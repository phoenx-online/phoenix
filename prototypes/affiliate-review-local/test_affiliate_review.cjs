const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const path=require('node:path');
const workflow=JSON.parse(fs.readFileSync(path.join(__dirname,'affiliate_review_synthetic.json'),'utf8'));
assert.equal(workflow.active,false);
assert.equal(workflow.nodes.length,2);
assert.deepEqual(workflow.nodes.map(n=>n.type),['n8n-nodes-base.manualTrigger','n8n-nodes-base.code']);
for(const node of workflow.nodes) assert.equal(node.credentials,undefined);
const code=workflow.nodes[1].parameters.jsCode;
// Evaluate the checked-in code-node source in a blank Node VM; this isn't n8n runtime acceptance.
const result=JSON.parse(JSON.stringify(vm.runInNewContext('(function(){'+code+'})()',{}, {timeout:1000})));
assert.equal(result.length,8);
const byId=id=>result.find(r=>r.json.id===id).json;
assert.equal(byId('DEMO-OK').status,'HUMAN_REVIEW_CANDIDATE');
for(const [id,reason] of [['DEMO-MISSING','METRICS_MISSING_OR_UNVERIFIED'],['DEMO-LOW','TEST_THRESHOLD_NOT_MET'],
['DEMO-STOCK','SKU_OR_STOCK_HOLD'],['DEMO-APPROVAL','BRAND_DECISION_HOLD'],
['DEMO-RIGHTS','CONTENT_RIGHTS_HOLD'],['DEMO-DUPLICATE','DUPLICATE_REVIEW_ID']]){
 assert.equal(byId(id).status,'HOLD'); assert.ok(byId(id).reasons.includes(reason));
}
assert.equal(result.filter(r=>r.json.status==='HOLD').length,7);
for(const r of result){
 assert.equal(r.json.providerCostMinor,0);
 assert.equal(r.json.writeEnabled,false);assert.equal(r.json.shipEnabled,false);assert.equal(r.json.sendEnabled,false);
 assert.equal(r.json.scope,'SYNTHETIC_DEV_ONLY');
}
console.log('PASS: 8 synthetic rows, 1 human review candidate, 7 holds; no writes, send, dispatch or spend');
