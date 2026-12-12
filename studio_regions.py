"""Opt-in geometry and masked single-character passes for Studio-generated API graphs."""
import math


def _number(value, lo, hi, title):
    if type(value) not in (float, int) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{title}应在 {lo} 到 {hi} 之间")
    return value


def boxes(value):
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("请分别设置主角和副角的范围")
    out = []
    for row in value:
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("区域需要横纵坐标和宽高")
        x, y, w, h = [round(_number(v, 0, 100, "坐标")) for v in row]
        if min(w, h) < 8 or x + w > 100 or y + h > 100:
            raise ValueError("区域不能超出画幅，宽高至少为 8%")
        out.append([x, y, w, h])
    (x, y, w, h), (a, b, c, d) = out
    overlap = max(0, min(x+w, a+c)-max(x, a)) * max(0, min(y+h, b+d)-max(y, b))
    if overlap > 0.85 * c * d:
        raise ValueError("主角已覆盖副角的大部分区域，请拉开两个选框")
    return out


def layout(value):
    if value is None:
        return {}
    if not isinstance(value, dict) or set(value) - {"boxes", "weights", "refine", "denoise", "repair", "references"}:
        raise ValueError("无法识别的双人布局")
    cfg = {"boxes": boxes(value.get("boxes")), "refine": value.get("refine", "off"),
           "denoise": _number(value.get("denoise", .42), .15, .85, "重绘强度")}
    if cfg["refine"] not in ("off", "primary", "secondary", "both"):
        raise ValueError("请选择精修对象")
    weights = value.get("weights", [None, None])
    if not isinstance(weights, list) or len(weights) != 2:
        raise ValueError("需要两项角色权重")
    cfg["weights"] = [None if w is None else _number(w, 0, 1.5, "角色权重") for w in weights]
    for key in ("repair", "references"):
        if value.get(key):
            if cfg["refine"] == "off":
                raise ValueError("请先选择局部精修对象")
            cfg[key] = value[key]
    if "references" in cfg:
        refs = cfg["references"]
        if not cfg["boxes"] or not isinstance(refs, list) or len(refs) != 2:
            raise ValueError("角色参考需要两个自由框")
        for i, ref in enumerate(refs):
            if ref and cfg["refine"] not in ("both", ("primary", "secondary")[i]):
                raise ValueError("参考图必须对应已启用精修的角色")
    return cfg


def placement(rects):
    (x, y, w, h), (a, b, c, d) = rects
    dx, dy = 2*(a-x)+c-w, 2*(b-y)+d-h
    v = dy if abs(dy) > abs(dx) else dx
    return ("tb" if abs(dy) > abs(dx) else "lr", "left" if v < 0 else "right")


def add(g, key, kind, **inputs):
    g[key] = {"class_type": kind, "inputs": inputs}
    return [key, 0]


def pixels(box, width, height):
    x,y,w,h = box
    a,b = round(x*width/100), round(y*height/100)
    return a,b,round((x+w)*width/100)-a,round((y+h)*height/100)-b


def apply_boxes(g, cfg, pair, width, height):
    # Keep 43/44 in spatial order for existing text conditioning. Boxes follow *roles*.
    ids = ("44", "43") if pair["sec_on_left"] else ("43", "44")
    for key in ("40", "41"):
        g.pop(key, None)
    for idx, box in enumerate(cfg["boxes"]):
        x,y,w,h = pixels(box,width,height)
        feather = min(64, max(2, round(min(w,h)*.10)))
        tag = "box" + str(idx)
        solid = add(g,tag,"SolidMask",value=1.,width=w,height=h)
        blend = add(g,tag+"edge","FeatherMask",mask=solid,left=feather if x else 0,
                    top=feather if y else 0,right=feather if x+w<width else 0,bottom=feather if y+h<height else 0)
        mask = add(g, "boxB" if idx else ids[0], "MaskComposite",
                   destination=["42",0],source=blend,x=x,y=y,operation="add")
        if idx:
            add(g,ids[1],"MaskComposite",destination=mask,source=[ids[0],0],x=0,y=0,operation="subtract")


def finish(result, cfg, pair, names, width, height):
    if not cfg:
        return result
    g, seed, meta = result
    anima = meta.get("arch") == "anima"
    if anima:
        width, height = max(256,int(width)//16*16), max(256,int(height)//16*16)
    if cfg["boxes"] or cfg["refine"] != "off":
        if not pair or "43" not in g:
            raise ValueError("需要两个独立角色和可用的分区，请检查角色、分区开关或重叠姿势。")
    if cfg["boxes"]:
        apply_boxes(g, cfg, pair, width, height)
        meta["regional_split"] = "自由框 · 重叠处主角优先"
    if names[0] and names[0] == names[1] and (any(w is not None for w in cfg["weights"]) or cfg["refine"]!="off"):
        raise ValueError("两个角色共用同一 LoRA，无法独立调权或精修。请分别绑定。")
    strengths = [0.,0.]
    for key in ("4","4b"):
        if key not in g or not g[key]["class_type"].startswith("LoraLoader"):
            continue
        i = g[key]["inputs"]
        idx = names.index(i["lora_name"])
        weight = cfg["weights"][idx]
        if weight is not None:
            i["strength_model"] = weight
            if "strength_clip" in i:
                i["strength_clip"] = weight
        strengths[idx] = i["strength_model"]
    meta["char_lora"] = "+".join(str(w) for w in strengths if w) or 0.
    if cfg["refine"] == "off":
        return result
    if "16" not in g or g["26"]["inputs"]["images"] != ["16",0]:
        raise ValueError("区域精修请先用普通画质生成，再从画廊独立放大")
    if not anima and (int(width)%8 or int(height)%8):
        raise ValueError("SDXL 局部精修宽高应为 8 的倍数")
    vae = ["3",0] if anima else ["1",2]
    base = ["16",0]
    latent = ["15",0]
    if cfg.get("repair"):
        base = add(g,"fixSource","LoadImage",image=cfg["repair"])
        latent = add(g,"fixInput","VAEEncode",pixels=base,vae=vae)
    for idx,role in enumerate(("primary","secondary")):
        if cfg["refine"] not in ("both",role):
            continue
        if not strengths[idx]:
            raise ValueError("精修角色需绑定独立的 LoRA 且权重大于零")
        tag = "fix" + str(idx)
        side = "right" if bool(idx) != pair["sec_on_left"] else "left"
        mask = ["43" if side == "left" else "44", 0]
        # Branch from the original model. No other character LoRA reaches this sampler or encoder.
        model = ["1",0] if anima or "3" not in g else ["3",0]
        clip = ["2",0] if anima else ["1",1]
        model = add(g,tag+"lora","LoraLoader",model=model,clip=clip,lora_name=names[idx],
                    strength_model=strengths[idx],strength_clip=strengths[idx])
        clip = [tag+"lora",1]
        if anima:
            model = add(g,tag+"flow","ModelSamplingAuraFlow",model=model,shift=g["5"]["inputs"]["shift"])
        ref = cfg.get("references",[None,None])[idx]
        if ref:
            x,y,w,h = pixels(cfg["boxes"][idx],width,height)
            img = add(g,tag+"ref","LoadImage",image=ref)
            scaled = add(g,tag+"size","ImageScale",image=img,width=w,height=h,upscale_method="lanczos",crop="center")
            cropped = add(g,tag+"crop","CropMask",mask=mask,x=x,y=y,width=w,height=h)
            mixed = add(g,tag+"mix","ImageCompositeMasked",destination=base,source=scaled,x=x,y=y,
                        resize_source=False,mask=cropped)
            latent = add(g,tag+"encode","VAEEncode",pixels=mixed,vae=vae)
        pos = add(g,tag+"pos","CLIPTextEncode",clip=clip,text=pair[side+"_pos"])
        neg = add(g,tag+"neg","CLIPTextEncode",clip=clip,text=pair[side+"_neg"])
        masked = add(g,tag+"mask","SetLatentNoiseMask",samples=latent,mask=mask)
        sampler = dict(g["15"]["inputs"], model=model, positive=pos, negative=neg,
                       latent_image=masked, seed=(seed+101+idx)%(2**48), steps=10, denoise=cfg["denoise"])
        latent = add(g,tag+"sample","KSampler",**sampler)
        decoded = add(g,tag+"decode","VAEDecode",samples=latent,vae=vae)
        base = add(g,tag+"out","ImageCompositeMasked",destination=base,source=decoded,
                   mask=mask,resize_source=False,x=0,y=0)
    g["26"]["inputs"]["images"] = base
    meta["regional_split"] += " · 分角色精修"
    return result
