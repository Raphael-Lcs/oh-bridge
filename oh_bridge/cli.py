"""CLI interface — oh-bridge status/ask/collaborate/config commands."""

import argparse
import json
import sys
from typing import Optional

from oh_bridge.bridge import DualBrain
from oh_bridge.config import BridgeConfig


def cmd_status(args: argparse.Namespace, config: BridgeConfig) -> int:
    """Check bridge status — prints JSON with health of both brains."""
    brain = DualBrain(config)
    status = brain.status()
    print(json.dumps(status, indent=2, ensure_ascii=False))
    return 0


def cmd_ask(args: argparse.Namespace, config: BridgeConfig) -> int:
    """Ask a question to one of the brains."""
    brain = DualBrain(config)

    if args.to == "hermes":
        result = brain.delegate_to_hermes(
            args.question,
            max_tokens=args.max_tokens,
            temperature=args.temperature,
        )
    elif args.to == "openclaw":
        result = brain.ask_openclaw(args.question)
    else:
        print(f"Unknown brain: {args.to}. Use 'hermes' or 'openclaw'.", file=sys.stderr)
        return 1

    print(result)
    return 0


def cmd_collaborate(args: argparse.Namespace, config: BridgeConfig) -> int:
    """Run a collaborative task through both brains."""
    brain = DualBrain(config)
    result = brain.collaborate(
        args.task,
        order=args.order,
    )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for step in result["steps"]:
            print(f"--- {step['brain']} ({step['role']}, {step['time_seconds']}s) ---")
            print(step["response"])
            print()
        print(f"Total time: {result['total_time']}s")

    return 0


def cmd_config(args: argparse.Namespace, config: BridgeConfig) -> int:
    """Show or validate configuration."""
    discovery = config.discover()

    if args.validate:
        ok = True
        if not discovery["openclaw"]["found"]:
            print("WARNING: OpenClaw CLI not found", file=sys.stderr)
            ok = False
        if not discovery["openclaw"]["config_exists"]:
            print("WARNING: OpenClaw config not found", file=sys.stderr)
            ok = False
        if not discovery["hermes"]["config_exists"]:
            print("WARNING: Hermes config not found", file=sys.stderr)
            ok = False

        if ok:
            print("Config OK — all components found.")
            return 0
        else:
            print("Config has warnings. See above.", file=sys.stderr)
            return 1

    print(json.dumps(discovery, indent=2, ensure_ascii=False))
    return 0


def main(argv: Optional[list[str]] = None):
    """Entry point for the oh-bridge CLI."""
    parser = argparse.ArgumentParser(
        prog="oh-bridge",
        description="Bridge between OpenClaw and Hermes — Dual Brain collaboration",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # status
    p_status = sub.add_parser("status", help="Check bridge status")
    p_status.set_defaults(func=cmd_status)

    # ask
    p_ask = sub.add_parser("ask", help="Ask a question to one brain")
    p_ask.add_argument("question", help="Question or task text")
    p_ask.add_argument(
        "--to", choices=["hermes", "openclaw"], default="hermes",
        help="Which brain to ask (default: hermes)",
    )
    p_ask.add_argument("--max-tokens", type=int, default=None, help="Max tokens")
    p_ask.add_argument("--temperature", type=float, default=0.7, help="Temperature")
    p_ask.set_defaults(func=cmd_ask)

    # collaborate
    p_collab = sub.add_parser("collaborate", help="Collaborative task through both brains")
    p_collab.add_argument("task", help="Task description")
    p_collab.add_argument(
        "--order", choices=["hermes-first", "openclaw-first"],
        default="hermes-first", help="Execution order (default: hermes-first)",
    )
    p_collab.add_argument("--json", action="store_true", help="Output as JSON")
    p_collab.set_defaults(func=cmd_collaborate)

    # config
    p_config = sub.add_parser("config", help="Show or validate configuration")
    p_config.add_argument("--validate", action="store_true", help="Validate config")
    p_config.set_defaults(func=cmd_config)

    args = parser.parse_args(argv)
    config = BridgeConfig()
    sys.exit(args.func(args, config))


if __name__ == "__main__":
    main()
