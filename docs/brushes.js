// All distances in scene units. Sample the quadratic by arc length so bends do
// not compress lipid heads or stretch the helix at the ends of the stroke.
export const brushes={
 bilayer_brush:['Phospholipid bilayer|磷脂双分子层','#2389ac',48,14],
 dna_brush:['DNA double helix|DNA 双螺旋','#525bc2',48,100],
 vessel_brush:['Blood vessel|血管','#bd4059',64,88],
 rna_brush:['RNA strand|RNA 链','#108d81',34,80]
};
export const isBrush=n=>Object.hasOwn(brushes,n.type);
export const isLine=n=>n.type==='arrow'||isBrush(n);
export function brush(type,x1,y1,x2,y2,bend=0){
 const [,stroke,thickness,period]=brushes[type];
 return {type,x1,y1,x2,y2,bend,stroke,thickness,period};
}
const fmt=x=>+x.toFixed(2);
const mix=(hex,f)=>'#'+hex.slice(1).match(/../g).map(h=>Math.round(parseInt(h,16)*(1-Math.abs(f))+255*Math.max(0,f)).toString(16).padStart(2,'0')).join('');
export function brushArt(n){
 const {x1,y1,x2,y2,bend,stroke:c,thickness:w}=n;
 const dx=x2-x1,dy=y2-y1,L=Math.hypot(dx,dy);
 if(L<.01)return '';
 const u=dx/L,v=dy/L,table=[0];
 for(let i=1;i<=128;i++)table.push(table[i-1]+Math.hypot(L,4*bend*(1-(2*i-1)/128))/128);
 const length=table[128],count=Math.max(1,Math.min(400,Math.round(length/n.period))),step=length/count;
 function sample(s){
   let a=0,b=128;
   while(b-a>1){const m=(a+b)>>1;if(table[m]>s)b=m;else a=m}
   const t=(a+(s-table[a])/(table[b]-table[a]))/128,h=4*bend*t*(1-t);
   const angle=Math.atan2(v,u)+Math.atan2(4*bend*(1-2*t),L);
   const x=x1+dx*t-v*h,y=y1+dy*t+u*h;
   return {at:r=>fmt(x-r*Math.sin(angle))+' '+fmt(y+r*Math.cos(angle)),
     transform:'translate('+fmt(x)+' '+fmt(y)+') rotate('+fmt(angle*180/Math.PI)+')'};
 }
 const pale=mix(c,.65),dark=mix(c,-.28),light=mix(c,.36);
 const axis='M'+x1+' '+y1+'Q'+[(x1+x2)/2-2*bend*v,(y1+y2)/2+2*bend*u,x2,y2].join(' ');
 const out=[`<path data-hit="" d="${axis}" fill="none" stroke="transparent" stroke-width="${Math.max(18,w)}"/>`];
 const line=(d,color,size)=>out.push(`<path d="${d}" stroke="${color}" stroke-width="${fmt(size)}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`);
 if(n.type==='bilayer_brush'){
   const r=Math.min(w*.14,step*.46),id='head-'+n.id;
   out.push(`<defs><radialGradient id="${id}" cx=".34" cy=".28" r=".76"><stop stop-color="${pale}"/><stop offset=".6" stop-color="${c}"/><stop offset="1" stop-color="${dark}"/></radialGradient></defs>`);
   line(axis,mix(c,.89),w*.62);
   for(let i=0;i<count;i++){
     out.push(`<g transform="${sample((i+.5)*step).transform}">`);
     for(const side of [-1,1]){
       const y=side*(w/2-r),d=r*.43;
       line(`M${-d} ${y} L${-d} ${side*w*.065} M${d} ${y} L${d*1.55} ${y*.55} L${d*.65} ${side*w*.065}`,light,d*.84);
       out.push(`<circle cy="${y}" r="${r}" fill="url(#${id})"/>`);
     }
     out.push('</g>');
   }
 }else if(n.type==='vessel_brush'){
   for(const [factor,col] of [[1,dark],[.95,c],[.86,light],[.76,pale],[.68,c],[.61,mix(c,.73)],[.48,mix(c,.82)]])line(axis,col,w*factor);
   for(let i=0;i<count;i++)for(const j of [-1,1]){
     out.push(`<ellipse transform="${sample((i+(j===1 ? .25 : .75))*step).transform}" cy="${j*w*.41}" rx="${Math.min(step*.19,w*.21)}" ry="${w*.045}" fill="${dark}"/>`);
   }
 }else{
   const dna=n.type==='dna_brush';
   for(let k=0;k<count*2;k++){
     const strands=['',''];
     for(let j=0;j<=16;j++){
       const phase=k+j/16,p=sample(phase*step/2),r=Math.sin(phase*Math.PI)*w*.39;
       if(j%4===2)line('M'+p.at(r)+'L'+p.at(dna?-r:r-w*.23),j%8===2?light:mix(c,-.1),w*.064);
       strands[0]+=(j?'L':'M')+p.at(r);strands[1]+=(j?'L':'M')+p.at(-r);
     }
     if(dna){
       // Keep each strand's color stable, alternating which passes in front.
       for(const j of k%2?[1,0]:[0,1])line(strands[j],j?dark:light,w*.14);
     }
     else line(strands[0],c,w*.14);
   }
 }
 return `<g data-brush="${n.type}">${out.join('')}</g>`;
}
