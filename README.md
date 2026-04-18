# oh-bridge

Bridge between **OpenClaw** (right brain, perception & communication) and **Hermes** (left brain, logic & execution).

## Installation

```bash
cd oh-bridge
pip install -e .
```

Or use directly without install:

```bash
export PYTHONPATH=$(pwd):$PYTHONPATH
```

## Quick Start

### Python API

```python
from oh_bridge import DualBrain

brain = DualBrain()

# Ask Hermes (left brain)
result = brain.delegate_to_hermes("Write a Python function to compute fibonacci")
print(result)

# Ask OpenClaw (right brain)
result = brain.ask_openclaw("Summarize the latest news")
print(result)

# Collaborate
result = brain.collaborate("Analyze the market trends and write a report")
print(result["total_time"])
```

### CLI

```bash
# Check status
oh-bridge status

# Ask Hermes
oh-bridge ask "What is 2+2?" --to hermes

# Ask OpenClaw
oh-bridge ask "Write a poem" --to openclaw

# Collaborate
oh-bridge collaborate "Analyze this data and summarize findings"

# Config
oh-bridge config
oh-bridge config --validate
```

### HTTP Server

```bash
python -m oh_bridge.server --port 8640
```

Endpoints:
- `GET /api/status` — Check both brains' health
- `POST /api/ask` — Ask a question (body: `{"question": "...", "to": "hermes"}`)
- `POST /api/collaborate` — Run a collaborative task (body: `{"task": "..."}`)

## Architecture

```
┌─────────────┐         ┌─────────────┐
│  OpenClaw   │◄───────►│   Hermes    │
│  (Right     │  Bridge │  (Left      │
│   Brain)    │         │   Brain)    │
└─────────────┘         └─────────────┘
     │                       │
  CLI: openclaw        HTTP: localhost:8642
  agent --local        /v1/chat/completions
```

## Configuration

Auto-discovers from default paths:
- OpenClaw: `~/.local/bin/openclaw`, config `~/.openclaw/openclaw.json`
- Hermes: API `http://localhost:8642/v1/chat/completions`, config `~/.hermes/config.yaml`

### Configuration Precedence (highest to lowest)

1. **Constructor kwargs** — pass directly to `BridgeConfig(...)`
2. **Environment variables** — `OH_BRIDGE_*` prefix (see table below)
3. **Config file extraction** — fields read from `~/.openclaw/openclaw.json` and `~/.hermes/config.yaml`
4. **Built-in defaults** — hardcoded fallback values

### Environment Variables

| Variable | Description | Example |
|---|---|---|
| `OH_BRIDGE_OPENCLAW_PATH` | Path to openclaw CLI | `~/.local/bin/openclaw` |
| `OH_BRIDGE_OPENCLAW_CONFIG` | Path to openclaw config JSON | `~/.openclaw/openclaw.json` |
| `OH_BRIDGE_OPENCLAW_SESSIONS_DIR` | Path to sessions directory | `~/.openclaw/agents/main/sessions/` |
| `OH_BRIDGE_OPENCLAW_GATEWAY` | OpenClaw gateway URL | `http://localhost:18789` |
| `OH_BRIDGE_HERMES_API_URL` | Hermes API endpoint | `http://localhost:8642/v1/chat/completions` |
| `OH_BRIDGE_HERMES_API_KEY` | Hermes API key | `sk-xxx` |
| `OH_BRIDGE_HERMES_MODEL` | Hermes model name | `qwen3.6-plus` |
| `OH_BRIDGE_HERMES_CONFIG` | Path to Hermes config YAML | `~/.hermes/config.yaml` |
| `OH_BRIDGE_HERMES_TIMEOUT` | Hermes request timeout (seconds) | `120` |
| `OH_BRIDGE_HERMES_MAX_RETRIES` | Hermes max retry count | `3` |
| `OH_BRIDGE_OPENCLAW_TIMEOUT` | OpenClaw CLI timeout (seconds) | `300` |

### Config File Extraction

When config files exist, the bridge automatically extracts relevant fields:

- From `~/.openclaw/openclaw.json`: default model, gateway port
- From `~/.hermes/config.yaml`: base URL, API key, default model, server port

These extracted values serve as defaults that can be overridden by env vars or kwargs.

## Contributing

Contributions are welcome! Here's how to get started:

1. **Fork** the repository and clone your fork
2. **Create a branch** for your feature or bugfix: `git checkout -b feature/my-feature`
3. **Make your changes** and ensure tests pass
4. **Commit** with clear, descriptive messages
5. **Push** to your fork and open a **Pull Request**

### Guidelines

- Keep changes focused — one feature or fix per PR
- Follow existing code style (PEP 8)
- Add tests for new functionality
- Update documentation if API behavior changes
- No new external dependencies without discussion

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

Copyright (c) 2026 RaphaelLcs
