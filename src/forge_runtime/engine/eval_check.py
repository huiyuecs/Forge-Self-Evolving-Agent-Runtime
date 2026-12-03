"""Explicit, small live endpoint checks before a benchmark run."""
from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from .config import resolve_agent_options
from .eval_agent import EVAL_TOOLS, EvaluationAgent
from .eval_media import image_content


async def check(args):
    if args.env_file.is_file():
        load_dotenv(args.env_file, override=False)
    options = resolve_agent_options(model=args.model)
    if not options["api_key"]:
        raise ValueError("Configure a valid API key in the selected local environment file")
    checks = []
    with tempfile.TemporaryDirectory(prefix="forge-api-check-") as temporary:
        root = Path(temporary).resolve()
        agent = EvaluationAgent(workspace_root=root, **options, custom_system_prompt="Follow the user's response format exactly.",
            custom_tools=EVAL_TOOLS, is_sub_agent=True, enable_folding=False, enable_mcp=False,
            enable_memory_prefetch=False, enable_online_evolution=False, max_turns=2, max_output_tokens=64)
        try:
            try:
                result = await asyncio.wait_for(agent.run_once("Reply exactly READY."), timeout=30)
                checks.append({"check": "text", "passed": result["text"].strip() == "READY", "tokens": result["tokens"]})
            except Exception as error:
                checks.append({"check": "text", "passed": False, "error_type": type(error).__name__})
            if args.vision:
                from PIL import Image
                path = root / "blue.png"
                Image.new("RGB", (32, 32), "blue").save(path)
                try:
                    result = await asyncio.wait_for(agent.run_once("What is the dominant color in the attached image? Reply with one color word.",
                        images=[image_content(path, use_openai=agent.use_openai)]), timeout=30)
                    checks.append({"check": "vision", "passed": result["text"].strip().lower().rstrip(".") == "blue", "tokens": result["tokens"]})
                except Exception as error:
                    checks.append({"check": "vision", "passed": False, "error_type": type(error).__name__})
            if args.search:
                try:
                    result = json.loads(await agent._search("Python official documentation"))
                    checks.append({"check": "search", "passed": bool(result["untrusted_search_results"])})
                except Exception as error:
                    checks.append({"check": "search", "passed": False, "error_type": type(error).__name__})
            if args.audio:
                import shutil
                path = root / args.audio.name
                shutil.copyfile(args.audio, path)
                try:
                    transcript = await agent._transcribe(path)
                    checks.append({"check": "audio", "passed": bool(transcript.strip()), "transcript_characters": len(transcript)})
                except Exception as error:
                    checks.append({"check": "audio", "passed": False, "error_type": type(error).__name__})
        finally:
            await agent.aclose()
    return {"passed": all(item["passed"] for item in checks), "checks": checks,
        "note": "This command makes explicitly selected live requests. Provider billing and free allowances depend on your endpoint."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--model")
    parser.add_argument("--vision", action="store_true")
    parser.add_argument("--search", action="store_true")
    parser.add_argument("--audio", type=Path)
    args = parser.parse_args()
    result = asyncio.run(check(args))
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
