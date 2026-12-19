// Diagnostic runner for instrumented compiler output; all application state stays in Goose.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
import {createGooseImports} from '../packages/browser/vendor/runtime.js';
import {createMemoryAccess} from '../packages/browser/vendor/memory.js';

const [directory, countText]=process.argv.slice(2), count=Number(countText);
const module=await WebAssembly.compile(fs.readFileSync(path.join(directory,'app.wasm')));
const names={0:'draft copy',1:'mutation helper',2:'draft validation (inclusive)',3:'commit roles',4:'commit key extraction',5:'unchanged-key check',6:'reconciliation (inclusive)',8:'duplicate-key hash (nested)',9:'old index / slot preparation',10:'key matching',11:'slot lifecycle',12:'LIS moves',13:'final key index',14:'flush (inclusive)'};
const median=xs=>{xs=[...xs].sort((a,b)=>a-b);return (xs[Math.floor((xs.length-1)/2)]+xs[Math.ceil((xs.length-1)/2)])/2;};
const cases=[];
for(const [name,setup,action,repeats,rows] of [['update1k-x16','run','update',16,1000],['swap1k','run','swaprows',1,1000],['update10k-x16','runlots','update',16,10000],['swap10k','runlots','swaprows',1,10000]]) {
  const state={memory:null,memory64:false,reserve:null}, mem=createMemoryAccess(state);
  let api, rootHtml='', metrics={}, hostCalls={}, random=123456789;
  const env={book_clock:()=>performance.now(),book_phase:(id,start)=>{const m=metrics[id]??={ms:0,calls:0};m.ms+=performance.now()-start;m.calls++;},
    host_random:()=>{random^=random<<13;random^=random>>>17;random^=random<<5;return (random>>>0)/4294967296;},
    host_collection_mount:(...args)=>{rootHtml=mem.readSliceUtf8(args).text;},host_schedule_flush:()=>{}};
  for(const imp of WebAssembly.Module.imports(module)) {
    if(imp.module==='env'&&!(imp.name in env)) {
      assert(imp.name.startsWith('host_collection_'),imp.name);
      env[imp.name]=()=>{hostCalls[imp.name]=(hostCalls[imp.name]??0)+1;};
    }
  }
  const instance=await WebAssembly.instantiate(module,{goose:createGooseImports(mem,{writeStdout:()=>{},writeStderr:bytes=>{throw Error(new TextDecoder().decode(bytes));}}),env});
  api=instance.exports;state.memory=api.memory;state.reserve=api['goose.reserve'];api._start();
  const events={};for(const tag of rootHtml.matchAll(/<button\b[^>]*>/g)) {
    const id=tag[0].match(/\bid="([^"]+)"/), actionId=tag[0].match(/\bdata-gx-click="(\d+)"/);
    if(id&&actionId)events[id[1]]=Number(actionId[1]);
  }
  const send=id=>{assert(id in events,id);api.event(events[id],-1,0n);api.flush();};
  const reset=()=>{send('clear');send(setup);assert.equal(Number(api.row_count()),rows);};
  for(let i=0;i<5;i++){reset();for(let j=0;j<repeats;j++)send(action);}
  const samples=[];
  for(let i=0;i<count;i++) {
    reset();metrics={};hostCalls={};const start=performance.now();
    for(let j=0;j<repeats;j++)send(action);
    const ms=performance.now()-start;
    assert.equal(metrics[14].calls,repeats);
    samples.push({ms,phases:structuredClone(metrics),hostCalls:{...hostCalls}});
    assert.equal(Number(api.row_count()),rows);assert.equal(api.diagnostic(),0);
  }
  const phases=Object.entries(names).filter(([id])=>samples.some(s=>s.phases[id])).map(([id,name])=>({name,medianMs:median(samples.map(s=>s.phases[id]?.ms??0)),calls:samples[0].phases[id]?.calls??0}));
  const report={name,repeats,rows,medianMs:median(samples.map(s=>s.ms)),phases,samples};cases.push(report);
  console.log(JSON.stringify({name,medianMs:report.medianMs,phases}));
}
fs.writeFileSync(path.join(directory,'profile.json'),JSON.stringify({diagnostic:true,clock:'Node performance.now; instrumented phases include nested children',dom:'no-op; no browser rendering or paint',cases},null,2)+'\n');
