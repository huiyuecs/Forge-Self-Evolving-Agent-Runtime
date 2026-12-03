# GAIA and HLE evaluation workflow

Forge supports images and attachments, per-task traces, memory-folding comparisons, resumable runs, and independent grading. The CLI, web workspace, and evaluator share the same runtime.

The local suite contains 165 GAIA tasks and 500 HLE tasks, totaling 665. This fixed subset is distinct from other dataset versions and the complete official HLE dataset.

## Supported inputs and tools

- Images are sent as native OpenAI or Anthropic vision messages containing actual pixels. The `view_image` tool can inspect input images and rendered document pages.
- PDFs expose extracted text and rendered pages. Vision handles scanned pages. Pages are loaded on demand rather than sending the entire document in one request.
- Excel extraction preserves sheets, cell coordinates, formulas, cached values, chart references, and embedded images. It does not execute formulas, macros, or external links.
- Word extraction includes paragraphs, tables, headers, footers, and embedded images. PowerPoint extraction includes slide text, shape positions, tables, chart data, notes, and images. It works without the PowerPoint application and does not reproduce slide layouts pixel for pixel.
- ZIP archives are expanded and parsed within resource limits. Path traversal, symbolic links, and duplicate overwrites are rejected. Python, PDB, CSV, and JSON-LD files are read as data; scripts are not executed automatically.
- Audio uses an explicitly configured transcription endpoint, with caching within each condition. Offline checks for the three MP3 files verify availability and input registration; actual transcription requires a live endpoint check.
- Research tools provide public web search, HTML/text/PDF/image fetching, and a bounded calculator. Web tools do not execute JavaScript or play videos. External pages, search results, and source files are treated as untrusted data.

Each task and condition has an isolated working directory. Task tools can read only its inputs and generated files. Reference answers, annotator steps, HLE solutions, and answer images are excluded. Agent learning, historical memory recall, and automatic external MCP loading are disabled during evaluation.

## Installation and offline checks

Use Python 3.11 or later. Install the package and evaluation dependencies:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-eval.txt -e '.[dev,evaluation]'
.venv/bin/python -m forge_runtime.engine.eval_folding --suite gaia-hle --output .forge/folding-eval/preflight --preflight
```

On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`. Preflight checks all referenced attachments, document parsing, and vision-message preparation. It sends no model, audio, or search requests and records no benchmark scores.

Run the offline regression suite:

```bash
.venv/bin/python -m pytest -q
node --test src/forge_runtime/web/tests/*.test.mjs
```

## Local configuration

Copy `.env.example` to `.env` and configure your selected model provider. `MODEL` must be a model ID supported by that provider, with image input enabled. For an OpenAI-compatible service:

```dotenv
MODEL=your-model-id
OPENAI_API_KEY=your-api-key
OPENAI_BASE_URL=https://your-provider.example/v1
```

Anthropic endpoints support `ANTHROPIC_API_KEY` and `ANTHROPIC_BASE_URL`. The `APIKEY` and `API` aliases are also supported. Keep credentials out of command arguments, Git, and chat. Exported environment variables take precedence over `.env`.

The full suite also requires:

- Audio: `FORGE_AUDIO_MODEL`, `FORGE_AUDIO_API_KEY`, and `FORGE_AUDIO_BASE_URL`. Local OpenAI-compatible transcription services are supported. The primary OpenAI key and URL can serve as fallbacks.
- Search: `TAVILY_API_KEY`, or `FORGE_SEARCH_URL` pointing to a SearXNG-compatible `/search` endpoint with JSON output enabled. A self-hosted search service can avoid a commercial search API.
- HLE semantic grading: optionally set `FORGE_JUDGE_MODEL` to a grading model available through the same provider. It is called only when `eval_grade --run-judge` is explicitly requested.

Code, datasets, and offline parsing do not incur API charges. Hosted model, transcription, search, and grading costs depend on your services and quotas. Local services can use your own hardware. Confirm the selected services and billing before making live requests.

## Live endpoint checks

These commands make a small number of real service requests:

```bash
.venv/bin/python -m forge_runtime.engine.eval_check --vision
.venv/bin/python -m forge_runtime.engine.eval_check --search
.venv/bin/python -m forge_runtime.engine.eval_check --audio data/benchmarks/GAIA/files/1f975693-876d-457b-a649-393859e79bf3.mp3
```

The vision check uses a locally generated blue image to verify that the model accepts image input. The audio check requires a valid audio file. Output includes success status and text length without exposing credentials. After all three checks pass, run the three-turn memory smoke cases:

```bash
.venv/bin/python -m forge_runtime.engine.eval_folding --cases data/benchmarks/folding_eval_smoke.jsonl --output .forge/folding-eval/smoke-001 --fold-after-turn 2
```

## Full runs and resumption

Run the 665-task main evaluation with `fold_on` only. The default paired conditions would require 1,330 attempts:

```bash
.venv/bin/python -m forge_runtime.engine.eval_folding --suite gaia-hle --conditions fold_on --output .forge/folding-eval/full-001
```

Run an additional 165-task GAIA control with folding disabled when needed:

```bash
.venv/bin/python -m forge_runtime.engine.eval_folding --cases data/benchmarks/GAIA/all.json --conditions fold_off --output .forge/folding-eval/gaia-off-001
```

For a paired experiment, specify `--conditions fold_on fold_off` on the same task set. Condition order alternates. Accuracy differences cannot be attributed to folding if no folding actually occurred in the enabled condition.

Resume an interrupted run by adding `--resume` to its original command:

```bash
.venv/bin/python -m forge_runtime.engine.eval_folding --suite gaia-hle --conditions fold_on --output .forge/folding-eval/full-001 --resume
```

Configuration, tasks, original attachments, dependency versions, and runtime code must match the original run. Completed attempts, including failures, are not retried to select better answers. Incomplete attempts left by a crash without `result.json` are archived before restarting. A process lock prevents concurrent requests against the same output directory.

`--max-cost` limits estimated model cost per task condition. `--max-total-cost` checks the estimated total between attempts. Set `FORGE_INPUT_PRICE_PER_MILLION` and `FORGE_OUTPUT_PRICE_PER_MILLION` to your provider's prices. These are estimates rather than provider-enforced billing caps: one request may exceed a threshold. Search and audio calls are counted separately from model token costs.

## Grading and reports

Each condition saves `result.json`, `trace.json`, `console.log`, and an isolated input directory. The run directory stores frozen configuration, `results.jsonl`, a continuously updated `summary.json`, and a review queue.

The `overall` and `datasets` summaries always use the full selected task count as the denominator, including timeouts, failures, and pending tasks. Valid pairs with observed folding and audited tool requirements are analyzed separately without replacing this denominator. Preliminary string matching by the task runner is distinct from final HLE semantic grading.

Grade saved answers without rerunning the task agent:

```bash
# Apply GAIA number, ordered-list, and text matching; leave HLE pending.
.venv/bin/python -m forge_runtime.engine.eval_grade --run-dir .forge/folding-eval/full-001

# Explicitly enable HLE semantic grading after configuring the judge endpoint.
.venv/bin/python -m forge_runtime.engine.eval_grade --run-dir .forge/folding-eval/full-001 --run-judge --judge-model your-judge-model-id
```

Grading cache keys include hashes of the task, actual response, judge model, endpoint, and grading prompt. Successful judgments are reused. `grading/summary.json` remains incomplete while tasks or judgments are pending. HLE grading follows answer-equivalence principles and stores extracted answers and reasoning. Different judge models or prompts are not presented as identical to official leaderboard evaluation.

References: [GAIA scorer](https://huggingface.co/spaces/gaia-benchmark/leaderboard/blob/main/scorer.py) and [HLE judge](https://github.com/centerforaisafety/hle/blob/main/hle_eval/run_judge_results.py).

Forge reports only scores backed by completed runs, completed grading, and reviewable per-task artifacts. Unrun and ungraded work remains explicitly pending.
