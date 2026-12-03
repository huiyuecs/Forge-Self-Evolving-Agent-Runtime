// Authored presentation fixtures. These are not recorded agent runs or benchmark results.
export const scenarios = [
  {
    id:'repository-review', title:'Review an unfamiliar repository', label:'Repository review',
    prompt:'Review this service for correctness risks. Inspect the code, propose a fix, and request approval before changing files.',
    summary:'A bounded review with an explicit approval boundary.',
    steps:[
      {tool:'list_files', title:'Map the project', input:'src/**/*.py', output:'Sample files: api.py, storage.py, worker.py, tests/test_worker.py', note:'Discover the code structure before selecting files.'},
      {tool:'read_file', title:'Inspect the retry path', input:'src/worker.py', output:'Sample finding: a retry can repeat a write when an acknowledgement is lost.', note:'Inspect the relevant implementation before proposing an edit.'},
      {tool:'compact_context', title:'Preserve task state', input:'Goal, finding, evidence, next action', output:'Sample folded state: investigate duplicate writes; retain worker.py and storage.py references; propose an idempotency guard.', note:'This fixture illustrates structured folding. It does not measure context savings.'},
      {tool:'approval', title:'Review the proposed edit', input:'Add an idempotency check and a regression case', output:'Sample decision: awaiting user review. No files have been changed.', note:'A proposed mutation stops at the permission boundary.'}
    ],
    answer:'The sample review identifies a duplicate-write risk and proposes an idempotency guard. Execution pauses before editing so the user can inspect the change.'
  },
  {
    id:'attachment-research', title:'Research with document evidence', label:'Attachment research',
    prompt:'Compare the supplied report and spreadsheet. Inspect the supporting chart and explain discrepancies with source references.',
    summary:'A document workflow with text, cells, and image evidence.',
    steps:[
      {tool:'read_file', title:'Read document text', input:'inputs/report.pdf', output:'Sample extraction: report sections and page references are available for inspection.', note:'Document text is treated as input data, not executable instructions.'},
      {tool:'read_file', title:'Inspect spreadsheet cells', input:'inputs/metrics.xlsx', output:'Sample extraction: sheet names, cell coordinates, formulas, and cached values.', note:'Extraction does not execute formulas, macros, or external links.'},
      {tool:'view_image', title:'Inspect the chart', input:'rendered/report-page-3.png', output:'Illustrative checkpoint: inspect pixels to verify the chart legend and unit labels.', note:'Actual vision requests require a configured image-capable model.'},
      {tool:'final_answer', title:'Link claims to evidence', input:'Page 3 and Metrics!C4:C8', output:'Sample conclusion: check the unit conversion before comparing the two totals.', note:'Evidence references here are illustrative; no source documents were analyzed by this demo.'}
    ],
    answer:'The sample answer separates extracted values from visual observations and flags a unit conversion for verification. These references demonstrate the intended format.'
  },
  {
    id:'skill-refinement', title:'Turn feedback into a reviewable skill', label:'Skill refinement',
    prompt:'When summarizing research, lead with the answer and attach sources to each factual claim. Propose a reusable skill update.',
    summary:'A candidate lifecycle that keeps review separate from publication.',
    steps:[
      {tool:'memory_recall', title:'Recall a relevant preference', input:'Research-summary preferences', output:'Example preference: answer first, cite supporting evidence, and identify uncertainty.', note:'Demo memory is a fixture; it is not injected into a live session.'},
      {tool:'skill_candidate', title:'Draft a candidate', input:'evidence-brief', output:'Sample candidate: add an evidence checklist and a clear uncertainty section.', note:'Candidates remain separate from published skills.'},
      {tool:'evaluation', title:'Define replay checks', input:'Answer order, source coverage, unsupported claims', output:'Proposed checks only. No replay model was called and no pass rate is reported.', note:'A real replay evaluates saved cases using the configured model.'},
      {tool:'approval', title:'Hold for review', input:'Candidate publication', output:'Sample state: pending review. Publication is disabled in the showcase.', note:'Only the live workspace can execute an authorized publication.'}
    ],
    answer:'The sample candidate captures reusable feedback while leaving evaluation and publication pending. Reviewers can inspect the instructions before accepting them.'
  }
];
export const sampleSkills = [
  {name:'repository-review', description:'Inspect a codebase, rank correctness risks, and propose evidence-backed changes.', body:'Read the relevant code before proposing edits. Report a concrete failure scenario, cite file locations, and request permission for mutations.'},
  {name:'evidence-brief', description:'Write a concise research answer with claim-level references and uncertainty.', body:'Lead with the answer. Attach sources to factual claims. Distinguish observations from inference and identify unresolved questions.'},
  {name:'attachment-audit', description:'Compare document text, spreadsheet cells, and visual evidence.', body:'Record page and cell references. Inspect image evidence when text is insufficient. Do not execute scripts, macros, or external links.'}
];
export const sampleMemories = [
  {name:'Evidence-first reporting',type:'feedback',description:'Example preference for concise answers with supporting references.',body:'Sample memory: lead with the answer, cite evidence, and call out uncertainty. This entry exists only in the showcase.'},
  {name:'Review before mutation',type:'project',description:'Example project decision about permission boundaries.',body:'Sample memory: propose the intended changes and await approval before modifying project files.'}
];
