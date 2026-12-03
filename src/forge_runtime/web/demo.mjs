import {scenarios, sampleSkills, sampleMemories} from './demo-data.mjs';
const $ = id => document.getElementById(id);
const escape = (value = '') => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let view='workspace', selected=0, step=0;
const heading=(kicker,title,body)=>`<div class="eyebrow">${kicker}</div><h1>${title}</h1><p class="demo-subtitle">${body}</p>`;
function render() {
  $('view-name').textContent={workspace:'Workspace',skills:'Skills',memory:'Memory',evaluation:'Evaluations'}[view];
  document.title='Forge · Demo '+$('view-name').textContent;
  document.querySelectorAll('[data-view]').forEach(button=>{const active=button.dataset.view===view;button.classList.toggle('active',active);if(active)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');});
  if(view==='workspace') {
    const scenario=scenarios[selected], current=scenario.steps[step];
    $('demo-content').innerHTML=heading('INTERACTIVE WALKTHROUGH','From request to reviewable action.','Choose a sample task, then inspect the tool calls and decisions that shape its outcome.')+
      `<div class="scenario-tabs" aria-label="Sample tasks">${scenarios.map((s,i)=>`<button class="button ${i===selected?'primary':'secondary'}" data-scenario="${i}" aria-pressed="${i===selected}">${escape(s.label)}</button>`).join('')}</div>
      <div class="demo-grid"><section class="demo-card"><span class="table-tag">SAMPLE REQUEST</span><h2>${escape(scenario.title)}</h2><p>${escape(scenario.prompt)}</p><div class="trace-list" aria-label="Sample execution steps">${scenario.steps.map((s,i)=>`<button class="trace-step ${i===step?'selected':''}" data-step="${i}" aria-current="${i===step?'step':'false'}"><span class="trace-number">${i+1}</span><span>${escape(s.title)}<small>${escape(s.tool)}</small></span><span>${i<step?'Reviewed':i===step?'Inspecting':'Next'}</span></button>`).join('')}</div><div class="demo-outcome"><div class="eyebrow">SAMPLE OUTCOME</div><p>${escape(scenario.answer)}</p></div></section>
      <section class="demo-card step-inspector" aria-live="polite"><div class="eyebrow">STEP ${step+1} OF ${scenario.steps.length} · AUTHORED EXAMPLE</div><h2>${escape(current.title)}</h2><span class="table-tag">${escape(current.tool)}</span><h3>Input</h3><pre>${escape(current.input)}</pre><h3>Illustrative output</h3><pre>${escape(current.output)}</pre><h3>Why this step matters</h3><p>${escape(current.note)}</p><div class="step-controls"><button class="button secondary" data-action="restart">Restart</button><button class="button primary" data-action="next" ${step===scenario.steps.length-1?'disabled':''}>Next step</button></div></section></div>`;
  } else if(view==='skills'||view==='memory') {
    const skills=view==='skills', items=skills?sampleSkills:sampleMemories;
    $('demo-content').innerHTML=heading('SAMPLE LIBRARY',skills?'Reusable instructions, with review.':'Keep useful context across tasks.',skills?'Inspect example skill definitions. These fixtures are not installed in the runtime.':'Inspect example project memory. These entries are not saved to your live memory store.')+
      `<div class="demo-library">${items.map((item,i)=>`<button class="demo-card library-card" data-detail="${i}"><span class="table-tag">${skills?'SAMPLE SKILL':escape(item.type)}</span><h2>${escape(item.name)}</h2><p>${escape(item.description)}</p><span class="demo-inspect">Inspect example</span></button>`).join('')}</div>`+
      (skills?'<section class="demo-card candidate-example"><div class="eyebrow">SAMPLE CANDIDATE · PENDING REVIEW</div><h2>Improve evidence-brief</h2><p>Proposed update: add an explicit source-coverage checklist. Evaluation has not run; publication is unavailable in the showcase.</p></section>':'');
  } else {
    $('demo-content').innerHTML=heading('EVALUATION READINESS','A visible path to verifiable results.','This showcase explains the evaluation workflow. It contains no measured results.')+
      `<div class="demo-metrics"><div class="demo-card"><span>Configured task subset</span><strong>665</strong><p>165 GAIA + 500 HLE</p></div><div class="demo-card"><span>Demo benchmark executions</span><strong>0</strong><p>No benchmark requests made</p></div><div class="demo-card"><span>Reported accuracy</span><strong>Not run</strong><p>Requires execution and grading</p></div></div>
      <section class="demo-card"><h2>How a real evaluation becomes a report</h2><ol class="evaluation-flow"><li><strong>Validate inputs</strong><p>Check attachments and document parsing offline.</p></li><li><strong>Verify endpoints</strong><p>Check model vision, transcription, and search with live requests.</p></li><li><strong>Execute isolated tasks</strong><p>Record answers and traces; preserve failures in the full denominator.</p></li><li><strong>Grade and inspect</strong><p>Apply GAIA matching and configured HLE judgment, then review artifacts.</p></li></ol><a class="button secondary" href="/">Inspect real evaluation status</a></section>`;
  }
}
document.addEventListener('click',event=>{
  const button=event.target.closest('button');if(!button)return;
  const d=button.dataset;
  if(d.view){view=d.view;render();}
  if(d.scenario!==undefined){selected=Number(d.scenario);step=0;render();}
  if(d.step!==undefined){step=Number(d.step);render();}
  if(d.action){step=d.action==='restart'?0:Math.min(step+1,scenarios[selected].steps.length-1);render();}
  if(d.detail!==undefined){const item=(view==='skills'?sampleSkills:sampleMemories)[Number(d.detail)];$('sample-title').textContent=item.name;$('sample-body').textContent=item.body;$('sample-detail').showModal();}
});
$('close-sample').addEventListener('click',()=>$('sample-detail').close());
render();
