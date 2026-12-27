"""Self-contained browser client. User values enter text nodes or form values only."""
from . import studio_web

PAGE = r"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>fig-audit · 投稿工作台</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f6;color:#163446;font:15px/1.6 system-ui,sans-serif}
main{max-width:1180px;padding:24px;margin:auto}header,.bar,.flex{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
header{justify-content:space-between;padding-bottom:16px;border-bottom:1px solid #cfdddf}header b{font-size:23px;letter-spacing:-1px}
small,.muted{color:#526675}h1{font-size:clamp(25px,4vw,38px);line-height:1.2;margin:26px 0 10px}
h2{margin:12px 0;font-size:20px}h3{margin:6px 0}p{margin:6px 0 14px}
section,details{border:1px solid #d9e3e5;border-radius:14px;background:white;padding:18px;margin:14px 0;overflow-wrap:anywhere}
details{padding:12px}summary{cursor:pointer;color:#095e59;font-weight:650}
label{display:block;font-size:13px;color:#425b68}input,select,textarea,button,a{font:inherit;border:1px solid #c6d5da;background:white;color:#153e50;border-radius:8px;padding:9px 11px}
input:not([type=checkbox]),textarea,select{width:100%;min-width:0;display:block}input[type=checkbox]{accent-color:#06756a}
textarea{min-height:100px}button,a{cursor:pointer;text-decoration:none;font-weight:550;font-size:14px}
button:hover,a:hover{border-color:#047468;background:#edfaf6}button:disabled{opacity:.55;cursor:wait}
.primary,button.active,.primary:hover{background:#086b61;color:white;border-color:#086b61}
.grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));align-items:end}
.bar{margin:12px 0}.bar label{flex:auto}.accent{color:#00756a;font-weight:600}
#message{margin:8px 0;color:#97511c}fieldset{border:0;padding:0;min-width:0;margin:0}
table{width:100%;border-collapse:collapse;table-layout:fixed}td,th{text-align:left;padding:12px 8px;border-bottom:1px solid #dce5ea;vertical-align:top}
th:first-child{width:24%}td:first-child{background:#f7fafb}td label{margin:4px 0}td details{background:#fbfcfd}
iframe{width:100%;height:78vh;border:1px solid #ccdadd;border-radius:14px}code{font-size:12px}
#downloads{overflow-wrap:anywhere}#results{scroll-margin:14px}footer{font-size:13px;padding:20px 0}
@media(max-width:680px){main{padding:14px}section{padding:11px}thead{display:none}table,tbody,tr,td{display:block;width:100%}.bar>*{flex-grow:1}td{padding:10px 0}td:first-child{padding:9px}.grid{grid-template-columns:1fr}button{padding:10px}}
""" + studio_web.CSS + r"""</style></head><body><main>
<header><b>fig-audit <small> / Studio</small></b><span class="accent">● 本机处理 · Local only</span></header>
<h1>科学绘图与投稿核对 <small>Scientific Figure Studio</small></h1>
<p class="muted">先检查来源与许可，再把报告交给合作者。 Review sources and publication records before sharing.</p>
<div class="bar"><button id="studioTab">绘图 · Studio</button><button id="single">单稿预检 · Preflight</button><button id="pair">修订对比 · R0 → R1</button></div>
""" + studio_web.BODY + r"""
<div id="reviewPane"><fieldset id="controls">
<section><h2>01　载入图件 / Load submission</h2>
<div id="paths"></div>
<div class="bar"><button class="primary" id="load">读取本地资料 · Load</button><button id="demo">体验示例 · Load demo</button></div>
<small>仅输入本机文件夹或清单路径。优先使用目录中的 manifest.json。 Enter local paths. A manifest in the folder takes precedence.</small>
</section>
<div id="editor"></div>
<div class="bar" id="actions" hidden></div>
</fieldset>
<p role="status" id="message"></p>
<div id="results" hidden>
<h2>03　核对结果 / Review</h2>
<div id="downloads" class="bar"></div>
<details><summary>图注和致谢 / Figure Legend &amp; Acknowledgements</summary>
<textarea readonly id="credits" aria-label="Attribution draft"></textarea>
<button id="copy">复制草稿 · Copy draft</button></details>
<iframe sandbox title="离线报告 / Offline report" id="report"></iframe>
</div>
</div><footer>不鉴定 AI，不提供法律意见、授权批准或发表保证。 No AI detection, legal advice, rights clearance or publication guarantee.</footer>
</main><script>
'use strict';
const $=id=>document.getElementById(id);
let pair=false, entries=[], urls=[];
const tools=['BioRender','BioGDP','Figdraw','Illustrator','Inkscape','PowerPoint','Bioicons','NIH BioArt','Servier','SciDraw','Unknown'];
const tiers=['Academic','Individual','Institutional','Team','Free','Free trial','Undergraduate','Unknown'];
const licenses=['CC0','CC BY 3.0','CC BY 4.0','CC BY-SA 3.0','CC BY-SA 4.0','MIT','BSD-2-Clause','BSD-3-Clause','BioRender publication','BioGDP','Figdraw','Public Domain','Original','Unknown'];
function el(tag,parent,text,cls){
  const node=document.createElement(tag);
  if(text!==undefined)node.textContent=text;
  if(cls)node.className=cls;
  parent.append(node);return node;
}
function button(parent,text,callback,cls){
  const b=el('button',parent,text,cls);b.onclick=callback;return b;
}
function clearResults(){
  $('results').hidden=true;$('report').removeAttribute('srcdoc');$('downloads').replaceChildren();
  urls.forEach(url=>URL.revokeObjectURL(url));urls=[];
}
function input(parent,label,value,update,options){
  const wrap=el('label',parent,label);
  const node=el(options?'select':'input',wrap);
  if(options){
    for(const s of new Set(['',...options,value||'']))node.add(new Option(s||'待确认 / Choose',s));
    node.add(new Option('自定义 / Custom…','__custom'));
  }
  node.value=value||'';
  node.oninput=()=>{
    clearResults();
    if(node.value==='__custom'){
      const other=input(parent,label,'',update);wrap.remove();other.focus();
    }else update(node.value);
  };
  return node;
}
function check(parent,label,value,update){
  const wrap=el('label',parent);
  const box=el('input',wrap);box.type='checkbox';box.checked=!!value;
  box.indeterminate=value===null;wrap.append(' '+label);
  box.onchange=()=>{clearResults();update(box.checked)};
}
function fields(parent,obj,items){
  const grid=el('div',parent,undefined,'grid');
  for(const [k,label,opts] of items)input(grid,label,obj[k],v=>obj[k]=v,opts);
}
function confirmMined(parent,obj){
  if(obj.provenance)el('small',parent,obj.provenance+' · 自动提取 / Extracted');
  if('needs_human_confirmation' in obj)
    check(parent,'已人工确认 / Human confirmed',!obj.needs_human_confirmation,v=>obj.needs_human_confirmation=!v);
}
function details(parent,title,open=false){
  const d=el('details',parent);el('summary',d,title);d.open=open;return d;
}
function editOne(entry,index){
  const m=entry.manifest, section=el('section',$('editor'));
  el('h2',section,'02　'+(pair?'R'+index+' · ':'')+'核对清单 / Review manifest');
  el('small',section,entry.root+' · '+m.panels.length+' panels');
  if(m.manuscript.synthetic)el('p',section,'合成示例，凭证无效 / Synthetic example only','accent');
  fields(section,m.manuscript,[['target_journal','目标期刊 / Journal'],['revision_label','版本 / Revision']]);
  el('h3',section,'凭证 / License records');
  if(!m.license_records.length)el('small',section,'未提供凭证 / No records loaded');
  for(const r of m.license_records){
    const d=details(section,r.record_id+' · '+(r.extraction_status||'Record')+' · '+r.file_path,true);
    el('code',d,'SHA-256 '+(r.sha256||'—'));
    el('p',d,[...(r.extraction_issues||[]),...(r.todos||[])].join(' '));
    fields(d,r,[['license_id','协议编号 / ID'],['license_type','许可类型 / Type'],['issued_date','签发 / YYYY-MM-DD'],['creation_date','创建 / Created'],['source_url','链接 / URL'],['figure_title','图题 / Title']]);
    confirmMined(d,r);
    el('b',d,'覆盖面板 · Covers');
    const checks=el('div',d,undefined,'flex');
    for(const p of m.panels)check(checks,p.panel_id,r.covers_panels.includes(p.panel_id),v=>{
      r.covers_panels=r.covers_panels.filter(x=>x!==p.panel_id);if(v)r.covers_panels.push(p.panel_id);
    });
  }
  const table=el('table',section),head=el('tr',el('thead',table));
  el('th',head,'面板 / Panel');el('th',head,'来源与署名 / Sources & credits');
  const body=el('tbody',table);
  for(const p of m.panels){
    const row=el('tr',body),left=el('td',row),right=el('td',row);
    el('b',left,p.panel_id);el('p',left,p.file_path);
    fields(left,p,[['figure_id','图号 / Figure'],['source_tool','工具 / Tool',tools],['plan_tier','导出档位 / Plan',tiers]]);
    if(p.format==='svg')fields(left,p,[['svg_group','组 / Group']]);
    check(left,'申报 AI / AI declared',!!p.ai_generated,v=>p.ai_generated=v);
    confirmMined(left,p);
    if(p.scan_warning)el('small',left,p.scan_warning);
    const list=el('div',right);
    function asset(a){
      const d=details(list,a.name||'素材 / Asset',true);
      fields(d,a,[['name','名称 / Name'],['source','来源 / Source'],['author','作者 / Author'],['license','许可 / License',licenses],['url','原始链接 / URL']]);
      if(a.rights)el('small',d,a.rights);
      if(a.license_candidates?.length>1)el('p',d,'多项许可 / Check candidates · '+a.license_candidates.join(', '));
      const notice=el('textarea',el('label',d,'完整声明 / Full notice'));
      notice.value=a.notice||'';notice.oninput=()=>{a.notice=notice.value;clearResults()};
      check(d,'已修改 / Modified (− 未知 unknown)',a.modified??null,v=>a.modified=v);
      confirmMined(d,a);
      button(d,'移除 / Remove',()=>{p.assets.splice(p.assets.indexOf(a),1);d.remove();clearResults()});
    }
    p.assets.forEach(asset);
    button(right,'＋ 添加素材 / Add asset',()=>{const a={modified:null};p.assets.push(a);asset(a);clearResults()});
  }
}
function setMode(both){
  pair=both;entries=[];clearResults();$('editor').replaceChildren();$('actions').replaceChildren();
  $('message').textContent='';$('paths').replaceChildren();
  $('single').classList.toggle('active',!pair);$('pair').classList.toggle('active',pair);
  for(let i=0;i<(pair?2:1);i++){
    const line=el('div',$('paths'),undefined,'bar');
    const field=input(line,(pair?'R'+i+' · ':'')+'图件目录或清单 / Folder or manifest','',()=>{});
    field.id='root'+i;field.placeholder='/path/to/figures';
    const pdf=input(line,'可选凭证目录 / Optional PDF folder','',()=>{});
    pdf.id='pdf'+i;pdf.placeholder='/path/to/licenses';
  }
}
async function api(name,obj){
  const r=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)});
  const data=await r.json();if(!r.ok)throw Error(data.error);return data;
}
async function busy(fn){
  $('controls').disabled=true;$('message').textContent='核对中 / Working…';clearResults();
  try{await fn();$('message').textContent=''}catch(e){$('message').textContent='错误 / Error · '+e.message}
  finally{$('controls').disabled=false}
}
function load(demo){
  busy(async()=>{
    let loaded=[];
    if(demo){
      const d=await api('demo',{});loaded=pair?[d.v1,d.v2]:[d.v1];
    }else for(let i=0;i<(pair?2:1);i++)
      loaded.push(await api('init',{dir:$('root'+i).value.trim(),licenses:$('pdf'+i).value.trim()}));
    entries=loaded;$('editor').replaceChildren();entries.forEach(editOne);
    const bar=$('actions');bar.hidden=false;bar.replaceChildren();
    button(bar,pair?'对比修订 / Run diff':'预检投稿 / Run preflight',run,'primary');
    entries.forEach((entry,i)=>button(bar,(pair?'R'+i+' · ':'')+'保存清单 / Save manifest',()=>{
      const url=blob('manifest.json',JSON.stringify(entry.manifest,null,2));
      const a=document.createElement('a');a.href=url;a.download='manifest.json';a.click();
    }));
    el('small',bar,'保存到对应图件目录 / Save each manifest beside its figures.');
  });
}
function blob(name,text){
  const type=name.endsWith('.html')?'text/html':name.endsWith('.json')?'application/json':'text/markdown';
  const url=URL.createObjectURL(new Blob([text],{type:type+';charset=utf-8'}));urls.push(url);return url;
}
function run(){
  busy(async()=>{
    const data=pair?await api('audit',{v1:entries[0],v2:entries[1]}):await api('preflight',{input:entries[0]});
    if(!pair)data.files['manifest.json']=JSON.stringify(entries[0].manifest,null,2);
    for(const [name,text] of Object.entries(data.files)){
      const link=el('a',$('downloads'),'↓ '+name);link.href=blob(name,text);link.download=name;
    }
    $('credits').value=data.files['attribution_draft.md'];$('report').srcdoc=data.files['report.html'];
    $('results').hidden=false;$('results').scrollIntoView();
  });
}
$('copy').onclick=async()=>{
  $('credits').select();
  try{await navigator.clipboard.writeText($('credits').value);$('copy').textContent='已复制 / Copied'}
  catch(e){$('copy').textContent='已选中，请手动复制 / Selected, copy manually'}
};
$('load').onclick=()=>load(false);$('demo').onclick=()=>load(true);setMode(false);
""" + studio_web.SCRIPT + r"""</script></body></html>"""
