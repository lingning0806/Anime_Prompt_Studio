"""Read-only inspection. Graphs never become executable Studio prompts."""
import unicodedata

# Widget order is only assumed for these standard loaders. Custom nodes vary by version.
SLOTS = {
    "CheckpointLoaderSimple": ("ckpt_name",), "CheckpointLoader": ("config_name","ckpt_name"),
    "UNETLoader": ("unet_name",), "UNETLoaderGGUF": ("unet_name",),
    "UnetLoaderGGUF": ("unet_name",), "CLIPLoader": ("clip_name",),
    "DualCLIPLoader": ("clip_name1","clip_name2"), "TripleCLIPLoader": ("clip_name1","clip_name2","clip_name3"),
    "QuadrupleCLIPLoader": ("clip_name1","clip_name2","clip_name3","clip_name4"),
    "VAELoader": ("vae_name",), "LoraLoader": ("lora_name",), "LoraLoaderModelOnly": ("lora_name",),
    "ControlNetLoader": ("control_net_name",), "DiffControlNetLoader": ("control_net_name",),
    "UpscaleModelLoader": ("model_name",), "ModelPatchLoader": ("name",),
    "CLIPVisionLoader": ("clip_name",), "StyleModelLoader": ("style_model_name",),
    "UltralyticsDetectorProvider": ("model_name",), "DepthAnythingPreprocessor": ("ckpt_name",),
}
FOLDERS = {"ckpt_name":"checkpoints","unet_name":"diffusion_models","clip_name":"text_encoders",
           "vae_name":"vae","lora_name":"loras","control_net_name":"controlnet","name":"model_patches",
           "style_model_name":"style_models","config_name":"configs"}
VIRTUAL = {"Note","MarkdownNote","Reroute","PrimitiveNode","SubgraphInput","SubgraphOutput"}


def catalogue(info):
    result = {}
    for cls, keys in SLOTS.items():
        inputs = info.get(cls, {}).get("input") or {}
        for key in keys:
            spec = inputs.get("required", {}).get(key) or inputs.get("optional", {}).get(key)
            if not isinstance(spec, list) or not spec:
                continue
            values = spec[0]
            if values == "COMBO" and len(spec)>1 and isinstance(spec[1], dict):
                values = spec[1].get("options")
            if isinstance(values, list) and all(isinstance(s,str) for s in values):
                result[(cls,key)] = set(values)
    return result


def norm(name):
    return unicodedata.normalize("NFC", name.replace("\\","/")).casefold()


def choice(name, available):
    if available is None or not name:
        return "unknown", []
    if name in available:
        return "ok", []
    key = norm(name)
    matched = [s for s in available if norm(s)==key]
    if not matched:
        matched = [s for s in available if norm(s).split("/")[-1]==key.split("/")[-1]]
    if len(matched)>1:
        return "ambiguous", sorted(matched)[:8]
    return ("rename", matched) if matched else ("missing", [])


def link(raw):
    if isinstance(raw, dict):
        raw = [raw.get(k) for k in ("id","origin_id","origin_slot","target_id","target_slot")]
    if (not isinstance(raw,list) or len(raw)<5 or
            any(type(n) is not int or abs(n)>2**53-1 for n in raw[:5]) or min(raw[0],raw[2],raw[4])<0):
        raise ValueError("连接编号及端口需为有效整数")
    return raw[:5]


def inspect(doc, snapshot):
    if not isinstance(doc,dict) or not doc:
        raise ValueError("请选择 ComfyUI API 图或画布工作流 JSON")
    for wrapper in ("workflow","prompt","graph"):
        candidate = doc.get(wrapper)
        if "nodes" not in doc and isinstance(candidate,dict) and "class_type" not in candidate:
            doc=candidate
            break
    ui = isinstance(doc.get("nodes"),list)
    reg = snapshot.get("nodes",{})
    catalog = snapshot.get("workflow_choices",{})
    deps, nodes, notes, definitions = [], {}, [], {}
    visited, count = set(), 0
    def note(msg):
        if len(notes)<100:
            notes.append(msg[:400])
    def index(graph):
        entries=graph.get("definitions",{}).get("subgraphs",[])
        if not isinstance(entries,list) or len(entries)>256:
            raise ValueError("子图定义过多或格式错误")
        for sub in entries:
            key=sub.get("id")
            if not isinstance(key,str) or not key or key in definitions:
                raise ValueError("子图编号重复或缺失")
            definitions[key]=sub

    def walk(graph, stack, at):
        nonlocal count
        if len(stack)>8:
            note(at+" · 嵌套超过 8 层，已停止解析")
            return
        entries = graph.get("nodes") if ui else list(graph.values())
        if not isinstance(entries,list) or not entries:
            raise ValueError("没有找到有效节点")
        count+=len(entries)
        if count>2048:
            raise ValueError("工作流超过 2048 个节点")
        if ui:
            seen=set()
            ids=set()
            for n in entries:
                if not isinstance(n,dict) or type(n.get("id")) not in (str,int):
                    raise ValueError("画布节点缺少编号")
                if str(n["id"]) in ids:
                    note(at+" · 存在重复节点编号")
                ids.add(str(n["id"]))
            for raw in graph.get("links",[]):
                try:
                    k,a,_,b,_=link(raw)
                    if k in seen or any(x>=0 and str(x) not in ids for x in (a,b)):
                        note(at+" · 连接 "+str(k)+" 重复或指向不存在的节点")
                    seen.add(k)
                except ValueError as exc:
                    note(at+" · "+str(exc))
        for idx,n in (enumerate(entries) if ui else graph.items()):
            cls = n.get("type" if ui else "class_type") if isinstance(n,dict) else None
            if not isinstance(cls,str) or not cls or len(cls)>200:
                raise ValueError("节点缺少有效类型，请确认不是配方文件")
            where=at+"/"+str(n.get("id",idx))[:64]
            if ui and (n.get("mode") in (2,4) or cls in VIRTUAL):
                continue
            if ui and cls in definitions:
                if cls in stack:
                    note(where+" · 循环子图，已停止展开")
                elif cls not in visited:
                    visited.add(cls)
                    note(where+" · 检查子图默认值，不推断外层控件覆盖")
                    walk(definitions[cls], stack+(cls,),where)
                continue
            nodes[cls]=nodes.get(cls,0)+1
            inputs=n.get("inputs",{} if not ui else [])
            if not ui:
                if not isinstance(inputs,dict):
                    raise ValueError("API 节点 inputs 应为对象")
                for v in inputs.values():
                    if isinstance(v,list) and len(v)==2 and type(v[0]) in (int,str) and type(v[1]) is int:
                        if str(v[0]) not in graph or v[1]<0:
                            note(where+" · 输入引用的节点或端口无效")
            widgets=n.get("widgets_values",[]) if ui else inputs
            wired={i.get("name") for i in inputs if isinstance(i,dict) and i.get("link") is not None} if ui else set()
            slots=SLOTS.get(cls,())
            if not slots and ("loader" in cls.lower() or "lora" in cls.lower()):
                note(where+" · "+cls+" 的自定义模型字段需要人工核对")
            for i,key in enumerate(slots):
                val=widgets.get(key) if isinstance(widgets,dict) else (
                    widgets[i] if isinstance(widgets,list) and len(widgets)>i else None)
                if key in wired or not isinstance(val,str) or len(val)>1024:
                    val=""
                choices=catalog.get((cls,key))
                status,candidates=choice(val,choices)
                folder=FOLDERS.get(key.rstrip("1234"),"")
                if cls=="CLIPVisionLoader":folder="clip_vision"
                if cls=="UpscaleModelLoader":folder="upscale_models"
                deps.append(dict(at=where,node=cls,field=key,value=val,status=status,alternatives=candidates,
                                 folder="models/"+folder if folder else ""))
    if ui:
        pending=[doc]
        while pending:
            here=pending.pop()
            index(here)
            if len(definitions)>256:
                raise ValueError("子图定义过多")
            pending.extend(here.get("definitions",{}).get("subgraphs",[]))
    walk(doc,(),"图")
    return {"format":"LiteGraph" if ui else "API","online":bool(reg),
            "nodes":[{"type":k,"count":v,"status":("ok" if reg.get(k) else "missing") if reg else "unknown"}
                     for k,v in sorted(nodes.items())],"dependencies":deps,"notes":notes}
