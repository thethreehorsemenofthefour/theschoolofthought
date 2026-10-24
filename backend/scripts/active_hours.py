"""Load app/utils/active_hours.py directly so the runners avoid importing the Flask app package."""

import importlib.util
import os

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "utils", "active_hours.py")
_spec = importlib.util.spec_from_file_location("mirofish_active_hours", _path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

normalize_active_hours = _module.normalize_active_hours
