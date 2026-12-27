// Standalone smoke test. Requires a local Chromium browser, Node and Python. No npm.
import {spawn,execFileSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,rmSync,readFileSync} from 'node:fs';
import {once} from 'node:events';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import assert from 'node:assert/strict';
const profile=mkdtempSync(join(tmpdir(),'biofig-'));
const server=spawn('python3',['-Bu','-c',`from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
with ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory='docs')) as s:
 print(s.server_port)
 s.serve_forever()`]);
const chrome=spawn(process.env.CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
 ['--headless','--disable-gpu','--disable-background-networking','--disable-component-update','--disable-sync','--no-first-run',
  '--no-default-browser-check','--remote-debugging-pipe','--user-data-dir='+profile,'about:blank'],
 {stdio:['ignore','ignore','ignore','pipe','pipe']});
const sleep=t=>new Promise(r=>setTimeout(r,t));
let seq=0,buffer=Buffer.alloc(0),sessionId;
const verified=new Map(),responses=new Map();
const waiting=new Map(),errors=[];
function send(method,params={},sid=sessionId){
 return new Promise((resolve,reject)=>{
   const id=++seq;
   const timer=setTimeout(()=>reject(Error('Timeout '+method)),30000);
   waiting.set(id,m=>{clearTimeout(timer);m.error?reject(Error(m.error.message)):resolve(m.result)});
   chrome.stdio[3].write(JSON.stringify({method,params,id,sessionId:sid})+'\0');
 });
}
chrome.stdio[4].on('data',chunk=>{
 buffer=Buffer.concat([buffer,chunk]);
 while(buffer.includes(0)){
   const i=buffer.indexOf(0),m=JSON.parse(buffer.subarray(0,i).toString());buffer=buffer.subarray(i+1);
   if(m.method==='Network.responseReceived'){
     const {url,status,headers}=m.params.response;
     responses.set(url,status);
     if(url.startsWith('https://images.phylopic.org/')&&Object.entries(headers).some(([k,v])=>k.toLowerCase()==='access-control-allow-origin'&&v==='*'))verified.set(url,status);
   }
   if(m.id){waiting.get(m.id)?.(m);waiting.delete(m.id)}
   if(m.method==='Runtime.exceptionThrown'||m.method==='Runtime.consoleAPICalled'&&m.params.type==='error')errors.push(m.params);
   if(m.method==='Log.entryAdded'&&m.params.entry.level==='error')errors.push(m.params.entry);
 }
});
async function js(expression){
 const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});
 if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);
 return r.result.value;
}
async function until(expr,ms=35000){
 const end=Date.now()+ms;
 while(Date.now()<end){if(await js(expr))return;await sleep(160)}
 throw Error('Not ready: '+expr+' '+await js('document.body.innerText.slice(0,600)'));
}
const loc=sel=>js(`(()=>{const r=document.querySelector('${sel}').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()`);
async function mouse(type,pos,clickCount=1,modifiers=0){
 await send('Input.dispatchMouseEvent',{type,...pos,button:'left',buttons:type==='mouseReleased'?0:1,clickCount,modifiers});
}
async function drag(start,dx=0,dy=0,count=1,mods=0){
 const a=typeof start==='string'?await loc(start):start,b={x:a.x+dx,y:a.y+dy};
 await mouse('mousePressed',a,count,mods);
 if(dx||dy)await mouse('mouseMoved',b,count,mods);
 await mouse('mouseReleased',b,count,mods);
}
const shot=async file=>writeFileSync(file,Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
const click=sel=>js(`document.querySelector('${sel}').click()`);
try{
 const port=Number(String((await once(server.stdout,'data'))[0]));
 const {targetId}=await send('Target.createTarget',{url:'about:blank'});
 sessionId=(await send('Target.attachToTarget',{targetId,flatten:true})).sessionId;
 for(const m of ['Page.enable','Runtime.enable','Log.enable','Network.enable'])await send(m);
 await send('Emulation.setDeviceMetricsOverride',{width:1512,height:910,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/'});
 await until('document.querySelectorAll(".tile").length>0');
 await js('(async()=>{window.C=await import("./canvas.js");window.E=await import("./export.js")})()');
 const stats=await js('fetch("bioicons-index.json").then(r=>r.json()).then(x=>[x.icons.length,new Set(x.icons.map(i=>i.id)).size])');
 assert.deepEqual(stats,[2804,2804]);
 console.log('Catalog',stats);
 await click('#example');
 await until('C.scene.items.length>5');
 await until('Array.from(document.querySelectorAll(".tile")).slice(0,15).every(b=>b.querySelector("img")?.naturalWidth>0)');
 await sleep(500);
 await js('C.select([C.scene.items.find(n=>n.asset?.name==="b-lymphocyte").id])');

 const counts=await js(`(()=>{
   const s=document.getElementById('search'),get=()=>document.getElementById('total').textContent;
   const results=['cell','抗体','mouse',''].map(q=>{s.value=q;s.dispatchEvent(new Event('input'));return get()});
   document.querySelector('[data-filter=cc0]').click();results.push(get());
   document.querySelector('[data-filter=by]').click();results.push(get());
   document.querySelector('[data-filter=all]').click();return results;
 })()`);
 console.log('Search + filters',counts);
 assert(counts.slice(0,3).every(n=>parseInt(n)>0));assert.deepEqual(counts.slice(3),['2,804','465','2,258']);
 await drag('.tile[data-id="625"]');
 await until('C.selection()[0]?.asset?.name==="macrophage"');
 const id=await js('C.selection()[0].id');
 const sel=()=>js('(({x,y,r,w,h})=>({x,y,r,w,h}))(C.selection()[0])');
 const before=await sel();
 await drag('#'+id,47,-33);
 const moved=await sel();assert(moved.x>before.x+30&&moved.y<before.y);
 assert.equal(await js('document.querySelectorAll("[data-h]").length'),9);
 await drag('[data-h="se"]',20,18);
 const resized=await sel();
 assert(resized.w>before.w);assert(Math.abs(resized.w/resized.h-before.w/before.h)<1e-6);
 await drag('[data-h="rotate"]',70,33,1,8);
 const rotated=await sel();assert(rotated.r>0&&rotated.r%15===0);
 console.log('Move, resize, rotate',before,moved,resized,rotated);
 await click('#undo');assert.equal(await js('C.scene.items.at(-1).r'),0);
 await click('#redo');assert.equal(await js('C.scene.items.at(-1).r'),rotated.r);
 await click('[data-tool="inhibit"]');
 const mid=await loc('#art');
 await drag({x:mid.x-120,y:mid.y+122},160,9);
 assert.equal(await js('C.selection()[0].head'),'tbar');
 await drag('[data-h="bend"]',0,-40);
 assert(Math.abs(await js('C.selection()[0].bend'))>30);
 const x1=await js('C.selection()[0].x1');
 await drag('[data-h="start"]',-21,-15);assert(await js('C.selection()[0].x1')<x1);
 const x2=await js('C.selection()[0].x2');
 await drag('[data-h="end"]',20,8);assert(await js('C.selection()[0].x2')>x2);
 const title=await js('C.scene.items[0].id');
 await drag('#'+title);await drag('#'+title,0,0,2);
 assert.equal(await js('document.activeElement.id'),'inline');
 await send('Input.insertText',{text:'Cell signaling · 免疫'});
 await js('document.activeElement.blur()');
 assert.equal(await js('C.scene.items[0].text'),'Cell signaling · 免疫');
 console.log('T-bar, 3 handles, double click text, undo/redo OK');
 await js('C.command("duplicate");C.select([C.scene.items.find(n=>n.asset).id]);C.command("duplicate")');
 const savedFile=await js(`(async()=>{
   const xml=E.serialize(C.scene);
   const dt=new DataTransfer();
   dt.items.add(new File([${JSON.stringify(readFileSync('examples/curve_diff_ic50.svg','utf8'))}],'plot.svg',{type:'image/svg+xml'}));
   const canvas=document.createElement('canvas');canvas.width=40;canvas.height=20;
   const png=await new Promise(ok=>canvas.toBlob(ok));
   dt.items.add(new File([png],'image.png',{type:'image/png'}));
   await document.getElementById('stage').ondrop({dataTransfer:dt,clientX:700,clientY:420,preventDefault(){}});
   const upload=E.serialize(C.scene);
   const hasPlot=upload.includes('IC50 comparison')&&upload.includes('data:image/png;base64,');
   C.history();C.history();
   const filtered=E.cleanSVG('<svg xmlns="http://www.w3.org/2000/svg"><script>bad()</script><rect onload="bad()" fill="url(https://invalid.test/x)" width="3" height="3"/></svg>').svg;
   return [hasPlot,xml===E.serialize(C.scene),!filtered.includes('bad()')&&!filtered.includes('invalid.test')];
 })()`);
 assert.deepEqual(savedFile,[true,true,true]);
 console.log('Local chart + PNG drop, SVG sanitization OK');
 const result=await js(`(()=>{
   const xml=E.serialize(C.scene),doc=new DOMParser().parseFromString(xml,'image/svg+xml');
   const ids=Array.from(doc.querySelectorAll('[id]'),n=>n.id);
   const refs=Array.from(xml.matchAll(/url\\(#([^)]+)\\)/g),m=>m[1]);
   return [!doc.querySelector('parsererror'),ids.length===new Set(ids).size,refs.every(id=>ids.includes(id)),
     !doc.querySelector('[data-hit],script,image'),!!doc.querySelector('text'),refs.length,xml.length];
 })()`);
 console.log('SVG parse, unique IDs, resolved references, offline vectors, text, refs, bytes',result);
 assert(result.slice(0,5).every(Boolean));assert(result[5]>0);
 const png=await js(`(async()=>{
   const out=[];
   for(const dpi of [300,600]){
     const blob=await E.raster(C.scene,dpi);
     const b=new DataView(await blob.arrayBuffer());
     out.push([b.getUint32(16),b.getUint32(20),b.getUint32(41)]);
   }
   return out;
 })()`);
 console.log('PNG width, height, pixels/m',png);assert.deepEqual(png,[[4000,2250,11811],[8000,4500,23622]]);
 await js(`(async()=>{
   window.saved=JSON.stringify({schema:'biofig/1',...C.scene});
   const file=new File([saved],'roundtrip.biofig.json');
   C.scene.items=[];C.refresh();
   await document.getElementById('project').onchange({target:{files:[file]}});
 })()`);
 const [loaded,original]=await js('[C.scene.items,JSON.parse(saved).items]');
 assert.equal(loaded.length,original.length);
 for(const [i,item] of loaded.entries())assert.deepEqual(item,original[i], 'Roundtrip item '+i);
 console.log('Project roundtrip OK');
 // Real pointer events on two assets, then a marquee over the entire artboard.
 const first=await js('C.scene.items.find(n=>n.asset).id');
 await drag('#'+first);
 await drag('#'+id,0,0,1,8);
 assert.equal(await js('C.selection().length'),2);
 const allItems=await js('C.scene.items.length');
 const box=await js('document.querySelector("#paper").getBoundingClientRect().toJSON()');
 await drag({x:box.x+2,y:box.y+2},box.width-4,box.height-4);
 assert.equal(await js('C.selection().length'),allItems);
 await drag('#'+id);
 assert.deepEqual(await js('C.view.sel'),[id]);
 const depth=await js('C.scene.items.findIndex(n=>C.view.sel.includes(n.id))');
 for(let i=depth+1;i<allItems;i++)await key(']');
 assert.equal(await js('C.scene.items.at(-1).id'),id);
 await click('[data-tab="layers"]');
 await click('.layer.active [title="Backward"]');
 assert.equal(await js('C.scene.items.at(-2).id'),id);
 await click('.layer.active [title="Lock"]');
 assert(await js('C.scene.items.at(-2).locked'));
 await click('.layer:nth-child(2) [title="Lock"]');
 await click('.layer:nth-child(2) [title="Visibility"]');
 assert.equal(await js('document.getElementById("'+id+'")'),null);
 await click('.layer:nth-child(2) [title="Visibility"]');
 await drag('#'+id);
 async function key(key,modifiers=0){
   for(const type of ['keyDown','keyUp'])await send('Input.dispatchKeyEvent',{type,key,modifiers});
 }
 await key('c',2);await key('v',2);
 assert.equal(await js('C.scene.items.length'),allItems+1);
 const oldX=await js('C.selection()[0].x');
 await key('ArrowRight');assert.equal(await js('C.selection()[0].x'),oldX+1);
 await key('Delete');assert.equal(await js('C.scene.items.length'),allItems);
 await click('[data-tab="shapes"]');
 await click('[data-shape="double"]');
 assert(await js('C.selection()[0].tail==="arrow"'));
 await click('[data-tab="icons"]');
 await click('#plus');assert(await js('C.view.z>.7'));
 await click('#fit');
 console.log('Shift multi-select, marquee, layer order, lock, visibility, copy/paste, nudge, delete, shape, zoom OK');


 // Verify response headers on the browser's actual cross-origin requests.
 await js("document.querySelector('#source').value='PhyloPic';document.querySelector('#source').onchange()");
 const extra=JSON.parse(readFileSync('docs/phylopic-index.json'));
 await until('document.querySelectorAll(".tile img").length>=9');
 await js("document.getElementById('tiles').scrollTop=500");
 await until('Array.from(document.querySelectorAll(".tile")).every(b=>b.querySelector("img")?.naturalWidth>0)');
 assert.equal(await js('document.querySelectorAll(".tile").length'),extra.icons.length);
 for(const item of extra.icons)assert.equal(verified.get(item.url),200,item.url);
 await click('.tile');
 await until('C.selection()[0]?.asset?.source==="PhyloPic"');
 assert.equal(await js('E.sources(C.selection())[0].license'),'CC0');
 console.log('PhyloPic SVGs HTTP 200 + wildcard CORS + decoded',verified.size);
 await js("document.querySelector('#source').value='Bioicons';document.querySelector('#source').onchange()");
 await click('[data-tab="shapes"]');
 await js('C.scene.items=[];C.select([]);C.record()');
 const at=(x,y)=>({x:box.x+x*box.width/1280,y:box.y+y*box.height/720});
 const types=['bilayer_brush','dna_brush','vessel_brush','rna_brush'];
 for(const [i,type] of types.entries()){
   if(!i){await click('#brushMenu');await click('#menu button')}
   else await click('[data-tool="'+type+'"]');
   await drag(at(50,95+i*161),365,0);
   assert.equal(await js('C.selection()[0].type'),type);
   const elements=()=>js('document.querySelector("#objects [data-brush='+type+']").childElementCount');
   const count=await elements();assert(count>3);
   await drag('[data-h="end"]',119,0);
   assert(await elements()>count);
   await drag('[data-h="bend"]',0,43);
   assert(await js('C.selection()[0].bend>40'));
   await drag('[data-h="start"]',13,0);
   await js(`for(const [k,v] of [['stroke','#346398'],['thickness',36],['period',${i?65:12}]]){
     const el=document.querySelector('[data-prop='+k+']');el.value=v;el.oninput();el.onchange();
   }`);
   assert.equal(await js('C.selection()[0].thickness'),36);
 }
 console.log('All four brushes, arc-length tiling, handles and inspector OK');
 await click('[data-tab="icons"]');
 async function drop(id,x,y){
   await js(`(async()=>{const dt=new DataTransfer();dt.setData('application/x-bioicon','${id}');
     await document.querySelector('#stage').ondrop({dataTransfer:dt,clientX:${at(x,y).x},clientY:${at(x,y).y},preventDefault(){}})})()`);
   assert(await js('!!C.selection()[0]?.svg'),await js("document.querySelector('#toast').textContent"));
 }
 await drop(625,850,150);
 const colors=()=>js(`(()=>{const root=document.getElementById(C.selection()[0].id);
   const ctx=document.createElement('canvas').getContext('2d');
   return [...root.querySelectorAll('[fill],[stroke],[stop-color]')].flatMap(el=>['fill','stroke','stop-color'].map(k=>el.getAttribute(k))).filter(v=>v&&CSS.supports('color',v))
     .map(v=>{ctx.fillStyle=v;return ctx.fillStyle}).filter(v=>/^#[a-f0-9]{6}$/i.test(v))})()`);
 const orig=await colors();
 const brightness=c=>{const a=c.slice(1).match(/../g).map(h=>parseInt(h,16));return Math.max(...a)+Math.min(...a)};
 for(const swatch of ['Teal','Coral']){
   await click('[data-swatch="'+swatch+'"]');
   const shades=await colors();
   assert.equal(shades.length,orig.length);assert(new Set(shades).size>4);assert.notDeepEqual(shades,orig);
   assert(shades.every((s,i)=>Math.abs(brightness(s)-brightness(orig[i]))<=1));
   await click('[data-swatch="Original"]');assert.deepEqual(await colors(),orig);
 }
 await click('[data-swatch="Teal"]');
 await drop(674,1030,400);await click('[data-swatch="Coral"]');
 await drop(545,1190,595);
 console.log('Real Bioicons hues + lightness + original restore OK',new Set(orig).size);
 await js('C.select(C.scene.items.slice(-3).map(n=>n.id))');
 for(const axis of ['X','Y']){
   await click('[data-command="distribute'+axis+'"]');
   const gaps=await js(`(()=>{const [a,b,c]=C.selection(),k='${axis.toLowerCase()}',dim=k==='x'?'w':'h';return [b[k]-a[k]-(b[dim]+a[dim])/2,c[k]-b[k]-(b[dim]+c[dim])/2]})()`);
   assert(Math.abs(gaps[1]-gaps[0])<.01);
 }
 await key('g',2);
 assert.equal(await js('C.selection()[0].children.length'),3);
 await click('[data-tab="layers"]');await click('[title="Expand group"]');
 assert.equal(await js('document.querySelectorAll(".layer.child").length'),3);
 const start=await sel();
 await drag('#'+await js('C.selection()[0].id'),-47,-20);
 assert((await sel()).x<start.x-35);
 await drag('[data-h="se"]',-22,-20);
 assert(await js('C.selection()[0].scale<1'));
 await drag('[data-h="rotate"]',45,20,1,8);
 assert((await sel()).r>0);
 const geom=()=>js(`E.leaves(C.scene.items).filter(n=>n.asset).map(n=>{const m=document.getElementById(n.id).querySelector('svg').getScreenCTM();return [m.a,m.b,m.c,m.d,m.e,m.f]}).flat()`);
 const grouped=await geom();
 await key('g',10);
 assert.equal(await js('C.selection().length'),3);
 const released=await geom();assert(released.every((v,i)=>Math.abs(v-grouped[i])<.001),JSON.stringify([released,grouped]));
 await click('#undo');assert(await js('C.scene.items.at(-1).children.length===3'));
 await click('#redo');assert.equal(await js('C.scene.items.length'),7);
 await click('#undo');
 await js('C.select(C.scene.items.map(n=>n.id));C.command("group");C.command("duplicate")');
 assert.equal(await js('E.sources(C.scene.items).length'),6);
 assert(await js(`(()=>{const doc=new DOMParser().parseFromString(E.serialize(C.scene),'image/svg+xml');
 const ids=[...doc.querySelectorAll('[id]')].map(n=>n.id);
 return !doc.querySelector('parsererror,image,script,[data-hit]')&&ids.length===new Set(ids).size&&doc.querySelectorAll('[data-brush]').length===8&&JSON.parse(doc.querySelector('metadata').textContent).assets.filter(a=>a.modified).length===4})()`));
 await js('C.command("delete")');
 await js(`(async()=>{
   window.saved=JSON.stringify({schema:'biofig/1',...C.scene});
   window.vector=E.serialize(C.scene);
   C.scene.items=[];C.refresh();
   await document.getElementById('project').onchange({target:{files:[new File([saved],'test.biofig.json')]}});
 })()`);
 assert.deepEqual(await js('C.scene.items'),await js('JSON.parse(saved).items'));
 assert(await js('vector===E.serialize(C.scene)'));
 console.log('Distribution, group/ungroup transforms, nested duplication, layers, undo/redo, offline SVG + JSON OK');
 // Exercise a group containing unlike object types and every selection alignment.
 await js(`C.insert([C.shape('text',560,330),C.arrow(48,37,270,38,'tbar'),C.shape('rect',570,240)])`);
 for(const [cmd,k,dim,offset] of [['left','x','w',-.5],['center','x','w',0],['right','x','w',.5],['top','y','h',-.5],['middle','y','h',0],['bottom','y','h',.5]]){
   await js('C.select(C.scene.items.slice(-3).filter(n=>n.type!=="arrow").map(n=>n.id))');
   await click('[data-command="'+cmd+'"]');
   const edges=await js(`C.selection().map(n=>n['${k}']+n['${dim}']*${offset})`);
   assert(Math.abs(edges[0]-edges[1])<.001);
   await click('#undo');
 }
 await js('C.select(C.scene.items.map(n=>n.id));C.command("group")');
 assert(await js('E.serialize(C.scene).includes("tspan")&&C.selection()[0].children.length===4'));
 await click('#undo');await click('#undo');
 assert(await js('vector===E.serialize(C.scene)'));
 const pngStage=await js(`(async()=>{
   const out=[];
   for(const dpi of [300,600]){
     const blob=await E.raster(C.scene,dpi);
     if(dpi===300){
       const bitmap=await createImageBitmap(blob),ctx=document.createElement('canvas').getContext('2d');
       ctx.canvas.width=1280;ctx.canvas.height=720;ctx.drawImage(bitmap,0,0,1280,720);bitmap.close();
       const pixels=ctx.getImageData(0,0,1280,720).data;
       let teal=0,coral=0,blue=0;
       for(let i=0;i<pixels.length;i+=4){
         const r=pixels[i],g=pixels[i+1],b=pixels[i+2];
         if(g-r>22&&b-r>22&&Math.abs(b-g)<20)teal++;
         if(r-g>30&&r-b>30)coral++;
         if(b-g>25&&g-r>10)blue++;
       }
       if(Math.min(teal,coral,blue)<100)throw Error('Missing recolored artwork or brushes in PNG');
     }
     const b=new DataView(await blob.arrayBuffer());
     out.push([b.getUint32(16),b.getUint32(20),b.getUint32(41)]);
   }
   return out;
 })()`);
 console.log('PNG width, height, pixels/m',pngStage);assert.deepEqual(pngStage,[[4000,2250,11811],[8000,4500,23622]]);
 await click('[data-tab="icons"]');
 await js(`(async()=>{C.scene.items=[];C.view.sel=[];C.scene.title='Membrane-bound immunoglobulins';C.record();
 window.caption=(text,x,y,fs,fill,bold=true)=>{const n={...C.shape('text',x,y),text,fs,fill,bold};C.measureText(n);return n};
 const {brush}=await import('./brushes.js');
 C.insert([caption('Membrane-bound immunoglobulins',640,78,48,'#183755'),
   caption('Antigen recognition   ·   Membrane anchor   ·   Cytoplasmic tail',640,138,24,'#60798d',false),
   {...brush('bilayer_brush',58,505,1222,505,-70),thickness:66,period:17,stroke:'#4388ae'},
   caption('Illustrative models    /    Bioicons · Servier    /    CC BY 3.0 · adapted',640,656,20,'#6a8091',false)])})()`);
 for(const [i,icon] of [605,607,606].entries()){
   const x=245+i*395,y=i===1?435:467;
   await js(`C.insert([{...C.shape('rect',${x},${y}),w:14,h:118,stroke:'#315270',fill:'#5b7897'}])`);
   await drop(icon,x,y-133);
   await js(`{const n=C.selection()[0],s=178/n.h;n.w*=s;n.h*=s;C.record()}`);
   await click('[data-swatch="'+['Teal','Coral','Violet'][i]+'"]');
   await js(`C.insert([caption('${['IgD','IgG','IgE'][i]}',${x},577,32,'#193750')]);C.select(C.scene.items.slice(-3).map(n=>n.id));C.command('group')`);
 }
 await js(`C.select([C.scene.items.at(-2).id]);C.command('ungroup');C.select([C.selection()[1].id]);document.getElementById('inspector').scrollTop=0`);
 await until('Array.from(document.querySelectorAll(".tile")).slice(0,15).every(b=>b.querySelector("img")?.naturalWidth>0)');
 await until('document.getElementById("toast").hidden');await sleep(350);
 // Exercise each card as an editable project. Compare browser responses with
 // pinned catalog paths, including assets already cached on the featured shelf.
 const layouts=JSON.parse(readFileSync('docs/templates.json'));
 const bio=JSON.parse(readFileSync('docs/bioicons-index.json'));
 await click('[data-tab="templates"]');
 await until('document.querySelectorAll("[data-template][data-ready]").length===5');
 const useTemplate=async name=>{
   await click('[data-template="'+name+'"]');
   await until('C.scene.title==='+JSON.stringify(layouts[name].title));
 };
 const used=new Set();
 for(const [name,layout] of Object.entries(layouts)){
   const prior=await js('C.scene.title');
   await useTemplate(name);
   const ids=layout.items.filter(n=>n.icon_id).map(n=>n.icon_id);
   assert.deepEqual(await js('C.scene.items.filter(n=>n.svg).map(n=>n.icon_id)'),ids);
   for(const id of ids){
     const suffix='/static/icons/'+bio.icons[id-1].path;
     assert([...responses].some(([url,status])=>status===200&&url.includes(bio.commit)&&decodeURIComponent(url).endsWith(suffix)),suffix);
     used.add(id);
   }
   assert(await js(`C.scene.items.filter(n=>n.svg).every(n=>{
     const b=document.getElementById(n.id).querySelector('svg').getBBox();
     return b.width>0&&b.height>0;
   })`));
   assert(await js(`(()=>{const xml=E.serialize(C.scene),doc=new DOMParser().parseFromString(xml,'image/svg+xml');
     return !doc.querySelector('parsererror,image,script')&&!xml.includes('NaN')&&
     [...document.querySelectorAll('#objects>g')].every(n=>{
       const b=n.getBoundingClientRect(),p=document.querySelector('#art').getBoundingClientRect();
       return b.left>=p.left-1&&b.top>=p.top-1&&b.bottom<=p.bottom+1&&b.right<=p.right+1;
     })})()`),name);
   if(process.env.CANVAS_SHOTS)await shot(join(process.env.CANVAS_SHOTS,name+'.png'));
   await click('#undo');assert.equal(await js('C.scene.title'),prior);
   await click('#redo');assert.equal(await js('C.scene.title'),layout.title);
   console.log(name,ids.length,'native icons, bounds, SVG and undo OK');
 }
 console.log('Distinct HTTP 200 template icons',used.size);
 await useTemplate('membrane_signaling');
 await js(`C.select([C.scene.items.find(n=>n.icon_id===1424).id]);document.querySelector('#inspector').scrollTop=0;document.querySelector('#templates').scrollTop=0`);
 await until('document.getElementById("toast").hidden');await sleep(500);
 await shot(process.argv[2]||'preview.png');
 console.log('Screenshot saved');
 const draft='fig-audit.biofig/1.draft';
 await key('ArrowRight');
 const savedScene=await js('JSON.stringify({schema:"biofig/1",...C.scene})');
 await until('localStorage.getItem("'+draft+'")===JSON.stringify({schema:"biofig/1",...C.scene})');
 await send('Page.reload');
 await sleep(650);
 await until('document.querySelector("#restore")?.onclick&&!document.querySelector("#restore").hidden');
 await js('(async()=>{window.C=await import("./canvas.js");window.E=await import("./export.js")})()');
 assert.equal(await js('C.scene.items.length'),0);
 await click('#restore');await until('C.scene.items.length>0');
 assert.deepEqual(await js('C.scene.items'),JSON.parse(savedScene).items);
 await click('#blank');assert.equal(await js('C.scene.items.length'),0);
 await click('#restore');await until('C.scene.items.length>0');
 console.log('Draft save, reload, recovery and new blank OK');

 const path=join(profile,'handoff.biofig.json');
 function rpc(name,args){
   const request=JSON.stringify({jsonrpc:'2.0',method:'tools/call',id:1,params:{name,arguments:args}});
   const reply=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-B','-m','fig_audit.mcp_server'],
     {input:request+'\n',encoding:'utf8',env:{...process.env,PYTHONPATH:'src'}}));
   assert.equal(reply.result?.isError,false,JSON.stringify(reply));
   return JSON.parse(reply.result.content[0].text);
 }
 const created=rpc('canvas_create_project',{path,template:'adaptive_immune'});
 const assetId=created.items.find(n=>n.icon_id===555).id;
 rpc('canvas_edit_project',{path,ops:[
   {op:'move',id:assetId,dx:8},{op:'recolor',id:assetId,color:'#9846ba'},
   {op:'add_brush',brush:'dna_brush',x1:50,y1:630,x2:310,y2:630,bend:15},
   {op:'add_text',text:'MCP → Studio',x:1100,y:650,fs:24},
   {op:'add_icon',icon_id:2805,size:65,x:950,y:630}]});
 async function openFile(){
   const {root}=await send('DOM.getDocument');
   const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#project'});
   await send('DOM.setFileInputFiles',{nodeId,files:[path]});
 }
 await openFile();
 await until('C.scene.items.some(n=>n.text==="MCP → Studio")');
 assert(await js(`C.scene.items.filter(n=>n.svg).length===5&&C.scene.items.some(n=>n.tint==='#9846ba'&&n.x===183)&&C.scene.items.at(-1).asset.source==='PhyloPic'`));
 // Save through the actual browser export menu, feed the blob back to Python.
 const round=await js(`(async()=>{
   const orig=HTMLAnchorElement.prototype.click,make=URL.createObjectURL;
   let blob;
   try{
     HTMLAnchorElement.prototype.click=()=>{};
     URL.createObjectURL=b=>{blob=b.text();return make.call(URL,b)};
     document.querySelector('#export').click();document.querySelectorAll('#menu button')[3].click();
     return await blob;
   }finally{HTMLAnchorElement.prototype.click=orig;URL.createObjectURL=make}
 })()`);
 writeFileSync(path,round);
 const inspected=rpc('canvas_edit_project',{path});
 assert.equal(inspected.attribution.length,5);
 rpc('canvas_edit_project',{path,ops:[{op:'set_title',text:'Human + agent'}]});
 await openFile();await until('C.scene.title==="Human + agent"');
 console.log('MCP creation, edit, browser import, save, MCP inspect and re-open OK');
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 await sleep(200);await click('#mobileLibrary');
 assert(await js('document.body.scrollWidth<=390&&document.getElementById("left").clientWidth>200'));
 await click('#mobileInspector');
 assert(await js('document.getElementById("right").clientWidth>200'));
 assert(await js("document.querySelector('#stage').getBoundingClientRect().bottom<=document.querySelector('#right').getBoundingClientRect().top+1"));
 await click('#mobileFit');await sleep(300);
 await send('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:2});
 const touch=await loc('#'+assetId);
 for(const [type,dx] of [['touchStart',0],['touchMove',18],['touchMove',35],['touchEnd',35]])
   await send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x:touch.x+dx,y:touch.y,id:1}]});
 await until('C.scene.items.find(n=>n.icon_id===555).x>230');
 console.log('390px mobile drawers, fit and touch drag OK');
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/review.html'});
 await until('document.querySelector("#demo")?.onclick');
 await js('document.querySelector("#demo").onclick()');
 assert((await js('document.querySelector("#draft").value')).includes('CC BY 3.0'));
 await click('[data-tab="gallery"]');
 await until('document.querySelector("#sample").naturalWidth>100');
 console.log('Review demo and gallery OK');
}finally{
 console.log('Errors:',JSON.stringify(errors).slice(0,900));
 server.kill();
 if(chrome.exitCode===null){
   const done=once(chrome,'exit');
   send('Browser.close',{},null).catch(()=>{});
   await Promise.race([done,sleep(1800)]);
   if(chrome.exitCode===null){chrome.kill();await done}
 }
 rmSync(profile,{recursive:true,force:true,maxRetries:4});
}
assert.equal(errors.length,0);
