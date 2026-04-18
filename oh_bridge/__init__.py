"""oh-bridge: Bridge between OpenClaw (right brain) and Hermes (left brain).

Provides a unified interface for dual-brain AI collaboration:
- OpenClaw handles perception, communication, and creative tasks
- Hermes handles logic, code execution, and data processing

Public API:
    DualBrain       — Main collaboration interface
    BridgeConfig    — Configuration with env var + file auto-discovery
    OpenClawClient  — CLI wrapper for OpenClaw agent
    HermesClient    — HTTP client for Hermes Chat Completions API
"""

__version__ = "0.1.0"

from oh_bridge.bridge import DualBrain
from oh_bridge.config import BridgeConfig
from oh_bridge.hermes_client import HermesClient
from oh_bridge.openclaw_client import OpenClawClient

__all__ = [
    "DualBrain",
    "BridgeConfig",
    "HermesClient",
    "OpenClawClient",
]
