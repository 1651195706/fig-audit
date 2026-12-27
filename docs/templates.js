// Shared layout data with the Python bridge. A preview is a detached render,
// never the object inserted into the document or the undo history.
import {base,uid,shape,arrow,measureText,content} from './canvas.js';
import {brush,isBrush} from './brushes.js';

export async function loadTemplates(){
 const response=await fetch('templates.json');
 if(!response.ok)throw Error('Template catalog unavailable');
 return response.json();
}

export async function instantiate(layout,resolve){
 return Promise.all(layout.items.map(async spec=>{
   let defaults;
   if(spec.type==='asset')defaults=await resolve(spec);
   else if(spec.type==='arrow')defaults=arrow();
   else if(isBrush(spec))defaults=brush(spec.type);
   else if(spec.type==='text')defaults=shape('text');
   else throw Error('Unsupported template object');
   const n={...base,...defaults,...spec,id:uid()};
   if(n.type==='asset')Object.assign(n,{w:defaults.w,h:defaults.h});
   if(n.type==='text')measureText(n);
   return n;
 }));
}

export function thumbnail(rows){
 const groups=rows.map(n=>{
   const transform=n.x==null?'':`translate(${n.x} ${n.y}) rotate(${n.r})`;
   return `<g transform="${transform}">${content(n)}</g>`;
 });
 return `<svg viewBox="0 0 1280 720" aria-hidden="true">${groups.join('')}</svg>`;
}
