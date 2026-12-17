"""Minimal stand-in for Decky Loader's `decky` module, for running the backend under pytest."""
import logging
import tempfile

logger = logging.getLogger("decky")

_base = tempfile.mkdtemp(prefix="sdachievement_test_")
DECKY_USER_HOME = _base
DECKY_PLUGIN_DIR = _base
DECKY_PLUGIN_SETTINGS_DIR = f"{_base}/settings"
DECKY_PLUGIN_RUNTIME_DIR = f"{_base}/runtime"
