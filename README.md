# Forge — Self-Evolving Agent Runtime

Forge is a Python agentic harness for long-horizon software engineering. It orchestrates OpenAI-compatible and Anthropic-compatible models, executes tools behind a permission boundary, recovers sessions, connects MCP servers, loads reusable Skills, delegates isolated sub-agents, and folds long interaction histories into structured memory.

The model proposes actions; the runtime owns execution. That separation makes permissions, persistence, context management, and capability evolution explicit and inspectable instead of hiding them inside a monolithic prompt.

> Status: research-grade alpha. Run Forge in a disposable workspace until you have reviewed your model, tools, MCP servers, and permission rules.

## What is implemented

- Provider adapters for OpenAI-compatible and Anthropic-compatible APIs
- An agent loop that parses tool calls, checks permissions, executes tools, returns results, retries transient failures, and enforces turn/cost budgets
- Workspace-scoped file tools, read-before-write conflict detection, dangerous-command confirmation, read-only planning, auto-deny, accept-edits, and explicit bypass modes
- Session persistence and `--resume`
- Autonomous structured memory folding into episode, working, and tool memory
- Project-isolated durable memory with lightweight retrieval
- Project and user Skills with inline or forked execution
- Online Skill extraction, add/merge/discard decisions, versioned evolution, replay evaluation, programmatic rules, optional LLM-as-Judge, candidate variants, and champion selection
- A stdio JSON-RPC MCP client with dynamic tool discovery
- Built-in `explore`, `plan`, and `general` sub-agents plus custom `.forge/agents/*.md` definitions
- An interactive REPL and one-shot CLI

## Runtime architecture

```mermaid
flowchart LR
    U[User task] --> H[Forge harness]
    H --> P[Prompt + memory + Skills]
    P --> M[OpenAI / Anthropic-compatible model]
    M -->|tool calls| G[Permission gate]
    G --> T[Built-in tools]
    G --> X[MCP tools]
    G --> S[Skills / sub-agents]
    T --> H
    X --> H
    S --> H
    H --> F[Structured memory folding]
    H --> E[Skill evolution + evaluation]
    F --> P
    E --> P
```

The main loop lives in `src/forge_runtime/agent.py`. Tool schemas and permission decisions are in `tools.py`; structured folding is in `session_memory.py`; Skill mutation and evaluation are in `skill_evolution.py`, `online_skill_evolution.py`, and `online_skill_eval.py`.

## Quick start

Requirements: Python 3.11+ and an API key for a supported model endpoint.

```bash
git clone https://github.com/huiyuecs/forge-agent-runtime.git
cd forge-agent-runtime
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
cp .env.example .env
```

Set either an OpenAI-compatible endpoint:

```env
MODEL=gpt-4o-mini
OPENAI_API_KEY=your-key
OPENAI_BASE_URL=https://api.openai.com/v1
```

or an Anthropic-compatible endpoint:

```env
MODEL=claude-sonnet-4-20250514
ANTHROPIC_API_KEY=your-key
ANTHROPIC_BASE_URL=https://api.anthropic.com
```

Start the REPL or execute a one-shot task:

```bash
forge
forge --plan "Map the refactor before changing files"
forge --accept-edits "Fix the failing tests and explain the root cause"
forge --resume
```

Run `forge --help` for the complete CLI and REPL command list.

## Permission model

Forge has five modes:

- `default`: read operations are allowed; new files, dangerous shell commands, and Skill mutation may require confirmation.
- `--plan`: file changes and shell commands are blocked; only the generated plan file is writable.
- `--accept-edits`: file edits are approved automatically while dangerous shell commands still require confirmation.
- `--dont-ask`: confirmation-required actions are denied, which is useful in CI.
- `--yolo`: runtime confirmations are bypassed. The filesystem boundary still applies.

File reads and writes are confined to `FORGE_WORKSPACE`, which defaults to the launch directory. Extra read-only roots can be explicitly supplied with the platform path separator:

```bash
FORGE_ADDITIONAL_READ_ROOTS=/docs:/shared/reference forge
```

User-level sessions, memories, plans, agents, and Skills default to `~/.forge`; set `FORGE_HOME` to move that state directory.

Rules can be stored in `.forge/settings.json` or `~/.forge/settings.json`:

```json
{
  "permissions": {
    "allow": ["run_shell(pytest*)"],
    "deny": ["run_shell(git push*)"]
  }
}
```

Permission checks reduce risk; they are not an OS sandbox. For untrusted models or repositories, run Forge in a container or VM with narrowly scoped credentials.

## Structured session-memory folding

Long tool trajectories are lossy if they are truncated by token count alone. Forge instead folds completed history into a typed continuation state:

```json
{
  "episode_memory": {
    "task_description": "...",
    "key_events": [],
    "current_progress": "..."
  },
  "working_memory": {
    "immediate_goal": "...",
    "current_challenges": "...",
    "next_actions": []
  },
  "tool_memory": {
    "tools_used": [],
    "derived_rules": []
  }
}
```

The folded record preserves exact paths, verified facts, failures, pending decisions, and next actions. Forge persists the record and injects it as task state before continuing beyond the original context window. Use `/compact` to fold manually; the runtime can also fold automatically based on context pressure and trajectory state.

## Skills and self-evolution

A Skill is a versionable prompt package stored at `.forge/skills/<name>/SKILL.md` for a project or `~/.forge/skills/<name>/SKILL.md` for a user. See `examples/hello_skill/SKILL.md` for a minimal example.

With `FORGE_AUTO_SKILL_EVOLUTION=1`, Forge can turn explicit user feedback into a candidate reusable behavior. The evolution pipeline:

1. captures a bounded task-and-feedback window;
2. extracts a candidate without copying secrets or one-off facts;
3. chooses add, merge, or discard;
4. snapshots versioned provenance;
5. freezes replay samples and applies programmatic checks;
6. optionally generates candidate variants and evaluates them with an LLM judge;
7. promotes the strongest qualifying candidate as champion.

Evolution artifacts are written under `.forge/skill-evolution/` and are ignored by Git by default.

## MCP and sub-agents

Copy `.mcp.json.example` to `.mcp.json` and define stdio MCP servers. Forge starts configured servers, discovers their tool schemas, and exposes them to the model as `mcp__<server>__<tool>`.

The `agent` tool launches an isolated sub-agent. `explore` and `plan` are read-only; `general` has the parent runtime's normal tool surface. Custom sub-agents can be declared in `.forge/agents/*.md`.

## Evaluation

The supplied project documentation reports evaluation over 665 tasks:

- GAIA: 88/165, **53.3% Pass@1**
- HLE: 101/500, **20.2% Pass@1**
- GAIA with autonomous memory folding disabled: **44.7% Pass@1**

The aggregate record is checked into `benchmarks/results.json`. The original archive did not include a complete set of raw per-task trajectories, so this repository identifies the numbers as imported project results rather than claiming an independent rerun. See `benchmarks/README.md` for provenance.

## Development

```bash
python -m pip install -e '.[dev]'
pytest
python -m compileall -q src
ruff check src tests
```

Never commit `.env`, `.forge/sessions`, generated evolution artifacts, provider credentials, or licensed benchmark datasets.

## License

MIT © 2026 huiyuecs
