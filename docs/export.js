// Untrusted artwork is never mounted directly. Copy static SVG geometry into a fresh tree.
export const NS='http://www.w3.org/2000/svg';
export const esc=v=>String(v).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[k]));
const tags=new Set('svg g defs path rect line polyline polygon ellipse circle text tspan linearGradient radialGradient stop clipPath mask marker pattern symbol use filter feGaussianBlur feOffset feBlend feColorMatrix title desc'.split(' '));
const attrs=new Set(('x y dx dy x1 x2 y1 y2 width height cx cy r rx ry fx fy d points transform viewBox preserveAspectRatio fill fill-rule fill-opacity stroke stroke-width stroke-opacity stroke-dasharray stroke-dashoffset stroke-linecap stroke-linejoin stroke-miterlimit opacity color clip-path clip-rule clipPathUnits mask maskUnits maskContentUnits gradientUnits gradientTransform spreadMethod offset stop-color stop-opacity font-family font-size font-weight font-style text-anchor textLength lengthAdjust baseline-shift dominant-baseline letter-spacing marker-start marker-mid marker-end markerUnits markerWidth markerHeight refX refY orient patternUnits patternTransform patternContentUnits vector-effect display visibility filter in in2 result stdDeviation type values mode').split(' '));

export function cleanSVG(raw){
 if(raw.length>12000000||/<!ENTITY|<\?xml-stylesheet/i.test(raw))throw Error('Unsupported SVG declarations');
 const doc=new DOMParser().parseFromString(raw.replace(/<!DOCTYPE[^>]*>/i,''),'image/svg+xml');
 const root=doc.documentElement;
 if(root.localName!=='svg'||doc.querySelector('parsererror'))throw Error('Invalid SVG');
 const list=[...root.querySelectorAll('*')];
 if(list.length>60000)throw Error('SVG too complex');
 const ids=new Map(),css=[];
 for(const el of list){
   if(el.id&&tags.has(el.localName)){
     if(ids.has(el.id))throw Error('Duplicate SVG ID');
     ids.set(el.id,'local'+ids.size);
   }
   if(el.localName==='style'){
     for(const m of el.textContent.matchAll(/([^{}]+)\{([^{}]+)\}/g)){
       for(const sel of m[1].split(','))if(/^[.#]?[\w-]+$/.test(sel.trim()))css.push([sel.trim(),m[2]]);
     }
   }
 }
 if(css.length*list.length>5000000)throw Error('Too many style rules');
 const ref=id=>ids.get(id);
 function copy(el,depth){
   if(depth>90)throw Error('SVG too deep');
   const tag=el.localName;
   const out=document.createElementNS(NS,tag);
   if(el.id&&ref(el.id))out.id=ref(el.id);
   function set(k,val){
     let v=val.trim();
     if(k==='href'){
       if(v.startsWith('#')&&ref(v.slice(1))&&['linearGradient','radialGradient','pattern','use'].includes(tag))
         out.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#'+ref(v.slice(1)));
       return;
     }
     if(!attrs.has(k)||/[\\@{};]/.test(v)||v.includes('/*'))return;
     if(/url\s*\(/i.test(v)){
       const match=v.match(/^url\(\s*['"]?#([^'"\s)]+)['"]?\s*\)$/i);
       if(!match||!ref(match[1]))return;
       v='url(#'+ref(match[1])+')';
     }
     out.setAttribute(k,v);
   }
   function style(s){
     for(const pair of s.split(';')){
       const i=pair.indexOf(':');
       if(i>0)set(pair.slice(0,i).trim(),pair.slice(i+1));
     }
   }
   for(const a of el.attributes)set(a.localName,a.value);
   for(const [selector,body] of css){
     if(selector==='.'||selector==='#')continue;
     if(selector[0]==='.'?el.classList.contains(selector.slice(1)):selector[0]==='#'?el.id===selector.slice(1):tag===selector)style(body);
   }
   style(el.getAttribute('style')||'');
   for(const child of el.childNodes){
     if(child.nodeType===1&&tags.has(child.localName))out.append(copy(child,depth+1));
     else if([3,4].includes(child.nodeType)&&['text','tspan','title','desc'].includes(tag))out.append(document.createTextNode(child.textContent));
   }
   return out;
 }
 const svg=copy(root,0);
 // An unsupported parent may have removed a referenced definition.
 const actual=new Set(Array.from(svg.querySelectorAll('[id]'),node=>node.id));
 for(const el of svg.querySelectorAll('*'))for(const attr of [...el.attributes]){
   const target=attr.localName==='href'?attr.value.slice(1):attr.value.match(/^url\(#(.+)\)$/)?.[1];
   if(target&&!actual.has(target))el.removeAttributeNode(attr);
 }
 if(!svg.querySelector('path,rect,line,circle,ellipse,polygon,polyline,text,use'))throw Error('No supported vector shapes');
 let box=(root.getAttribute('viewBox')||'').trim().split(/[\s,]+/).map(Number);
 if(box.length!==4)box=[0,0,parseFloat(root.getAttribute('width'))||100,parseFloat(root.getAttribute('height'))||100];
 if(!box.every(Number.isFinite)||box[2]<=0||box[3]<=0)throw Error('Invalid viewBox');
 svg.setAttribute('viewBox',box.join(' '));
 for(const attr of ['id','width','height','x','y','preserveAspectRatio'])svg.removeAttribute(attr);
 const meta=list.filter(el=>el.closest('metadata'));
 const value=el=>(el.getAttributeNS('http://www.w3.org/1999/02/22-rdf-syntax-ns#','resource')||el.textContent).trim().slice(0,800);
 const pick=name=>meta.filter(el=>el.localName===name).map(value).filter(Boolean);
 const terms=new Set([...pick('license'),...pick('rights')].map(s=>{
   const m=s.match(/creativecommons\.org\/licenses\/(by(?:-sa)?)\/([34]\.0)(?:\/|$)/i)||s.match(/^CC (BY(?:-SA)?) ([34]\.0)$/i);
   if(m)return 'CC '+m[1].toUpperCase()+' '+m[2];
   if(/creativecommons\.org\/publicdomain\/zero\/1\.0\/|^CC0(-1.0)?$/i.test(s))return 'CC0';
   return 'Unknown';
 }));
 const credit={author:pick('creator').join(', '),url:pick('source')[0]||'',license:terms.size===1?[...terms][0]:'Unknown'};
 return {svg:new XMLSerializer().serializeToString(svg),ratio:box[2]/box[3],credit};
}

// Map solid paints (including gradient stops) from the original on each edit.
// Keep HSL lightness and alpha. Never rewrite path data, text or local URL refs.
const colors=document.createElement('canvas').getContext('2d');
function hsl(rgb){
 const [r,g,b]=rgb.map(x=>x/255),hi=Math.max(r,g,b),lo=Math.min(r,g,b),d=hi-lo,l=(hi+lo)/2;
 const h=!d?0:hi===r?(g-b)/d:hi===g?2+(b-r)/d:4+(r-g)/d;
 return [(h*60+360)%360,d?d/(1-Math.abs(2*l-1)):0,l];
}
const bytes=hex=>hex.slice(1).match(/../g).map(x=>parseInt(x,16));
function recolor(svg,target){
 const [h,s]=hsl(bytes(target)),cache=new Map();
 const root=new DOMParser().parseFromString(svg,'image/svg+xml').documentElement;
 function paint(v){
   if(cache.has(v))return cache.get(v);
   if(!/^(#[0-9a-f]{3,8}|[a-z]+|(?:rgb|hsl)a?\([0-9.,% /+-]+\))$/i.test(v)||!CSS.supports('color',v)||/^(currentcolor|inherit|unset|initial)$/i.test(v))return v;
   colors.fillStyle=v;
   const normalized=colors.fillStyle;
   const [r,g,b,a=1]=normalized.startsWith('#')?bytes(normalized):normalized.match(/[0-9.]+/g).map(Number);
   const [,sat,l]=hsl([r,g,b]);
   // Convert back to sRGB hex for editors without CSS HSL support.
   const channel=n=>{
     const k=(n+h/30)%12,amplitude=s*(.62+.38*sat)*Math.min(l,1-l);
     return Math.round(255*(l-amplitude*Math.max(-1,Math.min(k-3,9-k,1))));
   };
   const rgb=[0,8,4].map(channel);
   const value=a===1?'#'+rgb.map(v=>v.toString(16).padStart(2,'0')).join(''):'rgba('+[...rgb,a].join(',')+')';
   cache.set(v,value);return value;
 }
 for(const el of [root,...root.querySelectorAll('[fill],[stroke],[stop-color],[color]')])
   for(const k of ['fill','stroke','stop-color','color'])if(el.hasAttribute(k))el.setAttribute(k,paint(el.getAttribute(k)));
 return new XMLSerializer().serializeToString(root);
}
export function inlineArtwork(n){
 const prefix=n.id+'-';
 const svg=(n.tint?recolor(n.svg,n.tint):n.svg).replace(/( id="|xlink:href="#|url\(#)local(\d+)/g,(_,lead,v)=>lead+prefix+v);
 return svg.replace('<svg ', '<svg x="-0.5" y="-0.5" width="1" height="1" preserveAspectRatio="none" ');
}
export function download(data,name,type){
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([data],{type}));a.download=name;
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
export function leaves(items){
 return items.flatMap(n=>n.children?leaves(n.children):[n]);
}
export function sources(items){
 return leaves(items).filter(n=>n.asset).map(n=>({...n.asset,node_id:n.id,modified:!!n.tint||n.asset.modified||false}));
}
export function attribution(items){
 const unique=new Map();
 for(const a of sources(items))unique.set(JSON.stringify([a.name,a.author,a.source,a.license,a.url,a.modified]),a);
 const rows=[...unique.values()];
 const todo=key=>'[TODO: verify '+key+']';
 function line(a,zh){
   const by=[a.name,a.author||todo('author'),a.source,a.license&&a.license!=='Unknown'?a.license:todo('license'),a.url||todo('source URL')];
   if(/^CC BY(-SA)? [34]\.0$/.test(a.license))by.push('https://creativecommons.org/licenses/'+(a.license.includes('-SA')?'by-sa':'by')+'/'+a.license.slice(-3)+'/');
   if(a.modified)by.push(zh?'已改编':'adapted');
   if(['MIT','BSD'].includes(a.license))by.push(todo('full copyright and license notice'));
   if(a.license.includes('BY-SA'))by.push(todo('ShareAlike'));
   return by.join(' · ');
 }
 const authors=[...new Set(rows.map(a=>a.author||todo('author')))].join(', ');
 return ['Figure legend',...rows.map(a=>line(a,false)),'','Acknowledgements','Illustrations by '+authors+'.','','图注',...rows.map(a=>line(a,true)),'','致谢','感谢 '+authors+' 提供插图。'].join('\n');
}
export function serialize(state){
 const art=document.getElementById('art').cloneNode(true);
 art.removeAttribute('id');
 art.setAttribute('width',state.width+state.unit);
 art.setAttribute('height',state.height+state.unit);
 art.querySelectorAll('[data-hit]').forEach(n=>n.remove());
 art.querySelectorAll('[data-id]').forEach(n=>{n.removeAttribute('data-id');n.removeAttribute('pointer-events')});
 const ledger=document.createElementNS(NS,'metadata');
 ledger.id='fa-ledger';
 ledger.textContent=JSON.stringify({schema:'fig-audit.scene/1',title:state.title,assets:sources(state.items.filter(n=>!n.hidden))});
 const title=document.createElementNS(NS,'title');title.textContent=state.title;
 const bg=document.createElementNS(NS,'rect');
 bg.setAttribute('width','100%');bg.setAttribute('height','100%');bg.setAttribute('fill','#ffffff');
 art.prepend(title,ledger,bg);
 return new XMLSerializer().serializeToString(art);
}

// Canvas.toBlob defaults to 96 DPI. Replace or add the PNG pHYs chunk and its CRC.
function physical(bytes,dpi){
 const chunk=new Uint8Array(21),v=new DataView(chunk.buffer);
 v.setUint32(0,9);v.setUint32(4,0x70485973);
 for(const i of [8,12])v.setUint32(i,Math.round(dpi/.0254));
 chunk[16]=1;
 let crc=-1;
 for(const b of chunk.slice(4,17)){
   crc^=b;
   for(let bit=0;bit<8;bit++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);
 }
 v.setUint32(17,~crc);
 const view=new DataView(bytes.buffer),parts=[bytes.slice(0,33),chunk];
 for(let i=33;i<bytes.length;){
   const end=i+12+view.getUint32(i);
   if(view.getUint32(i+4)!==0x70485973)parts.push(bytes.slice(i,end));
   i=end;
 }
 return new Blob(parts,{type:'image/png'});
}
export async function raster(state,dpi){
 const canvas=document.createElement('canvas'),scale=dpi/(state.unit==='mm'?25.4:96);
 canvas.width=Math.round(state.width*scale);canvas.height=Math.round(state.height*scale);
 const img=new Image(),url=URL.createObjectURL(new Blob([serialize(state)],{type:'image/svg+xml'}));
 try{
   img.src=url;await img.decode();
   canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
   const png=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
   if(!png)throw Error('Canvas memory limit. Try 300 DPI.');
   return physical(new Uint8Array(await png.arrayBuffer()),dpi);
 }finally{URL.revokeObjectURL(url);canvas.width=canvas.height=0}
}
