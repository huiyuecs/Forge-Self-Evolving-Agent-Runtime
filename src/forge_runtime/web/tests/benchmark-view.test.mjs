import test from 'node:test';
import assert from 'node:assert/strict';
import {renderBenchmarkPanel} from '../benchmark-view.mjs';

test('empty benchmark state shows inventory without an invented score', () => {
  const html = renderBenchmarkPanel({datasets:{GAIA:165,HLE:500},total_tasks:665,runs:[]});
  assert.match(html,/665/);
  assert.match(html,/No benchmark results yet/);
  assert.doesNotMatch(html, /\d+\.\d+%/);
});

test('ungraded or incomplete results do not display an accuracy', () => {
  const html = renderBenchmarkPanel({runs:[{id:'run-1',summary:{overall:{fold_on:{attempted:1,total:665,pass_at_1:0.533}}},grading:{complete:false,datasets:{GAIA:{fold_on:{final:false,pass_at_1:0.533}}}}}]});
  assert.match(html,/1 \/ 665/);
  assert.doesNotMatch(html,/53\.3%/);
});

test('completed grading is displayed and report identifiers are escaped', () => {
  const html = renderBenchmarkPanel({runs:[{id:'<script>bad()</script>',summary:{overall:{fold_on:{attempted:2,total:2}}},grading:{complete:true,datasets:{GAIA:{fold_on:{final:true,pass_at_1:0.5}}}}}]});
  assert.match(html,/50\.0%/);
  assert.doesNotMatch(html,/<script>/);
  assert.match(html,/&lt;script&gt;/);
});
