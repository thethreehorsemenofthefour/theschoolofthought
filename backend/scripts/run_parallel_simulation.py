"""
OASIS dual-platform parallel simulation script
Runs the Twitter and Reddit simulations concurrently from the same config file

Features:
- Parallel dual-platform (Twitter + Reddit) simulation
- Keeps the environment open after the simulation and enters command-wait mode
- Accepts Interview commands over IPC
- Supports single-agent and batch interviews
- Supports a remote close-environment command

Usage:
    python run_parallel_simulation.py --config simulation_config.json
    python run_parallel_simulation.py --config simulation_config.json --no-wait  # close immediately when finished
    python run_parallel_simulation.py --config simulation_config.json --twitter-only
    python run_parallel_simulation.py --config simulation_config.json --reddit-only

Log layout:
    sim_xxx/
    ├── twitter/
    │   └── actions.jsonl    # Twitter action log
    ├── reddit/
    │   └── actions.jsonl    # Reddit action log
    ├── simulation.log       # main simulation process log
    └── run_state.json       # run state (queried by the API)
"""

# ============================================================
# Fix Windows encoding issues: force UTF-8 before any other imports.
# This works around the OASIS library opening files without an explicit encoding.
# ============================================================
import sys
import os

if sys.platform == 'win32':
    # Make UTF-8 Python's default I/O encoding
    # (affects every open() call that doesn't specify an encoding)
    os.environ.setdefault('PYTHONUTF8', '1')
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    
    # Reconfigure stdout/stderr as UTF-8 (prevents garbled non-ASCII console output)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    
    # Force the default encoding used by open().
    # Note: this normally has to be set at interpreter startup and may not take effect at runtime,
    # so we also monkey-patch the built-in open().
    import builtins
    _original_open = builtins.open
    
    def _utf8_open(file, mode='r', buffering=-1, encoding=None, errors=None, 
                   newline=None, closefd=True, opener=None):
        """
        Wrap open() so text mode defaults to UTF-8.
        Fixes third-party libraries (e.g. OASIS) that open files without an explicit encoding.
        """
        # Only default the encoding for text (non-binary) mode when none was given
        if encoding is None and 'b' not in mode:
            encoding = 'utf-8'
        return _original_open(file, mode, buffering, encoding, errors, 
                              newline, closefd, opener)
    
    builtins.open = _utf8_open

import argparse
import asyncio
import json
import logging
import multiprocessing
import random
import signal
import sqlite3
import warnings
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple


# Globals used by the signal handlers
_shutdown_event = None
_cleanup_done = False

# Add the backend directory to sys.path
# (this script always lives in backend/scripts/)
_scripts_dir = os.path.dirname(os.path.abspath(__file__))
_backend_dir = os.path.abspath(os.path.join(_scripts_dir, '..'))
_project_root = os.path.abspath(os.path.join(_backend_dir, '..'))
sys.path.insert(0, _scripts_dir)
sys.path.insert(0, _backend_dir)

# Load the .env file from the project root (LLM_API_KEY etc.)
from dotenv import load_dotenv
_env_file = os.path.join(_project_root, '.env')
if os.path.exists(_env_file):
    load_dotenv(_env_file)
    print(f"Loaded environment config: {_env_file}")
else:
    # Fall back to backend/.env
    _backend_env = os.path.join(_backend_dir, '.env')
    if os.path.exists(_backend_env):
        load_dotenv(_backend_env)
        print(f"Loaded environment config: {_backend_env}")


class MaxTokensWarningFilter(logging.Filter):
    """Filter out camel-ai's max_tokens warning (we deliberately leave max_tokens unset so the model decides)."""
    
    def filter(self, record):
        # Drop records that carry the max_tokens warning
        if "max_tokens" in record.getMessage() and "Invalid or missing" in record.getMessage():
            return False
        return True


# Install the filter at import time so it is active before any camel code runs
logging.getLogger().addFilter(MaxTokensWarningFilter())


def disable_oasis_logging():
    """
    Silence the OASIS library's verbose logging.
    OASIS logs every agent observation and action, which is too noisy; we use our own action_logger instead.
    """
    # Disable all OASIS loggers
    oasis_loggers = [
        "social.agent",
        "social.twitter", 
        "social.rec",
        "oasis.env",
        "table",
    ]
    
    for logger_name in oasis_loggers:
        logger = logging.getLogger(logger_name)
        logger.setLevel(logging.CRITICAL)  # critical errors only
        logger.handlers.clear()
        logger.propagate = False


def init_logging_for_simulation(simulation_dir: str):
    """
    Initialise logging for a simulation run
    
    Args:
        simulation_dir: Path to the simulation directory
    """
    # Silence verbose OASIS logging
    disable_oasis_logging()
    
    # Remove the legacy log directory if present
    old_log_dir = os.path.join(simulation_dir, "log")
    if os.path.exists(old_log_dir):
        import shutil
        shutil.rmtree(old_log_dir, ignore_errors=True)


from action_logger import SimulationLogManager, PlatformActionLogger
from mirofish_audit.runtime import audit_session
from mirofish_audit.reasoning import model_config_from_env
from active_hours import normalize_active_hours
from agent_memory import limit_agent_memory

try:
    from camel.models import ModelFactory
    from camel.types import ModelPlatformType
    import oasis
    from oasis import (
        ActionType,
        LLMAction,
        ManualAction,
        generate_twitter_agent_graph,
        generate_reddit_agent_graph
    )
except ImportError as e:
    print(f"Error: missing dependency {e}")
    print("Please install it first: pip install oasis-ai camel-ai")
    sys.exit(1)


# Actions available on Twitter (INTERVIEW excluded; it can only be triggered manually via ManualAction)
TWITTER_ACTIONS = [
    ActionType.CREATE_POST,
    ActionType.LIKE_POST,
    ActionType.REPOST,
    ActionType.FOLLOW,
    ActionType.DO_NOTHING,
    ActionType.QUOTE_POST,
]

# Actions available on Reddit (INTERVIEW excluded; it can only be triggered manually via ManualAction)
REDDIT_ACTIONS = [
    ActionType.LIKE_POST,
    ActionType.DISLIKE_POST,
    ActionType.CREATE_POST,
    ActionType.CREATE_COMMENT,
    ActionType.LIKE_COMMENT,
    ActionType.DISLIKE_COMMENT,
    ActionType.SEARCH_POSTS,
    ActionType.SEARCH_USER,
    ActionType.TREND,
    ActionType.REFRESH,
    ActionType.DO_NOTHING,
    ActionType.FOLLOW,
    ActionType.MUTE,
]


# IPC constants
IPC_COMMANDS_DIR = "ipc_commands"
IPC_RESPONSES_DIR = "ipc_responses"
ENV_STATUS_FILE = "env_status.json"

class CommandType:
    """Command type constants"""
    INTERVIEW = "interview"
    BATCH_INTERVIEW = "batch_interview"
    CLOSE_ENV = "close_env"


class ParallelIPCHandler:
    """
    Dual-platform IPC command handler
    
    Holds both platform environments and handles Interview commands
    """
    
    def __init__(
        self,
        simulation_dir: str,
        twitter_env=None,
        twitter_agent_graph=None,
        reddit_env=None,
        reddit_agent_graph=None
    ):
        self.simulation_dir = simulation_dir
        self.twitter_env = twitter_env
        self.twitter_agent_graph = twitter_agent_graph
        self.reddit_env = reddit_env
        self.reddit_agent_graph = reddit_agent_graph
        
        self.commands_dir = os.path.join(simulation_dir, IPC_COMMANDS_DIR)
        self.responses_dir = os.path.join(simulation_dir, IPC_RESPONSES_DIR)
        self.status_file = os.path.join(simulation_dir, ENV_STATUS_FILE)
        
        # Make sure the directories exist
        os.makedirs(self.commands_dir, exist_ok=True)
        os.makedirs(self.responses_dir, exist_ok=True)
    
    def update_status(self, status: str):
        """Update the environment status file"""
        with open(self.status_file, 'w', encoding='utf-8') as f:
            json.dump({
                "status": status,
                "twitter_available": self.twitter_env is not None,
                "reddit_available": self.reddit_env is not None,
                "timestamp": datetime.now().isoformat()
            }, f, ensure_ascii=False, indent=2)
    
    def poll_command(self) -> Optional[Dict[str, Any]]:
        """Poll for a pending command"""
        if not os.path.exists(self.commands_dir):
            return None
        
        # Collect command files (sorted by modification time)
        command_files = []
        for filename in os.listdir(self.commands_dir):
            if filename.endswith('.json'):
                filepath = os.path.join(self.commands_dir, filename)
                command_files.append((filepath, os.path.getmtime(filepath)))
        
        command_files.sort(key=lambda x: x[1])
        
        for filepath, _ in command_files:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                continue
        
        return None
    
    def send_response(self, command_id: str, status: str, result: Dict = None, error: str = None):
        """Write a response"""
        response = {
            "command_id": command_id,
            "status": status,
            "result": result,
            "error": error,
            "timestamp": datetime.now().isoformat()
        }
        
        response_file = os.path.join(self.responses_dir, f"{command_id}.json")
        with open(response_file, 'w', encoding='utf-8') as f:
            json.dump(response, f, ensure_ascii=False, indent=2)
        
        # Delete the command file
        command_file = os.path.join(self.commands_dir, f"{command_id}.json")
        try:
            os.remove(command_file)
        except OSError:
            pass
    
    def _get_env_and_graph(self, platform: str):
        """
        Get the environment and agent_graph for a platform
        
        Args:
            platform: Platform name ("twitter" or "reddit")
            
        Returns:
            (env, agent_graph, platform_name) or (None, None, None)
        """
        if platform == "twitter" and self.twitter_env:
            return self.twitter_env, self.twitter_agent_graph, "twitter"
        elif platform == "reddit" and self.reddit_env:
            return self.reddit_env, self.reddit_agent_graph, "reddit"
        else:
            return None, None, None
    
    async def _interview_single_platform(self, agent_id: int, prompt: str, platform: str) -> Dict[str, Any]:
        """
        Run an Interview on a single platform
        
        Returns:
            A result dict, or a dict containing an error
        """
        env, agent_graph, actual_platform = self._get_env_and_graph(platform)
        
        if not env or not agent_graph:
            return {"platform": platform, "error": f"{platform} platform is unavailable"}
        
        try:
            agent = agent_graph.get_agent(agent_id)
            interview_action = ManualAction(
                action_type=ActionType.INTERVIEW,
                action_args={"prompt": prompt}
            )
            actions = {agent: interview_action}
            await env.step(actions)
            
            result = self._get_interview_result(agent_id, actual_platform)
            result["platform"] = actual_platform
            return result
            
        except Exception as e:
            return {"platform": platform, "error": str(e)}
    
    async def handle_interview(self, command_id: str, agent_id: int, prompt: str, platform: str = None) -> bool:
        """
        Handle a single-agent interview command
        
        Args:
            command_id: Command ID
            agent_id: Agent ID
            prompt: Interview question
            platform: Target platform (optional)
                - "twitter": interview on Twitter only
                - "reddit": interview on Reddit only
                - None/omitted: interview on both platforms and return combined results
            
        Returns:
            True on success, False on failure
        """
        # If a platform was specified, interview on that platform only
        if platform in ("twitter", "reddit"):
            result = await self._interview_single_platform(agent_id, prompt, platform)
            
            if "error" in result:
                self.send_response(command_id, "failed", error=result["error"])
                print(f"  Interview failed: agent_id={agent_id}, platform={platform}, error={result['error']}")
                return False
            else:
                self.send_response(command_id, "completed", result=result)
                print(f"  Interview completed: agent_id={agent_id}, platform={platform}")
                return True
        
        # No platform specified: interview on both platforms
        if not self.twitter_env and not self.reddit_env:
            self.send_response(command_id, "failed", error="No simulation environment available")
            return False
        
        results = {
            "agent_id": agent_id,
            "prompt": prompt,
            "platforms": {}
        }
        success_count = 0
        
        # Interview on both platforms in parallel
        tasks = []
        platforms_to_interview = []
        
        if self.twitter_env:
            tasks.append(self._interview_single_platform(agent_id, prompt, "twitter"))
            platforms_to_interview.append("twitter")
        
        if self.reddit_env:
            tasks.append(self._interview_single_platform(agent_id, prompt, "reddit"))
            platforms_to_interview.append("reddit")
        
        # Run concurrently
        platform_results = await asyncio.gather(*tasks)
        
        for platform_name, platform_result in zip(platforms_to_interview, platform_results):
            results["platforms"][platform_name] = platform_result
            if "error" not in platform_result:
                success_count += 1
        
        if success_count > 0:
            self.send_response(command_id, "completed", result=results)
            print(f"  Interview completed: agent_id={agent_id}, successful platforms={success_count}/{len(platforms_to_interview)}")
            return True
        else:
            errors = [f"{p}: {r.get('error', 'Unknown error')}" for p, r in results["platforms"].items()]
            self.send_response(command_id, "failed", error="; ".join(errors))
            print(f"  Interview failed: agent_id={agent_id}, all platforms failed")
            return False
    
    async def handle_batch_interview(self, command_id: str, interviews: List[Dict], platform: str = None) -> bool:
        """
        Handle a batch interview command
        
        Args:
            command_id: Command ID
            interviews: [{"agent_id": int, "prompt": str, "platform": str(optional)}, ...]
            platform: Default platform (each interview item may override it)
                - "twitter": interview on Twitter only
                - "reddit": interview on Reddit only
                - None/omitted: interview each agent on both platforms
        """
        # Group by platform
        twitter_interviews = []
        reddit_interviews = []
        both_platforms_interviews = []  # items to interview on both platforms
        
        for interview in interviews:
            item_platform = interview.get("platform", platform)
            if item_platform == "twitter":
                twitter_interviews.append(interview)
            elif item_platform == "reddit":
                reddit_interviews.append(interview)
            else:
                # No platform specified: interview on both
                both_platforms_interviews.append(interview)
        
        # Split both_platforms_interviews across the two platforms
        if both_platforms_interviews:
            if self.twitter_env:
                twitter_interviews.extend(both_platforms_interviews)
            if self.reddit_env:
                reddit_interviews.extend(both_platforms_interviews)
        
        results = {}
        
        # Run the Twitter interviews
        if twitter_interviews and self.twitter_env:
            try:
                twitter_actions = {}
                for interview in twitter_interviews:
                    agent_id = interview.get("agent_id")
                    prompt = interview.get("prompt", "")
                    try:
                        agent = self.twitter_agent_graph.get_agent(agent_id)
                        twitter_actions[agent] = ManualAction(
                            action_type=ActionType.INTERVIEW,
                            action_args={"prompt": prompt}
                        )
                    except Exception as e:
                        print(f"  Warning: could not get Twitter agent {agent_id}: {e}")
                
                if twitter_actions:
                    await self.twitter_env.step(twitter_actions)
                    
                    for interview in twitter_interviews:
                        agent_id = interview.get("agent_id")
                        result = self._get_interview_result(agent_id, "twitter")
                        result["platform"] = "twitter"
                        results[f"twitter_{agent_id}"] = result
            except Exception as e:
                print(f"  Twitter batch interview failed: {e}")
        
        # Run the Reddit interviews
        if reddit_interviews and self.reddit_env:
            try:
                reddit_actions = {}
                for interview in reddit_interviews:
                    agent_id = interview.get("agent_id")
                    prompt = interview.get("prompt", "")
                    try:
                        agent = self.reddit_agent_graph.get_agent(agent_id)
                        reddit_actions[agent] = ManualAction(
                            action_type=ActionType.INTERVIEW,
                            action_args={"prompt": prompt}
                        )
                    except Exception as e:
                        print(f"  Warning: could not get Reddit agent {agent_id}: {e}")
                
                if reddit_actions:
                    await self.reddit_env.step(reddit_actions)
                    
                    for interview in reddit_interviews:
                        agent_id = interview.get("agent_id")
                        result = self._get_interview_result(agent_id, "reddit")
                        result["platform"] = "reddit"
                        results[f"reddit_{agent_id}"] = result
            except Exception as e:
                print(f"  Reddit batch interview failed: {e}")
        
        if results:
            self.send_response(command_id, "completed", result={
                "interviews_count": len(results),
                "results": results
            })
            print(f"  Batch interview completed: {len(results)} agents")
            return True
        else:
            self.send_response(command_id, "failed", error="No interviews succeeded")
            return False
    
    def _get_interview_result(self, agent_id: int, platform: str) -> Dict[str, Any]:
        """Fetch the latest Interview result from the database"""
        db_path = os.path.join(self.simulation_dir, f"{platform}_simulation.db")
        
        result = {
            "agent_id": agent_id,
            "response": None,
            "timestamp": None
        }
        
        if not os.path.exists(db_path):
            return result
        
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Query the most recent Interview record
            cursor.execute("""
                SELECT user_id, info, created_at
                FROM trace
                WHERE action = ? AND user_id = ?
                ORDER BY created_at DESC
                LIMIT 1
            """, (ActionType.INTERVIEW.value, agent_id))
            
            row = cursor.fetchone()
            if row:
                user_id, info_json, created_at = row
                try:
                    info = json.loads(info_json) if info_json else {}
                    result["response"] = info.get("response", info)
                    result["timestamp"] = created_at
                except json.JSONDecodeError:
                    result["response"] = info_json
            
            conn.close()
            
        except Exception as e:
            print(f"  Failed to read interview result: {e}")
        
        return result
    
    async def process_commands(self) -> bool:
        """
        Process pending commands
        
        Returns:
            True to keep running, False if the process should exit
        """
        command = self.poll_command()
        if not command:
            return True
        
        command_id = command.get("command_id")
        command_type = command.get("command_type")
        args = command.get("args", {})
        
        print(f"\nReceived IPC command: {command_type}, id={command_id}")
        
        if command_type == CommandType.INTERVIEW:
            await self.handle_interview(
                command_id,
                args.get("agent_id", 0),
                args.get("prompt", ""),
                args.get("platform")
            )
            return True
            
        elif command_type == CommandType.BATCH_INTERVIEW:
            await self.handle_batch_interview(
                command_id,
                args.get("interviews", []),
                args.get("platform")
            )
            return True
            
        elif command_type == CommandType.CLOSE_ENV:
            print("Received close-environment command")
            self.send_response(command_id, "completed", result={"message": "Environment is shutting down"})
            return False
        
        else:
            self.send_response(command_id, "failed", error=f"Unknown command type: {command_type}")
            return True


def load_config(config_path: str) -> Dict[str, Any]:
    """Load the config file"""
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


# Non-core action types to filter out (little analytical value)
FILTERED_ACTIONS = {'refresh', 'sign_up'}

# Action type map (database name -> canonical name)
ACTION_TYPE_MAP = {
    'create_post': 'CREATE_POST',
    'like_post': 'LIKE_POST',
    'dislike_post': 'DISLIKE_POST',
    'repost': 'REPOST',
    'quote_post': 'QUOTE_POST',
    'follow': 'FOLLOW',
    'mute': 'MUTE',
    'create_comment': 'CREATE_COMMENT',
    'like_comment': 'LIKE_COMMENT',
    'dislike_comment': 'DISLIKE_COMMENT',
    'search_posts': 'SEARCH_POSTS',
    'search_user': 'SEARCH_USER',
    'trend': 'TREND',
    'do_nothing': 'DO_NOTHING',
    'interview': 'INTERVIEW',
}


def get_agent_names_from_config(config: Dict[str, Any]) -> Dict[int, str]:
    """
    Build an agent_id -> entity_name map from simulation_config
    
    so actions.jsonl shows real entity names instead of placeholders like "Agent_0"
    
    Args:
        config: Contents of simulation_config.json
        
    Returns:
        Dict mapping agent_id -> entity_name
    """
    agent_names = {}
    agent_configs = config.get("agent_configs", [])
    
    for agent_config in agent_configs:
        agent_id = agent_config.get("agent_id")
        entity_name = agent_config.get("entity_name", f"Agent_{agent_id}")
        if agent_id is not None:
            agent_names[agent_id] = entity_name
    
    return agent_names


def fetch_new_actions_from_db(
    db_path: str,
    last_rowid: int,
    agent_names: Dict[int, str]
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Fetch new action records from the database and enrich them with context
    
    Args:
        db_path: Path to the database file
        last_rowid: Highest rowid read last time (rowid is used instead of created_at because platforms format created_at differently)
        agent_names: agent_id -> agent_name map
        
    Returns:
        (actions_list, new_last_rowid)
        - actions_list: list of actions, each with agent_id, agent_name, action_type, action_args (including context)
        - new_last_rowid: new highest rowid
    """
    actions = []
    new_last_rowid = last_rowid
    
    if not os.path.exists(db_path):
        return actions, new_last_rowid
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Track processed records by rowid (SQLite's built-in auto-increment column)
        # to avoid created_at format differences (Twitter uses integers, Reddit uses datetime strings)
        cursor.execute("""
            SELECT rowid, user_id, action, info
            FROM trace
            WHERE rowid > ?
            ORDER BY rowid ASC
        """, (last_rowid,))
        
        for rowid, user_id, action, info_json in cursor.fetchall():
            # Update the highest rowid
            new_last_rowid = rowid
            
            # Skip non-core actions
            if action in FILTERED_ACTIONS:
                continue
            
            # Parse action arguments
            try:
                action_args = json.loads(info_json) if info_json else {}
            except json.JSONDecodeError:
                action_args = {}
            
            # Slim down action_args to the key fields (content is kept in full, not truncated)
            simplified_args = {}
            if 'content' in action_args:
                simplified_args['content'] = action_args['content']
            if 'post_id' in action_args:
                simplified_args['post_id'] = action_args['post_id']
            if 'comment_id' in action_args:
                simplified_args['comment_id'] = action_args['comment_id']
            if 'quoted_id' in action_args:
                simplified_args['quoted_id'] = action_args['quoted_id']
            if 'new_post_id' in action_args:
                simplified_args['new_post_id'] = action_args['new_post_id']
            if 'follow_id' in action_args:
                simplified_args['follow_id'] = action_args['follow_id']
            if 'query' in action_args:
                simplified_args['query'] = action_args['query']
            if 'like_id' in action_args:
                simplified_args['like_id'] = action_args['like_id']
            if 'dislike_id' in action_args:
                simplified_args['dislike_id'] = action_args['dislike_id']
            
            # Map the action type name
            action_type = ACTION_TYPE_MAP.get(action, action.upper())
            
            # Add context (post content, user names, etc.)
            _enrich_action_context(cursor, action_type, simplified_args, agent_names)
            
            actions.append({
                'agent_id': user_id,
                'agent_name': agent_names.get(user_id, f'Agent_{user_id}'),
                'action_type': action_type,
                'action_args': simplified_args,
            })
        
        conn.close()
    except Exception as e:
        print(f"Failed to read actions from database: {e}")
    
    return actions, new_last_rowid


def _enrich_action_context(
    cursor,
    action_type: str,
    action_args: Dict[str, Any],
    agent_names: Dict[int, str]
) -> None:
    """
    Enrich an action with context (post content, user names, etc.)
    
    Args:
        cursor: Database cursor
        action_type: Action type
        action_args: Action arguments (modified in place)
        agent_names: agent_id -> agent_name map
    """
    try:
        # Like/dislike post: add post content and author
        if action_type in ('LIKE_POST', 'DISLIKE_POST'):
            post_id = action_args.get('post_id')
            if post_id:
                post_info = _get_post_info(cursor, post_id, agent_names)
                if post_info:
                    action_args['post_content'] = post_info.get('content', '')
                    action_args['post_author_name'] = post_info.get('author_name', '')
        
        # Repost: add original post content and author
        elif action_type == 'REPOST':
            new_post_id = action_args.get('new_post_id')
            if new_post_id:
                # A repost's original_post_id points at the original post
                cursor.execute("""
                    SELECT original_post_id FROM post WHERE post_id = ?
                """, (new_post_id,))
                row = cursor.fetchone()
                if row and row[0]:
                    original_post_id = row[0]
                    original_info = _get_post_info(cursor, original_post_id, agent_names)
                    if original_info:
                        action_args['original_content'] = original_info.get('content', '')
                        action_args['original_author_name'] = original_info.get('author_name', '')
        
        # Quote post: add original content, author and the quote text
        elif action_type == 'QUOTE_POST':
            quoted_id = action_args.get('quoted_id')
            new_post_id = action_args.get('new_post_id')
            
            if quoted_id:
                original_info = _get_post_info(cursor, quoted_id, agent_names)
                if original_info:
                    action_args['original_content'] = original_info.get('content', '')
                    action_args['original_author_name'] = original_info.get('author_name', '')
            
            # Get the quote post's commentary (quote_content)
            if new_post_id:
                cursor.execute("""
                    SELECT quote_content FROM post WHERE post_id = ?
                """, (new_post_id,))
                row = cursor.fetchone()
                if row and row[0]:
                    action_args['quote_content'] = row[0]
        
        # Follow: add the followed user's name
        elif action_type == 'FOLLOW':
            follow_id = action_args.get('follow_id')
            if follow_id:
                # Look up followee_id in the follow table
                cursor.execute("""
                    SELECT followee_id FROM follow WHERE follow_id = ?
                """, (follow_id,))
                row = cursor.fetchone()
                if row:
                    followee_id = row[0]
                    target_name = _get_user_name(cursor, followee_id, agent_names)
                    if target_name:
                        action_args['target_user_name'] = target_name
        
        # Mute: add the muted user's name
        elif action_type == 'MUTE':
            # Get user_id or target_id from action_args
            target_id = action_args.get('user_id') or action_args.get('target_id')
            if target_id:
                target_name = _get_user_name(cursor, target_id, agent_names)
                if target_name:
                    action_args['target_user_name'] = target_name
        
        # Like/dislike comment: add comment content and author
        elif action_type in ('LIKE_COMMENT', 'DISLIKE_COMMENT'):
            comment_id = action_args.get('comment_id')
            if comment_id:
                comment_info = _get_comment_info(cursor, comment_id, agent_names)
                if comment_info:
                    action_args['comment_content'] = comment_info.get('content', '')
                    action_args['comment_author_name'] = comment_info.get('author_name', '')
        
        # Create comment: add details of the post being commented on
        elif action_type == 'CREATE_COMMENT':
            post_id = action_args.get('post_id')
            if post_id:
                post_info = _get_post_info(cursor, post_id, agent_names)
                if post_info:
                    action_args['post_content'] = post_info.get('content', '')
                    action_args['post_author_name'] = post_info.get('author_name', '')
    
    except Exception as e:
        # Context enrichment failures must not break the main flow
        print(f"Failed to enrich action context: {e}")


def _get_post_info(
    cursor,
    post_id: int,
    agent_names: Dict[int, str]
) -> Optional[Dict[str, str]]:
    """
    Get post details
    
    Args:
        cursor: Database cursor
        post_id: Post ID
        agent_names: agent_id -> agent_name map
        
    Returns:
        Dict with content and author_name, or None
    """
    try:
        cursor.execute("""
            SELECT p.content, p.user_id, u.agent_id
            FROM post p
            LEFT JOIN user u ON p.user_id = u.user_id
            WHERE p.post_id = ?
        """, (post_id,))
        row = cursor.fetchone()
        if row:
            content = row[0] or ''
            user_id = row[1]
            agent_id = row[2]
            
            # Prefer the name from agent_names
            author_name = ''
            if agent_id is not None and agent_id in agent_names:
                author_name = agent_names[agent_id]
            elif user_id:
                # Fall back to the name in the user table
                cursor.execute("SELECT name, user_name FROM user WHERE user_id = ?", (user_id,))
                user_row = cursor.fetchone()
                if user_row:
                    author_name = user_row[0] or user_row[1] or ''
            
            return {'content': content, 'author_name': author_name}
    except Exception:
        pass
    return None


def _get_user_name(
    cursor,
    user_id: int,
    agent_names: Dict[int, str]
) -> Optional[str]:
    """
    Get a user's display name
    
    Args:
        cursor: Database cursor
        user_id: User ID
        agent_names: agent_id -> agent_name map
        
    Returns:
        The user's name, or None
    """
    try:
        cursor.execute("""
            SELECT agent_id, name, user_name FROM user WHERE user_id = ?
        """, (user_id,))
        row = cursor.fetchone()
        if row:
            agent_id = row[0]
            name = row[1]
            user_name = row[2]
            
            # Prefer the name from agent_names
            if agent_id is not None and agent_id in agent_names:
                return agent_names[agent_id]
            return name or user_name or ''
    except Exception:
        pass
    return None


def _get_comment_info(
    cursor,
    comment_id: int,
    agent_names: Dict[int, str]
) -> Optional[Dict[str, str]]:
    """
    Get comment details
    
    Args:
        cursor: Database cursor
        comment_id: Comment ID
        agent_names: agent_id -> agent_name map
        
    Returns:
        Dict with content and author_name, or None
    """
    try:
        cursor.execute("""
            SELECT c.content, c.user_id, u.agent_id
            FROM comment c
            LEFT JOIN user u ON c.user_id = u.user_id
            WHERE c.comment_id = ?
        """, (comment_id,))
        row = cursor.fetchone()
        if row:
            content = row[0] or ''
            user_id = row[1]
            agent_id = row[2]
            
            # Prefer the name from agent_names
            author_name = ''
            if agent_id is not None and agent_id in agent_names:
                author_name = agent_names[agent_id]
            elif user_id:
                # Fall back to the name in the user table
                cursor.execute("SELECT name, user_name FROM user WHERE user_id = ?", (user_id,))
                user_row = cursor.fetchone()
                if user_row:
                    author_name = user_row[0] or user_row[1] or ''
            
            return {'content': content, 'author_name': author_name}
    except Exception:
        pass
    return None


def create_model(config: Dict[str, Any], use_boost: bool = False):
    """
    Create the LLM model
    
    Supports two LLM configs to speed up parallel simulation:
    - Default config: LLM_API_KEY, LLM_BASE_URL, LLM_MODEL_NAME
    - Boost config (optional): LLM_BOOST_API_KEY, LLM_BOOST_BASE_URL, LLM_BOOST_MODEL_NAME
    
    With a boost LLM configured, each platform can use a different API provider for more concurrency.
    
    Args:
        config: Simulation config dict
        use_boost: Use the boost LLM config if available
    """
    # Check for a boost config
    boost_api_key = os.environ.get("LLM_BOOST_API_KEY", "")
    boost_base_url = os.environ.get("LLM_BOOST_BASE_URL", "")
    boost_model = os.environ.get("LLM_BOOST_MODEL_NAME", "")
    has_boost_config = bool(boost_api_key)
    
    # Choose which LLM to use based on the argument and available config
    if use_boost and has_boost_config:
        # Use the boost config
        llm_api_key = boost_api_key
        llm_base_url = boost_base_url
        llm_model = boost_model or os.environ.get("LLM_MODEL_NAME", "")
        config_label = "[Boost LLM]"
    else:
        # Use the default config
        llm_api_key = os.environ.get("LLM_API_KEY", "")
        llm_base_url = os.environ.get("LLM_BASE_URL", "")
        llm_model = os.environ.get("LLM_MODEL_NAME", "")
        config_label = "[Default LLM]"
    
    # Fall back to the config if .env has no model name
    if not llm_model:
        llm_model = config.get("llm_model", "gpt-4o-mini")
    
    # Set the environment variables camel-ai expects
    if llm_api_key:
        os.environ["OPENAI_API_KEY"] = llm_api_key
    
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Missing API key: set LLM_API_KEY in the .env file at the project root")
    
    if llm_base_url:
        os.environ["OPENAI_API_BASE_URL"] = llm_base_url
    
    print(f"{config_label} model={llm_model}, base_url={llm_base_url[:40] if llm_base_url else 'default'}...")
    
    return ModelFactory.create(
        model_platform=ModelPlatformType.OPENAI,
        model_type=llm_model,
        model_config_dict=model_config_from_env(),
    )


def get_active_agents_for_round(
    env,
    config: Dict[str, Any],
    current_hour: int,
    round_num: int
) -> List:
    """Decide which agents are active this round, based on time and config"""
    time_config = config.get("time_config", {})
    agent_configs = config.get("agent_configs", [])
    
    base_min = time_config.get("agents_per_hour_min", 5)
    base_max = time_config.get("agents_per_hour_max", 20)
    
    peak_hours = time_config.get("peak_hours", [9, 10, 11, 14, 15, 20, 21, 22])
    off_peak_hours = time_config.get("off_peak_hours", [0, 1, 2, 3, 4, 5])
    
    if current_hour in peak_hours:
        multiplier = time_config.get("peak_activity_multiplier", 1.5)
    elif current_hour in off_peak_hours:
        multiplier = time_config.get("off_peak_activity_multiplier", 0.3)
    else:
        multiplier = 1.0
    
    target_count = int(random.uniform(base_min, base_max) * multiplier)
    
    candidates = []
    for cfg in agent_configs:
        agent_id = cfg.get("agent_id", 0)
        active_hours = normalize_active_hours(cfg.get("active_hours"))
        activity_level = cfg.get("activity_level", 0.5)
        
        if current_hour not in active_hours:
            continue
        
        if random.random() < activity_level:
            candidates.append(agent_id)
    
    selected_ids = random.sample(
        candidates, 
        min(target_count, len(candidates))
    ) if candidates else []
    if not selected_ids:
        # Someone is awake at this hour: a round should not pass without a decision
        awake = [cfg.get("agent_id", 0) for cfg in agent_configs
                 if current_hour in normalize_active_hours(cfg.get("active_hours"))]
        if awake:
            selected_ids = [random.choice(awake)]
    
    active_agents = []
    for agent_id in selected_ids:
        try:
            agent = env.agent_graph.get_agent(agent_id)
            active_agents.append((agent_id, agent))
        except Exception:
            pass
    
    return active_agents


def events_due(events, round_no: int, total_rounds: int) -> list:
    """Scheduled events that fall in this round: an explicit "round", else "after_fraction" of the run."""
    due = []
    for event in events or []:
        if not isinstance(event, dict) or not event.get("content"):
            continue
        try:
            at = int(event["round"]) if event.get("round") is not None else round(float(event.get("after_fraction", 0.5)) * total_rounds)
        except (TypeError, ValueError):
            continue
        if max(1, min(int(at), total_rounds)) == round_no:
            due.append(event)
    return due


async def post_events(env, events, log_info) -> list:
    """Post scheduled events as their assigned agents; returns the poster ids."""
    actions, posters = {}, []
    for event in events:
        agent_id = event.get("poster_agent_id", 0)
        try:
            agent = env.agent_graph.get_agent(agent_id)
        except Exception:
            continue
        action = ManualAction(action_type=ActionType.CREATE_POST, action_args={"content": event["content"]})
        if agent in actions:
            actions[agent] = actions[agent] if isinstance(actions[agent], list) else [actions[agent]]
            actions[agent].append(action)
        else:
            actions[agent] = action
        posters.append(agent_id)
    if actions:
        await env.step(actions)
        log_info(f"Posted {len(events)} scheduled event(s)")
    return posters


def log_round_actions(action_logger, db_path: str, last_rowid: int, agent_names: Dict[int, str], round_no: int):
    """Log every action the database recorded since last time under this round; returns (count, last_rowid)."""
    actual, last_rowid = fetch_new_actions_from_db(db_path, last_rowid, agent_names)
    for data in actual:
        if action_logger:
            action_logger.log_action(round_num=round_no, agent_id=data['agent_id'], agent_name=data['agent_name'],
                                     action_type=data['action_type'], action_args=data['action_args'])
    return len(actual), last_rowid


def anyone_active(config: Dict[str, Any], hour: int) -> bool:
    """True when at least one agent's active hours include this hour."""
    return any(hour in normalize_active_hours(cfg.get("active_hours")) for cfg in config.get("agent_configs", []))


class PlatformSimulation:
    """Container for a platform simulation result"""
    def __init__(self):
        self.env = None
        self.agent_graph = None
        self.total_actions = 0


async def run_twitter_simulation(
    config: Dict[str, Any], 
    simulation_dir: str,
    action_logger: Optional[PlatformActionLogger] = None,
    main_logger: Optional[SimulationLogManager] = None,
    max_rounds: Optional[int] = None,
    audit=None,
) -> PlatformSimulation:
    """Run the Twitter simulation
    
    Args:
        config: Simulation config
        simulation_dir: Simulation directory
        action_logger: Action logger
        main_logger: Main log manager
        max_rounds: Maximum number of rounds (optional, truncates long simulations)
        
    Returns:
        PlatformSimulation: Result object holding env and agent_graph
    """
    result = PlatformSimulation()
    
    def log_info(msg):
        if main_logger:
            main_logger.info(f"[Twitter] {msg}")
        print(f"[Twitter] {msg}")
    
    log_info("Initialising...")
    
    # Twitter uses the default LLM config
    model = create_model(config, use_boost=False)
    
    # OASIS Twitter uses CSV profiles
    profile_path = os.path.join(simulation_dir, "twitter_profiles.csv")
    if not os.path.exists(profile_path):
        log_info(f"Error: profile file not found: {profile_path}")
        raise FileNotFoundError(profile_path)
    
    result.agent_graph = await generate_twitter_agent_graph(
        profile_path=profile_path,
        model=model,
        available_actions=TWITTER_ACTIONS,
    )
    limit_agent_memory(result.agent_graph)
    
    # Get real agent names from the config (entity_name rather than the default Agent_X)
    agent_names = get_agent_names_from_config(config)
    # Use the OASIS default name for any agent missing from the config
    for agent_id, agent in result.agent_graph.get_agents():
        if agent_id not in agent_names:
            agent_names[agent_id] = getattr(agent, 'name', f'Agent_{agent_id}')
    
    db_path = os.path.join(simulation_dir, "twitter_simulation.db")
    if os.path.exists(db_path):
        os.remove(db_path)
    
    result.env = oasis.make(
        agent_graph=result.agent_graph,
        platform=oasis.DefaultPlatformType.TWITTER,
        database_path=db_path,
        semaphore=30,  # cap concurrent LLM requests to avoid overloading the API
    )
    
    await result.env.reset()
    if audit:
        audit.bind(result.env, "twitter")
        audit.begin_round("twitter", 0)
    log_info("Environment started")
    
    if action_logger:
        action_logger.log_simulation_start(config)
    
    total_actions = 0
    last_rowid = 0  # last processed database row (rowid avoids created_at format differences)
    
    # Run the initial events
    event_config = config.get("event_config", {})
    initial_posts = event_config.get("initial_posts", [])
    scheduled_events = event_config.get("scheduled_events", [])
    
    # Log the start of round 0 (initial events phase)
    if action_logger:
        action_logger.log_round_start(0, 0)  # round 0, simulated_hour 0
    
    initial_action_count = 0
    if initial_posts:
        initial_actions = {}
        for post in initial_posts:
            agent_id = post.get("poster_agent_id", 0)
            content = post.get("content", "")
            try:
                agent = result.env.agent_graph.get_agent(agent_id)
                initial_action = ManualAction(
                    action_type=ActionType.CREATE_POST,
                    action_args={"content": content}
                )
                if agent in initial_actions:
                    if not isinstance(initial_actions[agent], list):
                        initial_actions[agent] = [initial_actions[agent]]
                    initial_actions[agent].append(initial_action)
                else:
                    initial_actions[agent] = initial_action
                
                if action_logger:
                    action_logger.log_action(
                        round_num=0,
                        agent_id=agent_id,
                        agent_name=agent_names.get(agent_id, f"Agent_{agent_id}"),
                        action_type="CREATE_POST",
                        action_args={"content": content}
                    )
                    total_actions += 1
                    initial_action_count += 1
            except Exception:
                if audit:
                    raise
        
        if initial_actions:
            await result.env.step(initial_actions)
            log_info(f"Published {len(initial_actions)} initial posts")
            # Logged above already: move past the seed rows so the first active round does not log them again
            _, last_rowid = fetch_new_actions_from_db(db_path, last_rowid, agent_names)
    
    # Log the end of round 0
    if audit:
        await audit.end_round("twitter", 0, [p.get("poster_agent_id", 0) for p in initial_posts])

    if action_logger:
        action_logger.log_round_end(0, initial_action_count)
    
    # Main simulation loop
    time_config = config.get("time_config", {})
    total_hours = time_config.get("total_simulation_hours", 72)
    minutes_per_round = time_config.get("minutes_per_round", 30)
    # Hour of day the first round represents (0 = midnight, the original behaviour)
    start_hour = int(time_config.get("start_hour", 0)) % 24
    total_rounds = (total_hours * 60) // minutes_per_round
    
    # Truncate to max_rounds if given
    if max_rounds is not None and max_rounds > 0:
        original_rounds = total_rounds
        total_rounds = min(total_rounds, max_rounds)
        if total_rounds < original_rounds:
            log_info(f"Rounds truncated: {original_rounds} -> {total_rounds} (max_rounds={max_rounds})")
    
    start_time = datetime.now()
    
    skipped_minutes = 0  # clock time skipped over hours when no agent is active
    for round_num in range(total_rounds):
        # Check for a shutdown signal
        if _shutdown_event and _shutdown_event.is_set():
            if main_logger:
                main_logger.info(f"Shutdown signal received, stopping simulation at round {round_num + 1}")
            break
        
        simulated_minutes = start_hour * 60 + round_num * minutes_per_round + skipped_minutes
        # A capped run should not spend its rounds asleep: jump to the next hour someone is active
        for _ in range(24):
            if anyone_active(config, (simulated_minutes // 60) % 24):
                break
            simulated_minutes += 60
            skipped_minutes += 60
        simulated_hour = (simulated_minutes // 60) % 24
        simulated_day = simulated_minutes // (60 * 24) + 1
        
        active_agents = get_active_agents_for_round(
            result.env, config, simulated_hour, round_num
        )
        
        # Log the round start whether or not any agents are active
        if action_logger:
            action_logger.log_round_start(round_num + 1, simulated_hour)
        
        if audit:
            audit.begin_round("twitter", round_num + 1)

        # Scheduled events: developments that change the picture part-way through the run
        posters = await post_events(result.env, events_due(scheduled_events, round_num + 1, total_rounds), log_info)

        if not active_agents:
            count, last_rowid = log_round_actions(action_logger, db_path, last_rowid, agent_names, round_num + 1)
            total_actions += count
            if audit:
                await audit.end_round("twitter", round_num + 1, posters)
            if action_logger:
                action_logger.log_round_end(round_num + 1, count)
            continue

        actions = {agent: LLMAction() for _, agent in active_agents}
        await result.env.step(actions)

        # Log the actions the database recorded for this round (agents' and scheduled events')
        round_action_count, last_rowid = log_round_actions(action_logger, db_path, last_rowid, agent_names, round_num + 1)
        total_actions += round_action_count

        if action_logger:
            action_logger.log_round_end(round_num + 1, round_action_count)

        if audit:
            await audit.end_round("twitter", round_num + 1, [agent_id for agent_id, _ in active_agents] + posters)

        if (round_num + 1) % 20 == 0:
            progress = (round_num + 1) / total_rounds * 100
            log_info(f"Day {simulated_day}, {simulated_hour:02d}:00 - Round {round_num + 1}/{total_rounds} ({progress:.1f}%)")
    
    # Note: the environment is left open for Interview use
    
    if action_logger:
        action_logger.log_simulation_end(total_rounds, total_actions)
    
    result.total_actions = total_actions
    elapsed = (datetime.now() - start_time).total_seconds()
    log_info(f"Simulation loop finished! Elapsed: {elapsed:.1f}s, total actions: {total_actions}")
    
    return result


async def run_reddit_simulation(
    config: Dict[str, Any], 
    simulation_dir: str,
    action_logger: Optional[PlatformActionLogger] = None,
    main_logger: Optional[SimulationLogManager] = None,
    max_rounds: Optional[int] = None,
    audit=None,
) -> PlatformSimulation:
    """Run the Reddit simulation
    
    Args:
        config: Simulation config
        simulation_dir: Simulation directory
        action_logger: Action logger
        main_logger: Main log manager
        max_rounds: Maximum number of rounds (optional, truncates long simulations)
        
    Returns:
        PlatformSimulation: Result object holding env and agent_graph
    """
    result = PlatformSimulation()
    
    def log_info(msg):
        if main_logger:
            main_logger.info(f"[Reddit] {msg}")
        print(f"[Reddit] {msg}")
    
    log_info("Initialising...")
    
    # Reddit uses the boost LLM config if available, otherwise the default config
    model = create_model(config, use_boost=True)
    
    profile_path = os.path.join(simulation_dir, "reddit_profiles.json")
    if not os.path.exists(profile_path):
        log_info(f"Error: profile file not found: {profile_path}")
        raise FileNotFoundError(profile_path)
    
    result.agent_graph = await generate_reddit_agent_graph(
        profile_path=profile_path,
        model=model,
        available_actions=REDDIT_ACTIONS,
    )
    limit_agent_memory(result.agent_graph)
    
    # Get real agent names from the config (entity_name rather than the default Agent_X)
    agent_names = get_agent_names_from_config(config)
    # Use the OASIS default name for any agent missing from the config
    for agent_id, agent in result.agent_graph.get_agents():
        if agent_id not in agent_names:
            agent_names[agent_id] = getattr(agent, 'name', f'Agent_{agent_id}')
    
    db_path = os.path.join(simulation_dir, "reddit_simulation.db")
    if os.path.exists(db_path):
        os.remove(db_path)
    
    result.env = oasis.make(
        agent_graph=result.agent_graph,
        platform=oasis.DefaultPlatformType.REDDIT,
        database_path=db_path,
        semaphore=30,  # cap concurrent LLM requests to avoid overloading the API
    )
    
    await result.env.reset()
    if audit:
        audit.bind(result.env, "reddit")
        audit.begin_round("reddit", 0)
    log_info("Environment started")
    
    if action_logger:
        action_logger.log_simulation_start(config)
    
    total_actions = 0
    last_rowid = 0  # last processed database row (rowid avoids created_at format differences)
    
    # Run the initial events
    event_config = config.get("event_config", {})
    initial_posts = event_config.get("initial_posts", [])
    scheduled_events = event_config.get("scheduled_events", [])
    
    # Log the start of round 0 (initial events phase)
    if action_logger:
        action_logger.log_round_start(0, 0)  # round 0, simulated_hour 0
    
    initial_action_count = 0
    if initial_posts:
        initial_actions = {}
        for post in initial_posts:
            agent_id = post.get("poster_agent_id", 0)
            content = post.get("content", "")
            try:
                agent = result.env.agent_graph.get_agent(agent_id)
                if agent in initial_actions:
                    if not isinstance(initial_actions[agent], list):
                        initial_actions[agent] = [initial_actions[agent]]
                    initial_actions[agent].append(ManualAction(
                        action_type=ActionType.CREATE_POST,
                        action_args={"content": content}
                    ))
                else:
                    initial_actions[agent] = ManualAction(
                        action_type=ActionType.CREATE_POST,
                        action_args={"content": content}
                    )
                
                if action_logger:
                    action_logger.log_action(
                        round_num=0,
                        agent_id=agent_id,
                        agent_name=agent_names.get(agent_id, f"Agent_{agent_id}"),
                        action_type="CREATE_POST",
                        action_args={"content": content}
                    )
                    total_actions += 1
                    initial_action_count += 1
            except Exception:
                if audit:
                    raise
        
        if initial_actions:
            await result.env.step(initial_actions)
            log_info(f"Published {len(initial_actions)} initial posts")
            # Logged above already: move past the seed rows so the first active round does not log them again
            _, last_rowid = fetch_new_actions_from_db(db_path, last_rowid, agent_names)
    
    # Log the end of round 0
    if audit:
        await audit.end_round("reddit", 0, [p.get("poster_agent_id", 0) for p in initial_posts])

    if action_logger:
        action_logger.log_round_end(0, initial_action_count)
    
    # Main simulation loop
    time_config = config.get("time_config", {})
    total_hours = time_config.get("total_simulation_hours", 72)
    minutes_per_round = time_config.get("minutes_per_round", 30)
    # Hour of day the first round represents (0 = midnight, the original behaviour)
    start_hour = int(time_config.get("start_hour", 0)) % 24
    total_rounds = (total_hours * 60) // minutes_per_round
    
    # Truncate to max_rounds if given
    if max_rounds is not None and max_rounds > 0:
        original_rounds = total_rounds
        total_rounds = min(total_rounds, max_rounds)
        if total_rounds < original_rounds:
            log_info(f"Rounds truncated: {original_rounds} -> {total_rounds} (max_rounds={max_rounds})")
    
    start_time = datetime.now()
    
    skipped_minutes = 0  # clock time skipped over hours when no agent is active
    for round_num in range(total_rounds):
        # Check for a shutdown signal
        if _shutdown_event and _shutdown_event.is_set():
            if main_logger:
                main_logger.info(f"Shutdown signal received, stopping simulation at round {round_num + 1}")
            break
        
        simulated_minutes = start_hour * 60 + round_num * minutes_per_round + skipped_minutes
        # A capped run should not spend its rounds asleep: jump to the next hour someone is active
        for _ in range(24):
            if anyone_active(config, (simulated_minutes // 60) % 24):
                break
            simulated_minutes += 60
            skipped_minutes += 60
        simulated_hour = (simulated_minutes // 60) % 24
        simulated_day = simulated_minutes // (60 * 24) + 1
        
        active_agents = get_active_agents_for_round(
            result.env, config, simulated_hour, round_num
        )
        
        # Log the round start whether or not any agents are active
        if action_logger:
            action_logger.log_round_start(round_num + 1, simulated_hour)
        
        if audit:
            audit.begin_round("reddit", round_num + 1)

        # Scheduled events: developments that change the picture part-way through the run
        posters = await post_events(result.env, events_due(scheduled_events, round_num + 1, total_rounds), log_info)

        if not active_agents:
            count, last_rowid = log_round_actions(action_logger, db_path, last_rowid, agent_names, round_num + 1)
            total_actions += count
            if audit:
                await audit.end_round("reddit", round_num + 1, posters)
            if action_logger:
                action_logger.log_round_end(round_num + 1, count)
            continue

        actions = {agent: LLMAction() for _, agent in active_agents}
        await result.env.step(actions)

        # Log the actions the database recorded for this round (agents' and scheduled events')
        round_action_count, last_rowid = log_round_actions(action_logger, db_path, last_rowid, agent_names, round_num + 1)
        total_actions += round_action_count

        if action_logger:
            action_logger.log_round_end(round_num + 1, round_action_count)

        if audit:
            await audit.end_round("reddit", round_num + 1, [agent_id for agent_id, _ in active_agents] + posters)

        if (round_num + 1) % 20 == 0:
            progress = (round_num + 1) / total_rounds * 100
            log_info(f"Day {simulated_day}, {simulated_hour:02d}:00 - Round {round_num + 1}/{total_rounds} ({progress:.1f}%)")
    
    # Note: the environment is left open for Interview use
    
    if action_logger:
        action_logger.log_simulation_end(total_rounds, total_actions)
    
    result.total_actions = total_actions
    elapsed = (datetime.now() - start_time).total_seconds()
    log_info(f"Simulation loop finished! Elapsed: {elapsed:.1f}s, total actions: {total_actions}")
    
    return result


async def main():
    parser = argparse.ArgumentParser(description='OASIS dual-platform parallel simulation')
    parser.add_argument(
        '--config', 
        type=str, 
        required=True,
        help='Path to the config file (simulation_config.json)'
    )
    parser.add_argument(
        '--twitter-only',
        action='store_true',
        help='Run only the Twitter simulation'
    )
    parser.add_argument(
        '--reddit-only',
        action='store_true',
        help='Run only the Reddit simulation'
    )
    parser.add_argument(
        '--max-rounds',
        type=int,
        default=None,
        help='Maximum number of rounds (optional, truncates long simulations)'
    )
    parser.add_argument(
        '--no-wait',
        action='store_true',
        default=False,
        help='Close the environment as soon as the simulation finishes instead of waiting for commands'
    )
    
    args = parser.parse_args()
    
    # Create the shutdown event at the start of main so the whole program can react to exit signals
    global _shutdown_event
    _shutdown_event = asyncio.Event()
    
    if not os.path.exists(args.config):
        print(f"Error: config file not found: {args.config}")
        sys.exit(1)
    
    config = load_config(args.config)
    simulation_dir = os.path.dirname(args.config) or "."
    wait_for_commands = not args.no_wait
    
    # Initialise logging (silence OASIS logs, clean up old files)
    init_logging_for_simulation(simulation_dir)
    
    # Create the log manager
    log_manager = SimulationLogManager(simulation_dir)
    twitter_logger = log_manager.get_twitter_logger()
    reddit_logger = log_manager.get_reddit_logger()
    
    log_manager.info("=" * 60)
    log_manager.info("OASIS dual-platform parallel simulation")
    log_manager.info(f"Config file: {args.config}")
    log_manager.info(f"Simulation ID: {config.get('simulation_id', 'unknown')}")
    log_manager.info(f"Command-wait mode: {'enabled' if wait_for_commands else 'disabled'}")
    log_manager.info("=" * 60)
    
    time_config = config.get("time_config", {})
    total_hours = time_config.get('total_simulation_hours', 72)
    minutes_per_round = time_config.get('minutes_per_round', 30)
    config_total_rounds = (total_hours * 60) // minutes_per_round
    
    log_manager.info(f"Simulation parameters:")
    log_manager.info(f"  - Total simulated time: {total_hours} hours")
    log_manager.info(f"  - Time per round: {minutes_per_round} minutes")
    log_manager.info(f"  - Configured total rounds: {config_total_rounds}")
    if args.max_rounds:
        log_manager.info(f"  - Max rounds limit: {args.max_rounds}")
        if args.max_rounds < config_total_rounds:
            log_manager.info(f"  - Rounds to run: {args.max_rounds} (truncated)")
    log_manager.info(f"  - Agent count: {len(config.get('agent_configs', []))}")
    
    log_manager.info("Log layout:")
    log_manager.info(f"  - Main log: simulation.log")
    log_manager.info(f"  - Twitter actions: twitter/actions.jsonl")
    log_manager.info(f"  - Reddit actions: reddit/actions.jsonl")
    log_manager.info("=" * 60)
    
    platforms = ["twitter"] if args.twitter_only else ["reddit"] if args.reddit_only else ["twitter", "reddit"]
    async with audit_session(simulation_dir, config, platforms, _shutdown_event) as audit:
        start_time = datetime.now()

        # Results for each platform
        twitter_result: Optional[PlatformSimulation] = None
        reddit_result: Optional[PlatformSimulation] = None

        if args.twitter_only:
            twitter_result = await run_twitter_simulation(config, simulation_dir, twitter_logger, log_manager, args.max_rounds, audit=audit)
        elif args.reddit_only:
            reddit_result = await run_reddit_simulation(config, simulation_dir, reddit_logger, log_manager, args.max_rounds, audit=audit)
        else:
            # Run in parallel (each platform has its own action logger)
            results = await asyncio.gather(
                run_twitter_simulation(config, simulation_dir, twitter_logger, log_manager, args.max_rounds, audit=audit),
                run_reddit_simulation(config, simulation_dir, reddit_logger, log_manager, args.max_rounds, audit=audit),
            )
            twitter_result, reddit_result = results

        total_elapsed = (datetime.now() - start_time).total_seconds()
        log_manager.info("=" * 60)
        log_manager.info(f"Simulation loop finished! Total elapsed: {total_elapsed:.1f}s")

        # Enter command-wait mode if enabled
        if wait_for_commands:
            log_manager.info("")
            log_manager.info("=" * 60)
            log_manager.info("Entering command-wait mode - environment stays running")
            log_manager.info("Supported commands: interview, batch_interview, close_env")
            log_manager.info("=" * 60)

            # Create the IPC handler
            ipc_handler = ParallelIPCHandler(
                simulation_dir=simulation_dir,
                twitter_env=twitter_result.env if twitter_result else None,
                twitter_agent_graph=twitter_result.agent_graph if twitter_result else None,
                reddit_env=reddit_result.env if reddit_result else None,
                reddit_agent_graph=reddit_result.agent_graph if reddit_result else None
            )
            ipc_handler.update_status("alive")

            # Command-wait loop (uses the global _shutdown_event)
            try:
                while not _shutdown_event.is_set():
                    should_continue = await ipc_handler.process_commands()
                    if not should_continue:
                        break
                    # Use wait_for instead of sleep so shutdown_event is honoured
                    try:
                        await asyncio.wait_for(_shutdown_event.wait(), timeout=0.5)
                        break  # shutdown signal received
                    except asyncio.TimeoutError:
                        pass  # timed out, keep looping
            except KeyboardInterrupt:
                print("\nInterrupt received")
            except asyncio.CancelledError:
                print("\nTask cancelled")
            except Exception as e:
                print(f"\nError while processing commands: {e}")

            log_manager.info("\nClosing environments...")
            ipc_handler.update_status("stopped")

        # Close the environments
        if twitter_result and twitter_result.env:
            await twitter_result.env.close()
            log_manager.info("[Twitter] Environment closed")

        if reddit_result and reddit_result.env:
            await reddit_result.env.close()
            log_manager.info("[Reddit] Environment closed")

        log_manager.info("=" * 60)
        log_manager.info(f"All done!")
        log_manager.info(f"Log files:")
        log_manager.info(f"  - {os.path.join(simulation_dir, 'simulation.log')}")
        log_manager.info(f"  - {os.path.join(simulation_dir, 'twitter', 'actions.jsonl')}")
        log_manager.info(f"  - {os.path.join(simulation_dir, 'reddit', 'actions.jsonl')}")
        log_manager.info("=" * 60)


def setup_signal_handlers(loop=None):
    """
    Install signal handlers so SIGTERM/SIGINT exit cleanly
    
    In persistent mode the process stays alive after the simulation, waiting for interview commands.
    On a termination signal it must:
    1. Tell the asyncio loop to stop waiting
    2. Give the program a chance to clean up (close databases, environments, etc.)
    3. Only then exit
    """
    def signal_handler(signum, frame):
        global _cleanup_done
        sig_name = "SIGTERM" if signum == signal.SIGTERM else "SIGINT"
        print(f"\nReceived {sig_name}, exiting...")
        
        if not _cleanup_done:
            _cleanup_done = True
            # Signal the asyncio loop to exit (giving it a chance to clean up)
            if _shutdown_event:
                _shutdown_event.set()
        
        # Don't call sys.exit() directly; let the asyncio loop exit and clean up normally.
        # Only force an exit on a repeated signal.
        else:
            print("Forcing exit...")
            sys.exit(1)
    
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)


if __name__ == "__main__":
    setup_signal_handlers()
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nProgram interrupted")
    except SystemExit:
        pass
    finally:
        # Stop the multiprocessing resource tracker (avoids warnings on exit)
        try:
            from multiprocessing import resource_tracker
            resource_tracker._resource_tracker._stop()
        except Exception:
            pass
        print("Simulation process exited")
