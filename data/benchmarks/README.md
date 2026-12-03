# Benchmark inputs

This directory contains the fixed input snapshot used by Forge: 165 GAIA tasks, 500 HLE tasks, their 106 referenced input assets, and a separate synthetic folding smoke fixture. It is not the complete official HLE dataset.

- `GAIA/all.json`: 165 task records. Attachments are under `GAIA/files/`.
- `HLE/all_500.json`: 500 task records. Input images are under `HLE/images/`.
- `folding_eval_smoke.jsonl`: synthetic memory-folding smoke cases, separate from the 665-task benchmark.
- `../../benchmarks/dataset-manifest.json`: SHA-256 checksums and sizes for all 109 original input files. Documentation and license notices are outside this checksum inventory.

Question records include reference answers for grading. The evaluator copies only declared task inputs into isolated workspaces; annotator metadata, reference answers, rationales, and answer images are not model-visible inputs. Attachment scripts are treated as data and are not automatically executed.

Run an offline input check from the repository root:

```bash
forge-eval --suite gaia-hle --output .forge/folding-eval/preflight --preflight
```

This sends no model requests and produces no benchmark accuracy. Actual task execution and grading remain separate steps.

Dataset materials retain their applicable upstream terms; Forge's code license does not relicense them. Consult the [GAIA dataset card](https://huggingface.co/datasets/gaia-benchmark/GAIA/blob/main/README.md) and [HLE dataset card](https://huggingface.co/datasets/cais/hle/blob/main/README.md) for dataset terms, citation information, and benchmark contamination notices. Use these inputs for evaluation rather than model training.
