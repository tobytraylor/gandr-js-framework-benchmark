// Diagnostic event/commit profiling. These are not upstream benchmark scores.
import {chromium} from '../node_modules/playwright/index.mjs';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';

const root=fileURLToPath(new URL('../',import.meta.url));
const args=process.argv.slice(2);
function option(name,fallback){const i=args.indexOf(name);return i<0?fallback:args[i+1];}
const label=option('--label','diagnostic');
if(!/^[a-z0-9-]+$/.test(label))throw Error('Invalid profile label');
const count=Number(option('--count','3'));
if(!Number.isInteger(count)||count<2||count>100)throw Error('Count must be between 2 and 100');
const cases=option('--cases','create1k,create10k,update10th,clear1k').split(',');
if(!cases.length||cases.some(n=>!['create1k','create10k','update10th','clear1k','select1k','swap1k'].includes(n)))throw Error('Unknown profile case');
const entry=path.resolve(root,option('--entry','.tools/js-framework-benchmark/frameworks/keyed/gandr'));
const ports=JSON.parse(fs.readFileSync(path.join(root,'config/ports.json'))).benchmarks;
const prefix=`http://127.0.0.1:${ports.server}/frameworks/keyed/gandr/`;
const output=path.join(root,'results/collection-profiles',`${new Date().toISOString().replace(/[-:.]/g,'')}-${label}`);
fs.mkdirSync(output,{recursive:true});
const cache=path.join(os.homedir(),'.cache/ms-playwright');
const revision=fs.readdirSync(cache).filter(n=>n.startsWith('chromium-')).sort((a,b)=>b.localeCompare(a,undefined,{numeric:true}))[0];
const executablePath=path.join(cache,revision,'chrome-linux64/chrome');
const browser=await chromium.launch({headless:true,executablePath});
const report={label,entry,count,diagnostic:true,notes:'Unthrottled event plus microtask commit; instrumented host times and sampled CPU. CPU profiles include setup/reset work; per-action timings exclude it. Not official benchmark scores or paint timings.',browser:browser.version(),sources:{},cases:[]};
for(const file of ['app.wasm','collection-bridge.js'])report.sources[file]=crypto.createHash('sha256').update(fs.readFileSync(path.join(entry,file))).digest('hex');
try{
 for(const [name,setup,action] of [['create1k',null,'run'],['create10k',null,'runlots'],['update10th','run','update'],['clear1k','run','clear'],['select1k','run','select'],['swap1k','run','swaprows']]){
  if(!cases.includes(name))continue;
  const page=await browser.newPage({viewport:{width:1280,height:800}});
  await page.route(prefix+'**',route=>{
   const relative=new URL(route.request().url()).pathname.split('/gandr/')[1];
   const file=path.resolve(entry,relative);
   if(!file.startsWith(entry+path.sep))throw Error('Invalid entry path');
   route.fulfill({path:file,contentType:file.endsWith('.wasm')?'application/wasm':file.endsWith('.js')?'text/javascript':'text/html'});
  });
  await page.addInitScript(()=>{
   const instantiate=WebAssembly.instantiateStreaming;
   WebAssembly.instantiateStreaming=async function(source,imports){
    for(const name of Object.keys(imports.env)){
     if(!name.startsWith('host_collection_'))continue;
     const original=imports.env[name];
     imports.env[name]=function(...args){
      const start=performance.now();
      try{return original(...args);}finally{
       const metric=(globalThis.__hostMetrics??={})[name]??={count:0,ms:0};
       metric.count++;metric.ms+=performance.now()-start;
      }
     };
    }
    return instantiate.call(this,source,imports);
   };
  });
  await page.goto(prefix+'index.html');await page.waitForFunction(()=>globalThis.gooseCollection);
  const perform=async(id,reset=true)=>page.evaluate(async({id,reset})=>{
   if(reset)globalThis.__hostMetrics={};
   const target=id==='select'?document.querySelector('tbody > tr:nth-of-type(2) > td:nth-of-type(2) > a'):document.getElementById(id);
   const owner=target.closest('[data-gx-slot]');
   const event=Number(target.dataset.gxClick),start=performance.now();
   gooseCollection.exports.event(event,owner?Number(owner.dataset.gxSlot):-1,owner?BigInt(owner.dataset.gxGeneration):0n);await Promise.resolve();
   return {ms:performance.now()-start,host:globalThis.__hostMetrics,rows:Number(gooseCollection.exports.row_count())};
  },{id,reset});
  // Warm the same code before the samples; setup/reset is outside the timed action.
  if(setup)await perform(setup);await perform(action);
  const cdp=await page.context().newCDPSession(page);
  await cdp.send('Profiler.enable');await cdp.send('Profiler.setSamplingInterval',{interval:1000});
  const samples=[];
  await cdp.send('Profiler.start');
  for(let i=0;i<count;i++){
   await perform('clear');if(setup)await perform(setup);
   samples.push(await perform(action));
  }
  const {profile}=await cdp.send('Profiler.stop');
  fs.writeFileSync(path.join(output,name+'.cpuprofile'),JSON.stringify(profile));
  const nodes=new Map(profile.nodes.map(n=>[n.id,n.callFrame]));const self=new Map();
  for(let i=0;i<(profile.samples??[]).length;i++){
   const frame=nodes.get(profile.samples[i]);
   const key=`${frame.functionName||'(anonymous)'} ${frame.url}:${frame.lineNumber}`;
   self.set(key,(self.get(key)??0)+(profile.timeDeltas[i]??0)/1000);
  }
  const result={name,samples,topSelfMs:[...self].sort((a,b)=>b[1]-a[1]).slice(0,25)};
  report.cases.push(result);console.log(JSON.stringify({name,samples}));await page.close();
 }
}finally{await browser.close();}
fs.writeFileSync(path.join(output,'profile.json'),JSON.stringify(report,null,2)+'\n');
console.log(output);
