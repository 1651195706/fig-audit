import {brush,brushArt,isBrush,isLine,brushes} from './brushes.js';
import {NS,esc,inlineArtwork} from './export.js';

export const $=id=>document.getElementById(id);
export const presets=[
 ['16:9 Slide',1280,720,'px'],['Nature Double',183,110,'mm'],['Nature Single',89,89,'mm'],
 ['A4 Landscape',297,210,'mm'],['Square',1000,1000,'px']
];
const stage=$('stage'),paper=$('paper'),overlay=$('overlay'),objects=$('objects');
const clone=x=>JSON.parse(JSON.stringify(x));
const rad=r=>r*Math.PI/180;
const turn=(x,y,r)=>({x:x*Math.cos(rad(r))-y*Math.sin(rad(r)),y:x*Math.sin(rad(r))+y*Math.cos(rad(r))});
const corners=['nw','n','ne','e','se','s','sw','w'];
export const base={r:0,fx:1,fy:1,opacity:1,hidden:false,locked:false,stroke:'#264966',fill:'#dcf2f1',sw:3,dash:false};
export const uid=()=> 'n'+crypto.getRandomValues(new Uint32Array(2)).join('-');
export const point=(x,y)=>({x,y});
export const scene={title:'Untitled figure',preset:0,items:[]};
export const view={z:1,x:0,y:0,tool:'select',snap:true,grid:false,sel:[]};
export const selection=()=>scene.items.filter(n=>view.sel.includes(n.id)&&!n.hidden&&!n.locked);
export const center=()=>point(scene.w/2,scene.h/2);
export const position=e=>{
 const b=paper.getBoundingClientRect();
 return point((e.clientX-b.left)/view.z,(e.clientY-b.top)/view.z);
};
const past=[],future=[];
let last='',clipboard=[],action=null,space=false,edit=null,pinch=null;
const pointers=new Map();
export const hooks={changed(){},update(){},context(){},message(){},dismiss(){}};
export function size(i){
 const [,width,height,unit]=presets[i];
 Object.assign(scene,{width,height,unit,preset:i,w:width,h:height});
 if(unit==='mm'){scene.w=1200;scene.h=1200*height/width}
 paper.style.width=scene.w+'px';paper.style.height=scene.h+'px';
 for(const n of [$('art'),overlay])n.setAttribute('viewBox',`0 0 ${scene.w} ${scene.h}`);
}
function recenter(){
 paper.style.transform=`translate(${view.x}px,${view.y}px) scale(${view.z})`;
 $('zoom').textContent=Math.round(view.z*100)+'%';
 $('welcome').hidden=!!scene.items.length||view.tool!=='select';
 $('welcome').style.transform=`translate(-50%,-50%) scale(${Math.min(1/view.z,scene.w/330)})`;
 handles();
}
export function fit(){
 const w=stage.clientWidth,h=stage.clientHeight,gap=w<600?16:46;
 view.z=Math.max(.05,Math.min((w-gap*2)/scene.w,(h-gap*2)/scene.h));
 view.x=(w-scene.w*view.z)/2;view.y=(h-scene.h*view.z)/2;recenter();
}
export function zoom(z,x=stage.clientWidth/2,y=stage.clientHeight/2){
 z=Math.min(6,Math.max(.06,z));
 view.x=x-(x-view.x)*z/view.z;view.y=y-(y-view.y)*z/view.z;view.z=z;recenter();
}
export function tool(k){
 view.tool=k;
 document.querySelector('#brushMenu')?.classList.toggle('active',Object.hasOwn(brushes,k));
 stage.dataset.mode=k==='select'?'select':'draw';
 document.querySelectorAll('[data-tool]').forEach(b=>b.classList.toggle('active',b.dataset.tool===k));
}
export function record(){
 const next=JSON.stringify(scene);
 if(last!==next){
   if(last)past.push(last);
   if(past.length>60)past.shift();
   future.length=0;last=next;hooks.changed();
 }
 refresh();
}
export function history(redo=false){
 const stack=redo?future:past;
 if(!stack.length)return;
 (redo?past:future).push(last);
 const old=scene.preset;
 Object.assign(scene,JSON.parse(last=stack.pop()));view.sel=[];
 size(scene.preset);if(old!==scene.preset)fit();refresh();hooks.changed();
}
export function select(ids){view.sel=ids;handles();hooks.update()}
export function refresh(){
 paint();$('undo').disabled=!past.length;$('redo').disabled=!future.length;
 hooks.update();
}
export function insert(rows){
 function fresh(o){return {...base,...o,id:uid(),...(o.children?{children:o.children.map(fresh)}:{})}}
 const added=rows.map(fresh);
 scene.items.push(...added);view.sel=added.map(n=>n.id);tool('select');record();
 return added;
}
function move(n,dx,dy){
 if(isLine(n)){n.x1+=dx;n.y1+=dy;n.x2+=dx;n.y2+=dy}
 else{n.x+=dx;n.y+=dy}
}
// Group children are stored in the local frame, so pointer drags can update
// one SVG transform. Bake the similarity transform only on ungroup.
function ungroup(g){
 const s=g.scale,mirror=g.fx*g.fy;
 for(const n of g.children){
   function map(x,y){
     const p=turn(x*g.fx*s,y*g.fy*s,g.r);
     return [p.x+g.x,p.y+g.y];
   }
   n.opacity*=g.opacity;
   if(isLine(n)){
     [n.x1,n.y1]=map(n.x1,n.y1);[n.x2,n.y2]=map(n.x2,n.y2);
     n.bend*=mirror*s;
   }else{
     [n.x,n.y]=map(n.x,n.y);n.r=g.r+mirror*n.r;n.fx*=g.fx;n.fy*=g.fy;
   }
   for(const k of ['sw','fs','w','h','scale','thickness','period'])if(k in n)n[k]*=s;
 }
 return g.children;
}
function distribute(rows,axis){
 const dim=axis==='x'?'w':'h';
 const sorted=rows.map(n=>({n,b:bounds([n])})).sort((a,b)=>a.b[axis]-b.b[axis]);
 const first=sorted[0].b,last=sorted.at(-1).b;
 let edge=first[axis]-first[dim]/2;
 const gap=(last[axis]+last[dim]/2-edge-sorted.reduce((sum,r)=>sum+r.b[dim],0))/(rows.length-1);
 for(const {n,b} of sorted){
   const d=edge+b[dim]/2-b[axis];
   move(n,axis==='x'?d:0,axis==='y'?d:0);edge+=b[dim]+gap;
 }
}
export function command(key){
 const rows=selection(),ids=new Set(rows.map(n=>n.id));
 if(key==='undo'||key==='redo')return history(key==='redo');
 if(key==='paste'||key==='duplicate'){
   const data=clone(key==='paste'?clipboard:rows);
   if(!data.length)return;
   data.forEach(n=>move(n,24,24));clipboard=data;insert(data);return;
 }
 if(!rows.length)return;
 if(key==='copy'){clipboard=clone(rows);return}
 const list=scene.items;
 if(key==='group'&&rows.length>1){
   const b=bounds(rows),top=list.indexOf(rows.at(-1));
   const group={...base,...b,id:uid(),type:'group',scale:1,children:rows};
   for(const n of rows)move(n,-b.x,-b.y);
   list.splice(top,1,group);scene.items=list.filter(n=>!ids.has(n.id));view.sel=[group.id];
 }else if(key==='ungroup'){
   const released=[];
   scene.items=list.flatMap(n=>{
     if(!ids.has(n.id))return [n];
     const children=n.children?ungroup(n):[n];released.push(...children);return children;
   });
   view.sel=released.map(n=>n.id);
 }else if(key==='distributeX'||key==='distributeY'){
   if(rows.length>=3)distribute(rows,key==='distributeX'?'x':'y');
 }else if(['delete','front','back'].includes(key)){
   const other=list.filter(n=>!ids.has(n.id));
   scene.items=key==='front'?[...other,...rows]:key==='back'?[...rows,...other]:other;
   if(key==='delete')view.sel=[];
 }else if(['forward','backward'].includes(key)){
   const d=key==='forward'?1:-1;
   for(const n of (d===1?[...rows].reverse():rows)){
     const i=list.indexOf(n),j=i+d;
     if(list[j]&&!ids.has(list[j].id))[list[i],list[j]]=[list[j],list[i]];
   }
 }else if(key==='lock'||key==='hide'){
   rows.forEach(n=>n[key==='hide'?'hidden':'locked']=true);view.sel=[];
 }else if(['fx','fy'].includes(key)){
   for(const n of rows){
     if(isLine(n)){
       const k=key==='fx'?'x':'y';[n[k+'1'],n[k+'2']]=[n[k+'2'],n[k+'1']];n.bend*=-1;
     }else n[key]*=-1;
   }
 }else{
   const target=rows.length===1?{x:scene.w/2,y:scene.h/2,w:scene.w,h:scene.h}:bounds(rows);
   for(const n of rows){
     const b=bounds([n]),left=target.x-b.x,top=target.y-b.y,w=(target.w-b.w)/2,h=(target.h-b.h)/2;
     const d={left:[left-w,0],center:[left,0],right:[left+w,0],top:[0,top-h],middle:[0,top],bottom:[0,top+h]}[key];
     if(d)move(n,...d);
   }
 }
 record();
}
export function arrow(x1,y1,x2,y2,head='arrow',tail='none',bend=0){
 return {type:'arrow',x1,y1,x2,y2,head,tail,bend,label:'',sw:4};
}
export function shape(type,x,y){
 if(type==='text')return {type,x,y,w:210,h:48,text:'Text',font:'Arial',fs:32,fill:'#19334a',align:'middle',bold:false,italic:false};
 if(type==='ellipse')return {type,x,y,w:135,h:135};
 if(type==='badge'||type==='pill')return {type,x,y,w:type==='badge'?50:170,h:50,fill:'#ffdf92',label:type==='badge'?'P':'Label'};
 return {type:'rect',x,y,w:240,h:145,dash:type==='compartment',fill:type==='compartment'?'none':'#e3f3f2'};
}
function curve(n){
 const dx=n.x2-n.x1,dy=n.y2-n.y1,len=Math.hypot(dx,dy)||1;
 const x=(n.x1+n.x2)/2,y=(n.y1+n.y2)/2,u=-dy/len,v=dx/len;
 return {x,y,u,v,mx:x+n.bend*u,my:y+n.bend*v,cx:x+2*n.bend*u,cy:y+2*n.bend*v};
}
function path(n){
 const {cx,cy,mx,my}=curve(n);
 const d=`M${n.x1} ${n.y1}Q${cx} ${cy} ${n.x2} ${n.y2}`;
 function end(x,y,style){
   const angle=Math.atan2(y-cy,x-cx)*180/Math.PI,k=1+n.sw*.17;
   const mark={arrow:'<path d="M0 0L-12 -5L-10 0L-12 5Z"/>',tbar:`<path d="M0 -8V8" stroke="${n.stroke}" stroke-width="2.8"/>`,dot:'<circle r="4"/>',none:''}[style];
   return `<g transform="translate(${x} ${y}) rotate(${angle}) scale(${k})" fill="${n.stroke}">${mark}</g>`;
 }
 return `<path d="${d}" stroke="${n.stroke}" stroke-width="${n.sw}" fill="none" ${n.dash?'stroke-dasharray="12 9"':''}/><path data-hit="" d="${d}" fill="none" stroke="transparent" stroke-width="22"/>`+
   end(n.x1,n.y1,n.tail)+end(n.x2,n.y2,n.head)+(n.label?`<text x="${mx}" y="${my-14}" font-family="Arial" font-size="24" text-anchor="middle" fill="${n.stroke}" stroke="white" stroke-width="5" paint-order="stroke">${esc(n.label)}</text>`:'');
}
export function content(n){
 if(isBrush(n))return brushArt(n);
 if(isLine(n))return path(n);
 if(n.children)return n.children.map(child=>
   `<g id="${child.id}" opacity="${child.opacity}" transform="${isLine(child)?'':transform(child)+` scale(${child.fx} ${child.fy})` }">${nested(child)}</g>`).join('');
 if(n.type==='asset'){
   const pic=n.svg?inlineArtwork(n):`<image href="${n.png}" x="-0.5" y="-0.5" width="1" height="1" preserveAspectRatio="none"/>`;
   const tint=n.png&&n.tint?`<defs><filter id="t-${n.id}" color-interpolation-filters="sRGB"><feFlood flood-color="${n.tint}"/><feComposite in2="SourceGraphic" operator="in"/></filter></defs>`:'';
   return tint+`<g transform="scale(${n.w} ${n.h})" ${tint?'filter="url(#t-'+n.id+')"':''}>${pic}</g>`;
 }
 const {w,h}=n;
 if(n.type==='text'){
   const x=n.align==='start'?-w/2:n.align==='end'?w/2:0,lines=n.text.split('\n');
   return `<text text-anchor="${n.align}" font-family="${esc(n.font)}" font-size="${n.fs}" font-weight="${n.bold?700:400}" font-style="${n.italic?'italic':'normal'}" fill="${n.fill}">${lines.map((s,i)=>`<tspan x="${x}" y="${(i-(lines.length-1)/2)*n.fs*1.22+n.fs*.34}">${esc(s)}</tspan>`).join('')}</text>`;
 }
 const attrs=`fill="${n.fill}" stroke="${n.stroke}" stroke-width="${n.sw}" ${n.dash?'stroke-dasharray="12 8"':''}`;
 const body=n.type==='ellipse'?`<ellipse rx="${w/2}" ry="${h/2}" ${attrs}/>`:`<rect x="${-w/2}" y="${-h/2}" width="${w}" height="${h}" rx="${n.type==='rect'?18:h/2}" ${attrs}/>`;
 return body+(n.label?`<text font-family="Arial" font-size="${Math.min(h*.57,w*1.55/n.label.length)}" y="0" dominant-baseline="central" text-anchor="middle" fill="${n.stroke}">${esc(n.label)}</text>`:'');
}
function transform(n){return `translate(${n.x} ${n.y}) rotate(${n.r})`}
function nested(n){return n.children?`<g transform="scale(${n.scale})">${content(n)}</g>`:content(n)}
export function paint(){
 const keep=new Set();let prev=null;
 for(const n of scene.items){
   if(n.hidden)continue;
   let g=document.getElementById(n.id);
   if(g?.parentNode!==objects)g=null;
   if(!g){g=document.createElementNS(NS,'g');g.id=n.id;g.dataset.id=n.id}
   if((prev?prev.nextSibling:objects.firstChild)!==g)objects.insertBefore(g,prev?prev.nextSibling:objects.firstChild);
   prev=g;keep.add(g);
   const linear=isLine(n);
   if(!linear)g.setAttribute('transform',transform(n)+` scale(${n.fx} ${n.fy})`);
   g.setAttribute('opacity',n.opacity);
   g.setAttribute('pointer-events',n.locked?'none':'all');
   const cachedGroup=n.children&&g.group===n&&g.scaleValue===n.scale;
   const cachedAsset=n.type==='asset'&&g.cache===n.svg&&g.png===n.png&&g.tint===n.tint&&g.w===n.w&&g.h===n.h;
   if(!cachedGroup&&!cachedAsset){
     g.innerHTML=nested(n);
     if(n.children){g.group=n;g.scaleValue=n.scale}
     if(!linear){
       const hit=document.createElementNS(NS,'rect');
       for(const [k,v] of Object.entries({x:-n.w/2,y:-n.h/2,width:n.w,height:n.h,fill:'transparent','data-hit':''}))hit.setAttribute(k,v);
       g.append(hit);
     }
     if(n.type==='asset')Object.assign(g,{cache:n.svg,png:n.png,tint:n.tint,w:n.w,h:n.h});
   }
 }
 for(const g of [...objects.children])if(!keep.has(g))g.remove();
 $('welcome').hidden=!!scene.items.length||view.tool!=='select';handles();
}
function bounds(rows){
 const xs=[],ys=[];
 for(const n of rows){
   if(isLine(n)){
     const {cx,cy}=curve(n);
     const pad=(n.thickness||n.sw)/2;
     function extent(arr,a,c,b){
       const t=(a-c)/(a-2*c+b),q=t>0&&t<1?a*(1-t)**2+2*t*(1-t)*c+t*t*b:a;
       arr.push(Math.min(a,b,q)-pad,Math.max(a,b,q)+pad);
     }
     extent(xs,n.x1,cx,n.x2);extent(ys,n.y1,cy,n.y2);
   }else{
     const c=Math.abs(Math.cos(rad(n.r))),s=Math.abs(Math.sin(rad(n.r)));
     const dx=(c*n.w+s*n.h)/2,dy=(s*n.w+c*n.h)/2;
     xs.push(n.x-dx,n.x+dx);ys.push(n.y-dy,n.y+dy);
   }
 }
 const l=Math.min(...xs),r=Math.max(...xs),t=Math.min(...ys),b=Math.max(...ys);
 return {x:(l+r)/2,y:(t+b)/2,w:r-l,h:b-t,r:0};
}
function frame(rows){return rows.length===1&&!isLine(rows[0])?rows[0]:bounds(rows)}
function handles(){
 const rows=selection(),z=view.z;
 let result='';
 const handle=(x,y,id,cursor,round=false)=>{
   const size=(matchMedia('(pointer:coarse)').matches?15:10)/z;
   return `<rect data-h="${id}" x="${x-size/2}" y="${y-size/2}" width="${size}" height="${size}" rx="${round?size/2:2/z}" fill="${id==='bend'?'#b5eff5':'white'}" style="cursor:${cursor}"/>`;
 };
 if(rows.length===1&&isLine(rows[0])){
   const a=rows[0],c=curve(a);
   result=handle(a.x1,a.y1,'start','crosshair',true)+handle(a.x2,a.y2,'end','crosshair',true)+handle(c.mx,c.my,'bend','move',true);
 }else if(rows.length){
   const b=frame(rows),x=b.w/2,y=b.h/2;
   result=`<g transform="${transform(b)}"><rect x="${-x}" y="${-y}" width="${b.w}" height="${b.h}" fill="none"/><path d="M0 ${-y}v${-28/z}"/>`;
   for(const h of corners)result+=handle(h.includes('e')?x:h.includes('w')?-x:0,h.includes('s')?y:h.includes('n')?-y:0,h,h+'-resize');
   result+=handle(0,-y-28/z,'rotate','grab',true)+'</g>';
   if(action?.handle==='rotate')result+=`<text x="${b.x}" y="${b.y}" font-size="${15/z}" fill="#193453" stroke="white" stroke-width="${4/z}" paint-order="stroke">${Math.round(action.angle)}°</text>`;
 }
 overlay.innerHTML=`<g stroke="#3273ed" stroke-width="${1.5/z}">${result}</g>`;
}


function snapMove(a,dx,dy){
 const lines=[];
 if(!view.snap)return {dx,dy,lines};
 const targets=[{...center(),w:scene.w,h:scene.h},...scene.items.filter(n=>!n.hidden&&!view.sel.includes(n.id)).map(n=>bounds([n]))];
 function match(k,size,d){
   let best=6/view.z,offset=0,guide;
   for(const t of targets)for(const i of [-.5,0,.5])for(const j of [-.5,0,.5]){
     const line=t[k]+i*t[size],gap=line-(a.box[k]+j*a.box[size]+d);
     if(Math.abs(gap)<best){best=Math.abs(gap);offset=gap;guide=line}
   }
   if(guide!==undefined)lines.push(k==='x'?`M${guide} 0V${scene.h}`:`M0 ${guide}H${scene.w}`);
   return d+offset;
 }
 return {dx:match('x','w',dx),dy:match('y','h',dy),lines};
}
function transformRows(a,p,shift){
 const b=a.frame,h=a.handle,rotate=h==='rotate';
 const dx=h.includes('e')?1:h.includes('w')?-1:0,dy=h.includes('s')?1:h.includes('n')?-1:0;
 const delta=turn(p.x-a.p.x,p.y-a.p.y,-b.r);
 let sx=Math.max(.03,1+dx*delta.x/(b.w||1)),sy=Math.max(.03,1+dy*delta.y/(b.h||1));
 if((dx&&dy&&!shift)||a.pairs.some(([n])=>n.children))sx=sy=Math.abs(sx-1)>Math.abs(sy-1)?sx:sy;
 const angle=q=>Math.atan2(q.y-b.y,q.x-b.x)*180/Math.PI;
 let dr=angle(p)-angle(a.p);
 if(shift)dr=Math.round((b.r+dr)/15)*15-b.r;
 a.angle=(b.r+dr+720)%360;
 function map(x,y){
   if(rotate)return turn(x-b.x,y-b.y,dr);
   const pt=turn(x-b.x,y-b.y,-b.r);
   return turn(pt.x*sx+dx*b.w*(sx-1)/2,pt.y*sy+dy*b.h*(sy-1)/2,b.r);
 }
 for(const [n,o] of a.pairs){
   if(isLine(n)){
     for(const k of [1,2]){
       const q=map(o['x'+k],o['y'+k]);
       n['x'+k]=q.x+b.x;n['y'+k]=q.y+b.y;
     }
     if(!rotate){
       n.bend=o.bend*Math.sqrt(sx*sy);
       if(isBrush(o)){n.thickness=o.thickness*Math.sqrt(sx*sy);n.period=o.period*Math.sqrt(sx*sy)}
     }
   }else{
     const q=map(o.x,o.y);n.x=q.x+b.x;n.y=q.y+b.y;
     if(rotate)n.r=(o.r+dr+720)%360;
     else if(n.children){n.w=o.w*sx;n.h=o.h*sx;n.scale=o.scale*sx}
     else{n.w=Math.max(4,o.w*sx);n.h=Math.max(4,o.h*sy);if(o.fs)n.fs=Math.max(4,o.fs*sy)}
   }
 }
}
export function measureText(n){
 const ctx=document.createElement('canvas').getContext('2d');
 ctx.font=`${n.italic?'italic ':''}${n.bold?'bold ':''}${n.fs}px ${n.font}`;
 const lines=n.text.split('\n');
 n.w=Math.max(32,...lines.map(s=>ctx.measureText(s).width+10));n.h=lines.length*n.fs*1.22+6;
}
function editText(n){
 if(!n||n.locked||!['text','badge','pill','arrow'].includes(n.type))return;
 const field=$('inline'),b=n.type==='arrow'?bounds([n]):n,z=view.z;
 field.hidden=false;edit=n;field.value=n.text??n.label;
 const width=Math.min(stage.clientWidth,Math.max(140,b.w*z+30));
 Object.assign(field.style,{width:width+'px',height:Math.max(46,b.h*z+12)+'px',
   left:Math.max(0,Math.min(stage.clientWidth-width,view.x+b.x*z-width/2))+'px',
   top:Math.max(0,view.y+b.y*z-Math.max(23,b.h*z/2+6))+'px',fontSize:Math.max(16,(n.fs||20)*z)+'px',fontFamily:n.font||'Arial'});
 field.focus();field.select();
}
$('inline').onblur=()=>{
 if(!edit)return;
 const f=$('inline');
 if(edit.type==='text'){edit.text=f.value;measureText(edit)}
 else edit.label=f.value;
 f.hidden=true;edit=null;record();
};
$('inline').onkeydown=e=>{
 if(e.key==='Escape'){edit=null;$('inline').hidden=true}
 if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing)$('inline').blur();
};
function nodeAt(e){return scene.items.find(n=>n.id===e.target.closest('[data-id]')?.dataset.id&&!n.locked)}
const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
function fingers(){
 const [a,b]=pointers.values(),rect=stage.getBoundingClientRect();
 return {x:(a.x+b.x)/2-rect.left,y:(a.y+b.y)/2-rect.top,len:dist(a,b)||1};
}
stage.onpointerdown=e=>{
 if(e.target.closest('button,textarea')||e.button===2)return;
 if(e.pointerType==='touch'&&document.body.matches('.showLeft,.showRight')){hooks.dismiss();return}
 hooks.dismiss();stage.focus({preventScroll:true});
 const p=position(e),hit=nodeAt(e),handle=e.target.dataset.h;
 pointers.set(e.pointerId,point(e.clientX,e.clientY));
 stage.setPointerCapture(e.pointerId);
 if(pointers.size>1){if(action)record();action=null;pinch=fingers();return}
 const a=action={p,id:e.pointerId,handle,hit};
 if(space||e.button===1){Object.assign(a,{mode:'pan',x:view.x,y:view.y,start:point(e.clientX,e.clientY)});return}
 const k=view.tool;
 if(k!=='select'){
   const n={...base,id:uid(),...(Object.hasOwn(brushes,k)?brush(k,p.x,p.y,p.x,p.y):k==='arrow'||k==='inhibit'?arrow(p.x,p.y,p.x,p.y,k==='arrow'?'arrow':'tbar'):shape(k,p.x,p.y))};
   scene.items.push(n);view.sel=[n.id];a.mode='draw';a.node=n;paint();return;
 }
 if(hit&&e.shiftKey){select(view.sel.includes(hit.id)?view.sel.filter(id=>id!==hit.id):[...view.sel,hit.id]);action=null;return}
 if(!handle&&!hit){a.mode='marquee';a.prior=e.shiftKey?view.sel:[];select(a.prior);return}
 if(hit&&!view.sel.includes(hit.id))select([hit.id]);
 const rows=selection();
 a.pairs=rows.map(n=>[n,{...n}]);a.box=bounds(rows);a.frame={...frame(rows)};a.mode=handle?'handle':'move';
};
stage.onpointermove=e=>{
 if(!pointers.has(e.pointerId))return;
 pointers.set(e.pointerId,point(e.clientX,e.clientY));
 if(pinch&&pointers.size>=2){
   const now=fingers();
   view.x+=now.x-pinch.x;view.y+=now.y-pinch.y;
   zoom(view.z*now.len/pinch.len,now.x,now.y);pinch=now;return;
 }
 const a=action;if(!a||a.id!==e.pointerId)return;
 const p=position(e),dx=p.x-a.p.x,dy=p.y-a.p.y;
 if(!a.moved&&Math.hypot(dx,dy)*view.z<2)return;
 a.moved=true;
 if(a.mode==='pan'){
   view.x=a.x+e.clientX-a.start.x;view.y=a.y+e.clientY-a.start.y;recenter();return;
 }
 if(a.mode==='marquee'){
   const x=Math.min(p.x,a.p.x),y=Math.min(p.y,a.p.y),w=Math.abs(dx),h=Math.abs(dy);
   view.sel=[...new Set(a.prior.concat(scene.items.filter(n=>{
     const b=bounds([n]);return !n.hidden&&!n.locked&&Math.abs(x+w/2-b.x)<(w+b.w)/2&&Math.abs(y+h/2-b.y)<(h+b.h)/2;
   }).map(n=>n.id)))];
   handles();overlay.insertAdjacentHTML('beforeend',`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#3273ed18" stroke="#3273ed"/>`);return;
 }
 if(a.mode==='draw'){
   const n=a.node;
   if(isLine(n)){n.x2=p.x;n.y2=p.y}
   else if(n.type!=='text'){n.x=a.p.x+dx/2;n.y=a.p.y+dy/2;n.w=Math.max(6,Math.abs(dx));n.h=Math.max(6,Math.abs(dy))}
 }else if(a.mode==='move'){
   const delta=snapMove(a,dx,dy);
   for(const [n,orig] of a.pairs)move(Object.assign(n,orig),delta.dx,delta.dy);
   paint();
   for(const d of delta.lines)overlay.insertAdjacentHTML('beforeend',`<path stroke="#ef3a9b" stroke-width="${1/view.z}" d="${d}"/>`);
   return;
 }else if(['start','end','bend'].includes(a.handle)){
   const n=a.pairs[0][0],c=curve(n);
   if(a.handle==='bend')n.bend=(p.x-c.x)*c.u+(p.y-c.y)*c.v;
   else{const k=a.handle==='start'?1:2;n['x'+k]=p.x;n['y'+k]=p.y}
 }else transformRows(a,p,e.shiftKey);
 paint();
};
let tap={};
stage.onpointerup=stage.onpointercancel=stage.onlostpointercapture=e=>{
 if(!pointers.delete(e.pointerId))return;
 if(pointers.size<2)pinch=null;
 const a=action;if(!a||e.pointerId!==a.id)return;
 action=null;
 if(a.mode==='pan')return;
 if(a.mode==='draw'){
   if(!a.moved&&isLine(a.node))a.node.x2+=190;
   tool('select');record();
   if(a.node.type==='text')editText(a.node);
   return;
 }
 // Keep the selection together during a drag, collapse it on a plain click.
 if(!a.moved&&a.hit&&view.sel.length>1)view.sel=[a.hit.id];
 record();
 if(!a.moved&&a.hit){
   const now=performance.now();
   if(tap.id===a.hit.id&&now-tap.time<420){editText(a.hit);tap={}}
   else tap={id:a.hit.id,time:now};
 }
};
stage.oncontextmenu=e=>{
 e.preventDefault();const hit=nodeAt(e);
 if(hit&&!view.sel.includes(hit.id))select([hit.id]);
 hooks.context(e);
};
stage.addEventListener('wheel',e=>{
 e.preventDefault();const r=stage.getBoundingClientRect();
 zoom(view.z*Math.exp(-e.deltaY*(e.ctrlKey?.009:.0016)),e.clientX-r.left,e.clientY-r.top);
},{passive:false});
window.addEventListener('keydown',e=>{
 if(e.target.matches('input,textarea,select')||e.isComposing)return;
 const k=e.key.toLowerCase(),mod=e.ctrlKey||e.metaKey;
 const cmd=mod?{g:e.shiftKey?'ungroup':'group',z:e.shiftKey?'redo':'undo',y:'redo',d:'duplicate',c:'copy',v:'paste'}[k]:
   {backspace:'delete',delete:'delete','[':'backward',']':'forward'}[k];
 const key={v:'select',b:'bilayer_brush',a:'arrow',i:'inhibit',t:'text',r:'rect',o:'ellipse'}[k];
 if(cmd)command(cmd);
 else if(mod&&k==='a')select(scene.items.filter(n=>!n.locked&&!n.hidden).map(n=>n.id));
 else if(!mod&&key)tool(key);
 else if(k===' '){space=true;stage.dataset.mode='pan'}
 else if(k==='escape'){tool('select');select([]);hooks.dismiss()}
 else if(k.startsWith('arrow')){
   const d=e.shiftKey?10:1;
   selection().forEach(n=>move(n,k==='arrowleft'?-d:k==='arrowright'?d:0,k==='arrowup'?-d:k==='arrowdown'?d:0));record();
 }else return;
 e.preventDefault();
});
window.addEventListener('keyup',e=>{if(e.key===' '){space=false;tool(view.tool)}});
window.addEventListener('blur',()=>{space=false;tool(view.tool)});
new ResizeObserver(fit).observe(stage);
