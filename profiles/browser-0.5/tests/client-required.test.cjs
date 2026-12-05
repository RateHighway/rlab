'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {createSettings}=require('../sdk/rlab-page-settings.js');
const declaration={version:'1.0.0',required:true,fields:[{key:'showTotals',label:'Show totals',type:'boolean',initial:true}]};
const digest='sha256:'+'a'.repeat(64);
let next=0;
function fixture(send) {
  const calls=[];
  const controller=createSettings({declaration,declarationSha256:digest,send:send||((type,payload)=>{
    const id='00000000-0000-4000-8000-'+String(++next).padStart(12,'0');
    calls.push({type,payload,id});return id;
  }),timers:{set:()=>1,clear:()=>{}}});
  controller.start();
  return {controller,calls};
}
const hydrate=(c,revision,selected=true)=>c.receive('rlab.host.settings.hydrate',{declarationSha256:digest,revision,values:{showTotals:true},personalKeys:selected?['showTotals']:[]});
test('required saving with an unavailable live transport stays at Retry',()=>{
  const {controller:c}=fixture(()=>null);
  assert.equal(c.state(),'failed');
  assert.equal(c.set('showTotals',false),false);
  assert.equal(c.status().retry,true);
});
test('a required page treats an unavailable host as a failed read',()=>{
  const {controller:c}=fixture();
  c.receive('rlab.host.settings.unavailable',{code:'settings.unavailable',message:'Unavailable',nextStep:'Try again.'});
  assert.equal(c.state(),'failed');
  assert.equal(c.set('showTotals',false),false);
});
test('reset-all detects an intervening saved revision even when the visible personal value matches again',()=>{
  const {controller:c,calls}=fixture();
  hydrate(c,1);
  c.useDefaults();
  const reset=calls.at(-1);
  c.receive('rlab.host.settings.refused',{code:'settings.stale-revision',requestId:reset.id,revision:3,message:'Newer revision',nextStep:'Read again.'});
  hydrate(c,3);
  assert.equal(c.status().state,'conflict');
  assert.equal(calls.filter(x=>x.type.endsWith('.reset')).length,1);
});
test('loss of current page access during save clears the saved view and disables editing',()=>{
  const {controller:c,calls}=fixture();
  c.receive('rlab.host.settings.hydrate',{declarationSha256:digest,revision:1,values:{showTotals:false},personalKeys:['showTotals']});
  c.set('showTotals',true);
  c.receive('rlab.host.settings.refused',{code:'settings.not-permitted',requestId:calls.at(-1).id,message:'Page unavailable',nextStep:'Open an authorized page.'});
  assert.equal(c.state(),'failed');
  assert.equal(c.set('showTotals',false),false);
  assert.deepEqual(c.view().personalKeys,[]);
});
