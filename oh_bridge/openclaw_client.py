"""OpenClaw client — wraps the `openclaw agent` CLI for session management and messaging.

Session model:
  - The `openclaw agent --session-id <id>` CLI will use an existing session
    if the corresponding .jsonl file exists in the sessions directory, or
    create/initialize a new one if it does not.
  - `create_session()` generates a UUID and registers it locally for
    convenience; it does NOT touch the filesystem — the CLI handles
    initialization on first use.
  - `new_session()` is an alias for create_session() with clearer naming.
  - `send_message()` without a session_id uses the most recently used
    session, or creates one automatically.
"""

import json
import re
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from oh_bridge.config import BridgeConfig


class OpenClawClient:
    """Wrapper around the `openclaw agent` CLI.

    Manages session lifecycle: create, send messages, parse output.

    The OpenClaw CLI handles session persistence via .jsonl files in the
    sessions directory. When you pass --session-id, the CLI will:
      - Resume the session if the .jsonl file exists
      - Create a new session file if it does not exist
    """

    def __init__(self, config: Optional[BridgeConfig] = None):
        self.config = config or BridgeConfig()
        self._active_sessions: dict[str, str] = {}  # session_id -> label

    def _run_cli(self, args: list[str], timeout: Optional[int] = None) -> str:
        """Run an openclaw CLI command and return stdout.

        Raises:
            OpenClawError: If the CLI exits with a non-zero return code
        """
        cmd = [self.config.openclaw_path] + args
        t = timeout or self.config.openclaw_timeout
        # Ensure node is on PATH for openclaw CLI
        import os as _os
        env = _os.environ.copy()
        local_bin = _os.path.expanduser("~/.local/bin")
        if local_bin not in env.get("PATH", ""):
            env["PATH"] = local_bin + ":" + env.get("PATH", "")
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=t,
            env=env,
        )
        if result.returncode != 0:
            stderr = result.stderr.strip()
            raise OpenClawError(
                f"openclaw CLI exited with code {result.returncode}: {stderr}"
            )
        return result.stdout

    def create_session(self, label: str = "default") -> str:
        """Generate a new session ID for use with `openclaw agent --session-id`.

        This does NOT create a file on disk. The OpenClaw CLI will
        initialize the session file on first use when this ID is passed
        via --session-id.

        Args:
            label: Human-readable label for tracking (stored in-memory only)

        Returns:
            A UUID string usable as session_id
        """
        session_id = str(uuid.uuid4())
        self._active_sessions[session_id] = label
        return session_id

    def new_session(self, label: str = "default") -> str:
        """Alias for create_session() — clearer naming for 'create new' semantics.

        Args:
            label: Human-readable label for tracking (stored in-memory only)

        Returns:
            A UUID string usable as session_id
        """
        return self.create_session(label=label)

    def use_session(self, session_id: str, label: str = "") -> str:
        """Register an existing session ID for subsequent use.

        Use this when you want to target a session that already exists
        on disk (e.g. listed via list_sessions()) rather than creating
        a new one.

        Args:
            session_id: Existing session UUID
            label: Optional human-readable label

        Returns:
            The same session_id
        """
        self._active_sessions[session_id] = label or session_id[:8]
        return session_id

    def send_message(
        self,
        message: str,
        session_id: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> str:
        """Send a message to an OpenClaw session and return the response text.

        If session_id is None:
          - Uses the most recently used session from _active_sessions
          - If no active sessions exist, creates a new one automatically

        The CLI will resume an existing session (if the .jsonl file exists)
        or initialize a new one (if it does not).

        Args:
            message: The message text to send
            session_id: Optional session UUID (auto-created if not provided)
            timeout: Override timeout in seconds (default: config.openclaw_timeout)

        Returns:
            Parsed response text from the CLI output

        Raises:
            OpenClawError: If the CLI call fails
        """
        if session_id is None:
            # Use the most recent session or create one
            if self._active_sessions:
                session_id = list(self._active_sessions.keys())[-1]
            else:
                session_id = self.create_session()

        t = timeout or self.config.openclaw_timeout
        stdout = self._run_cli(
            [
                "agent",
                "--local",
                "--session-id", session_id,
                "--message", message,
                "--timeout", str(t),
            ],
            timeout=t + 30,  # extra margin for subprocess timeout
        )
        return self._parse_response(stdout)

    def _parse_response(self, raw: str) -> str:
        """Parse raw CLI output into a clean response string."""
        raw = raw.strip()
        if not raw:
            return ""

        # Filter known noise lines from OC CLI output
        noise_prefixes = ("Config", "[plugins]", "[tools]", "[agent]", "Gateway", "Source:", "Bind:", "openclaw:")
        clean = []
        for line in raw.split(chr(10)):
            s = line.strip()
            if not s:
                continue
            if any(s.startswith(p) for p in noise_prefixes):
                continue
            clean.append(s)
        raw = chr(10).join(clean) if clean else raw

        # Try JSON extraction
        first_brace = raw.find("{")
        if first_brace >= 0:
            candidate = raw[first_brace:]
            try:
                data = json.loads(candidate)
                for key in ("response", "message", "content", "text", "output", "result"):
                    if key in data:
                        val = data[key]
                        return str(val) if not isinstance(val, str) else val
                return json.dumps(data, indent=2, ensure_ascii=False)
            except json.JSONDecodeError:
                pass

        return raw

    def list_sessions(self) -> list[dict]:
        """List existing session files in the sessions directory.

        Returns:
            List of session dicts sorted by modification time (newest first).
            Each dict contains: session_id, path, size_bytes, modified.
        """
        sessions_dir = Path(self.config.openclaw_sessions_dir)
        if not sessions_dir.is_dir():
            return []

        sessions = []
        for f in sessions_dir.glob("*.jsonl"):
            if ".deleted." in f.name or ".reset." in f.name:
                continue
            stat = f.stat()
            sessions.append({
                "session_id": f.stem,
                "path": str(f),
                "size_bytes": stat.st_size,
                "modified": stat.st_mtime,
            })

        sessions.sort(key=lambda s: s["modified"], reverse=True)
        return sessions

    def get_session_path(self, session_id: str) -> Optional[str]:
        """Get the file path for a given session ID.

        Returns:
            Full path to the .jsonl file, or None if not found
        """
        p = Path(self.config.openclaw_sessions_dir) / f"{session_id}.jsonl"
        if p.is_file():
            return str(p)
        return None


class OpenClawError(Exception):
    """Raised when an openclaw CLI call fails."""
    pass
