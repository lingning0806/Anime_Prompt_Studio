'use strict';
const $ = id => document.getElementById(id);
function syncPrivacy(){
  document.documentElement.classList.toggle('blur-all-media',localStorage.getItem('studio_blur_all')==='1');
}
syncPrivacy();
window.addEventListener('storage',syncPrivacy);
window.addEventListener('keydown',e=>{
  if(e.altKey && e.code==='KeyB'){
    e.preventDefault();
    localStorage.setItem('studio_blur_all',document.documentElement.classList.contains('blur-all-media')?'0':'1');
    syncPrivacy();
  }
});
function onlySafe(){
  try{return JSON.parse(localStorage.getItem('anime_prompt_studio_state_v2')||'{}').contentFilter==='sfw';}
  catch{return false;}
}

const node = (type, text='', cls='') => {
  const el = document.createElement(type);
  el.className=cls; el.textContent=text; return el;
};
let msgTimer;
function notify(text) {
  $('message').textContent=text;
  $('message').hidden=false;
  clearTimeout(msgTimer);
  msgTimer=setTimeout(()=> $('message').hidden=true, 6500);
}
function action(fn) {
  return async event => {
    try { await fn(event); }
    catch (e) { notify(e.message); }
  };
}
async function api(url, data) {
  const res=await fetch(url, data===undefined ? {cache:'no-store'} : {
    method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
  });
  const d=await res.json();
  if (!res.ok || d.error) throw Error(d.error || '请求失败');
  return d;
}
const call = (verb, data={}) => api('/api/creator/'+verb, {...data,sfw:onlySafe()});
function download(name, data) {
  const a=node('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function options(id, choices, value) {
  const el=$(id);
  el.replaceChildren(...choices.map(([k,label])=>new Option(label,k)));
  if (value && !choices.some(c=>c[0]===value)) el.add(new Option(value+' · 未在清单中',value));
  if (value!=null) el.value=value;
}
let forkLayout, all=[], active, favorites=false, dragged='', health={}, people=[], busy=false;
function clean() {
  $('query').value=''; $('filter').value=''; favorites=false;
  $('favorites').setAttribute('aria-pressed','false');
}
async function refresh(id) {
  all=(await call('list')).items;
  const groups=[...new Set(all.map(r=>r.group).filter(Boolean))].sort();
  const chosen=$('filter').value;
  options('filter',[['','所有分组'], ...groups.map(g=>[g,g])],groups.includes(chosen)?chosen:'');
  $('groups').replaceChildren(...groups.map(g=>new Option(g,g)));
  draw(id);
}
function draw(id=active?.id) {
  const q=$('query').value.toLowerCase().trim();
  const group=$('filter').value;
  const labels=new Map(people);
  const rows=all.filter(r=>(!group||group===r.group) && (!favorites||r.favorite) &&
    [r.title,r.group,r.request.char_mode,r.request.second_char_mode,labels.get(r.request.char_mode),labels.get(r.request.second_char_mode),...r.models.map(m=>m.name)]
    .join(' ').toLowerCase().includes(q));
  const grid=$('cards');
  grid.replaceChildren();
  if (!rows.length) grid.append(node('p',all.length?'没有匹配的配方':'从画廊存入第一张原图，或导入脱敏构图模板。','empty'));
  active=rows.find(r=>r.id===id)||rows[0];
  for (const r of rows) {
    const tile=node('button','',r===active?'card selected':'card');
    tile.draggable=true; tile.dataset.id=r.id;
    const img=node(r.cover?'img':'span',r.cover?'':'◇','cover'); img.draggable=false;
    if (r.cover) { img.alt=''; img.src='data:image/jpeg;base64,'+r.cover; }
    tile.append(img,node('strong',(r.favorite?'★ ':'')+r.title),
      node('small',(r.group||'未分组')+' · '+(r.request.width||'?')+' × '+(r.request.height||'?')));
    tile.onclick=()=>{
      history.replaceState(null,'','#recipe/'+r.id);
      draw(r.id);
      if (innerWidth<=820) $('editor').scrollIntoView({block:'center'});
    };
    tile.ondragstart=e=>{dragged=r.id;e.dataTransfer.setData('text/plain',r.id)};
    tile.ondragend=()=>dragged='';
    tile.ondragover=e=>e.preventDefault();
    tile.ondrop=action(async e=>{
      e.preventDefault();
      const from=all.find(x=>x.id===dragged);
      if(!from||from===r)return;
      await call('order',{id:from.id,rev:from.rev,before:r.id,after:all.indexOf(from)<all.indexOf(r)});
      await refresh(from.id);
    });
    grid.append(tile);
  }
  $('editor').hidden=!active;
  if (!active) return;
  const r=active, p=r.request;
  const person=id=>people.find(row=>row[0]===id)?.[1] || id;
  forkLayout=p.duo_layout||null;
  $('title').value=r.title; $('group').value=r.group;
  $('star').textContent=r.favorite?'★':'☆';
  $('params').textContent=[p.checkpoint_name||'未绑定底模',person(p.char_mode),person(p.second_char_mode),
    (p.width||'?')+' × '+(p.height||'?'), 'Seed '+(p.seed||'随机'),
    p.duo_layout?.boxes?'自由框':p.person_mode!=='solo' && p.regional_split!==false ? (p.regional_axis==='tb'?'上':'左')+(p.regional_pct||50)+'%':''].filter(Boolean).join(' · ');
  $('warning').textContent=r.warning;
  $('deps').replaceChildren(...r.models.map(m=>node('p',m.name+(m.model!=null?' · '+m.model+' / '+(m.clip??'—'):''))));
  $('override').open=!!r.warning;
  $('positive').value=p.positive||''; $('negative').value=p.negative||''; $('seed').value=p.seed||0;
  options('model',[['','选择底模'],...(health.checkpoints||[]).map(m=>[m,m])],p.checkpoint_name||'');
  options('primary',people,p.char_mode||'general');
  options('secondary',[['','无副角'],...people.filter(c=>c[0]!=='general')],p.second_char_mode||'');
  updateButtons();
}
function updateButtons(){
  $('replay').disabled=busy||!active?.fingerprint||!!active?.warning;
  $('fork').disabled=busy;
  $('toComic').disabled=!active?.fingerprint || !!active?.warning;
}
async function edit(patch) {
  const {id,rev}=active;
  await call('edit',{id,rev,...patch});
  clean(); await refresh(id);
}
$('save').onclick=action(()=>edit({title:$('title').value,group:$('group').value}));
$('star').onclick=action(()=>edit({favorite:!active.favorite}));
$('remove').onclick=action(async()=>{
  if(!confirm('从创作库移除此配方？原图将保留。'))return;
  await call('delete',{id:active.id,rev:active.rev}); await refresh();
});
$('query').oninput=$('filter').onchange=()=>draw();
$('favorites').onclick=()=>{
  favorites=!favorites; $('favorites').setAttribute('aria-pressed',String(favorites)); draw();
};
$('bring').onclick=()=>$('file').click();
$('file').onchange=action(async e=>{
  const file=e.target.files[0]; if(!file)return;
  e.target.value='';
  if(file.size>65536)throw Error('请选择小于 64 KiB 的脱敏模板');
  const r=await call('import',{template:JSON.parse(await file.text())});
  clean(); await refresh(r.id);
});
$('export').onclick=action(async()=>download('layout.recipe.json',await call('export',{id:active.id})));
$('adjust').onclick=()=>{
  const p=active.request;
  editDuoLayout(forkLayout,p.width||832,p.height||1216,next=>{
    forkLayout=next; notify('布局已用于「另生成」');
  });
};
function settings() {
  const req={...active.request,duo_layout:forkLayout,checkpoint_name:$('model').value,positive:$('positive').value.trim(),
    negative:$('negative').value.trim(),seed:Number($('seed').value),char_mode:$('primary').value,
    second_char_mode:$('secondary').value};
  if(!req.checkpoint_name||!req.positive||!Number.isSafeInteger(req.seed)||req.seed<0)
    throw Error('请填写底模、正向提示词和有效种子');
  if(req.second_char_mode && req.second_char_mode===req.char_mode)throw Error('请选择不同的主角与副角');
  if(req.second_char_mode && !req.person_mode?.startsWith('duo')) req.person_mode='duo';
  if(req.person_mode?.startsWith('duo') && (!req.second_char_mode || !req.char_mode || req.char_mode==='general'))
    throw Error('双人模板需要绑定主角与副角');
  if(forkLayout) req.regional_split=true;
  return req;
}
async function waitForImage(pid, report) {
  for(let attempt=0;attempt<1800;attempt++){
    await new Promise(ok=>setTimeout(ok,1500));
    const state=await api('/api/comfy/status?prompt_id='+encodeURIComponent(pid));
    if(!state.done){report(state.state==='queued'?'排队中':'生成中');continue;}
    const im=state.images?.filter(i=>i.type==='output' && i.filename).pop();
    if(!im)throw Error('任务中断或未生成图片，请检查队列');
    return {filename:im.filename,subfolder:im.subfolder||''};
  }
  throw Error('等待超时，请先核对队列与画廊');
}
function imageUrl(image){return '/api/comfy/image?'+new URLSearchParams({...image,type:'output'})}
async function generate(exact) {
  if(busy||!active)return;
  if(drawing || running())return notify('请先完成分镜任务');
  const data=exact?{...active.request,expected_graph:active.fingerprint}:settings();
  if(!exact && active.warning && !confirm('当前为模板或非完整记录。已核对绑定，继续另生成？'))return;
  busy=true; updateButtons();
  $('job').hidden=false; $('view').hidden=$('collect').hidden=true;
  const report=text=>$('status').textContent=text;
  try {
    report('正在核对模型…');
    const res=await api('/api/comfy/generate',{...data,capture_recipe:true});
    const image=await waitForImage(res.prompt_id,report);
    $('view').href=imageUrl(image); $('view').hidden=$('collect').hidden=false;
    $('collect').onclick=action(async()=>{
      const saved=await call('add',{...image,title:image.filename});
      clean(); await refresh(saved.id); $('collect').hidden=true;
    });
    report('已生成 · Seed '+res.seed);
  } catch(e) {report(e.message);}
  finally {busy=false;updateButtons();}
}
$('replay').onclick=action(()=>generate(true));
$('fork').onclick=action(()=>generate(false));
async function route() {
  const [tab,id]=location.hash.slice(1).split('/');
  const key=[...document.querySelectorAll('nav a')].some(a=>a.hash==='#'+tab)?tab:'recipe';
  for (const a of document.querySelectorAll('nav a')) {
    const name=a.hash.slice(1);
    a.classList.toggle('active',name===key);
    $(name).hidden=name!==key;
  }
  if (key==='recipe') await refresh(id);
  if (key==='comic') await loadStories(id);
}
async function init(){
  const config=await api('/api/config');
  const rows=[...(config.characters||[]),...(config.preset_characters||[])];
  people=[...new Map([['general','通用'],...rows.map(c=>[c.id,c.label||c.name||c.id])])];
  window.onhashchange=action(route);
  await route();
  health=await api('/api/health');
  if(active)options('model',[['','选择底模'],...(health.checkpoints||[]).map(m=>[m,m])],$('model').value);
}
window.addEventListener('DOMContentLoaded',action(init));

let inspected=null;
const labels={ok:'可用',missing:'缺失',unknown:'待核对',ambiguous:'同名冲突',rename:'路径不符'};
async function inspectFile(file) {
  if(!file)return;
  inspected=null; $('rescan').disabled=true; $('report').replaceChildren();
  $('checkSummary').textContent='';
  if(file.size>1.9*1024*1024)throw Error('文件超过 1.9 MiB');
  try { inspected=JSON.parse((await file.text()).replace(/^\uFEFF/,'')); }
  catch {throw Error('无法读取 JSON，请检查文件格式');}
  await inspectGraph(false);
}
async function inspectGraph(refresh) {
  const handle=inspected;
  $('rescan').disabled=true;
  $('checkSummary').textContent='核对中…';
  const report=$('report');
  report.replaceChildren();
  try {
    const d=await call('inspect',{graph:handle,refresh});
    if(handle!==inspected)return;
    const missing=[...d.nodes,...d.dependencies].filter(x=>x.status==='missing').length;
    $('checkSummary').textContent=d.format+' · '+d.nodes.length+' 种节点 · '+d.dependencies.length+' 项模型依赖 · '+
      (d.online?'已确认缺失 '+missing+' 项':'未取得在线清单，未知项不计为缺失');
    for(const [name,rows] of [['模型与加载器',d.dependencies],['节点类型',d.nodes],['需要人工核对',d.notes]]){
      if(!rows.length)continue;
      const panel=node('section','','panel');
      panel.append(node('h2',name));
      for(const r of rows) {
        if(typeof r==='string'){panel.append(node('p',r,'warn'));continue;}
        const line=node('div','','dep '+r.status);
        line.append(node('span',labels[r.status]));
        line.append(node('b',r.type?r.type+' × '+r.count:r.value||'动态输入或缺少参数'));
        let advice='';
        if(r.type && r.status==='missing')advice='检查节点包及 ComfyUI 版本，重启后刷新';
        if(!r.type)advice=[r.at,r.node+'.'+r.field,r.folder,
          r.alternatives.length?'请手动选择 '+r.alternatives.join(' 或 '):'',
          r.status==='missing'?'请检查模型目录并刷新清单':''].filter(Boolean).join(' · ');
        line.append(node('small',advice)); panel.append(line);
      }
      report.append(panel);
    }
  } catch(e) { $('checkSummary').textContent=e.message; }
  finally { $('rescan').disabled=false; }
}
$('workflow').onchange=action(async e=>{
  const file=e.target.files[0]; e.target.value=''; await inspectFile(file);
});
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('hot')};
$('drop').ondragleave=()=>$('drop').classList.remove('hot');
$('drop').ondrop=action(e=>{
  e.preventDefault();$('drop').classList.remove('hot');return inspectFile(e.dataTransfer.files[0]);
});
$('rescan').onclick=action(()=>inspectGraph(true));
