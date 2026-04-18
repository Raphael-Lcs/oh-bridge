"""HTTP server for the OH Bridge — /api/status, /api/ask, /api/collaborate."""

import json
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional
from urllib.parse import urlparse

from oh_bridge.bridge import DualBrain
from oh_bridge.config import BridgeConfig


# Global brain instance (created once at startup)
_brain: Optional[DualBrain] = None


def get_brain(config: Optional[BridgeConfig] = None) -> DualBrain:
    """Get or create the global DualBrain instance."""
    global _brain
    if _brain is None:
        _brain = DualBrain(config)
    return _brain


class BridgeHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the OH Bridge API."""

    def _send_json(self, data: dict, status: int = 200):
        """Send a JSON response."""
        body = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        """Read and parse the JSON request body."""
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            return {}
        raw = self.rfile.read(content_length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        """Handle GET requests."""
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path == "/api/status":
            brain = get_brain()
            self._send_json(brain.status())
        elif path == "" or path == "/":
            self._send_json({
                "service": "oh-bridge",
                "version": "0.1.0",
                "endpoints": [
                    "GET  /api/status",
                    "POST /api/ask",
                    "POST /api/collaborate",
                ],
            })
        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        """Handle POST requests."""
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        try:
            body = self._read_body()
        except (json.JSONDecodeError, ValueError) as e:
            self._send_json({"error": f"Invalid JSON: {e}"}, 400)
            return

        if path == "/api/ask":
            self._handle_ask(body)
        elif path == "/api/collaborate":
            self._handle_collaborate(body)
        else:
            self._send_json({"error": "Not found"}, 404)

    def _handle_ask(self, body: dict):
        """Handle /api/ask."""
        question = body.get("question", body.get("message", ""))
        if not question:
            self._send_json({"error": "Missing 'question' field"}, 400)
            return

        brain = get_brain()
        target = body.get("to", "hermes")

        if target == "hermes":
            response = brain.delegate_to_hermes(question)
        elif target == "openclaw":
            response = brain.ask_openclaw(question)
        else:
            self._send_json({"error": f"Unknown target: {target}"}, 400)
            return

        self._send_json({
            "question": question,
            "target": target,
            "response": response,
        })

    def _handle_collaborate(self, body: dict):
        """Handle /api/collaborate."""
        task = body.get("task", body.get("message", ""))
        if not task:
            self._send_json({"error": "Missing 'task' field"}, 400)
            return

        brain = get_brain()
        order = body.get("order", "hermes-first")
        result = brain.collaborate(task, order=order)
        self._send_json(result)

    def log_message(self, format, *args):
        """Override to print to stderr with timestamp."""
        sys.stderr.write(f"[oh-bridge] {format % args}\n")


def run_server(
    host: str = "0.0.0.0",
    port: int = 8640,
    config: Optional[BridgeConfig] = None,
):
    """Start the OH Bridge HTTP server."""
    # Pre-initialize brain
    get_brain(config)

    server = HTTPServer((host, port), BridgeHandler)
    print(f"OH Bridge server running on http://{host}:{port}")
    print("Endpoints:")
    print("  GET  /api/status")
    print("  POST /api/ask")
    print("  POST /api/collaborate")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="OH Bridge HTTP server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address")
    parser.add_argument("--port", type=int, default=8640, help="Port to listen on")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port)
