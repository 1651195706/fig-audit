import {loadTemplates,instantiate,thumbnail} from './templates.js';
import {brushes,brush,brushArt,isLine,isBrush} from './brushes.js';
import {$,scene,view,selection,select,position,center,command,size,fit,zoom,refresh,paint,record,hooks,tool,insert,arrow,shape,measureText,presets} from './canvas.js';
import {esc,cleanSVG,download,serialize,raster,attribution,sources,leaves} from './export.js';

const pin='30f1dd71314bf99d22668318769e5f91834660ee';
const roots=[`https://cdn.jsdelivr.net/gh/duerrsimon/bioicons@${pin}/static/icons/`,
             `https://raw.githubusercontent.com/duerrsimon/bioicons/${pin}/static/icons/`];
const labels={'cc-0':'CC0','cc-by-3.0':'CC BY 3.0','cc-by-4.0':'CC BY 4.0','cc-by-sa-3.0':'CC BY-SA 3.0','cc-by-sa-4.0':'CC BY-SA 4.0',mit:'MIT',bsd:'BSD'};
const paths={
 library:'M3 4H21V20H3ZM10 4V20',undo:'M9 5L3 11L9 17M4 11H14Q21 11 21 19',redo:'M15 5L21 11L15 17M20 11H10Q3 11 3 19',
 select:'M5 3L20 13L13 14L9 21Z',text:'M5 7V4H19V7M12 4V20M8 20H16',
 arrow:'M4 20L20 4M10 4H20V14',inhibit:'M4 20L16 8M11 3L21 13',
 rect:'M4 5H20V19H4Z',ellipse:'M3 12a9 8 0 1 0 18 0a9 8 0 1 0 -18 0',
 upload:'M12 15V3M6 9L12 3L18 9M4 15V21H20V15',grid:'M4 4H20V20H4ZM4 12H20M12 4V20',
 snap:'M3 4V11Q3 21 12 21T21 11V4H16V11Q16 16 12 16T8 11V4ZM3 8H8M16 8H21',
 settings:'M4 7H10M14 7H20M4 17H6M10 17H20M10 4H14V10H10ZM6 14H10V20H6Z',
 search:'M16 16L21 21M18 10.5A7.5 7.5 0 1 1 3 10.5A7.5 7.5 0 1 1 18 10.5',
 eye:'M2 12Q12 -2 22 12Q12 26 2 12ZM15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12',
 lock:'M5 10H19V21H5ZM8 10V7A4 4 0 1 1 16 7V10',unlock:'M5 10H19V21H5ZM8 10V7A4 4 0 1 1 16 7',
 left:'M4 3V21M8 7H21M8 16H16',center:'M12 3V21M4 7H20M8 16H16',right:'M20 3V21M3 7H16M8 16H16',
 top:'M3 4H21M7 8V21M16 8V16',middle:'M3 12H21M7 4V20M16 8V16',bottom:'M3 20H21M7 3V16M16 8V16'
};
const icon=k=>`<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
let zh=/^zh/i.test(navigator.language),tab='icons',timer,catalog=[],aliases={},filter='all',category='';
const tr=s=>s.split('|')[zh?1:0]||s.split('|')[0];
const button=(name,fn,parent,title='')=>{
 const b=document.createElement('button');b.textContent=name;b.onclick=fn;b.title=title;
 parent.append(b);return b;
};
function message(text){
 $('toast').textContent=text;$('toast').hidden=false;clearTimeout(timer);
 timer=setTimeout(()=>$('toast').hidden=true,3800);
}
function attempt(fn){return async(...args)=>{try{await fn(...args)}catch(err){message(err.message)}}}
function dismiss(){
 $('menu').hidden=$('ledger').hidden=true;
 document.body.classList.remove('showLeft','showRight');
}
function drawer(which){
 const key=(innerWidth<=900?'show':'hide')+which;
 const change=!document.body.classList.contains(key);
 dismiss();document.body.classList.toggle(key,change);
}
$('libraryToggle').onclick=$('mobileLibrary').onclick=()=>drawer('Left');
$('properties').onclick=$('mobileInspector').onclick=()=>drawer('Right');
document.querySelector('.close').onclick=dismiss;
$('undo').onclick=()=>command('undo');$('redo').onclick=()=>command('redo');
$('minus').onclick=()=>zoom(view.z/1.2);$('plus').onclick=()=>zoom(view.z*1.2);
$('zoom').onclick=()=>zoom(1);$('fit').onclick=fit;
$('snap').onclick=()=>$('snap').classList.toggle('active',view.snap=!view.snap);
$('grid').onclick=()=>{
 $('paper').classList.toggle('grid',view.grid=!view.grid);$('grid').classList.toggle('active',view.grid);
};
$('preset').onchange=e=>{
 const old={...center()},w=scene.w,h=scene.h;
 size(+e.target.value);
 const s=Math.min(scene.w/w,scene.h/h);
 for(const n of scene.items){
   for(const k of ['x','x1','x2','y','y1','y2'])if(k in n)n[k]=(n[k]-old[k[0]])*s+center()[k[0]];
   for(const k of ['w','h','sw','fs','bend','thickness','period','scale'])if(k in n)n[k]*=s;
 }
 fit();record();
};
$('title').onchange=e=>{scene.title=e.target.value.trim()||'Untitled figure';record()};
function tabs(k){
 tab=k;
 for(const b of document.querySelectorAll('[data-tab]')){
   const active=b.dataset.tab===k;b.classList.toggle('active',active);$(b.dataset.tab).hidden=!active;
   b.onclick=()=>tabs(b.dataset.tab);
 }
 if(k==='layers')layers();
 if(k==='templates')attempt(templateShelf)();
}

// Cache only successful pinned responses. Share pending requests between thumbnails and insertions.
const cache=new Map();
const encoded=item=>item.path.split('/').map(encodeURIComponent).join('/');
function fetchIcon(item){
 if(!cache.has(item.id))cache.set(item.id,(async()=>{
   for(const url of item.url?[item.url]:roots.map(base=>base+encoded(item))){
     const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12500);
     try{
       const response=await fetch(url,{signal:controller.signal,credentials:'omit'});
       if(!response.ok)continue;
       const raw=await response.text(),graphic=cleanSVG(raw);
       const preview=URL.createObjectURL(new Blob([graphic.svg],{type:'image/svg+xml'}));
       return {...graphic,preview};
     }catch{ /* retry from the other pinned host */ }
     finally{clearTimeout(timeout)}
   }
   cache.delete(item.id);throw Error(tr('Cannot load icon. Try again.|图标载入失败，请重试。'));
 })());
 return cache.get(item.id);
}
async function asset(item,pos,max=175){
 const {svg,ratio}=await fetchIcon(item);
 return {type:'asset',icon_id:item.id,svg,...pos,w:Math.min(max,max*ratio),h:Math.min(max,max/ratio),
  asset:{source:item.source||'Bioicons',name:item.name,author:item.author,license:labels[item.license],
    url:item.url||'https://github.com/duerrsimon/bioicons/blob/'+pin+'/static/icons/'+encoded(item),path:item.path||item.url}};
}
let dropCount=0;
async function place(item,p){
 const c=center(),shift=(dropCount++%5)*28;
 const row=await asset(item,p||{x:c.x+shift,y:c.y+shift});
 insert([row]);dismiss();
}
const queue=[];
let pending=0;
function pump(){
 while(queue.length&&pending<5){
   const [b,item]=queue.shift();if(!b.isConnected)continue;
   pending++;
   fetchIcon(item).then(result=>{
     const img=new Image();img.alt=item.name;img.draggable=false;img.src=result.preview;
     b.classList.remove('pending');b.prepend(img);
   }).catch(()=>{b.className='tile failed';b.textContent=tr('Retry|重试')+' · '+item.name})
     .finally(()=>{pending--;pump()});
 }
}
let matches=[],shown=0;
const observer=new IntersectionObserver(entries=>{
 for(const e of entries)if(e.isIntersecting&&e.target.isConnected){
   const b=e.target;
   observer.unobserve(b);
   if(b.id==='more'){appendTiles();continue}
   queue.push([b,catalog[Number(b.dataset.id)-1]]);
 }
 pump();
},{root:$('tiles'),rootMargin:'45px'});
function appendTiles(){
 $('more')?.remove();
 for(const item of matches.slice(shown,shown+60)){
   const b=button('',attempt(()=>place(item)),$('tiles'),(item.source||'Bioicons')+' · '+item.name+' · '+labels[item.license]+' · '+item.author);
   b.className='tile pending';b.dataset.id=item.id;b.draggable=true;
   b.setAttribute('aria-label',b.title);b.innerHTML='<small>'+labels[item.license]+'</small>';
   b.ondragstart=e=>{e.dataTransfer.setData('application/x-bioicon',item.id);e.dataTransfer.effectAllowed='copy'};
   observer.observe(b);
 }
 shown+=60;
 if(shown<matches.length){const more=button(tr('More|更多'),appendTiles,$('tiles'));more.id='more';observer.observe(more)}
}
// Use the pinned order for IDs, with a small featured shelf before alphabetical browsing.
const featured=[625,674,544,1832,1405,555,545,569,1574,1149,1190,1196,607,1425,1319,1714,661,1626];
function search(){
 queue.length=0;observer.disconnect();$('tiles').replaceChildren();$('tiles').scrollTop=0;
 const query=$('search').value.trim().toLowerCase();
 const words=query.split(/\s+/).filter(Boolean).map(q=>{
   const translated=aliases[q]||q;
   return aliases[q]?translated.split(' '):[translated.replace(/[-_]/g,' ')];
 });
 matches=catalog.filter(i=>(i.source||'Bioicons')===$('source').value&&(filter==='all'||(filter==='cc0'?i.license==='cc-0':/^cc-by-[34]\.0$/.test(i.license)))&&
   (!category||category===i.category)&&words.every(group=>group.some(w=>i.search.includes(w))));
 const rank=i=>{const k=featured.indexOf(i.id);return k<0?10000+i.id:k};
 matches.sort((a,b)=>rank(a)-rank(b));
 $('total').textContent=matches.length.toLocaleString('en-US');
 if(!matches.length)$('tiles').innerHTML='<p class="full muted">'+tr('No matches. Try another filter.|没有结果，请调整筛选条件。')+'</p>';
 shown=0;appendTiles();
}
function filters(){
 const pool=catalog.filter(i=>(i.source||'Bioicons')===$('source').value),cc0=pool.filter(i=>i.license==='cc-0').length;
 $('filters').replaceChildren();
 for(const [k,v] of [['all','All open|全部开放'],['cc0','CC0 · '+cc0+'|免署名 '+cc0],['by','CC BY']]){
   const b=button(tr(v),()=>{filter=k;filters()},$('filters'),k==='cc0'?'CC0 Only · '+cc0:tr(v));
   b.disabled=k==='by'&&$('source').value==='PhyloPic';b.dataset.filter=k;b.classList.toggle('active',filter===k);
 }
 const cats=[...new Set(pool.map(i=>i.category))].sort();
 $('category').replaceChildren(new Option(tr('All categories|全部分类'),''));
 for(const k of cats)$('category').add(new Option(k.replaceAll('_',' '),k));
 $('category').value=category;
 $('category').onchange=e=>{category=e.target.value;filters()};
 $('categories').replaceChildren();
 for(const [k,text] of [['','All|全部'],['Cell_types','Cells|细胞'],['Blood_Immunology','Immune|免疫'],['Animals','Animals|动物'],['Lab_apparatus','Lab|实验'],['Viruses','Viruses|病毒'],['Oncology','Cancer|肿瘤']]){
   if(!k||cats.includes(k))button(tr(text),()=>{category=k;filters()},$('categories')).classList.toggle('active',category===k);
 }
 search();
}
$('search').oninput=search;
$('source').onchange=()=>{category='';filter='all';filters()};
async function initCatalog(){
 const data=await (await fetch('bioicons-index.json')).json();
 if(data.commit!==pin||data.icons.length!==2804)throw Error('Catalog version mismatch');
 catalog=data.icons;aliases=data.aliases;
 // The optional shelf must not disable the pinned library if its index is unavailable.
 let extra;
 try{extra=await (await fetch('phylopic-index.json')).json()}
 catch{extra={icons:[]};$('source').options[1].disabled=true}
 for(const i of extra.icons){
   if(i.license!=='cc-0'||!/^https:\/\/images\.phylopic\.org\/images\/[a-f0-9-]{36}\/vector\.svg$/.test(i.url))throw Error('Invalid PhyloPic record');
   catalog.push({...i,source:'PhyloPic',category:'Model_organisms',id:catalog.length+1});
 }
 for(const i of catalog)i.search=[i.name,i.category,i.author,i.keywords||''].join(' ').toLowerCase().replace(/[-_]/g,' ');
 filters();$('example').disabled=false;
}

const kinds=[['Activation|激活','arrow'],['Inhibition|抑制','tbar'],['Bidirectional|双向','double'],['Translocation|转运','dashed'],['Curved arrow|曲线','curve'],['Rounded box|圆角框','rect'],['Compartment|区室','compartment'],['Ellipse|椭圆','ellipse'],['Pill label|胶囊标签','pill'],['Badge|徽标','badge']];
function shapes(){
 const panel=$('shapes');
 panel.innerHTML='<h3>'+tr('Biological brushes|生物画笔')+'</h3>';
 for(const [k,[name]] of Object.entries(brushes)){
   const b=button(tr(name),()=>{tool(k);dismiss();message(tr('Drag on the canvas to draw|在画布上拖动绘制'))},panel);
   b.className='shape';b.dataset.tool=k;
   const preview={...brush(k,10,47,200,47,-14),id:'sample'};
   b.insertAdjacentHTML('afterbegin',`<svg width="72" height="36" viewBox="0 0 210 90">${brushArt(preview)}</svg>`);
   b.classList.toggle('active',view.tool===k);
 }
 panel.insertAdjacentHTML('beforeend','<h3>'+tr('Shapes & arrows|形状与箭头')+'</h3>');
 kinds.forEach(([title,k],i)=>{
   const b=button(tr(title),()=>{
     const a=arrow(scene.w/2-130,scene.h/2,scene.w/2+130,scene.h/2,k==='tbar'?k:'arrow',k==='double'?'arrow':'none',k==='curve'?-60:0);
     a.dash=k==='dashed';insert([i<5?a:shape(k,scene.w/2,scene.h/2)]);dismiss();
   },$('shapes'));
   b.className='shape';b.dataset.shape=k;
   const art=i<5?`<path d="M7 17${i===4?'Q32 -5 57 17':'H57'}" ${i===3?'stroke-dasharray="5 4"':''}/><path d="${i===1?'M57 8V26':i===4?'M47 18L57 17L54 7':'M48 11L57 17L48 23'}${i===2?'M16 11L7 17L16 23':''}"/>`:
   `<rect x="${i===7||i===9?20:6}" y="5" width="${i===7||i===9?24:52}" height="24" rx="${i>=7?12:5}" fill="${i===9?'#ffe097':'#d5f3ef'}" ${i===6?'stroke-dasharray="4 3"':''}/>${i===9?'<text x="28" y="22" fill="#284862" stroke="none">P</text>':''}`;
   b.insertAdjacentHTML('afterbegin',`<svg width="65" height="34" stroke="#284862" stroke-width="2" fill="none">${art}</svg>`);
 });
}
const itemName=n=>n.children?tr('Group|组合')+' · '+n.children.length:isBrush(n)?tr(brushes[n.type][0]):n.asset?.name||n.text||n.label||n.type;
const expanded=new Set();
function branch(n,depth=0){
 const row=document.createElement('div');
 row.className='line layer child';row.style.paddingLeft=depth*14+'px';
 if(n.children){
   button(expanded.has(n.id)?'▾':'▸',e=>{
     e.stopPropagation();expanded.has(n.id)?expanded.delete(n.id):expanded.add(n.id);layers();
   },row,'Expand group');
 }
 row.insertAdjacentHTML('beforeend','<span>'+esc(itemName(n))+'</span>');
 return row;
}
function descendants(n,id,depth=1){
 if(!expanded.has(n.id))return;
 for(const child of [...n.children].reverse()){
   const row=branch(child,depth);row.onclick=()=>select([id]);$('layers').append(row);
   if(child.children)descendants(child,id,depth+1);
 }
}
function layers(){
 $('layers').replaceChildren();
 for(const n of [...scene.items].reverse()){
   const el=branch(n);el.classList.remove('child');el.classList.toggle('active',view.sel.includes(n.id));

   el.onclick=e=>{if(!n.locked&&!n.hidden)select(e.shiftKey?[...new Set([...view.sel,n.id])]:[n.id])};
   for(const [key,k,title] of [['hidden','eye','Visibility'],['locked',n.locked?'lock':'unlock','Lock'],['up','','Forward'],['down','','Backward']]){
     const b=button('',e=>{
       e.stopPropagation();
       if(k){n[key]=!n[key];if(n[key])view.sel=view.sel.filter(id=>id!==n.id)}
       else{
         const i=scene.items.indexOf(n),j=i+(key==='up'?1:-1);
         if(scene.items[j])[scene.items[i],scene.items[j]]=[scene.items[j],n];
       }
       record();
     },el,title);
     b.innerHTML=k?icon(k):key==='up'?'↑':'↓';
     if(n.hidden&&key==='hidden')b.style.opacity='.35';
   }
   el.draggable=true;
   el.ondragstart=e=>e.dataTransfer.setData('application/x-layer',n.id);
   el.ondragover=e=>e.preventDefault();
   el.ondrop=e=>{
     e.preventDefault();const i=scene.items.findIndex(r=>r.id===e.dataTransfer.getData('application/x-layer')),j=scene.items.indexOf(n);
     if(i>=0){scene.items.splice(j,0,...scene.items.splice(i,1));record()}
   };
   $('layers').append(el);if(n.children)descendants(n,n.id);
 }
 if(!scene.items.length)$('layers').textContent=tr('No layers yet|暂无图层');
}


function inspector(){
 const panel=$('inspector'),rows=selection(),n=rows[0];
 panel.replaceChildren();
 const group=name=>{
   const g=document.createElement('div');g.className='group';
   if(name)g.innerHTML='<h3>'+esc(tr(name))+'</h3>';
   panel.append(g);return g;
 };
 if(!n){
   const g=group('Canvas|画布');
   g.innerHTML+=`<p>${$('preset').selectedOptions[0].text}</p><p>${tr('Drag an icon onto the page. Shift-click or drag across the page to select several objects.|拖入图标。按 Shift 点选，或拖框多选。')}</p>`;
   const h=group('Shortcuts|快捷键');
   for(const [key,l] of [['V','Select|选择'],['T','Text|文字'],['A / I','Arrow / Inhibit|箭头 / 抑制'],['R / O','Box / Ellipse|框 / 椭圆'],['B','Lipid bilayer|磷脂双层'],['⌘ / Ctrl G','Group|组合'],['Space','Pan|平移'],['⌘ / Ctrl D','Duplicate|复制副本'],['[   ]','Layer order|图层顺序']])
     h.insertAdjacentHTML('beforeend',`<p style="display:flex;justify-content:space-between">${tr(l)}<b>${key}</b></p>`);
   group('').innerHTML=`<p>${tr('Project files stay local. Artwork loads from Bioicons via jsDelivr or GitHub, and from PhyloPic.|工程保留在本地，图标按需从 jsDelivr、GitHub 或 PhyloPic 载入。')}</p><a href="review.html" target="_blank" rel="noopener">${tr('Gallery & preflight ↗|图库与预检 ↗')}</a>`;
   return;
 }
 const same=rows.every(r=>r.type===n.type);
 panel.innerHTML='<h2>'+esc(rows.length===1?itemName(n):rows.length+tr(' selected| 个选中'))+'</h2>';
 let g=group('');
 function field(title,k,type,min,max,step=1){
   const label=document.createElement('label');label.textContent=tr(title);
   const f=document.createElement(Array.isArray(type)?'select':'input');
   f.dataset.prop=k;
   if(Array.isArray(type)){for(const t of type)f.add(new Option(t,t))}
   else{f.type=type;if(min!==undefined){f.min=min;f.max=max;f.step=step}}
   if(type==='checkbox')f.checked=!!n[k];
   else if(type==='color')f.value=n[k]&&n[k]!=='none'?n[k]:'#264966';
   else f.value=n[k]??'';
   f.oninput=()=>{
     const numeric=type==='range'||type==='number';
     if(numeric&&!Number.isFinite(f.valueAsNumber))return;
     const v=type==='checkbox'?f.checked:numeric?Math.max(min,Math.min(max,+f.value)):f.value;
     for(const r of rows){r[k]=v;if(r.type==='text'&&['font','bold','italic','fs'].includes(k))measureText(r)}
     paint();
   };
   f.onchange=()=>record();label.append(f);g.append(label);
 }
 function line(keys){
   const l=document.createElement('div');l.className='line';
   for(const [k,t] of keys){
     const b=button(tr(t||''),()=>command(k),l,t?tr(t):k);
     b.dataset.command=k;if(!t)b.innerHTML=icon(k);
   }
   g.append(l);
 }
 field('Opacity|不透明度','opacity','range',0,1,.01);
 line([['fx','↔ Flip H|水平翻转'],['fy','↕ Flip V|垂直翻转']]);
 if(rows.length>1)line([['group','Group · ⌘G|组合 · ⌘G']]);
 if(rows.some(r=>r.children))line([['ungroup','Ungroup · ⇧⌘G|取消组合 · ⇧⌘G']]);
 if(same&&isBrush(n)){
   g=group('Biological brush|生物画笔');
   field('Color|颜色','stroke','color');
   field('Thickness|粗细','thickness','range',8,140);
   field('Spacing|间距','period','range',4,200);
   field('Bend|弯曲','bend','range',-500,500);
 }else if(same&&n.type==='asset'){
   g=group(rows.every(r=>r.svg)?'Smart recolor|智能换色':'Tint|着色');
   const palette=document.createElement('div');palette.className='palette';g.append(palette);
   for(const [name,color] of Object.entries({Original:null,Teal:'#0c9f95',Cobalt:'#2352d8',Coral:'#ea5e50',Violet:'#8645dd',Amber:'#e79810',Slate:'#546779'})){
     const b=button('',()=>{rows.forEach(r=>{if(color)r.tint=color;else delete r.tint});record()},palette,name);
     b.dataset.swatch=name;b.setAttribute('aria-label',name);
     if(color)b.style.background=color;
     b.classList.toggle('chosen',rows.every(r=>(r.tint||null)===color));
   }
   field('Custom color|自选颜色','tint','color');
   if(rows.length===1)g.insertAdjacentHTML('beforeend',`<div class="muted">${esc(n.asset.author)} · ${esc(n.asset.license)}</div>`);
 }else if(same&&n.type==='text'){
   g=group('Typography|文字');field('Family|字体','font',['Arial','Helvetica','Georgia','Times New Roman','Courier New','PingFang SC']);
   field('Size|字号','fs','number',4,350);field('Color|颜色','fill','color');
   field('Bold|粗体','bold','checkbox');field('Italic|斜体','italic','checkbox');field('Align|对齐','align',['start','middle','end']);
 }else if(same&&!n.children){
   g=group(n.type==='arrow'?'Connector|连接线':'Appearance|外观');
   if(n.type==='arrow'){
     for(const k of ['head','tail'])field(k==='head'?'Head|终点':'Tail|起点',k,['arrow','tbar','dot','none']);
     field('Bend|弯曲','bend','range',-500,500);
   }else field('Fill|填充','fill','color');
   if(['pill','badge','arrow'].includes(n.type))field('Label|标签','label','text');
   field('Stroke|描边','stroke','color');field('Width|线宽','sw','number',0,50,.5);field('Dashed|虚线','dash','checkbox');
 }
 g=group('Arrange|排列');
 line([['front','Front|置顶'],['forward','Forward|上移']]);line([['back','Back|置底'],['backward','Backward|下移']]);
 g=group(rows.length===1?'Align to canvas|对齐画布':'Align selection|选区对齐');
 line([['left'],['center'],['right']]);line([['top'],['middle'],['bottom']]);
 if(rows.length>=3){
   g=group('Distribute gaps|等距分布');
   line([['distributeX','Horizontal|水平分布'],['distributeY','Vertical|垂直分布']]);
 }
 g=group('');line([['duplicate','Duplicate|创建副本'],['delete','Delete|删除']]);line([['lock','Lock|锁定'],['hide','Hide|隐藏']]);
}
function ledger(){
 const box=$('ledger'),assets=sources(scene.items);
 box.innerHTML=`<div class="line"><b>${tr('Attribution|署名')} · ${assets.length}</b><span class="spacer"></span><button id="copy" class="primary">${tr('Copy credits|复制署名')}</button><button id="close">×</button></div>`;
 $('copy').onclick=copy;$('close').onclick=dismiss;
 for(const n of leaves(scene.items).filter(n=>n.asset)){
   const a=n.asset,el=document.createElement('div');el.className='group';
   el.innerHTML=`<strong>${esc(a.name)}</strong><br>${esc(a.author||'—')} · ${esc(a.license)} · ${esc(a.source)}${n.hidden?' · hidden':''}`;
   if(!a.path){
     for(const k of ['author','license','url']){
       const label=document.createElement('label'),f=document.createElement('input');label.textContent=k;
       f.value=a[k];f.onchange=()=>{a[k]=f.value;record()};label.append(f);el.append(label);
     }
   }
   box.append(el);
 }
 box.insertAdjacentHTML('beforeend',`<p class="muted">${tr('Includes hidden layers. Verify sources, license terms, adaptations and full notices before publication. No legal certification.|含隐藏图层。发表前请核实来源、许可、改编与完整声明。不提供法律认证。')}</p>`);
}
async function copy(){
 if(!sources(scene.items).length)return message(tr('No artwork yet|暂无插图'));
 const s=attribution(scene.items);
 try{await navigator.clipboard.writeText(s);message(tr('Credits copied|已复制署名'))}
 catch{const f=document.createElement('textarea');f.value=s;$('ledger').hidden=false;$('ledger').prepend(f);f.select();message(tr('Select and copy|请手动复制'))}
}
$('credits').onclick=()=>{ledger();$('ledger').hidden=!$('ledger').hidden};
function update(){
 $('title').value=scene.title;$('preset').value=scene.preset;
 $('dimensions').textContent=`${scene.width} × ${scene.height} ${scene.unit}`;
 $('status').textContent=scene.items.length+tr(' layers| 个图层')+'   ·   '+tr('Export a file to share|导出工程即可分享');
 $('credits').textContent=tr('Attribution|署名清单')+' · '+sources(scene.items).length+'  ↗';
 if(tab==='templates')for(const b of $('templates').querySelectorAll('button'))b.classList.toggle('current',scene.title===b.title);
 inspector();if(tab==='layers')layers();if(!$('ledger').hidden)ledger();
}
function popup(entries,x,y){
 const m=$('menu');m.replaceChildren();m.hidden=false;
 for(const [label,fn] of entries)button(tr(label),attempt(()=>{m.hidden=true;return fn()}),m);
 m.style.left=Math.max(5,Math.min(x,innerWidth-m.offsetWidth-6))+'px';
 m.style.top=Math.max(5,Math.min(y,innerHeight-m.offsetHeight-6))+'px';
}
hooks.update=update;hooks.dismiss=dismiss;
hooks.context=e=>popup([['copy','Copy|复制'],['paste','Paste|粘贴'],['duplicate','Duplicate|创建副本'],['group','Group|组合'],['ungroup','Ungroup|取消组合'],['front','Bring to front|置顶'],['back','Send to back|置底'],['lock','Lock|锁定'],['delete','Delete|删除']].map(([k,label])=>[label,()=>command(k)]),e.clientX,e.clientY);
document.addEventListener('pointerdown',e=>{
 if(!e.target.closest('#menu'))$('menu').hidden=true;
 if(!e.target.closest('#ledger,#credits'))$('ledger').hidden=true;
});
function validProject(doc){
 if(doc?.schema!=='biofig/1'||!Array.isArray(doc.items)||doc.items.length>1500||!Number.isInteger(doc.preset)||!presets[doc.preset]||typeof doc.title!=='string')throw Error('Invalid project');
 const ids=new Set();
 function read(n,depth=0){
   if(depth>32||ids.size>=1500||ids.has(n.id))throw Error('Invalid group or duplicate ID');
   ids.add(n.id);
   const types=['group',...Object.keys(brushes),'arrow','asset','badge','pill','text','ellipse','rect'];
   if(!types.includes(n.type))throw Error('Unknown object');
   const out={type:n.type};
   for(const k of ['r','fx','fy','opacity','sw',...(isLine(n)?['x1','x2','y1','y2','bend']:['x','y','w','h']),...(n.type==='text'?['fs']:[])]){
     if(!Number.isFinite(n[k])||Math.abs(n[k])>1e7)throw Error('Invalid geometry');out[k]=n[k];
   }
   if(n.type==='group'){
     if(!Array.isArray(n.children)||n.children.length<2)throw Error('Invalid members');
     out.children=n.children.map(child=>read(child,depth+1));
   }
   for(const k of isBrush(n)?['thickness','period']:n.type==='group'?['scale']:[]){
     if(!(Number.isFinite(n[k])&&n[k]>0&&n[k]<=1e7))throw Error('Invalid scale');
     out[k]=n[k];
   }
   for(const k of ['hidden','locked','italic','bold','dash'])if(k in n)out[k]=!!n[k];
   for(const k of ['stroke','fill','tint'])if(k in n){
     if(!/^(none|#[0-9a-f]{6})$/i.test(n[k])||(n[k]==='none'&&(k==='tint'||isBrush(n))))throw Error('Invalid color');out[k]=String(n[k]);
   }
   for(const k of ['text','font','label'])if(k in n)out[k]=String(n[k]);
   if(n.type==='text'&&n.measure)out.measure=true;
   if(n.type==='text')out.align=['start','end','middle'].includes(n.align)?n.align:'middle';
   if(n.type==='arrow')for(const k of ['head','tail'])out[k]=['arrow','tbar','dot','none'].includes(n[k])?n[k]:'none';
   if(n.type==='asset'){
     if(!(n.w>0&&n.h>0))throw Error('Invalid icon dimensions');
     if(Number.isInteger(n.icon_id))out.icon_id=n.icon_id;
     if(n.svg)out.svg=cleanSVG(n.svg).svg;
     else if(/^data:image\/png;base64,[a-zA-Z0-9+/=]+$/.test(n.png))out.png=String(n.png);
     else if(!out.icon_id)throw Error('Invalid image');
     out.asset={};for(const k of ['source','name','author','license','url','path'])if(k in n.asset)out.asset[k]=String(n.asset[k]);
     if(typeof out.asset.license!=='string')throw Error('Missing license');
   }
   if(typeof n.id!=='string'||!/^n\d+-\d+$/.test(n.id))throw Error('Invalid ID');
   out.id=n.id;return out;
 }
 return doc.items.map(n=>read(n));
}
// Resolve only indexed references. Never fetch a URL supplied by a project.
async function resolveIcon(n){
 await catalogReady;
 const item=catalog[n.icon_id-1];
 if(!item||item.id!==n.icon_id||(n.asset&&n.asset.path!==(item.path||item.url)))throw Error('Unknown icon reference');
 const result=await asset(item,{x:n.x,y:n.y},Math.max(n.w,n.h));
 const factor=Math.min(n.w/result.w,n.h/result.h);
 result.w*=factor;result.h*=factor;
 return result;
}
let loadToken=0;
function replaceCanvas(title,items,preset=0){
 loadToken++;
 size(preset);scene.items=items;scene.title=title;view.sel=[];
 dismiss();tool('select');fit();record();
}
async function openProject(doc){
 const ticket=++loadToken,items=validProject(doc);
 await Promise.all(leaves(items).map(async n=>{
   if(n.type==='asset'&&!n.svg&&!n.png)Object.assign(n,await resolveIcon(n));
   if(n.measure){measureText(n);delete n.measure}
 }));
 if(ticket===loadToken)replaceCanvas(doc.title,items,doc.preset);
}
$('project').onchange=attempt(async e=>{
 const file=e.target.files[0];e.target.value='';if(!file)return;
 await openProject(JSON.parse(await file.text()));
});
let layouts;
async function templateShelf(){
 const panel=$('templates');
 layouts??=await loadTemplates();
 panel.replaceChildren();
 for(const [key,layout] of Object.entries(layouts)){
   const card=button('',attempt(async()=>{
     const ticket=++loadToken;
     card.disabled=true;
     try{
       const rows=await instantiate(layout,resolveIcon);
       if(ticket===loadToken){
         replaceCanvas(layout.title,rows);
       }
     }finally{card.disabled=false}
   }),panel,layout.title);
   card.dataset.template=key;
   card.innerHTML='<span class="mini"></span><strong>'+esc(zh?layout.zh:layout.title)+'</strong>';
   card.classList.toggle('current',scene.title===layout.title);
   instantiate(layout,resolveIcon).then(rows=>{
     card.firstChild.innerHTML=thumbnail(rows);
     card.dataset.ready='true';
   }).catch(()=>{card.firstChild.textContent=tr('Click to retry|点击重试')});
 }
}
const draftKey='fig-audit.biofig/1.draft';
let dirty=false,saveTimer;
function projectJSON(){return JSON.stringify({schema:'biofig/1',...scene})}
function saveDraft(){
 if(!dirty)return;
 try{
   localStorage.setItem(draftKey,projectJSON());dirty=false;
   $('restore').hidden=false;
   $('saveState').textContent=tr('Saved locally|已存本机');
 }catch{
   $('saveState').textContent=tr('Save failed · export file|保存失败，请导出');
 }
}
function scheduleSave(){
 dirty=true;loadToken++;clearTimeout(saveTimer);
 $('saveState').textContent=tr('Saving…|保存中…');
 saveTimer=setTimeout(saveDraft,400);
}
function flush(){
 if(document.activeElement=== $('inline')||document.activeElement===$('title'))document.activeElement.blur();
 saveDraft();
}
window.addEventListener('pagehide',flush);
document.addEventListener('visibilitychange',()=>{if(document.hidden)flush()});
$('restore').onclick=attempt(async()=>{
 const raw=localStorage.getItem(draftKey);
 if(raw)await openProject(JSON.parse(raw));
});
$('blank').onclick=()=>{
 // Keep the previous draft recoverable until the first real edit.
 flush();
 replaceCanvas('Untitled figure',[]);
 clearTimeout(saveTimer);dirty=false;$('saveState').textContent='';
};
$('mobileFit').onclick=()=>{dismiss();requestAnimationFrame(fit)};
$('export').onclick=()=>{
 const name=scene.title.replace(/[\\/:*?"<>|]/g,'-');
 const png=async dpi=>{message(tr('Rendering…|渲染中…'));download(await raster(scene,dpi),name+'-'+dpi+'dpi.png','image/png');$('toast').hidden=true};
 popup([
  ['Editable SVG|可编辑 SVG',()=>download(serialize(scene),name+'.svg','image/svg+xml')],
  ['PNG · 300 DPI',()=>png(300)],['PNG · 600 DPI',()=>png(600)],
  ['Save .biofig.json|保存 .biofig.json',()=>download(projectJSON(),name+'.biofig.json','application/json')],
  ['Open .biofig.json|打开 .biofig.json',()=>$('project').click()],
  ['Copy attribution|复制双语署名',copy]
 ],innerWidth-222,57);
};
async function upload(files,p){
 for(const f of files){
   if(f.size>20000000)throw Error('20 MB maximum');
   let svg,ratio,png,credit;
   if(/\.png$/i.test(f.name)){
     const bytes=new Uint8Array(await f.slice(0,8).arrayBuffer());
     if(bytes.join(',')!=='137,80,78,71,13,10,26,10')throw Error('Invalid PNG');
     png=await new Promise((ok,fail)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result);reader.onerror=fail;reader.readAsDataURL(new Blob([f],{type:'image/png'}))});
     const img=new Image();img.src=png;await img.decode();ratio=img.width/img.height;
   }else if(/\.svg$/i.test(f.name))({svg,ratio,credit}=cleanSVG(await f.text()));
   else throw Error('SVG / PNG only');
   insert([{type:'asset',...p,w:Math.min(480,360*ratio),h:Math.min(360,480/ratio),svg,png,
     asset:{name:f.name,source:'Local upload',license:'Unknown',author:'',url:'',...credit}}]);
   p={x:p.x+25,y:p.y+25};
 }
 dismiss();
}
$('upload').onclick=()=>$('files').click();
$('files').onchange=attempt(async e=>{const files=Array.from(e.target.files);e.target.value='';await upload(files,center())});
$('stage').ondragover=e=>e.preventDefault();
$('stage').ondrop=attempt(async e=>{
 e.preventDefault();const id=e.dataTransfer.getData('application/x-bioicon'),p=position(e);
 if(id)await place(catalog[+id-1],p);
 else await upload(e.dataTransfer.files,p);
});


$('example').disabled=true;
$('example').onclick=attempt(async()=>{
 const b=$('example');b.disabled=true;
 try{
   message(tr('Loading Bioicons…|载入 Bioicons…'));
   const s=Math.min(scene.w/1280,scene.h/720),offset=(scene.h-720*s)/2;
   const point=(x,y)=>({x:x*s,y:y*s+offset});
   const text=(x,y,str,fs,color,bold=true)=>{
     const n={...shape('text',0,0),...point(x,y),text:str,fs:fs*s,bold,fill:color};
     measureText(n);return n;
   };
   const titles=['Dendritic cell','Helper T cell','B cell','Antibody'];
   const icons=await Promise.all([555,674,545,544].map((id,i)=>asset(catalog[id-1],point(175+310*i,343),[210,172,177,156][i]*s)));
   const rows=[text(640,91,'Adaptive immune response',49,'#1c344f'),
     text(640,151,'Antigen presentation  ·  T cell help  ·  Antibody production',25,'#587087',false)];
   for(let i=0;i<4;i++){
     const x=175+310*i;
     rows.push(icons[i],text(x,520,titles[i],30,'#223b52'));
     if(i<3)rows.push(arrow((x+113)*s,343*s+offset,(x+204)*s,343*s+offset));
   }
   rows.push(text(640,636,'Simplified pathway   /   Bioicons · Servier   /   CC BY 3.0',21,'#587087',false));
   if(!scene.items.length){scene.title='Adaptive immune response';insert(rows);select([])}
   $('toast').hidden=true;
 }finally{b.disabled=false}
});
function language(){
 document.documentElement.lang=zh?'zh-Hans':'en';
 $('language').textContent=zh?'EN':'中文';
 for(const el of document.querySelectorAll('[data-t]'))el.textContent=tr(el.dataset.t);
 for(const el of document.querySelectorAll('[data-icon]')){
   el.querySelector('svg')?.remove();el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon));
 }
 $('tools').replaceChildren();
 for(const [k,label,key] of [['select','Select|选择','V'],['text','Text|文字','T'],['arrow','Arrow|箭头','A'],['inhibit','Inhibit|抑制','I'],['rect','Rectangle|矩形','R'],['ellipse','Ellipse|椭圆','O']]){
   const b=button('',()=>{dismiss();tool(k)},$('tools'),tr(label)+' · '+key);
   b.dataset.tool=k;b.innerHTML=icon(k)+(k==='select'?tr(label):'');
 }
 const quick=button(tr('Brush ▾|画笔 ▾'),e=>{
   const r=e.currentTarget.getBoundingClientRect();
   popup(Object.entries(brushes).map(([k,[label]])=>[label,()=>{dismiss();tool(k)}]),r.left,r.bottom+4);
 },$('tools'),tr('Biological brushes|生物画笔')+' · B');
 quick.id='brushMenu';
 tool(view.tool);tabs(tab);shapes();if(catalog.length)filters();update();
}
$('language').onclick=()=>{zh=!zh;language()};
presets.forEach(([name,w,h,u],i)=>$('preset').add(new Option(name+' · '+(u==='px'?w+' × '+h:w+' mm'),i)));
$('snap').classList.add('active');
size(0);language();fit();record();
hooks.changed=scheduleSave;
try{$('restore').hidden=!localStorage.getItem(draftKey)}
catch{$('saveState').textContent=tr('Storage unavailable|本机存储不可用')}
const catalogReady=initCatalog();
catalogReady.catch(err=>message(err.message));
