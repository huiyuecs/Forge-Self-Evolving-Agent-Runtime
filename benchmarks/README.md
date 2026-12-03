# Forge benchmarks

Forge evaluates a fixed 165-question GAIA subset and 500-question HLE subset. The question files and referenced input attachments are versioned under `data/benchmarks/`. Their SHA-256 checksums and byte sizes are recorded in `dataset-manifest.json`. Runtime outputs remain excluded from version control.

See [the evaluation guide](../docs/benchmark-evaluation.md) for setup, attachment preflight, model checks, complete runs, resume, and grading.

```bash
forge-eval --suite gaia-hle --output .forge/folding-eval/preflight --preflight
forge-eval --suite gaia-hle --conditions fold_on --output .forge/folding-eval/full-001
```

`results.json` contains measured results only. It remains empty until model execution and grading have completed. Failed and pending tasks remain in fixed selected-task denominators. Reports identify the model, runtime configuration, code hashes and input hashes.
