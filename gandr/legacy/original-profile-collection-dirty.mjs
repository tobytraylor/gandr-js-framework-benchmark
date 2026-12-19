// Supplemental paired diagnostics. Mutations and application state remain Goose.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
import {createGooseImports} from '../packages/browser/vendor/runtime.js';
import {createMemoryAccess} from '../packages/browser/vendor/memory.js';
const directory=process.argv[2],count=100,repeats=16;
const median=values=>{const v=[...values].sort((a,b)=>a-b);return (v[49]+v[50])/2;};
async function load(role){
 const module=await WebAssembly.compile(fs.readFileSync(path.join(directory,role,'app.wasm')));
 const state={memory:null,memory64:false,reserve:null},mem=createMemoryAccess(state);
 let html='',random=1,writes=0;
 const env={host_random:()=>{random^=random<<13;random^=random>>>17;random^=random<<5;return (random>>>0)/4294967296;},
  host_collection_mount:(...args)=>{html=mem.readSliceUtf8(args).text;},host_schedule_flush:()=>{}};
 for(const imp of WebAssembly.Module.imports(module))if(imp.module==='env'&&!(imp.name in env)){
  assert(imp.name.startsWith('host_collection_'),imp.name);
  env[imp.name]=()=>{if(imp.name==='host_collection_binding')writes++;};
 }
 const {exports:api}=await WebAssembly.instantiate(module,{goose:createGooseImports(mem,{writeStdout:()=>{},writeStderr:b=>{throw Error(new TextDecoder().decode(b));}}),env});
 state.memory=api.memory;state.reserve=api['goose.reserve'];api._start();
 const events={};for(const tag of html.matchAll(/<button\b[^>]*>/g)){
  const id=tag[0].match(/\bid="([^"]+)"/),action=tag[0].match(/\bdata-gx-click="(\d+)"/);
  if(id&&action)events[id[1]]=Number(action[1]);
 }
 const send=id=>{assert(id in events);api.event(events[id],-1,0n);api.flush();};
 return {reset(mode,rows){send('clear');api.dirty_probe_config(mode);random=123456789;send(rows===1000?'run':'runlots');writes=0;},
  run(){const start=performance.now();for(let i=0;i<repeats;i++)send('update');const ms=performance.now()-start;
   assert.equal(api.diagnostic(),0);return {ms,writes,checksum:api.dirty_probe_checksum().toString()};}};
}
const instances={before:await load('before'),after:await load('after')},cases=[];
for(const rows of [1000,10000])for(const [mode,name]of [[0,'sparse-repeated'],[1,'changing-subset'],[2,'dense'],[3,'net-zero'],[4,'single-row'],[5,'same-length-text']]){
 for(let warm=0;warm<10;warm++)for(const role of ['before','after']){instances[role].reset(mode,rows);instances[role].run();}
 const samples=[];
 for(let i=0;i<count;i++){
  const sample={order:i%2?['after','before']:['before','after']};
  for(const role of sample.order){instances[role].reset(mode,rows);sample[role]=instances[role].run();}
  assert.equal(sample.before.checksum,sample.after.checksum);assert.equal(sample.before.writes,sample.after.writes);
  samples.push(sample);
 }
 const beforeMs=median(samples.map(s=>s.before.ms)),afterMs=median(samples.map(s=>s.after.ms));
 const result={name,rows,repeats,samples:count,beforeMs,afterMs,lessTimePercent:(1-afterMs/beforeMs)*100,
  hostWrites:samples[0].after.writes,rawSamples:samples};cases.push(result);
 console.log(JSON.stringify({...result,rawSamples:undefined}));
}
fs.writeFileSync(path.join(directory,'profile.json'),JSON.stringify({diagnostic:true,dom:'No-op; excludes decoding, DOM and paint.',count,cases},null,2)+'\n');
