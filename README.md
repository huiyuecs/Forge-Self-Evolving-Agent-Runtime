# Forge — Self-Evolving Agent Runtime

**A Python runtime for tool-using agents, with permissioned execution, persistent memory, reusable skills, and auditable long-horizon evaluation.**

Python · OpenAI-compatible / Anthropic-compatible APIs · MCP · Structured context folding · Skill evolution · Multimodal evaluation · Local Web workspace

**[Open the public Demo Showcase](https://forge-huiyuecs.goforreal-1179.chatgpt.site)** · [Run the workspace](docs/workspace-operations.md) · [Evaluation guide](docs/benchmark-evaluation.md) · [Benchmark inputs](data/benchmarks/README.md) · [Interface gallery](#interface-gallery)

![Forge agent task walkthrough — authored example](docs/screenshots/workspace.jpg)

## What the project demonstrates

- **Tool execution with review boundaries:** inspect tool arguments/results, approve mutations, and preserve conversation state across sessions.
- **Long-horizon context management:** staged tool-output reduction, structured memory folding, file-backed recall, and inspectable task state.
- **Reusable behavior:** skills, isolated candidate updates, replay evaluation, and explicit publication decisions.
- **Extensible execution:** MCP tool discovery, scoped subagents, and OpenAI/Anthropic-compatible model interfaces.
- **Auditable evaluation:** isolated task workspaces, images and document attachments, resumable attempts, frozen inputs, per-task traces, and independent grading.

## Architecture

```mermaid
flowchart TB
    CLI[CLI] --> Runtime[Agent runtime]
    Web[Local Web workspace] --> Runtime
    Runtime --> Model[Configured model provider]
    Runtime --> Gate[Permission and plan controls]
    Gate --> Tools[File / shell / scoped tools]
    Gate --> MCP[MCP integrations]
    Gate --> Sub[Subagents]
    Runtime --> Context[Context budget and structured folding]
    Context --> Session[(Persistent sessions)]
    Runtime <--> Memory[(Project memory)]
    Runtime --> Skills[Skill discovery and invocation]
    Skills --> Candidate[Isolated candidate review]
    Candidate --> Replay[Replay evaluation / publication decision]
    Inputs[Versioned GAIA / HLE subset] --> Eval[Isolated evaluator]
    Eval --> Runtime
    Eval --> Media[Image / PDF / spreadsheet / document / audio handling]
    Eval --> Trace[(Answers and per-task traces)]
    Trace --> Grade[Independent grading]
    Demo[Public static showcase] -. authored fixtures only .-> Browser[Browser walkthrough / no model calls]
```

The public showcase is a separate static presentation. Its examples never become live session history, installed skills, project memory, or benchmark results.

## Implementation and evidence

The local runtime, Web workspace, media preparation, resume/grading tools, and offline regression suites are implemented. A valid model endpoint is needed for live agent tasks; full 665-task execution and grading remain pending. No historical accuracy claim is presented as a reproduced result.

The repository includes **165 GAIA tasks + 500 HLE tasks**, their **106 referenced input attachments**, and a separate folding smoke fixture. Original input checksums are recorded in [the dataset manifest](benchmarks/dataset-manifest.json). Offline preflight validates local media without calling a model. Dataset terms remain separate from the runtime's code license.

[Current benchmark status](benchmarks/results.json) · [Evaluation design and commands](docs/benchmark-evaluation.md)

## Interface gallery

These screenshots show the public **Demo Showcase**, using visibly labeled authored examples. The local live workspace instead displays actual runs, skills, and memory; it can remain empty until tasks have been executed.

<details>
<summary><strong>Skills — inspect reusable instructions and a pending candidate</strong></summary>

![Sample skills and candidate review](docs/screenshots/skills.jpg)

</details>

<details>
<summary><strong>Memory — inspect example preferences and project context</strong></summary>

![Sample project memory](docs/screenshots/memory.jpg)

</details>

<details>
<summary><strong>Evaluations — dataset scope, readiness steps, and explicit pending results</strong></summary>

![Evaluation readiness — no benchmark score claimed](docs/screenshots/evaluations.jpg)

</details>

## Quick start

Python 3.11+:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,evaluation]'
cp .env.example .env
forge-web
```

Open `http://127.0.0.1:8765`. Configure one model provider in `.env` for execution. Secrets stay on the local server; do not commit them. The interface can be browsed without a model. Application-level tool permissions are not an operating-system sandbox.

```bash
forge --plan "Inspect this project and propose a plan"
forge --resume
forge-eval --suite gaia-hle --output .forge/folding-eval/preflight --preflight
```

## Validation and reproducibility

```bash
python -m pytest -q
node --test src/forge_runtime/web/tests/*.test.mjs
```

Offline tests and media preflight do not make paid model calls. Full execution additionally needs working vision, search, and audio endpoints; HLE semantic grading is explicitly invoked. [The guide](docs/benchmark-evaluation.md) covers checks, full runs, resume invariants, cost estimates, and grading. Benchmark outputs remain separate from the public sample walkthrough.

## Project map

- `src/forge_runtime/engine/`: agent, tools, sessions, memory, skills, Web API, and evaluation.
- `src/forge_runtime/web/`: shared local UI and standalone demo assets.
- `data/benchmarks/`: versioned question subset and original input attachments.
- `benchmarks/`: dataset hashes and measured-result status.
- `tests/`: runtime, reliability, media, grading, and UI regression suites.
- `docs/`: operations, evaluation guide, and interface screenshots.

Code, tests, frontend, documentation, and the fixed benchmark inputs are versioned. API keys, `.venv`, live session/memory state, model traces, and build outputs are intentionally excluded.

Related projects: [Forge Control Plane](https://github.com/huiyuecs/forge-control-plane) · [CloudScaleTrade](https://github.com/huiyuecs/cloudscaletrade-java)
