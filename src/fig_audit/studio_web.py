"""Embedded Studio tab. No client framework or hosted assets."""
CSS = """
[hidden]{display:none!important}#studioGrid{display:grid;grid-template-columns:minmax(270px,324px) minmax(0,1fr);gap:16px;align-items:start}
#studioGrid section{margin:0;padding:16px;min-width:0}#studioGrid h2{margin:0 0 9px;font-size:17px}
#studioGrid label{margin:5px 0}#studioGrid .bar{gap:6px}#studioGrid input,#studioGrid select{padding:8px;font-size:14px}
#studioGrid .two{display:grid;grid-template-columns:1fr 1fr;gap:9px}
#studioGrid .wide{width:100%}#studioGrid button{font-size:13px}#studioGrid details{padding:10px 0;border:0;border-top:1px solid #e2e9ed;border-radius:0}
#stage{min-height:245px;display:grid;align-items:center;padding:16px;background-color:#e9eef1;border-radius:10px;
background-image:radial-gradient(#c5ced5 .85px,transparent .85px);background-size:15px 15px}
#liveArt{display:block;width:100%;height:auto;max-height:67vh;object-fit:contain;background:white;box-shadow:0 4px 15px #102f3e15}
#empty{text-align:center;color:#4e6775;padding:35px 8px}#studioMsg{font-weight:550;color:#8c431c;overflow-wrap:anywhere}
#lintList{max-height:220px;overflow:auto}#lintList div{border-left:3px solid #c66d35;background:#fff5ea;padding:6px 10px;margin:5px 0}
#studioRight{position:sticky;top:8px}#studioFiles{overflow-wrap:anywhere}
@media(max-width:800px){#studioGrid{display:flex;flex-direction:column}#studioGrid section{width:100%}
#studioRight{position:static;order:-1}#stage{min-height:140px}}
"""
BODY = """
<fieldset id="studioControls">
<div id="studioGrid">
<section>
<h2>画布 / Canvas</h2>
<label>模板 / Template<select id="tpl"></select></label>
<label>标题 / Title<input id="artTitle" placeholder="使用模板标题 / Default title"></label>
<div class="two"><label>药物 / Drug<input id="drug"></label><label>靶点 / Target<input id="target"></label></div>
<small>双语文字用 | 分隔 / Use English|中文 for paired labels</small>
<label>主题 / Theme<select id="theme"></select></label>
<label><input id="bilingual" type="checkbox"> 双语标签 / Bilingual labels</label>
<div class="bar"><button id="newArt" class="primary">新会话 / Create</button>
<button id="restyle" disabled>应用 / Apply</button></div>
<small>新建保留旧会话。应用只更新标题、模板文字和主题。 Create keeps previous sessions. Apply preserves positions.</small>
<label>会话 / Sessions<select id="sessions"></select></label>
<details open><summary>图形 / Components</summary>
<label>添加组件 / Library<select id="library"></select></label>
<button id="insertArt" class="wide">＋ 添加 / Add</button>
<label>选中节点 / Selected node<select id="selected"></select></label>
<div class="two"><label>X<input type="number" step="any" id="posX"></label><label>Y<input type="number" step="any" id="posY"></label></div>
<label>标签 / Label<input id="artLabel"></label>
<label>副标 / Sublabel<input id="artSub"></label>
<div class="bar"><button id="updateArt">移动与修改 / Update</button><button id="deleteArt">删除 / Remove</button></div>
</details>
<details open><summary>修订 / History</summary>
<label>快照名称 / Snapshot label<input id="snapLabel" placeholder="R0"></label>
<button id="snapshot" class="wide">保存快照 / Snapshot</button>
<label>版本 / Revision<select id="revisions"></select></label>
<button id="rollback" class="wide">恢复为新版本 / Rollback</button>
</details>
</section>
<section id="studioRight">
<div class="flex" style="justify-content:space-between"><h2 id="artHeading">科学图件 / Schematic</h2><small id="generation"></small></div>
<p id="studioMsg" role="status"></p>
<div id="stage"><div id="empty">选择模板或空白画布，点击新会话。<br>Pick a template or blank canvas and select Create.</div>
<img id="liveArt" hidden alt="实时矢量预览 / Live SVG preview"></div>
<div class="bar"><label>印刷宽度 / Print width<select id="printPreset"></select></label>
<button id="lintArt">检查 / Lint</button><button id="tryNudge">预览微调 / Preview nudge</button>
<button id="cancelNudge" hidden>取消预览 / Cancel</button><button id="applyNudge" disabled>应用微调 / Apply nudge</button></div>
<div class="accent" id="lintCount"></div><div id="lintList"></div>
<div class="bar"><button class="primary" id="bundle">导出并预检 / Export &amp; preflight</button></div>
<div id="studioFiles" class="bar"></div><small id="compliance"></small>
</section></div></fieldset>
"""
SCRIPT = r"""
const studioState={sid:'',data:null,urls:[],preview:null};
const lintNames={node_overlap:'节点相交 / Node overlap',label_overlap:'标签重叠 / Label collision',
 canvas_clip:'画布越界 / Clipping',small_print_font:'字号偏小 / Small print',
 missing_license:'许可缺失 / Missing license',unconfirmed_provenance:'来源待核 / Unconfirmed provenance'};
function choice(id,items){
  const select=$(id);select.replaceChildren();
  for(const [value,label] of items)select.add(new Option(label,value));
}
function nodeFields(){
  const node=studioState.data?.scene.nodes.find(n=>n.id===$('selected').value);
  for(const [id,key] of [['posX','x'],['posY','y'],['artLabel','label'],['artSub','sublabel']])
    $(id).value=String(node?.[key]??'').replaceAll('\n','\\n');
}
function renderStudio(data,focus){
  const s=studioState;
  s.sid=data.session_id;s.data=data;
  if(![...$('sessions').options].some(o=>o.value===s.sid))
    $('sessions').add(new Option(s.sid.split('/').pop(),s.sid));
  $('sessions').value=s.sid;
  $('sessions').selectedOptions[0].textContent=(data.scene.title||'Untitled')+' · '+s.sid.split('/').pop().slice(7,15);
  $('artHeading').textContent=data.scene.title||'科学图件 / Schematic';
  $('generation').textContent='Edit '+data.generation+' · '+data.scene.nodes.length+' nodes · '+data.head+' snapshots';
  $('theme').value=data.scene.theme;
  if(s.preview)URL.revokeObjectURL(s.preview);
  s.preview=URL.createObjectURL(new Blob([data.svg],{type:'image/svg+xml'}));
  $('liveArt').src=s.preview;$('liveArt').hidden=false;$('empty').hidden=true;
  const selected=focus||$('selected').value;
  choice('selected',data.scene.nodes.map(n=>[n.id,n.id+' · '+n.component]));
  if(data.scene.nodes.some(n=>n.id===selected))$('selected').value=selected;
  nodeFields();
  choice('revisions',data.snapshots.map(h=>[h.revision,'#'+h.revision+'  '+h.label]));
  $('revisions').selectedIndex=data.snapshots.length-1;
  $('lintCount').textContent=data.lint.count+' 项提示 / findings';
  $('lintList').replaceChildren();
  for(const issue of data.lint.issues)
    el('div',$('lintList'),(lintNames[issue.code]||issue.code)+' · '+issue.ids.join(' / ')+(issue.pt!=null?' · '+issue.pt+' pt':''));
  const n=data.nudge;
  $('applyNudge').disabled=!(n&&!n.applied&&n.moves.length);
  $('studioMsg').textContent=n?((n.applied?'已应用 / Applied':'仅预览 / Preview')+' · '+n.before_count+' → '+n.after_count+' · '+
     n.moves.map(m=>m.id+' Δ('+m.dx.toFixed(1)+', '+m.dy.toFixed(1)+')').join(' ')):'';
  const previewOnly=!!(n&&!n.applied&&n.moves.length);
  for(const id of ['bundle','snapshot','insertArt','updateArt','deleteArt','restyle'])$(id).disabled=previewOnly;
  $('cancelNudge').hidden=!previewOnly;
  s.urls.forEach(u=>URL.revokeObjectURL(u));s.urls=[];
  $('studioFiles').replaceChildren();$('compliance').textContent='';
}
async function command(action,extra={},focus){
  const state=studioState;
  if(!state.sid&&!['catalog','create','open'].includes(action)){
    $('studioMsg').textContent='请先创建会话 / Create a session first';return;
  }
  $('studioControls').disabled=true;$('studioMsg').textContent='处理中 / Working…';
  try{
    const data=await api('studio/'+action,{session_id:state.sid,preset:$('printPreset').value||null,...extra});
    if(action==='catalog'){
      choice('tpl',[[ '', '空白 / Blank'],...data.templates.map(v=>[v,v.replaceAll('_',' ')])]);
      choice('theme',Object.keys(data.themes).map(v=>[v,v]));
      choice('library',[...Object.keys(data.components),...data.pack_assets.map(a=>a.component)].map(v=>[v,v]));
      choice('printPreset',[['','仅几何 / Geometry'],...Object.entries(data.presets).filter(([k])=>k!=='slide_16_9').map(([k,w])=>[k,k+' · '+w+' mm'])]);
      choice('sessions',[['','打开 / Open'],...data.sessions.map(v=>[v,v.split('/').pop()])]);
      $('studioMsg').textContent='';
    }else if(action==='export'){
      state.urls.forEach(u=>URL.revokeObjectURL(u));state.urls=[];$('studioFiles').replaceChildren();
      for(const [name,body] of Object.entries(data.files)){
        const url=URL.createObjectURL(new Blob([body],{type:name.endsWith('.svg')?'image/svg+xml':name.endsWith('.html')?'text/html;charset=utf-8':name.endsWith('.md')?'text/markdown;charset=utf-8':'application/json'}));
        state.urls.push(url);const a=el('a',$('studioFiles'),'↓ '+name);a.href=url;a.download=name;
      }
      $('compliance').textContent='Preflight / 预检 · '+Object.entries(data.summary).map(([k,v])=>k+' '+v).join(' · ');
      $('studioMsg').textContent='已导出 / Bundle saved';
    }else{
      renderStudio(data,focus);
      if(['create','open','rollback','restyle'].includes(action)){
        const title=data.template_name?(data.params.title||''):data.scene.title;
        $('artTitle').value=typeof title==='string'?title.replaceAll('\n','|'):[title.en,title.zh].join('|');
        $('tpl').value=data.template_name||'';
        $('drug').value=data.params?.drug_name||'';$('target').value=data.params?.target_name||'';
        $('bilingual').checked=!!data.params?.bilingual;
      }
    }
  }catch(e){$('studioMsg').textContent='错误 / Error · '+e.message}
  finally{$('studioControls').disabled=false}
}
function params(){
  const p={bilingual:$('bilingual').checked};
  for(const [name,id] of [['title','artTitle'],['drug_name','drug'],['target_name','target']])
    if($(id).value.trim())p[name]=$(id).value.trim();
  return p;
}
function editArt(ops,focus){return command('edit',{ops,expected_generation:studioState.data?.generation},focus)}
$('newArt').onclick=()=>{
  const t=$('tpl').value,p=params();
  command('create',{mode:t?'template':'blank',template_name:t||null,
     params:t?p:{title:p.title||''},theme:$('theme').value});
};
$('restyle').onclick=()=>{
  if($('tpl').value!==(studioState.data.template_name||'')){
    $('studioMsg').textContent='切换模板请新建会话 / Create a new session to switch templates';return;
  }
  command('restyle',{params:params(),theme:$('theme').value,expected_generation:studioState.data.generation});
};
$('sessions').onchange=()=>{if($('sessions').value)command('open',{session_id:$('sessions').value})};
$('selected').onchange=nodeFields;
$('insertArt').onclick=()=>{
  const scene=studioState.data?.scene;if(!scene)return command('edit');
  const kind=$('library').value;let i=scene.nodes.length+1;
  while(scene.nodes.some(n=>n.id==='item'+i))i++;
  const id='item'+i;
  editArt([{op:kind.startsWith('cc0:')?'insert_cc0_asset':'add_node',
    node:{id,component:kind,x:Math.max(6,scene.width/2-55),y:Math.max(6,scene.height/2-55),
          label:kind==='badge'?'P':kind==='label_box'?'Label':''}}],id);
};
$('updateArt').onclick=()=>editArt([{op:'update_node',id:$('selected').value,changes:{
 x:Number($('posX').value),y:Number($('posY').value),label:$('artLabel').value.replaceAll('\\n','\n'),
 sublabel:$('artSub').value.replaceAll('\\n','\n')}}]);
$('deleteArt').onclick=()=>editArt([{op:'remove_node',id:$('selected').value}]);
$('cancelNudge').onclick=$('lintArt').onclick=()=>command('lint');
$('printPreset').onchange=()=>{if(studioState.sid)command('lint')};
$('tryNudge').onclick=()=>command('lint',{auto_nudge:true});
$('applyNudge').onclick=()=>command('lint',{auto_nudge:true,apply:true,expected_generation:studioState.data.generation});
$('snapshot').onclick=()=>command('snapshot',{label:$('snapLabel').value});
$('rollback').onclick=()=>{if($('revisions').value)command('rollback',{revision:Number($('revisions').value)})};
$('bundle').onclick=()=>command('export');
function showTab(art,both){
  $('studioControls').hidden=!art;$('reviewPane').hidden=art;
  $('studioTab').classList.toggle('active',art);
  $('single').classList.toggle('active',!art&&!both);$('pair').classList.toggle('active',!art&&both);
  if(!art&&both!==pair)setMode(both);
}
$('studioTab').onclick=()=>showTab(true,false);
$('single').onclick=()=>showTab(false,false);
$('pair').onclick=()=>showTab(false,true);
showTab(true,false);command('catalog');
"""
