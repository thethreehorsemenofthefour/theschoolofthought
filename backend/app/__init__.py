"""
MiroFish Backend - Flask application factory
"""

import os
import warnings

# Silence multiprocessing resource_tracker warnings (from third-party libraries such as transformers).
# This must be set before any other import.
warnings.filterwarnings("ignore", message=".*resource_tracker.*")

from flask import Flask, request
from flask_cors import CORS

from .config import Config
from .utils.logger import setup_logger, get_logger


def create_app(config_class=Config):
    """Flask application factory"""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # JSON encoding: keep non-ASCII text readable instead of \uXXXX escapes.
    # Flask >= 2.3 uses app.json.ensure_ascii; older versions use the JSON_AS_ASCII setting.
    if hasattr(app, 'json') and hasattr(app.json, 'ensure_ascii'):
        app.json.ensure_ascii = False

    # Logging
    logger = setup_logger('mirofish')

    # Only log startup in the reloader child process (avoids printing twice in debug mode)
    is_reloader_process = os.environ.get('WERKZEUG_RUN_MAIN') == 'true'
    debug_mode = app.config.get('DEBUG', False)
    should_log_startup = not debug_mode or is_reloader_process

    if should_log_startup:
        logger.info("=" * 50)
        logger.info("MiroFish Backend starting...")
        logger.info("=" * 50)

    # Enable CORS
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # Register the simulation process cleanup (terminates all simulation processes on shutdown)
    from .services.simulation_runner import SimulationRunner
    SimulationRunner.register_cleanup()
    if should_log_startup:
        logger.info("Registered simulation process cleanup")

    # Request logging middleware
    @app.before_request
    def log_request():
        logger = get_logger('mirofish.request')
        logger.debug(f"Request: {request.method} {request.path}")
        if request.content_type and 'json' in request.content_type:
            logger.debug(f"Request body: {request.get_json(silent=True)}")

    @app.after_request
    def log_response(response):
        logger = get_logger('mirofish.request')
        logger.debug(f"Response: {response.status_code}")
        return response

    # Register blueprints
    from .api import graph_bp, simulation_bp, report_bp
    from .api.audit import audit_bp
    from mirofish_audit.flask_api import create_audit_blueprint
    app.register_blueprint(graph_bp, url_prefix='/api/graph')
    app.register_blueprint(simulation_bp, url_prefix='/api/simulation')
    app.register_blueprint(audit_bp, url_prefix='/api/simulation')
    app.register_blueprint(report_bp, url_prefix='/api/report')
    # The chain dashboard reads MiroFish simulations and the Zep-free testing app's runs.
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    audit_roots = [Config.OASIS_SIMULATION_DATA_DIR, os.path.join(project_root, '.local', 'test-app', 'runs')]
    app.register_blueprint(create_audit_blueprint(audit_roots), url_prefix='/api/audit')
    # One OpenAI-compatible endpoint for every model call: OpenRouter free models, else local
    from .api.llm_gateway import create_llm_gateway_blueprint
    app.register_blueprint(create_llm_gateway_blueprint(), url_prefix='/llm')
    # Landing page: grill the prompt, research the web, write the brief
    from .api.research import research_bp
    app.register_blueprint(research_bp, url_prefix='/api/research')
    from .api.settings import settings_bp
    app.register_blueprint(settings_bp, url_prefix='/api/settings')
    from .api.history import history_bp
    app.register_blueprint(history_bp, url_prefix='/api/history')

    # Health check
    @app.route('/health')
    def health():
        return {'status': 'ok', 'service': 'MiroFish Backend'}

    if should_log_startup:
        logger.info("MiroFish Backend started")

    return app

