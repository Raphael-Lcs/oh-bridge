"""Bridge configuration — auto-discovery of OpenClaw and Hermes installs.

Supports three layers of configuration (later layers override earlier):
  1. Built-in defaults
  2. Environment variables (OH_BRIDGE_* prefix)
  3. Constructor kwargs (highest priority)

Additionally, when config files exist (~/.openclaw/openclaw.json and
~/.hermes/config.yaml), relevant fields are extracted to supplement defaults.
"""

import json
import os
import shutil
from pathlib import Path
from typing import Optional


def _yaml_parse_simple(text: str) -> dict:
    """Minimal YAML parser for flat/nested key-value config (no deps needed).

    Handles:
      - key: value
      - nested keys via indentation (2-space)
      - comments (#)
      - true/false/null as Python bool/None
      - simple lists (- item)
    """
    result = {}
    stack = [(result, -1)]  # (dict, indent_level)
    current_list_key = None

    for line in text.splitlines():
        stripped = line.split("#")[0].rstrip()
        if not stripped.strip():
            continue

        indent = len(line) - len(line.lstrip())
        content = stripped.strip()

        # Pop stack to find parent at correct indent
        while len(stack) > 1 and stack[-1][1] >= indent:
            stack.pop()
            current_list_key = None

        parent = stack[-1][0]

        if content.startswith("- "):
            # List item
            if current_list_key and current_list_key in parent:
                if not isinstance(parent[current_list_key], list):
                    parent[current_list_key] = [parent[current_list_key]]
                parent[current_list_key].append(content[2:].strip())
            continue

        if ":" not in content:
            continue

        key, _, value = content.partition(":")
        key = key.strip()
        value = value.strip()

        if value == "":
            # Nested dict
            new_dict = {}
            parent[key] = new_dict
            stack.append((new_dict, indent))
            current_list_key = key
        else:
            # Parse value
            if value.lower() == "true":
                value = True
            elif value.lower() == "false":
                value = False
            elif value.lower() in ("null", "~"):
                value = None
            else:
                # Strip quotes
                if (value.startswith('"') and value.endswith('"')) or \
                   (value.startswith("'") and value.endswith("'")):
                    value = value[1:-1]
                # Try int/float
                try:
                    value = int(value)
                except ValueError:
                    try:
                        value = float(value)
                    except ValueError:
                        pass
            parent[key] = value
            current_list_key = None

    return result


# ── Environment variable helpers ──────────────────────────────────────────

def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    """Read an OH_BRIDGE_* environment variable, falling back to default."""
    return os.environ.get(name, default)


def _env_int(name: str, default: int) -> int:
    val = _env(name)
    if val is None:
        return default
    try:
        return int(val)
    except ValueError:
        return default


# ── Config extraction helpers ─────────────────────────────────────────────

def _extract_from_openclaw_json(path: str) -> dict:
    """Extract useful fields from ~/.openclaw/openclaw.json.

    Returns a dict of extracted values that can override defaults.
    Currently extracts: gateway port, default model.
    """
    extracted = {}
    try:
        with open(path, "r") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return extracted

    # Extract default model from agents.defaults.model.primary
    agents = data.get("agents", {})
    defaults = agents.get("defaults", {})
    model_cfg = defaults.get("model", {})
    primary_model = model_cfg.get("primary")
    if primary_model:
        extracted["default_model"] = primary_model

    # Extract gateway port if configured
    gateway_cfg = data.get("gateway", {})
    if isinstance(gateway_cfg, dict):
        port = gateway_cfg.get("port")
        if port is not None:
            extracted["gateway_port"] = int(port)

    return extracted


def _extract_from_hermes_yaml(path: str) -> dict:
    """Extract useful fields from ~/.hermes/config.yaml.

    Returns a dict of extracted values that can override defaults.
    Currently extracts: base_url, api_key, default model, server port.
    """
    extracted = {}
    try:
        with open(path, "r") as f:
            data = _yaml_parse_simple(f.read())
    except OSError:
        return extracted

    model_cfg = data.get("model", {})
    if isinstance(model_cfg, dict):
        # Note: model.base_url is HM's own DashScope endpoint, NOT the bridge URL
        # Bridge URL comes from platforms.api_server below

        # model.api_key is DashScope key, not the bridge key
        # Bridge key comes from platforms.api_server.key below

        default_model = model_cfg.get("default")
        if default_model:
            extracted["model"] = default_model

    # Extract server port from platforms.api_server
    platforms = data.get("platforms", {})
    api_server = platforms.get("api_server", {})
    if isinstance(api_server, dict):
        port = api_server.get("port")
        if port is not None:
            # Rebuild the API URL with the correct port
            host = api_server.get("host", "127.0.0.1")
            extracted["server_port"] = int(port)
            # Always use local api_server for bridge URL
            extracted["api_url"] = f"http://{host}:{port}/v1/chat/completions"
            # Use api_server key for bridge auth
            srv_key = api_server.get("key")
            if srv_key:
                extracted["api_key"] = srv_key

    return extracted


class BridgeConfig:
    """Unified config for the OH Bridge.

    Auto-discovers OpenClaw and Hermes installation paths, reads their
    configuration files, and allows overrides via constructor kwargs.

    Configuration precedence (highest to lowest):
      1. Constructor kwargs
      2. Environment variables (OH_BRIDGE_* prefix)
      3. Extracted values from config files (~/.openclaw/openclaw.json,
         ~/.hermes/config.yaml)
      4. Built-in defaults

    Supported environment variables:
      OH_BRIDGE_OPENCLAW_PATH        — Path to openclaw CLI
      OH_BRIDGE_OPENCLAW_CONFIG      — Path to openclaw config JSON
      OH_BRIDGE_OPENCLAW_SESSIONS_DIR — Path to sessions directory
      OH_BRIDGE_OPENCLAW_GATEWAY     — OpenClaw gateway URL
      OH_BRIDGE_HERMES_API_URL       — Hermes API endpoint URL
      OH_BRIDGE_HERMES_API_KEY       — Hermes API key
      OH_BRIDGE_HERMES_MODEL         — Hermes model name
      OH_BRIDGE_HERMES_CONFIG        — Path to Hermes config YAML
      OH_BRIDGE_HERMES_TIMEOUT       — Hermes request timeout (seconds)
      OH_BRIDGE_HERMES_MAX_RETRIES   — Hermes max retry count
      OH_BRIDGE_OPENCLAW_TIMEOUT     — OpenClaw CLI timeout (seconds)
    """

    # Built-in defaults (lowest priority)
    DEFAULT_OC_PATH = shutil.which("openclaw") or os.path.expanduser("~/.local/bin/openclaw")
    DEFAULT_OC_CONFIG = os.path.expanduser("~/.openclaw/openclaw.json")
    DEFAULT_OC_SESSIONS_DIR = os.path.expanduser("~/.openclaw/agents/main/sessions/")
    DEFAULT_OC_GATEWAY = "http://localhost:18789"

    DEFAULT_HM_API_URL = "http://localhost:8642/v1/chat/completions"
    DEFAULT_HM_API_KEY = "your-hermes-api-key-here"
    DEFAULT_HM_MODEL = "qwen3.6-plus"
    DEFAULT_HM_CONFIG = os.path.expanduser("~/.hermes/config.yaml")

    def __init__(
        self,
        openclaw_path: Optional[str] = None,
        openclaw_config: Optional[str] = None,
        openclaw_sessions_dir: Optional[str] = None,
        openclaw_gateway: Optional[str] = None,
        hermes_api_url: Optional[str] = None,
        hermes_api_key: Optional[str] = None,
        hermes_model: Optional[str] = None,
        hermes_config: Optional[str] = None,
        hermes_timeout: Optional[int] = None,
        hermes_max_retries: Optional[int] = None,
        openclaw_timeout: Optional[int] = None,
    ):
        # Layer 3: Extract values from config files
        oc_extracted = {}
        oc_config_path = openclaw_config or _env("OH_BRIDGE_OPENCLAW_CONFIG", self.DEFAULT_OC_CONFIG)
        if os.path.isfile(oc_config_path):
            oc_extracted = _extract_from_openclaw_json(oc_config_path)

        hm_extracted = {}
        hm_config_path = hermes_config or _env("OH_BRIDGE_HERMES_CONFIG", self.DEFAULT_HM_CONFIG)
        if os.path.isfile(hm_config_path):
            hm_extracted = _extract_from_hermes_yaml(hm_config_path)

        # Layer 2: Environment variables (override config file extraction)
        # Layer 3 + 2 merged: env vars take priority over file extraction
        env_openclaw_path = _env("OH_BRIDGE_OPENCLAW_PATH")
        env_openclaw_config = _env("OH_BRIDGE_OPENCLAW_CONFIG")
        env_openclaw_sessions_dir = _env("OH_BRIDGE_OPENCLAW_SESSIONS_DIR")
        env_openclaw_gateway = _env("OH_BRIDGE_OPENCLAW_GATEWAY")
        env_hermes_api_url = _env("OH_BRIDGE_HERMES_API_URL")
        env_hermes_api_key = _env("OH_BRIDGE_HERMES_API_KEY")
        env_hermes_model = _env("OH_BRIDGE_HERMES_MODEL")
        env_hermes_config = _env("OH_BRIDGE_HERMES_CONFIG")
        env_hermes_timeout = _env_int("OH_BRIDGE_HERMES_TIMEOUT", 0)
        env_hermes_max_retries = _env_int("OH_BRIDGE_HERMES_MAX_RETRIES", 0)
        env_openclaw_timeout = _env_int("OH_BRIDGE_OPENCLAW_TIMEOUT", 0)

        # Build effective defaults: kwargs > env > config_file > built-in
        self.openclaw_path = (
            openclaw_path
            or env_openclaw_path
            or self.DEFAULT_OC_PATH
        )
        self.openclaw_config = (
            openclaw_config
            or env_openclaw_config
            or self.DEFAULT_OC_CONFIG
        )
        self.openclaw_sessions_dir = (
            openclaw_sessions_dir
            or env_openclaw_sessions_dir
            or self.DEFAULT_OC_SESSIONS_DIR
        )
        self.openclaw_gateway = (
            openclaw_gateway
            or env_openclaw_gateway
            or str(oc_extracted.get("gateway_port", "")
                   and f"http://localhost:{oc_extracted['gateway_port']}"
                   or self.DEFAULT_OC_GATEWAY)
        )

        self.hermes_api_url = (
            hermes_api_url
            or env_hermes_api_url
            or hm_extracted.get("api_url", self.DEFAULT_HM_API_URL)
        )
        self.hermes_api_key = (
            hermes_api_key
            or env_hermes_api_key
            or hm_extracted.get("api_key", self.DEFAULT_HM_API_KEY)
        )
        self.hermes_model = (
            hermes_model
            or env_hermes_model
            or hm_extracted.get("model", self.DEFAULT_HM_MODEL)
        )
        self.hermes_config = (
            hermes_config
            or env_hermes_config
            or self.DEFAULT_HM_CONFIG
        )
        self.hermes_timeout = (
            hermes_timeout
            if hermes_timeout is not None
            else (env_hermes_timeout if env_hermes_timeout else 120)
        )
        self.hermes_max_retries = (
            hermes_max_retries
            if hermes_max_retries is not None
            else (env_hermes_max_retries if env_hermes_max_retries else 3)
        )
        self.openclaw_timeout = (
            openclaw_timeout
            if openclaw_timeout is not None
            else (env_openclaw_timeout if env_openclaw_timeout else 300)
        )

        # Parsed configs (lazily loaded)
        self._oc_config: Optional[dict] = None
        self._hm_config: Optional[dict] = None

    @property
    def oc_config(self) -> dict:
        """Parse and return the OpenClaw config file contents."""
        if self._oc_config is None:
            if os.path.isfile(self.openclaw_config):
                with open(self.openclaw_config, "r") as f:
                    self._oc_config = json.load(f)
            else:
                self._oc_config = {}
        return self._oc_config

    @property
    def hm_config(self) -> dict:
        """Parse and return the Hermes config file contents (YAML, no deps)."""
        if self._hm_config is None:
            if os.path.isfile(self.hermes_config):
                with open(self.hermes_config, "r") as f:
                    self._hm_config = _yaml_parse_simple(f.read())
            else:
                self._hm_config = {}
        return self._hm_config

    def discover(self) -> dict:
        """Run auto-discovery and return status dict for both brains."""
        status = {}

        # OpenClaw
        oc_exists = os.path.isfile(self.openclaw_path) or shutil.which("openclaw") is not None
        status["openclaw"] = {
            "found": oc_exists,
            "path": self.openclaw_path,
            "config_exists": os.path.isfile(self.openclaw_config),
            "sessions_dir_exists": os.path.isdir(self.openclaw_sessions_dir),
            "gateway": self.openclaw_gateway,
        }

        # Hermes
        hm_config_exists = os.path.isfile(self.hermes_config)
        status["hermes"] = {
            "config_exists": hm_config_exists,
            "api_url": self.hermes_api_url,
            "model": self.hermes_model,
            "config_path": self.hermes_config,
        }

        return status

    def __repr__(self):
        return (
            f"BridgeConfig(oc={self.openclaw_path!r}, "
            f"hm={self.hermes_api_url!r}, model={self.hermes_model!r})"
        )
