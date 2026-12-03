"""Prepare local GAIA/HLE inputs without redistributing benchmark contents."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path


def prepare(source: Path, output: Path, text_only: bool = False) -> dict:
    source = source.resolve()
    output.mkdir(parents=True, exist_ok=True)
    tasks, counts, missing = [], Counter(), []
    hashes = {}
    seen = set()
    dataset_root = source / "data" / "benchmarks" if (source / "data" / "benchmarks").is_dir() else source / "data" if (source / "data" / "GAIA").is_dir() else source
    for dataset, relative in [("GAIA", "GAIA/all.json"), ("HLE", "HLE/all_500.json")]:
        path = dataset_root / relative
        hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ValueError(f"Expected JSON array in {relative}")
        for row in rows:
            category = row.get("problem_type", "text").lower()
            counts[f"{dataset}/{category}"] += 1
            if text_only and (category != "text" or row.get("file_name") or row.get("image")):
                continue
            identifier = f"{dataset}:{row.get('task_id') or row['id']}"
            if identifier in seen:
                raise ValueError(f"Duplicate task: {identifier}")
            seen.add(identifier)
            question = row.get("Question") or row.get("question")
            if not isinstance(question, str) or not question.strip() or row.get("answer") is None:
                raise ValueError(f"Missing question/answer: {identifier}")
            assets = []
            for field, directory in [("file_name", "files"), ("image", "images")]:
                if not row.get(field):
                    continue
                asset_root = (dataset_root / dataset / directory).resolve()
                asset = (asset_root / row[field]).resolve()
                if not asset.is_relative_to(asset_root):
                    raise ValueError(f"Asset escapes dataset directory: {identifier}")
                if not asset.is_file():
                    missing.append({"task_id": identifier, "file": str(asset)})
                assets.append(str(asset))
            # Never include Annotator Metadata, rationale, or rationale_image in model-visible context.
            tasks.append({"task_id": identifier, "dataset": dataset, "question": question,
                          "expected": row["answer"], "problem_type": category, "input_files": assets,
                          "capabilities_verified": False})
    try:
        revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = None
    manifest = {"schema_version": 1, "source": "local_benchmark_inputs",
                "source_revision": revision, "source_sha256": hashes, "source_counts": dict(counts),
                "selected_tasks": len(tasks), "missing_assets": missing,
                "note": "Dataset inventory, not model results. Media/tool requirements need a compatible execution profile."}
    target = output / "tasks.jsonl"
    if target.exists():
        raise ValueError("Use a fresh directory; refusing to overwrite an existing task manifest")
    with target.open("x", encoding="utf-8") as stream:
        for task in tasks:
            stream.write(json.dumps(task, ensure_ascii=False) + "\n")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--text-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.output, args.text_only), indent=2))


if __name__ == "__main__":
    main()
