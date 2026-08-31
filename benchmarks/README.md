# Benchmark results

The checked-in summary in `results.json` records the 665-task GAIA/HLE evaluation described in the supplied project documentation:

- GAIA: 88/165, 53.3% Pass@1
- HLE: 101/500, 20.2% Pass@1
- GAIA without autonomous memory folding: 44.7% Pass@1

Provenance matters: the source archive contained processed benchmark data and written aggregate results, but no complete set of raw per-task trajectories that could independently reproduce all three numbers. The repository therefore labels these as imported project results rather than claiming they were rerun during repository preparation. Do not commit licensed benchmark datasets or model credentials.
