# Forge

Forge is an agent runtime and evaluation platform for long-horizon tasks. It combines permissioned tool execution, persistent sessions, structured memory folding, Skills, MCP integration, sub-agents, and a local Web workspace.

[Try the public Demo Showcase](https://forge-huiyuecs.goforreal-1179.chatgpt.site) — interactive English examples, no model account required.

## Start the workspace

Python 3.11+:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,evaluation]'
cp .env.example .env
forge-web
```

Open `http://127.0.0.1:8765`. The workspace can be opened before a model is configured. Set a valid model endpoint in `.env` to execute tasks.

The workspace includes conversations, streamed execution events, tool approvals, session history, Skills, memory, and evaluation reports. It uses a local HTTP service and serves its own frontend assets; a separate frontend build is not required.

## Two presentation modes

- **Demo Showcase** at `http://127.0.0.1:8765/demo.html`: interactive, authored examples of repository review, attachment research, and skill refinement. Inspect sample tool steps, skills, and memories without a model connection. No API calls or runtime writes occur. All examples are labeled; there are no sample accuracy claims.
- **Live Workspace** at `http://127.0.0.1:8765/`: actual sessions, installed skills, project memories, and recorded evaluations. Empty sections mean no corresponding records exist yet. Configuring a model enables execution; provider charges may apply when tasks run. Browsing existing records does not call the model.

Both modes link to each other. Demo fixtures live in `web/demo-data.mjs` and are never loaded into the runtime's memory, skill, session, or benchmark stores.

Export the standalone public demo with `python scripts/export_demo.py --output dist/demo`. Serve the generated directory with any static host. The export replaces local runtime links with the GitHub repository and includes only five static assets. It needs no environment variables or backend. Use a new, empty output directory for each export.

## Run from the terminal

```bash
forge --help
forge --plan "Inspect this project and propose a plan"
forge --resume
```

The runtime supports OpenAI-compatible and Anthropic-compatible endpoints. Permission modes cover per-operation confirmation, read-only planning, automatic edit approval, and unattended denial. These controls are application-level permissions, not an operating-system sandbox.

## Evaluate

The repository includes the fixed 165-task GAIA and 500-task HLE subsets under `data/benchmarks/`, with their referenced input attachments. A clone contains the inputs needed for offline preflight. Generated trajectories, credentials, and local runtime state remain excluded from Git. See [the dataset inventory](data/benchmarks/README.md) for checksums and dataset information.

```bash
forge-eval --suite gaia-hle --output .forge/folding-eval/preflight --preflight
forge-eval --suite gaia-hle --conditions fold_on --output .forge/folding-eval/full-001
```

The evaluation pipeline handles image inputs, PDF pages, spreadsheets, Word documents, presentations, ZIP archives and configured audio transcription. It isolates task inputs, records full trajectories, supports interruption recovery, and separates task accuracy from folding diagnostics.

Model, audio, search and judge endpoints require separate live checks. Model-service billing depends on the chosen provider or local execution setup. Benchmark results remain pending until actual runs and grading are complete.

[Evaluation guide](docs/benchmark-evaluation.md)

## Validate

```bash
python -m pytest -q
node --test src/forge_runtime/web/tests/*.test.mjs
```

## Project layout

- `src/forge_runtime/engine/`: runtime, Web API, memory, Skills, MCP and evaluation
- `src/forge_runtime/web/`: Web workspace assets
- `tests/engine/`: runtime and evaluation regression tests
- `benchmarks/`: benchmark status and instructions
- `docs/`: operation and evaluation guides
