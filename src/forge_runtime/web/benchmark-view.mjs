const escape = (value = '') => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels = {fold_on:'Folding enabled',fold_off:'Folding disabled'};

export function renderBenchmarkPanel(data = {}) {
  const datasets = data.datasets || {}, runs = data.runs || [];
  const count = Number.isFinite(data.total_tasks) ? data.total_tasks : 0;
  const summary = `<div class="report-meta"><div><small>Dataset tasks</small><strong>${count}</strong></div><div><small>GAIA</small><strong>${Number(datasets.GAIA || 0)}</strong></div><div><small>HLE</small><strong>${Number(datasets.HLE || 0)}</strong></div><div><small>Recorded runs</small><strong>${runs.length}</strong></div></div>`;
  let content = `<section class="report-section benchmark-panel"><div class="eyebrow">FORGE BENCHMARKS</div><h2>GAIA / HLE benchmarks</h2>${summary}`;
  if (!runs.length) {
    content += '<div class="info-note">No benchmark results yet. Task counts come from local datasets. Accuracy will appear after execution and grading are complete.</div><p class="table-description">Validate local inputs without calling a model:</p><pre>forge-eval --suite gaia-hle --output .forge/folding-eval/preflight --preflight</pre>';
  } else {
    content += '<table class="data-table"><thead><tr><th>Run</th><th>Condition / progress</th><th>Grading status</th></tr></thead><tbody>';
    runs.forEach((run,index) => {
      const totals = Object.entries(run.summary?.overall || {});
      const progress = totals.map(([condition,stats]) => `${escape(labels[condition] || condition)} · ${Number(stats.attempted || 0)} / ${Number(stats.total || 0)}`).join('<br>') || 'Legacy report';
      const completed = run.grading?.complete === true;
      const scores = completed ? Object.entries(run.grading.datasets || {}).flatMap(([dataset,conditions]) => Object.entries(conditions).map(([condition,stats]) => {
        if (!stats.final || !Number.isFinite(stats.pass_at_1)) return `${escape(dataset)} · Grading pending`;
        return `${escape(dataset)} / ${escape(labels[condition] || condition)} · ${(stats.pass_at_1*100).toFixed(1)}%`;
      })).join('<br>') : 'Execution or grading pending';
      content += `<tr><td><button class="table-name" data-benchmark-index="${index}">${escape(run.id)}</button></td><td class="table-description">${progress}</td><td class="table-description">${scores}</td></tr>`;
    });
    content += '</tbody></table>';
  }
  if (data.errors?.length) content += `<div class="info-note">${data.errors.map(escape).join('<br>')}</div>`;
  return content + '</section>';
}
