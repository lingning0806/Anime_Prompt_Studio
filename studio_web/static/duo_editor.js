// The coordinate system is the output canvas, in percent. Boxes always belong to roles.
function editDuoLayout(initial, width, height, apply, fixing=false) {
  const dlg=document.createElement('dialog');
  dlg.className='xy-duo';
  dlg.setAttribute('aria-label','双人构图与精修');
  dlg.innerHTML=`
    <form><div class="xy-row"><strong>双人构图与精修</strong><button type="button" data-close>关闭</button></div>
    <div class="xy-layout">
      <div>
        <label class="xy-row"><span><input type="checkbox" id="freeBox"> 自由框选</span><small id="xySize"></small></label>
        <div class="xy-pad"><div id="xyCanvas">
          <div class="xy-box" data-idx="0"><b>主角</b><i></i></div>
          <div class="xy-box" data-idx="1"><b>副角</b><i></i></div>
        </div></div>
        <p>拖动人物框，拉右下角改变大小。重叠区主角优先，框外由全局场景控制。框选影响提示词范围，不能锁定人物轮廓。</p>
        <div id="xyRows"></div>
      </div>
      <div>
        <div class="xy-row"><label>主角权重<input type="number" min="0" max="1.5" step="0.01" placeholder="自动" id="w0"></label>
        <label>副角权重<input type="number" min="0" max="1.5" step="0.01" placeholder="自动" id="w1"></label></div>
        <p>留空使用配方默认值，0 停用该角色的 LoRA。</p>
        <label>分角色精修 · 实验<select id="xyRefine"><option value="off">关闭 · 仅构图</option><option value="primary">仅主角</option><option value="secondary">仅副角</option><option value="both">先主角再副角</option></select></label>
        <div id="xyAdvanced">
          <label>重绘强度 <output id="xyD"></output><input type="range" min="0.15" max="0.85" step="0.01" id="xyStrength"></label>
          <label>修复已有画面<select id="xySource"></select></label>
          <div id="xyRefs"><label>主角参考图<select id="xyRef0"></select></label><label>副角参考图<select id="xyRef1"></select></label></div>
          <p>修复需同尺寸原图。参考图将居中裁剪到自由框内作为重绘底图。请使用普通画质和本机 PNG。</p>
        </div>
        <p id="xyDetails">每位精修角色需要独立 LoRA，额外采样 10 步。先试一张检查发饰与边缘。</p>
      </div>
    </div>
    <div id="xyError" role="alert"></div>
    <div class="xy-row"><button type="button" id="xyReset">恢复原分界</button><button class="xy-apply" id="xyApply">应用设置</button></div></form>`;
  document.body.append(dlg);
  const q=id=>dlg.querySelector('#'+id);
  const cfg=initial||{}, boxes=structuredClone(cfg.boxes||[[4,6,44,88],[52,6,44,88]]);
  const items=[...dlg.querySelectorAll('.xy-box')], frame=q('xyCanvas');
  q('freeBox').checked=!!cfg.boxes || !initial;
  q('xySize').textContent=width+' × '+height;
  frame.style.aspectRatio=width+'/'+height;
  frame.style.width='min(100%, '+Math.round(292*width/height)+'px)';
  q('xyRefine').value=cfg.refine||'off';
  q('xyStrength').value=cfg.denoise??.42;
  q('xyStrength').oninput=()=>q('xyD').textContent=q('xyStrength').value;
  q('xyStrength').oninput();
  const clamp=(x,lo,hi)=>Math.min(hi,Math.max(lo,Math.round(x)));
  function refresh() {
    const free=q('freeBox').checked, mode=q('xyRefine').value;
    q('xyRows').hidden=frame.parentElement.hidden=!free;
    q('xyAdvanced').hidden=mode==='off';
    q('xyRefs').hidden=!free;
    items.forEach((el,i)=>{
      const [x,y,w,h]=boxes[i];
      Object.assign(el.style,{left:x+'%',top:y+'%',width:w+'%',height:h+'%'});
      boxes[i].forEach((v,k)=>q('coord'+i+k).value=v);
      q('xyRef'+i).disabled=!(mode==='both'||mode===['primary','secondary'][i]);
    });
  }
  items.forEach((el,i)=>{
    q('w'+i).value=cfg.weights?.[i]??'';
    const row=document.createElement('div');row.className='xy-row';
    const name=i?'副':'主';row.textContent=name;
    ['横','纵','宽','高'].forEach((label,k)=>{
      const field=document.createElement('input');
      field.id='coord'+i+k;field.type='number';field.min=k<2?0:8;field.max=100;
      field.setAttribute('aria-label',name+label+' %');
      field.onchange=()=>{
        const old=boxes[i];
        old[k]=clamp(+field.value, k<2?0:8,100-old[(k+2)%4]);
        refresh();
      };
      const l=document.createElement('label');l.textContent=label;l.append(field);row.append(l);
    });
    q('xyRows').append(row);
    el.onpointerdown=e=>{
      e.preventDefault();el.setPointerCapture(e.pointerId);
      const start=[...boxes[i]], rect=frame.getBoundingClientRect(), size=e.target.tagName==='I';
      el.onpointermove=ev=>{
        const [x,y,w,h]=start,dx=(ev.clientX-e.clientX)/rect.width*100,dy=(ev.clientY-e.clientY)/rect.height*100;
        boxes[i]=size?[x,y,clamp(w+dx,8,100-x),clamp(h+dy,8,100-y)]:[clamp(x+dx,0,100-w),clamp(y+dy,0,100-h),w,h];
        refresh();
      };
      el.onlostpointercapture=()=>el.onpointermove=null;
    };
  });
  const key=im=>im?JSON.stringify({filename:im.filename,subfolder:im.subfolder||''}):'';
  const sources=[q('xySource'),q('xyRef0'),q('xyRef1')];
  function fill(images) {
    sources.forEach((sel,i)=>{
      const value=sel.options.length ? sel.value : key(i?cfg.references?.[i-1]:cfg.repair);
      sel.replaceChildren(new Option(i?'不用参考图':'从头生成',''));
      for(const im of images)sel.add(new Option([im.subfolder,im.filename].filter(Boolean).join('/'),key(im)));
      if(value&&![...sel.options].some(o=>o.value===value))sel.add(new Option('原图未列出 · 生成时核验',value));
      sel.value=value;
    });
  }
  fill([]);
  q('xySource').onchange=()=>{
    if(!q('xySource').value)frame.style.backgroundImage='';
    else frame.style.backgroundImage='url("/api/comfy/image?'+new URLSearchParams({...JSON.parse(q('xySource').value),type:'output'})+'")';
  };
  q('xySource').onchange();
  let fetched=false;
  function toggle(){
    refresh();
    if(!fetched&&q('xyRefine').value!=='off'){
      fetched=true;
      const sfw=typeof onlySafe==='function'?onlySafe():typeof StudioStore!=='undefined' && StudioStore.get().contentFilter==='sfw';
      fetch('/api/gallery?limit=100'+(sfw?'&sfw=1':'')).then(r=>r.json()).then(r=>fill(r.items||[]))
        .catch(()=>q('xyError').textContent='画廊暂不可用');
    }
  }
  q('xyRefine').onchange=q('freeBox').onchange=toggle;
  dlg.onclose=()=>dlg.remove();
  dlg.querySelector('[data-close]').onclick=()=>dlg.close();
  q('xyReset').onclick=()=>{apply(null);dlg.close()};
  dlg.querySelector('form').onsubmit=e=>{
    e.preventDefault();
    const [a,b]=boxes;
    const overlap=[0,1].map(j=>Math.max(0,Math.min(a[j]+a[j+2],b[j]+b[j+2])-Math.max(a[j],b[j])));
    if(q('freeBox').checked && overlap[0]*overlap[1]>.85*b[2]*b[3]){
      q('xyError').textContent='两个框过于重叠，请拉开一些。';return;
    }
    const next={boxes:q('freeBox').checked?boxes:null,weights:[0,1].map(i=>q('w'+i).value===''?null:+q('w'+i).value),
      refine:q('xyRefine').value,denoise:+q('xyStrength').value};
    if(next.refine!=='off'){
      if(sources[0].value)next.repair=JSON.parse(sources[0].value);
      const refs=sources.slice(1).map(s=>!s.disabled&&s.value?JSON.parse(s.value):null);
      if(next.boxes&&refs.some(Boolean))next.references=refs;
    }
    apply(next);dlg.close();
  };
  if(fixing){
    for(const id of ['w0','w1','xySource'])q(id).disabled=true;
    q('xyReset').hidden=true;
    q('xyRefine').options[0].disabled=true;
    q('xyApply').textContent='提交本格修复';
    q('xyDetails').textContent='沿用项目角色权重。只修复当前格，上一版会保留。';
  }
  toggle();dlg.showModal();
}
