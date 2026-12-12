"""Serial, revision-checked comic panels pinned to a private Studio recipe."""
import copy
import hashlib
import json
import threading
import uuid

import studio_creator as library
import studio_regions as regions

_LOCK = threading.RLock()


def signature(request, cards):
    # Do not persist the entire preset collection. Only pin generation-relevant fields.
    roles = []
    for key in ("char_mode", "second_char_mode"):
        role = cards.get(request.get(key)) or {}
        roles.append({k:role.get(k) for k in (
            "id","trigger_token","lora_name","anima_lora_name","tags","header","extra_neg",
            "gender","gender_hint","appearance_tags","appearance","variant_keyword")})
    return hashlib.sha256(json.dumps(roles,sort_keys=True).encode()).hexdigest()


def panel():
    return {"key":uuid.uuid4().hex, "action":"", "caption":"", "seed":None,
            "image":None, "task":"", "attempt":0, "error":""}


def storyboard(title, recipe, cards):
    if not recipe["fingerprint"] or recipe["warning"]:
        raise ValueError("请先用本机配方生成无外部参考的画面并保存，再建立连续分镜")
    req = copy.deepcopy(recipe["request"])
    if not req.get("positive") or not req.get("checkpoint_name"):
        raise ValueError("配方缺少提示词或底模")
    return {"title":library._label(title,recipe["title"]), "basis":recipe["title"],
            "base":req, "models":recipe["models"], "cast":signature(req,cards),
            "strategy":"step", "columns":2, "panels":[panel(),panel()]}


def update(current, body):
    entries=body["panels"]
    if not isinstance(entries,list) or not 1<=len(entries)<=64:
        raise ValueError("单个分镜项目需有 1 到 64 格")
    mode=body.get("strategy")
    if mode not in ("step","fixed") or body.get("columns") not in (1,2,3):
        raise ValueError("无效排版或种子策略")
    current.update(title=library._label(body.get("title"),current["title"]),
                   strategy=mode,columns=int(body["columns"]))
    existing={p["key"]:p for p in current["panels"]}
    rows=[]
    for i,entry in enumerate(entries):
        key=entry.get("key")
        p=existing.pop(key) if key else panel()
        text=str(entry.get("action","")).strip()
        caption=str(entry.get("caption","")).strip()
        if len(text)>2000 or len(caption)>300:
            raise ValueError("分镜提示词上限 2000 字，字幕上限 300 字")
        custom=entry.get("seed")
        if custom is not None and (type(custom) is not int or not 1<=custom<=2**53-1):
            raise ValueError("单格种子需为正整数或留空")
        p.update(action=text,caption=caption,seed=custom)
        rows.append(p)
    current["panels"]=rows


def request_for(doc, idx):
    p=doc["panels"][idx]
    req=copy.deepcopy(doc["base"])
    req["positive"]=", ".join(filter(None,[p["action"], req["positive"]]))
    offset=idx if doc["strategy"]=="step" else 0
    req["seed"]=p["seed"] or (int(req["seed"])-1+offset)%(2**53-1)+1
    req["capture_recipe"]=True
    req["expected_models"]=doc["models"]
    return req


def view(doc):
    result=copy.deepcopy(doc)
    for i,p in enumerate(result["panels"]):
        p["next_seed"]=request_for(doc,i)["seed"]
        p["stale"]=bool(p["image"] and (p.get("used_action")!=p["action"] or p.get("used_seed")!=p["next_seed"]))
    return result


def dispatch(root, verb, data, cards, submit, status, hidden=None):
    with _LOCK:
        if hidden and verb not in ("list","new"):
            doc=library.get(root,data["id"],"comic")
            if hidden(doc["base"].get("positive")) or any(hidden(p["action"]) for p in doc["panels"]):
                raise ValueError("该项目在当前内容筛选下不可见")
        if hidden and verb=="new" and hidden(library.get(root,data["recipe"])["request"].get("positive")):
            raise ValueError("该配方在当前内容筛选下不可见")
        if hidden and verb=="edit" and any(hidden(p.get("action")) for p in data.get("panels",[])):
            raise ValueError("分镜描述不符合当前内容筛选")
        return _dispatch(root,verb,data,cards,submit,status,hidden)


def _dispatch(root, verb, data, cards, submit, status, hidden):
    if verb=="list":
        return {"projects":[{"id":d["id"],"title":d["title"],"count":len(d["panels"])}
                            for d in library.items(root,"comic") if not hidden or
                            not (hidden(d["base"].get("positive")) or any(hidden(p["action"]) for p in d["panels"]))]}
    if verb=="new":
        entry=storyboard(data.get("title"),library.get(root,data["recipe"]),cards())
        result=library.change(root,"add",{},entry,"comic")
        return view(dict(entry,**result))
    doc=library.get(root,data["id"],"comic")
    if verb=="get":
        return view(doc)
    if data.get("rev")!=doc["rev"]:
        raise ValueError("分镜已被更新，请刷新后继续，避免重复提交")
    active=next((p for p in doc["panels"] if p["task"]),None)
    if active and verb not in ("poll","detach"):
        raise ValueError("尚有一格在生成，请先接回任务")
    if verb=="delete":
        return library.change(root,"delete",data,kind="comic")
    if verb=="edit":
        update(doc,data)
    elif verb=="undo":
        idx=data["index"]
        if type(idx) is not int or not 0<=idx<len(doc["panels"]):
            raise ValueError("不存在的分格")
        p=doc["panels"][idx]
        if not p.get("previous"):
            raise ValueError("此格没有上一张成图")
        prev=p.pop("previous")
        p["previous"]={k:p.get(k) for k in prev}
        p.update(prev,error="")
    elif verb=="start":
        idx=data.get("index")
        if type(idx) is not int or not 0<=idx<len(doc["panels"]):
            raise ValueError("请指定已有分格")
        p=doc["panels"][idx]
        if p["image"] and not data.get("regenerate"):
            raise ValueError("分格已有成图，请明确选择重画")
        if signature(doc["base"],cards())!=doc["cast"]:
            raise ValueError("角色卡内容发生变化，已暂停。请恢复角色卡或用新配方另建项目。")
        req=request_for(doc,idx)
        patch=data.get("repair")
        if patch is not None:
            fix=regions.layout(patch)
            if not p.get("image") or fix["refine"]=="off":
                raise ValueError("请先生成当前格，并指定要修复的角色")
            if p.get("used_action")!=p["action"] or req["seed"]!=p.get("used_seed"):
                raise ValueError("动作或种子已变，请先恢复旧值或重画本格")
            fix["repair"]=p["image"]
            fix["weights"]=(req.get("duo_layout") or {}).get("weights",[None,None])
            req.update(duo_layout=fix,regional_split=True)
            # Keep the original model + weight locks, excluding only the additional repair passes.
            req["expected_base_models"]=[m for m in doc["models"] if not m.get("branch")]
            del req["expected_models"]
        res=submit(req)
        if not res.get("prompt_id"):
            raise ValueError("未拿到任务编号，请先检查 ComfyUI 队列")
        p.update(task=res["prompt_id"],attempt=p["attempt"]+1,error="",pending_seed=res["seed"])
    elif verb in ("poll","detach"):
        if not active:
            return view(doc)
        if verb=="detach":
            active.update(task="",error="已解除跟踪，请检查画廊和队列再重试")
        else:
            state=status(active["task"])
            if not state.get("done"):
                return view(doc)
            images=[im for im in state.get("images",[]) if im.get("filename") and im.get("type")=="output"]
            active["task"]=""
            if state.get("error") or not images:
                active["error"]=state.get("error") or "任务中断或没有成图，请检查队列再重试"
            else:
                im=images[-1]
                if active.get("image"):
                    active["previous"]={k:active.get(k) for k in ("image","used_seed","used_action")}
                active.update(image={"filename":im["filename"],"subfolder":im.get("subfolder","")},
                              error="",used_seed=active["pending_seed"],used_action=active["action"])
    else:
        raise ValueError("不支持的分镜操作")
    revision={"id":doc.pop("id"),"rev":doc.pop("rev")}
    saved=library.change(root,"edit",revision,doc,"comic")
    return view(dict(doc,**saved))
