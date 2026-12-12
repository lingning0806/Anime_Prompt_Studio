'use strict';
let project, drawing=false, paused=false, dirty=false;
const storyCall=(name,body)=>call('comic/'+name,body);
const version=()=>({id:project.id,rev:project.rev});
const running=()=>project?.panels.some(p=>p.task);
function progress(s) { $('progress').textContent=s; }
function pending(){
  $('projects').disabled=drawing;
  $('storyEditor').disabled=drawing || !!running();
  $('pause').hidden=!drawing;
  $('recover').hidden=$('detach').hidden=drawing||!running();
  $('toComic').disabled=drawing||!active?.fingerprint||!!active?.warning;
}
function mark(){dirty=true;progress('有未保存的更改');}
function discard(){return !dirty || confirm('退出本项目并放弃尚未保存的编辑？');}
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=true;}});
$('toComic').onclick=action(async()=>{
  if(drawing||!discard())return;
  const key=active.id;
  $('toComic').disabled=true;
  try {
    const created=await storyCall('new',{recipe:key,title:active.title+' · 分镜'});
    dirty=false;location.hash='comic/'+created.id;
  } finally {pending();}
});
async function loadStories(id) {
  if(drawing || (dirty && (!id||project?.id===id)))return;
  if(!discard())return;
  const rows=(await storyCall('list',{})).projects;
  $('noStory').hidden=!!rows.length;
  $('story').hidden=$('projects').hidden=!rows.length;
  if(!rows.length){project=null;dirty=false;return;}
  const key=rows.find(p=>p.id===id)?.id||rows[0].id;
  options('projects',rows.map(p=>[p.id,p.title]),key);
  project=await storyCall('get',{id:key});dirty=false;
  history.replaceState(null,'','#comic/'+key);
  showProject();progress(running()?'已保留未完成任务，可接回进度':'已读取本机项目');
}
$('projects').onchange=()=>{
  if(!discard()){$('projects').value=project.id;return;}
  dirty=false;location.hash='comic/'+$('projects').value;
};
function showProject(){
  $('projectTitle').value=project.title;
  $('strategy').value=project.strategy;
  $('columns').value=String(project.columns);
  const src=project.base;
  $('locks').textContent=['来自 '+project.basis,src.char_mode,src.second_char_mode,src.width+' × '+src.height,'Seed '+src.seed].filter(Boolean).join(' · ');
  $('basis').textContent=[src.positive,src.negative,...project.models.map(m=>m.name+(m.model!=null?' × '+m.model:''))].join('\n');
  renderPanels();pending();
}
function collectRows(){
  return [...$('panels').children].map(el=>({
    key:el.dataset.key||null,action:el.querySelector('textarea').value,
    caption:el.querySelector('.caption').value,
    seed:el.querySelector('.seed').value?Number(el.querySelector('.seed').value):null
  }));
}
function renderPanels(){
  const list=$('panels');list.replaceChildren();
  project.panels.forEach((p,i)=>{
    const card=node('article','','panel');card.dataset.key=p.key||'';
    const bar=node('div','','row');bar.append(node('strong','第 '+(i+1)+' 格'));
    function button(text,fn,off=false){
      const b=node('button',text);b.type='button';b.disabled=off;b.onclick=action(fn);bar.append(b);
    }
    button('↑',()=>move(i,i-1),i===0);
    button('↓',()=>move(i,i+1),i===project.panels.length-1);
    button('移除',()=>{
      if(!p.image||confirm('从本页移除此格？画廊原图会保留。'))move(i,-1);
    },project.panels.length===1);
    card.append(bar);
    if(p.image){
      const a=node('a');a.href=imageUrl(p.image);a.target='_blank';a.rel='noopener';
      const img=node('img');img.alt='第 '+(i+1)+' 格成图';img.src=a.href;
      img.onerror=()=>{img.alt='原图已被移动，请重画此格';};a.append(img);card.append(a);
    }else card.append(node('div',p.task?'已提交…':'等待出图','cover'));
    const desc=node('textarea');desc.value=p.action||'';desc.rows=3;desc.maxLength=2000;
    desc.placeholder='本格动作与景别，例如 turning a page, side view';desc.setAttribute('aria-label','第 '+(i+1)+' 格提示词');
    const caption=node('input','','caption');caption.placeholder='字幕或对白（印入成页）';
    caption.maxLength=300;caption.value=p.caption||'';
    const row=node('div','','row');
    const seed=node('input','','seed');seed.type='number';seed.min=1;seed.value=p.seed??'';seed.placeholder='种子 · 随整页';
    seed.setAttribute('aria-label','覆盖单格种子');
    const b=node('button',p.image?'重画本格':'生成本格');
    b.onclick=action(()=>runFrames(i));row.append(seed,b);
    card.append(desc,caption,row);
    if(p.image){
      const bar=node('div','','tools');
      if(project.base.person_mode?.startsWith('duo')){
        const fix=node('button','局部修复');
        fix.onclick=()=>{
          const src=project.base;
          const initial={boxes:src.duo_layout?.boxes||[[0,0,48,100],[50,0,50,75]],
            weights:src.duo_layout?.weights,refine:'secondary',denoise:.55,repair:p.image};
          editDuoLayout(initial,src.width,src.height,layout=>{
            if(layout?.refine&&layout.refine!=='off')action(()=>runFrames(i,false,layout))();
          },true);
        };
        bar.append(fix);
      }
      if(p.previous){
        const undo=node('button','换回上一张');
        undo.onclick=action(()=>single(async()=>{
          await persist();project=await storyCall('undo',{...version(),index:i});showProject();
          progress('已恢复，另一版仍保留');
        }));
        bar.append(undo);
      }
      card.append(bar);
    }
    if (p.used_seed)card.append(node('small','已用种子 '+p.used_seed));
    if(p.error||p.stale)card.append(node('small',p.error||'动作或种子已变更，当前仍显示上一张成图。','warn'));
    list.append(card);
  });
}
function move(i,to) {
  const rows=collectRows();
  project.panels.forEach((p,j)=>Object.assign(p,rows[j]));
  const [removed]=project.panels.splice(i,1);
  if(to>=0)project.panels.splice(to,0,removed);
  renderPanels();mark();
}
$('append').onclick=()=>{
  if(project.panels.length>=64)return notify('每个项目最多 64 格');
  const rows=collectRows();
  project.panels.forEach((p,j)=>Object.assign(p,rows[j]));
  project.panels.push({});renderPanels();mark();
};
$('storyEditor').oninput=mark;
async function persist(){
  const body={...version(),title:$('projectTitle').value,panels:collectRows(),
    strategy:$('strategy').value,columns:+$('columns').value};
  project=await storyCall('edit',body);dirty=false;
  $('projects').selectedOptions[0].textContent=project.title;
  showProject();progress('已保存 '+project.panels.length+' 格');
}
$('persist').onclick=action(()=>single(persist));
async function single(job){
  if(drawing)return;
  drawing=true;pending();
  try {await job();} finally {drawing=false;pending();}
}
$('pause').onclick=()=>{paused=true;progress('待本格完成后暂停');};
async function runFrames(index,resume=false,repair=null) {
  if(drawing||busy)return notify('请先等待当前任务完成');
  return single(async()=>{
    paused=false;
    try {
      if(!resume)await persist();
      const rows=project.panels;
      const todo=rows.map((_,i)=>i).filter(i=>resume?rows[i].task:index==null?!rows[i].image:i===index);
      if(!todo.length){progress('所有分格已有成图，点击「重画本格」可单独重做');return;}
      for(const i of todo) {
        if(paused)break;
        progress('第 '+(i+1)+' 格 · 正在核对角色与依赖…');
        if(!resume) project=await storyCall('start',{...version(),index:i,regenerate:index!=null,repair});
        renderPanels();
        while(project.panels[i].task){
          progress('第 '+(i+1)+' / '+rows.length+' 格 · '+(paused?'完成后暂停':'生成中'));
          await new Promise(ok=>setTimeout(ok,1600));
          project=await storyCall('poll',version());
        }
        renderPanels();
        if(project.panels[i].error)throw Error(project.panels[i].error);
      }
      progress((paused?'已暂停':'任务完成')+' · 已保存 '+project.panels.filter(p=>p.image).length+' / '+rows.length+' 格');
    } catch(e){progress('已暂停 · '+e.message+'。如提交结果不明，请刷新后先确认队列。');}
  });
}
$('batch').onclick=action(()=>runFrames(null));
$('recover').onclick=action(()=>runFrames(null,true));
$('detach').onclick=action(async()=>{
  if(!confirm('仅解除本项目跟踪，ComfyUI 可能仍在运行。确认已检查队列？'))return;
  project=await storyCall('detach',version());showProject();progress('已解除跟踪');
});
$('deleteProject').onclick=action(async()=>{
  if(!confirm('删除本机分镜项目？保留所有配方和已生成的图片。'))return;
  await storyCall('delete',version());dirty=false;await loadStories();
});
$('toDlc').onclick=action(()=>single(async()=>{
  await persist();
  if(!confirm('此文件供本机漫画扩展导入，包含提示词和对白。请勿直接公开分享。'))return;
  const panels=project.panels.map(p=>({prompt:[p.action,project.base.positive].filter(Boolean).join(', '),
    bubbles:p.caption?[{text:p.caption}]:[]}));
  download('storyboard.local.json',{reading_order:'ltr',panels});
}));
function wrap(ctx,text,max) {
  const lines=[];let line='';
  for(const ch of text){
    if(line&&ctx.measureText(line+ch).width>max){lines.push(line);line='';}
    line+=ch;
  }
  if(line)lines.push(line);return lines;
}
$('pagePng').onclick=action(()=>single(async()=>{
  await persist();
  const rows=project.panels;
  if(rows.some(p=>!p.image))throw Error('请先补齐全部画格');
  if(rows.some(p=>p.stale||p.error)&&!confirm('部分格仍显示上一次成图，继续使用这些图拼页？'))return;
  const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
  const cols=Math.min(rows.length,project.columns), gap=20;
  const w=Math.min(1040,project.base.width),h=Math.round(w*project.base.height/project.base.width);
  const font=Math.max(17,Math.round(w*.036))+'px system-ui, sans-serif';
  ctx.font=font;
  const labels=rows.map(p=>wrap(ctx,p.caption,w-24));
  const line=Math.ceil(parseInt(font)*1.55);
  const ys=[gap];
  for(let j=0;j<rows.length;j+=cols)ys.push(ys.at(-1)+h+gap+Math.max(...labels.slice(j,j+cols).map(l=>l.length))*line);
  const width=cols*(w+gap)+gap,height=ys.at(-1);
  if(height>16384||width*height>35000000)throw Error('页面太高，请增加列数或拆分项目');
  canvas.width=width; canvas.height=height;ctx.font=font;
  ctx.fillStyle='#fff';ctx.fillRect(0,0,width,height);ctx.fillStyle='#151823';ctx.textBaseline='middle';ctx.textAlign='center';
  for(const [i,p] of rows.entries()){
    const im=new Image();im.src=imageUrl(p.image);
    try{await im.decode();}catch{throw Error('第 '+(i+1)+' 格原图已移动，请先恢复或重画');}
    const x=gap+i%cols*(gap+w),y=ys[Math.floor(i/cols)];
    ctx.drawImage(im,x,y,w,h);
    labels[i].forEach((s,j)=>ctx.fillText(s,x+w/2,y+h+(j+.64)*line));
  }
  const blob=await new Promise(ok=>canvas.toBlob(ok,'image/png'));
  if(!blob)throw Error('当前浏览器无法导出此尺寸');
  const a=node('a');a.download='comic.png';a.href=URL.createObjectURL(blob);a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1200);progress('已导出漫画 PNG · '+width+' × '+height);
}));
