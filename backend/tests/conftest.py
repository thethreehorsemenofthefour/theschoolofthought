"""Legacy unit tests do not submit transactions; audit tests opt in explicitly."""

import os

os.environ.setdefault("MIROFISH_AUDIT_ENABLED", "false")

pytest_plugins = ("audit_fixtures",)
