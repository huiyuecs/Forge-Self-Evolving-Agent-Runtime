"""Auditable Pass@1 evaluation. Inputs are local JSONL; never downloads datasets."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import time
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from dotenv import load_dotenv


def provider_config(provider: str, base_url: str | None) -> dict:
    """Resolve protocol explicitly; a URL alone does not identify an API protocol."""
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if provider == "auto":
        if bool(openai_key) == bool(anthropic_key):
            raise ValueError("Configure exactly one provider key, or select --provider openai/anthropic")
        provider = "openai" if openai_key else "anthropic"
    if provider == "openai":
        if not openai_key:
            raise ValueError("OPENAI_API_KEY is required")
        return {"api_key": openai_key, "api_base": base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"}
    if not anthropic_key:
        raise ValueError("ANTHROPIC_API_KEY is required")
    return {"api_key": anthropic_key, "anthropic_base_url": base_url or os.getenv("ANTHROPIC_BASE_URL") or None}


def normalize(answer: str) -> str:
    text = str(answer).strip().casefold()
    try:
        return str(Decimal(text.replace(",", "").replace("$", "").rstrip("%")).normalize())
    except InvalidOperation:
        return re.sub(r"\s+", "", text)


def load_jsonl(path: Path, key: str) -> dict[str, dict]:
    records = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        identifier = str(row[key])
        if identifier in records:
            raise ValueError(f"Duplicate {key}: {identifier}")
        records[identifier] = row
    if not records:
        raise ValueError(f"Empty input: {path}")
    return records


def score(tasks: dict, predictions: dict) -> dict:
    unknown = predictions.keys() - tasks.keys()
    if unknown:
        raise ValueError(f"Unknown prediction task IDs: {sorted(unknown)}")
    totals, passed = Counter(), Counter()
    results = []
    for identifier, task in tasks.items():
        dataset = task.get("dataset", "local")
        totals[dataset] += 1
        prediction = predictions.get(identifier, {})
        answer = prediction.get("answer", "")
        expected = task["expected"]
        alternatives = expected if isinstance(expected, list) else [expected]
        correct = bool(prediction) and not prediction.get("error") and any(
            normalize(answer) == normalize(value) for value in alternatives
        )
        passed[dataset] += int(correct)
        results.append({"task_id": identifier, "dataset": dataset, "answer": answer,
                        "passed": correct, "missing": identifier not in predictions,
                        "error": prediction.get("error"), "fold_count": prediction.get("fold_count", 0),
                        "tokens": prediction.get("tokens", {}), "duration_seconds": prediction.get("duration_seconds")})
    return {"schema_version": 1, "metric": "Pass@1", "scorer": "normalized_exact_match_v1",
            "note": "Local exact-match scorer; not an official GAIA/HLE leaderboard submission.",
            "evaluated_tasks": len(tasks),
            "datasets": {d: {"passed": passed[d], "total": n,
                              "pass_at_1": round(100 * passed[d] / n, 4)} for d, n in totals.items()},
            "tasks": results}


async def run_tasks(tasks: dict, output: Path, model: str, base_url: str | None,
                    max_turns: int, timeout: float, folding: bool, *, provider: str = "auto") -> Path:
    from forge_runtime.agent import Agent

    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    predictions = output / "predictions.jsonl"
    if predictions.exists():
        raise ValueError("Use a fresh output directory to keep each attempt auditable")
    with predictions.open("x", encoding="utf-8") as stream:
        for identifier, task in tasks.items():
            previous_cwd = Path.cwd()
            previous_env = {name: os.environ.get(name) for name in ("FORGE_HOME", "FORGE_WORKSPACE", "FORGE_AUTO_SKILL_EVOLUTION")}
            task_hash = hashlib.sha256(identifier.encode()).hexdigest()
            workspace = output / "workspaces" / task_hash
            workspace.mkdir(parents=True, exist_ok=True)
            os.chdir(workspace)
            os.environ["FORGE_WORKSPACE"] = str(workspace)
            os.environ["FORGE_HOME"] = str(output / "state" / task_hash)
            os.environ["FORGE_AUTO_SKILL_EVOLUTION"] = "0"
            started = time.monotonic()
            row = {"task_id": identifier, "model": model, "folding": folding}
            agent = None
            try:
                if task.get("problem_type") == "mm":
                    raise ValueError("This execution profile does not provide multimodal input")
                for filename in task.get("input_files", []):
                    attachment = Path(filename)
                    if attachment.suffix.lower() not in {".txt", ".md", ".csv", ".json", ".xml", ".html", ".py"}:
                        raise ValueError(f"Unsupported attachment type: {attachment.suffix}")
                    destination = workspace / attachment.name
                    shutil.copyfile(attachment, destination)
                from forge_runtime.tools import tool_definitions
                tools = [tool for tool in tool_definitions if tool["name"] in {"read_file", "list_files", "grep_search", "compact_context"}]
                agent = Agent(model=model, **provider_config(provider, base_url),
                              permission_mode="dontAsk", max_turns=max_turns, custom_tools=tools,
                          custom_system_prompt="Solve the task using only its prompt and workspace inputs. Return only the final answer.")
                agent.autonomous_folding = folding
                if not folding:
                    agent.tools = [tool for tool in agent.tools if tool["name"] != "compact_context"]
                result = await asyncio.wait_for(agent.run_once(
                    task["question"] + "\nReturn only your final answer, without explanation."
                ), timeout)
                row.update(answer=result["text"], tokens=result["tokens"])
                if agent._aborted:
                    row["error"] = "Task cancelled or timed out"
            except Exception as exc:
                row.update(answer="", error=f"{type(exc).__name__}: {exc}")
            finally:
                row["duration_seconds"] = round(time.monotonic() - started, 3)
                row["fold_count"] = agent._fold_count if agent else 0
                trace_name = hashlib.sha256(identifier.encode()).hexdigest() + ".json"
                (output / trace_name).write_text(json.dumps({"task_id": identifier,
                    "openaiMessages": agent._openai_messages if agent else [],
                    "anthropicMessages": agent._anthropic_messages if agent else []}, ensure_ascii=False, default=str), encoding="utf-8")
                try:
                    if agent:
                        await agent.aclose()
                finally:
                    os.chdir(previous_cwd)
                    for name, value in previous_env.items():
                        if value is None:
                            os.environ.pop(name, None)
                        else:
                            os.environ[name] = value
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
    return predictions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", type=Path)
    parser.add_argument("--predictions", type=Path, help="Replay existing answers without model calls")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run", action="store_true", help="Execute models; uses API credits")
    parser.add_argument("--env-file", type=Path, default=Path(".env"), help="Local dotenv file; exported environment variables take priority")
    parser.add_argument("--provider", choices=["auto", "openai", "anthropic"], default="auto")
    parser.add_argument("--model")
    parser.add_argument("--base-url", help="Endpoint for the selected API protocol")
    parser.add_argument("--max-turns", type=int, default=20)
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--disable-folding", action="store_true")
    parser.add_argument("--validate-only", action="store_true", help="Validate input schema without model calls")
    parser.add_argument("--limit", type=int, help="Select the first N manifest tasks")
    args = parser.parse_args()
    if args.env_file.is_file():
        load_dotenv(args.env_file, override=False)
    args.model = args.model or os.getenv("MODEL") or os.getenv("ANTHROPIC_MODEL")
    if not args.validate_only and args.run == bool(args.predictions):
        parser.error("Choose exactly one of --run or --predictions")
    if args.max_turns < 1 or args.timeout <= 0:
        parser.error("Turn limit and timeout must be positive")
    tasks = load_jsonl(args.tasks, "task_id")
    if args.limit is not None:
        if args.limit < 1:
            parser.error("Limit must be positive")
        tasks = dict(list(tasks.items())[:args.limit])
    for task in tasks.values():
        if not isinstance(task.get("question"), str) or not task["question"].strip() or "expected" not in task:
            parser.error("Every task needs question and expected fields")
    if args.validate_only:
        print(json.dumps({"validated_tasks": len(tasks), "datasets": dict(Counter(task.get("dataset", "local") for task in tasks.values()))}))
        return
    predictions = args.predictions
    if args.run:
        if not args.model:
            parser.error("Set MODEL in your environment file or pass --model")
        try:
            provider_config(args.provider, args.base_url)
        except ValueError as error:
            parser.error(str(error))
        predictions = asyncio.run(run_tasks(tasks, args.output, args.model, args.base_url,
                                             args.max_turns, args.timeout, not args.disable_folding, provider=args.provider))
    report = score(tasks, load_jsonl(predictions, "task_id"))
    report["tasks_sha256"] = hashlib.sha256(args.tasks.read_bytes()).hexdigest()
    report["predictions_sha256"] = hashlib.sha256(predictions.read_bytes()).hexdigest()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["datasets"], indent=2))


if __name__ == "__main__":
    main()
