"""Private recipe library. Only data compiled by Studio can become a replay."""
from contextlib import closing
import base64
import hashlib
import io
import json
import os
import sqlite3
import uuid
import studio_regions as regions

FIELDS = set("""
positive negative style_id width height seed quality_mode char_mode person_mode duo_gender
second_char_mode wardrobe_tags second_wardrobe_tags second_char_extra second_char_side
regional_split regional_axis regional_pct use_pose_cn pose_cn_type pose_cn_strength pose_cn_end
pose_skeleton_file pose_atlas_thumb checkpoint_name duo_layout
""".split())


def dependencies(graph):
    rows = []
    for key, node in graph.items():
        i = node.get("inputs", {})
        for name in ("ckpt_name", "unet_name", "vae_name", "clip_name", "lora_name", "control_net_name", "model_name"):
            if isinstance(i.get(name), str):
                rows.append(dict(kind=node["class_type"], name=i[name],
                                 model=i.get("strength_model"), clip=i.get("strength_clip")))
                if key.startswith("fix"):
                    rows[-1]["branch"]=True
    return rows


def fingerprint(graph):
    # Reject silent changes in any input (including edited triggers, negative text and sampler).
    # Output naming is unique per request, but never part of a sampling parameter.
    graph = {k: dict(node, inputs={n:v for n,v in node["inputs"].items() if n != "filename_prefix"})
             if node.get("class_type") == "SaveImage" else node for k,node in graph.items()}
    raw = json.dumps(graph, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def capture(body, graph, seed):
    request = {key: body[key] for key in FIELDS if key in body}
    request["seed"] = seed
    request.setdefault("width",832)
    request.setdefault("height",1216)
    request.setdefault("person_mode","solo")
    request.setdefault("char_mode", body.get("mode") or "general")
    request.setdefault("quality_mode", body.get("quality", "draft"))
    models = dependencies(graph)
    request["checkpoint_name"] = next((r["name"] for r in models
                                       if r["kind"] in ("CheckpointLoaderSimple", "UNETLoader")), "")
    external = any(n.get("class_type") in ("LoadImage", "LoadImageMask") for n in graph.values())
    return dict(request=request, models=models, fingerprint=fingerprint(graph),
                warning="原图依赖外部参考，请在工作台重新绑定后生成。" if external else "")


def _db(root):
    os.makedirs(root, exist_ok=True)
    db = sqlite3.connect(os.path.join(root, "creator.db"), timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS captures (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, kind TEXT, rev INTEGER, pos INTEGER, data TEXT)")
    return db


def remember(root, key, entry):
    data = json.dumps(entry, ensure_ascii=False, allow_nan=False)
    if len(data) > 100000:
        raise ValueError("配方内容过长")
    with closing(_db(root)) as db, db:
        db.execute("INSERT INTO captures VALUES(?, ?)", (key, data))
        db.execute("DELETE FROM captures WHERE rowid IN (SELECT rowid FROM captures ORDER BY rowid DESC LIMIT -1 OFFSET 256)")


def from_image(root, path, parse_legacy):
    from PIL import Image
    with Image.open(path) as im:
        if im.format != "PNG" or im.is_animated or im.width * im.height > 40000000:
            raise ValueError("请选择单帧 PNG（不超过 4000 万像素）")
        try:
            key = json.loads(im.info.get("studio_recipe_id", "null"))
            graph = json.loads(im.info.get("prompt", "{}"))
        except (ValueError, TypeError):
            raise ValueError("图片元数据不可读")
        with closing(_db(root)) as db:
            row = isinstance(key, str) and db.execute("SELECT data FROM captures WHERE id=?", (key,)).fetchone()
        if row and json.loads(row[0])["fingerprint"] == fingerprint(graph):
            entry = json.loads(row[0])
        else:
            with open(path, "rb") as f:
                meta = parse_legacy(f.read())
            if not meta.get("found"):
                raise ValueError("没有找到可用的原生 PNG 提示词，请改选原始出图。")
            request = {k: meta.get(k) for k in ("positive", "negative", "width", "height", "seed")}
            for field, actual in (("width",im.width), ("height",im.height)):
                v = request.get(field)
                if type(v) is not int or not 256 <= v <= 4096:
                    request[field] = max(256,min(4096,actual//16*16))
            request.update(char_mode="general", style_id="none", quality_mode="draft", person_mode="solo")
            entry = capture(request, graph, meta["seed"])
            entry.update(fingerprint="", warning="仅恢复旧图提示词和基础参数。核对角色、模型与画幅后再生成。")
        im.thumbnail((360, 300))
        out = io.BytesIO()
        im.convert("RGB").save(out, "JPEG", quality=83)
    entry["cover"] = base64.b64encode(out.getvalue()).decode("ascii")
    return entry


def _label(value, default=""):
    return str(value or "").strip()[:80] or default


def _unpack(row):
    key, rev, data = row
    return dict(json.loads(data), id=key, rev=rev)


def items(root, kind="recipe"):
    with closing(_db(root)) as db:
        return [_unpack(r) for r in db.execute("SELECT id,rev,data FROM items WHERE kind=? ORDER BY pos DESC,rowid DESC", (kind,))]


def get(root, key, kind="recipe"):
    with closing(_db(root)) as db:
        row = db.execute("SELECT id,rev,data FROM items WHERE id=? AND kind=?", (key, kind)).fetchone()
    if not row:
        raise ValueError("此条目已移除，请刷新列表")
    return _unpack(row)


def change(root, op, body, entry=None, kind="recipe"):
    # Serialise edits and compare the version the editor actually saw.
    with closing(_db(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if op == "add":
            key = uuid.uuid4().hex
            if kind == "recipe":
                entry.update(title=_label(body.get("title"), "未命名配方"),
                             group=_label(body.get("group")), favorite=False)
            db.execute("INSERT INTO items SELECT ?,?,1,COALESCE(MAX(pos),0)+1,? FROM items WHERE kind=?",
                       (key, kind, json.dumps(entry, ensure_ascii=False, allow_nan=False), kind))
            return {"id": key, "rev": 1}
        key = body.get("id")
        row = db.execute("SELECT rev,data FROM items WHERE id=? AND kind=?", (key, kind)).fetchone()
        if not row or body.get("rev") != row[0]:
            raise ValueError("内容已在其他页面更改，请刷新后重试")
        if op == "delete":
            db.execute("DELETE FROM items WHERE id=? AND kind=?", (key, kind))
            return {"deleted": key}
        if op == "order":
            keys = [r[0] for r in db.execute("SELECT id FROM items WHERE kind=? ORDER BY pos DESC,rowid DESC", (kind,))]
            before = body.get("before")
            if before not in keys or before == key:
                raise ValueError("请重新选择排序位置")
            keys.remove(key)
            keys.insert(keys.index(before) + int(bool(body.get("after"))), key)
            db.executemany("UPDATE items SET pos=? WHERE id=?", enumerate(reversed(keys)))
            return {"id": key}
        if op != "edit":
            raise ValueError("未知编辑操作")
        if kind == "recipe":
            entry = json.loads(row[1])
            entry.update(title=_label(body.get("title"), entry["title"]),
                         group=_label(body.get("group", entry["group"])),
                         favorite=bool(body.get("favorite", entry["favorite"])))
        db.execute("UPDATE items SET rev=rev+1,data=? WHERE id=?",
                   (json.dumps(entry, ensure_ascii=False, allow_nan=False), key))
        return {"id": key, "rev": row[0] + 1}


def public_template(data):
    """Construct an anonymous numeric template, never redact arbitrary private strings in place."""
    out = {}
    for field, default, low, high in (("width", 832, 256, 4096), ("height", 1216, 256, 4096),
                                      ("seed", 0, 0, 2**53 - 1), ("regional_pct", 50, 10, 90)):
        val = data.get(field) or default
        if type(val) is not int or not low <= val <= high:
            raise ValueError("无效的参数 " + field)
        out[field] = val
    for key, options in {"regional_axis": ("lr", "tb"), "second_char_side": ("right", "left", "front", "back"),
                         "person_mode": ("solo", "duo", "duo_ff", "duo_mm", "duo_fm", "multi"), "quality_mode": ("draft", "2k", "turbo", "fast")}.items():
        out[key] = data[key] if data.get(key) in options else options[0]
    out["regional_split"] = data.get("regional_split", True) is True
    cfg = regions.layout(data.get("duo_layout"))
    if cfg:
        out["duo_layout"] = {k:cfg[k] for k in ("boxes","weights","refine","denoise")}
    return {"format": "xingying.recipe/1", "settings": out}


def import_template(body):
    doc = body.get("template")
    if (not isinstance(doc, dict) or not isinstance(doc.get("settings"), dict)
            or json.dumps(public_template(doc["settings"]), sort_keys=True) != json.dumps(doc, sort_keys=True)):
        raise ValueError("只支持星映脱敏配方。请将工作流 JSON 交给工作流体检。")
    return dict(request=public_template(doc["settings"])["settings"], models=[], fingerprint="",
                warning="脱敏模板不含人物、底模和提示词。请先在本机补齐这些信息。", cover="")
