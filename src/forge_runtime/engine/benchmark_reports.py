"""Read-only benchmark inventory and recorded-run summaries for Forge Web."""
from __future__ import annotations

import json
import os
from pathlib import Path


def read_json(path: Path):
    if path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Report exceeds the display limit")
    return json.loads(path.read_text(encoding="utf-8"))


def benchmark_library(project: Path) -> dict:
    data = Path(os.environ.get("FORGE_BENCHMARK_DATA", str(project / "data" / "benchmarks")))
    datasets, errors, runs = {}, [], []
    for name, filename in (("GAIA", "all.json"), ("HLE", "all_500.json")):
        path = data / name / filename
        if path.is_file():
            try:
                rows = read_json(path)
                if not isinstance(rows, list):
                    raise ValueError("Dataset must contain an array")
                datasets[name] = len(rows)
            except (ValueError, OSError):
                errors.append(f"{name} dataset could not be loaded")
    root = (project / ".forge" / "folding-eval").resolve()
    if root.is_dir():
        directories = [path for path in root.iterdir() if path.is_dir() and path.resolve().is_relative_to(root)]
        for directory in sorted(directories, key=lambda path: path.stat().st_mtime, reverse=True)[:25]:
            path = directory / "summary.json"
            if not path.is_file() or not path.resolve().is_relative_to(root):
                continue
            try:
                summary = read_json(path)
                if not isinstance(summary, dict):
                    raise ValueError("Report must contain an object")
                allowed = {key: summary[key] for key in ("cases", "conditions", "overall", "datasets", "estimated_model_cost_usd", "cases_with_fold", "valid_pairs", "accuracy_delta_percentage_points") if key in summary}
                grading = None
                grade_path = directory / "grading" / "summary.json"
                if grade_path.is_file() and grade_path.resolve().is_relative_to(root):
                    graded = read_json(grade_path)
                    grading = {key: graded[key] for key in ("complete", "datasets") if key in graded}
                runs.append({"id": directory.name, "summary": allowed, "grading": grading})
            except (ValueError, OSError, TypeError):
                errors.append(f"Unable to load benchmark run: {directory.name}")
    return {"datasets": datasets, "total_tasks": sum(datasets.values()), "runs": runs, "errors": errors}
