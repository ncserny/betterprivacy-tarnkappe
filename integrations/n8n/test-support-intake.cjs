const assert = require('node:assert/strict');
const vm = require('node:vm');
const workflow = require('./templates/support-intake.json');
const nodes = Object.fromEntries(workflow.nodes.map(node => [node.name,node]));
const id='476f97f8-8566-4b6f-9f62-3a4da4200e11';
const text='I was billed twice. Contact demo@example.org.';
const intake = {ticket_id:id, text};
const clean = {text:'I was billed twice. Contact [EMAIL].', count:1};
function execute(name,input,original=intake) {
  const $ = node => {assert.equal(node,'Validate and minimize intake');return {first:()=>({json:original})}};
  return JSON.parse(JSON.stringify(vm.runInNewContext(`(function(){${nodes[name].parameters.jsCode}})()`,{$json:input,$}))).json;
}
function expr(value,input) {
  assert(value.startsWith('={{') && value.endsWith('}}'));
  return JSON.parse(JSON.stringify(vm.runInNewContext(`(${value.slice(3,-2)})`,{$json:input})));
}
function decision(queue,certainty,finish_reason='stop') {
  return {choices:[{finish_reason,message:{content:JSON.stringify({queue,certainty})}}]};
}
function checkDecision(actual,queue,reason,identifier=id){assert.deepEqual(actual,{ticket_id:identifier,queue,reason,requires_human_review:queue==='review'})}
const valid=execute('Validate and minimize intake',{body:{...intake,source:'private@example.org'},headers:{Authorization:'secret'}});
assert.deepEqual(valid,{...intake,valid:true});
assert.deepEqual(execute('Validate and minimize intake',{ticket_id:'bad@example.org',text}),{ticket_id:null,valid:false});
for(const bad of ['',null,' '.repeat(2),'x'.repeat(8001),{raw:'bad'}])assert.equal(execute('Validate and minimize intake',{ticket_id:id,text:bad}).valid,false);
assert.deepEqual(expr(nodes['Redact only ticket body'].parameters.jsonBody,valid),{text});
const masked=execute('Validate masked body',clean,valid);
assert.deepEqual(masked,{ticket_id:id,valid:true,masked_text:clean.text});
for(const bad of [{text,count:1},{text:clean.text,count:0},{text:clean.text,count:true},{text:clean.text,count:-1},{text:clean.text,count:'1'},{text:'',count:1},{text:clean.text,count:1.5},{text:'prefix '+text,count:1},{error:'demo@example.org'}]) assert.deepEqual(execute('Validate masked body',bad,valid),{ticket_id:id,valid:false});
const model=expr(nodes['Classify masked ticket'].parameters.jsonBody,masked);
assert.equal(model.messages[1].content,clean.text);
assert(!JSON.stringify(model).includes(id));assert(!JSON.stringify(model).includes('demo@example.org'));
for(const queue of ['billing','access','technical'])checkDecision(execute('Return safe queue decision',decision(queue,'clear')),queue,'category_suggested');
for(const [queue,certainty] of [['billing','uncertain'],['other','clear']])checkDecision(execute('Return safe queue decision',decision(queue,certainty)),'review','classification_uncertain');
for(const output of [{},{choices:[{finish_reason:'stop',message:{content:'not JSON'}}]},decision('demo@example.org','clear'),decision('billing','very sure'),decision('billing','clear','length'),{choices:[{finish_reason:'stop',message:{content:'{"queue":"billing","certainty":"clear","text":"raw"}'}}]}])checkDecision(execute('Return safe queue decision',output),'review','classification_invalid');
checkDecision(execute('Invalid intake - review',{ticket_id:null}),'review','invalid_input',null);
checkDecision(execute('Masking failure - review',{error:text}),'review','redaction_unverified');
checkDecision(execute('Model failure - review',{error:text}),'review','classification_unavailable');
for(const name of ['Redact only ticket body','Classify masked ticket'])assert.equal(nodes[name].onError,'continueErrorOutput');
assert.equal(nodes['Authenticated support intake'].parameters.authentication,'headerAuth');
assert.equal(workflow.active,false);assert.equal(workflow.settings.saveManualExecutions,false);assert.equal(workflow.settings.saveDataErrorExecution,'none');assert.equal(workflow.settings.saveDataSuccessExecution,'none');
assert.equal(workflow.connections['Valid ticket?'].main[1][0].node,'Invalid intake - review');
assert.equal(workflow.connections['Valid masking result?'].main[1][0].node,'Masking failure - review');
assert.equal(workflow.connections['Redact only ticket body'].main[1][0].node,'Masking failure - review');
assert.equal(workflow.connections['Classify masked ticket'].main[1][0].node,'Model failure - review');
for(const n of workflow.nodes)assert(!n.credentials,'No credentials in public template');
console.log('Support intake contract checks passed (input minimization, redaction gate, constrained decisions, all failure branches).');
