"""DualBrain bridge — orchestrates OpenClaw and Hermes collaboration."""

import os
import subprocess
import time
from typing import Optional

from oh_bridge.config import BridgeConfig
from oh_bridge.hermes_client import HermesClient, HermesAPIError
from oh_bridge.openclaw_client import OpenClawClient, OpenClawError


class DualBrain:
    """Dual Brain collaboration interface.

    Provides three core operations:
    - delegate_to_hermes: Send a task to Hermes (left brain, logic/execution)
    - ask_openclaw: Send a question to OpenClaw (right brain, perception/communication)
    - collaborate: Round-trip a task through both brains
    """

    def __init__(self, config: Optional[BridgeConfig] = None):
        self.config = config or BridgeConfig()
        self.hermes = HermesClient(self.config)
        self.openclaw = OpenClawClient(self.config)

    def delegate_to_hermes(
        self,
        task: str,
        system_prompt: Optional[str] = None,
        **kwargs,
    ) -> str:
        """Delegate a task to Hermes (left brain).

        Hermes handles logic, code execution, file operations, and data processing.

        Args:
            task: The task description
            system_prompt: Optional system prompt override
            **kwargs: Additional params passed to HermesClient.chat

        Returns:
            Hermes's response text, or an error string on failure
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": task})

        try:
            resp = self.hermes.chat(messages, **kwargs)
            return self.hermes._extract_text(resp)
        except HermesAPIError as e:
            return f"[Hermes Error] {e}"

    def ask_openclaw(
        self,
        question: str,
        session_id: Optional[str] = None,
        **kwargs,
    ) -> str:
        """Ask OpenClaw a question (right brain).

        OpenClaw handles perception, communication, and creative tasks.

        Args:
            question: The question to ask
            session_id: Optional session ID (auto-created if not provided)
            **kwargs: Additional params passed to OpenClawClient.send_message

        Returns:
            OpenClaw's response text, or an error string on failure
        """
        try:
            return self.openclaw.send_message(question, session_id=session_id, **kwargs)
        except OpenClawError as e:
            return f"[OpenClaw Error] {e}"

    def collaborate(
        self,
        task: str,
        order: str = "hermes-first",
        system_prompt: Optional[str] = None,
    ) -> dict:
        """Collaborate: run a task through both brains.

        Args:
            task: The task description
            order: "hermes-first" or "openclaw-first"
            system_prompt: Optional system prompt for the first brain

        Returns:
            Dict with results from both brains and timing info
        """
        result = {
            "task": task,
            "order": order,
            "steps": [],
            "total_time": 0,
        }

        t0 = time.time()

        if order == "hermes-first":
            # Step 1: Hermes analyzes
            system_part = f"{system_prompt}\n\n" if system_prompt else ""
            hermes_prompt = (
                f"{system_part}"
                f"Task: {task}\n\n"
                "Analyze this task and provide a structured response. "
                "Be thorough and specific."
            )
            step1_start = time.time()
            hermes_response = self.delegate_to_hermes(hermes_prompt)
            step1_time = round(time.time() - step1_start, 2)
            result["steps"].append({
                "brain": "hermes",
                "role": "analysis",
                "response": hermes_response,
                "time_seconds": step1_time,
            })

            # Step 2: OpenClaw refines/communicates
            step2_start = time.time()
            oc_question = (
                f"Here is analysis from our left brain:\n\n{hermes_response}\n\n"
                f"Original task: {task}\n\n"
                "Please review this analysis and provide a user-friendly summary "
                "or take any communication/creative actions needed."
            )
            oc_response = self.ask_openclaw(oc_question)
            step2_time = round(time.time() - step2_start, 2)
            result["steps"].append({
                "brain": "openclaw",
                "role": "refinement",
                "response": oc_response,
                "time_seconds": step2_time,
            })

        else:  # openclaw-first
            # Step 1: OpenClaw perceives
            step1_start = time.time()
            oc_response = self.ask_openclaw(task)
            step1_time = round(time.time() - step1_start, 2)
            result["steps"].append({
                "brain": "openclaw",
                "role": "perception",
                "response": oc_response,
                "time_seconds": step1_time,
            })

            # Step 2: Hermes executes
            step2_start = time.time()
            system_part = f"{system_prompt}\n\n" if system_prompt else ""
            hermes_prompt = (
                f"{system_part}"
                f"Context from right brain:\n\n{oc_response}\n\n"
                f"Original task: {task}\n\n"
                "Based on the context above, execute the technical/logical aspects "
                "of this task."
            )
            hermes_response = self.delegate_to_hermes(hermes_prompt)
            step2_time = round(time.time() - step2_start, 2)
            result["steps"].append({
                "brain": "hermes",
                "role": "execution",
                "response": hermes_response,
                "time_seconds": step2_time,
            })

        result["total_time"] = round(time.time() - t0, 2)
        return result

    def status(self) -> dict:
        """Check status of both brains with lightweight health checks.

        For Hermes: sends a minimal API request (health_check).
        For OpenClaw: verifies CLI is executable and reports version.

        Returns:
            Dict with status for both openclaw and hermes keys
        """
        oc_status = self.config.discover()["openclaw"]
        # Add OpenClaw CLI executability check
        oc_status.update(self._check_openclaw_cli())

        return {
            "openclaw": oc_status,
            "hermes": self.hermes.health_check(),
        }

    @staticmethod
    def _check_openclaw_cli() -> dict:
        """Lightweight OpenClaw CLI health check.

        Runs `openclaw --version` to verify the CLI is executable and
        does not require complex initialization.

        Returns:
            Dict with cli_ok (bool), version (str or None), and error (str or None)
        """
        oc_path = None
        # Try to find openclaw: check PATH first, then default location
        import shutil
        found_in_path = shutil.which("openclaw")
        if found_in_path:
            oc_path = found_in_path
        elif os.path.isfile(os.path.expanduser("~/.local/bin/openclaw")):
            oc_path = os.path.expanduser("~/.local/bin/openclaw")

        if not oc_path:
            return {
                "cli_ok": False,
                "version": None,
                "error": "openclaw CLI not found in PATH or default location",
            }

        if not os.access(oc_path, os.X_OK):
            return {
                "cli_ok": False,
                "version": None,
                "error": f"openclaw found but not executable: {oc_path}",
            }

        try:
            result = subprocess.run(
                [oc_path, "--version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                version = result.stdout.strip().split("\n")[0].strip()
                # Clean up: the version output may contain emoji/banner text
                # Try to extract a clean version string
                return {
                    "cli_ok": True,
                    "version": version,
                    "error": None,
                }
            else:
                return {
                    "cli_ok": False,
                    "version": None,
                    "error": f"CLI returned code {result.returncode}: {result.stderr.strip()[:200]}",
                }
        except subprocess.TimeoutExpired:
            return {
                "cli_ok": False,
                "version": None,
                "error": "CLI version check timed out (10s)",
            }
        except OSError as e:
            return {
                "cli_ok": False,
                "version": None,
                "error": f"Failed to execute CLI: {e}",
            }
