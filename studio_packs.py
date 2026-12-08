"""Modular extension-pack loader for Anime Prompt Studio (Core + Private Packs).

Directory layout:
    packs/
      README.md
      _example_pack/manifest.json    (template; disabled by default)
      <pack_id>/
        manifest.json
        characters.json              (optional extra characters / OCs)
        wardrobe_ext.json            (optional extra wardrobe/accessory categories)
        poses_ext.json               (optional extra poses/skeletons)
        scenes_ext.json              (optional extra scenes)
        styles_ext.json              (optional extra style recipes)
        char_presets_ext.json        (optional extra character preset categories)
        studios.json                 (optional dynamic studio schemas/presets/snippets)
        guards.json                  (optional dynamic anti-bleed / entanglement keywords)
        pose_skeletons/              (optional skeleton PNGs)
        assets/                      (optional preview images served via /api/packs/asset/)
"""

import copy
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import uuid
import zipfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PACKS_DIR = os.path.join(BASE_DIR, "packs")

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_BACKEND_CACHE = {}


def _read_json(path, default=None):
    if not path or not os.path.isfile(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[packs] failed to read {path}: {e}", flush=True)
        return default


def discover_packs(packs_dir=None):
    """Discover all enabled packs under packs/ sorted by (priority, id)."""
    root = packs_dir or PACKS_DIR
    if not os.path.isdir(root):
        return []
    found = []
    for name in sorted(os.listdir(root)):
        pdir = os.path.join(root, name)
        if not os.path.isdir(pdir):
            continue
        mpath = os.path.join(pdir, "manifest.json")
        if not os.path.isfile(mpath):
            continue
        manifest = _read_json(mpath)
        if not isinstance(manifest, dict):
            continue
        if manifest.get("enabled", True) is False:
            continue
        if name.startswith("_") and manifest.get("enabled") is not True:
            continue
        pack_id = str(manifest.get("id") or name).strip()
        if not _SAFE_ID_RE.match(pack_id):
            continue
        found.append({
            "id": pack_id,
            "dir": pdir,
            "manifest": manifest,
            "priority": int(manifest.get("priority", 100) or 100),
        })
    found.sort(key=lambda x: (x["priority"], x["id"]))
    return found


def strip_pack_items(data):
    """Return a clean copy of a category/style JSON without pack-injected items."""
    if not isinstance(data, dict):
        return data
    out = copy.deepcopy(data)
    if isinstance(out.get("categories"), list):
        kept_cats = []
        for c in out["categories"]:
            if not isinstance(c, dict) or c.get("_pack_id"):
                continue
            items = [it for it in (c.get("items") or []) if isinstance(it, dict) and not it.get("_pack_id")]
            c["items"] = items
            kept_cats.append(c)
        out["categories"] = kept_cats
    if isinstance(out.get("styles"), list):
        out["styles"] = [s for s in out["styles"] if isinstance(s, dict) and not s.get("_pack_id")]
    return out


def _rewrite_asset_url(val, pack_id):
    if not isinstance(val, str) or not val:
        return val
    if val.startswith("pack_asset://"):
        rel = val[len("pack_asset://"):].lstrip("/")
        return f"/api/packs/asset/{pack_id}/{rel}"
    return val


def merge_category_library(core_data, lib_key, packs=None):
    """Merge pack-provided categories/items into a copy of core category library."""
    merged = copy.deepcopy(core_data if isinstance(core_data, dict) else {"categories": []})
    cats = merged.setdefault("categories", [])
    cat_index = {c.get("id"): c for c in cats if isinstance(c, dict) and c.get("id")}
    seen_item_ids = set()
    for c in cats:
        for it in (c.get("items") or []):
            if isinstance(it, dict) and it.get("id"):
                seen_item_ids.add(it["id"])

    active_packs = discover_packs() if packs is None else packs
    front_cats = []
    for p in active_packs:
        libs = p["manifest"].get("libraries") or {}
        rel = libs.get(lib_key)
        if not rel:
            continue
        ext = _read_json(os.path.join(p["dir"], rel))
        if not isinstance(ext, dict):
            continue
        pack_id = p["id"]
        for c in (ext.get("categories") or []):
            if not isinstance(c, dict) or not c.get("id"):
                continue
            cid = c["id"]
            ext_items = []
            for it in (c.get("items") or []):
                if not isinstance(it, dict) or not it.get("id"):
                    continue
                if it["id"] in seen_item_ids:
                    continue
                seen_item_ids.add(it["id"])
                ni = copy.deepcopy(it)
                ni["_pack_id"] = pack_id
                if ni.get("preview"):
                    ni["preview"] = _rewrite_asset_url(ni["preview"], pack_id)
                ext_items.append(ni)
            if cid in cat_index:
                cat_index[cid].setdefault("items", []).extend(ext_items)
            elif ext_items:
                nc = copy.deepcopy(c)
                nc["items"] = ext_items
                nc["_pack_id"] = pack_id
                cat_index[cid] = nc
                if nc.get("insert_first"):
                    front_cats.append(nc)
                else:
                    cats.append(nc)
    if front_cats:
        merged["categories"] = front_cats + cats
    return merged


def merge_styles_library(core_data, packs=None):
    """Merge pack-provided styles into a copy of core styles library."""
    merged = copy.deepcopy(core_data if isinstance(core_data, dict) else {"styles": []})
    styles = merged.setdefault("styles", [])
    seen = {s.get("id") for s in styles if isinstance(s, dict) and s.get("id")}
    active_packs = discover_packs() if packs is None else packs
    for p in active_packs:
        libs = p["manifest"].get("libraries") or {}
        rel = libs.get("styles")
        if not rel:
            continue
        ext = _read_json(os.path.join(p["dir"], rel))
        if not isinstance(ext, dict):
            continue
        pack_id = p["id"]
        for s in (ext.get("styles") or []):
            if not isinstance(s, dict) or not s.get("id") or s["id"] in seen:
                continue
            seen.add(s["id"])
            ns = copy.deepcopy(s)
            ns["_pack_id"] = pack_id
            if ns.get("preview"):
                ns["preview"] = _rewrite_asset_url(ns["preview"], pack_id)
            styles.append(ns)
    return merged


def merge_characters_config(core_default_mode, core_chars, packs=None):
    """Merge pack-provided characters/OCs with core characters.

    Pack OCs are placed ahead of generic utility modes (scenery/general) so
    studio users immediately see their OCs first, while empty-pack Core keeps
    the clean generic starter list.
    """
    active_packs = discover_packs() if packs is None else packs
    default_mode = core_default_mode
    pack_chars = []
    pack_ids_seen = set()

    for p in active_packs:
        libs = p["manifest"].get("libraries") or {}
        rel = libs.get("characters")
        if not rel:
            continue
        ext = _read_json(os.path.join(p["dir"], rel))
        if not isinstance(ext, dict):
            continue
        pack_id = p["id"]
        if ext.get("default_mode"):
            default_mode = ext["default_mode"]
        for ch in (ext.get("characters") or []):
            if not isinstance(ch, dict) or not ch.get("id"):
                continue
            if ch["id"] in pack_ids_seen:
                continue
            pack_ids_seen.add(ch["id"])
            nc = copy.deepcopy(ch)
            nc["_pack_id"] = pack_id
            if nc.get("preview"):
                nc["preview"] = _rewrite_asset_url(nc["preview"], pack_id)
            pack_chars.append(nc)

    if not pack_chars:
        return default_mode, list(core_chars or [])

    # Drop generic placeholder `my_oc` when a studio pack supplies real OCs
    has_real_pack_oc = any(c.get("is_char_mode", True) for c in pack_chars)
    core_kept = []
    for ch in (core_chars or []):
        cid = ch.get("id")
        if cid in pack_ids_seen:
            continue
        if has_real_pack_oc and cid == "my_oc" and not ch.get("lora_name"):
            continue
        core_kept.append(copy.deepcopy(ch))

    return default_mode, pack_chars + core_kept


def get_pack_guards(packs=None):
    """Collect dynamic anti-bleed / entanglement keywords & rules from packs."""
    out = {
        "entangled_keywords": [],
        "personal_mark_keywords": [],
        "anti_smile_keywords": [],
        "hand_action_keywords": [],
        "futa_detect_keywords": [],
        "futa_dual_keywords": [],
        "futa_strip_keywords": [],
        "futa_duo_inject": {},
        "futa_neg_guards": {},
        "duo_fm_extra_bleed_rules": [],
        "trigger_aliases": {},
        "solo_override_names": [],
        "replace_char_names": [],
        "vision_char_hints": {},
        "outfit_bleed_guards": [],
    }
    active_packs = discover_packs() if packs is None else packs
    for p in active_packs:
        rel = p["manifest"].get("guards")
        if not rel:
            continue
        g = _read_json(os.path.join(p["dir"], rel))
        if not isinstance(g, dict):
            continue
        for k in (
            "entangled_keywords", "personal_mark_keywords", "anti_smile_keywords",
            "hand_action_keywords", "futa_detect_keywords", "futa_dual_keywords",
            "futa_strip_keywords", "duo_fm_extra_bleed_rules",
            "solo_override_names", "replace_char_names", "outfit_bleed_guards",
        ):
            vals = g.get(k)
            if isinstance(vals, list):
                out[k].extend(vals)
        for k in ("trigger_aliases", "vision_char_hints", "futa_duo_inject", "futa_neg_guards"):
            vals = g.get(k)
            if isinstance(vals, dict):
                out[k].update(vals)
    return out


def _summarize_pack(pack_id, pdir, manifest):
    enabled = manifest.get("enabled", True) is not False
    raw_pages = manifest.get("pages") if isinstance(manifest.get("pages"), list) else []
    pages = []
    for pg in raw_pages:
        if not isinstance(pg, dict) or not pg.get("id") or not pg.get("entry"):
            continue
        entry = str(pg.get("entry") or "").lstrip("/")
        if ".." in entry.split("/"):
            continue
        pages.append({
            "pack_id": pack_id,
            "id": str(pg["id"]),
            "label": str(pg.get("label") or pg["id"]),
            "badge": str(pg.get("badge") or ("DLC" if manifest.get("official_dlc") else "扩展")),
            "icon": str(pg.get("icon") or "dlc"),
            "url": f"/dlc/{pack_id}/{entry}",
        })
    return {
        "id": pack_id,
        "name": str(manifest.get("name") or pack_id),
        "version": str(manifest.get("version") or "1.0.0"),
        "description": str(manifest.get("description") or ""),
        "author": str(manifest.get("author") or ""),
        "enabled": enabled,
        "official_dlc": bool(manifest.get("official_dlc")),
        "enables_nsfw_filter": bool(manifest.get("enables_nsfw_filter")),
        "has_backend": bool(manifest.get("backend")),
        "pages": pages,
        "priority": int(manifest.get("priority", 100) or 100),
        "dir": pdir,
    }


def list_all_packs(packs_dir=None):
    """List all installed packs (both enabled and disabled, excluding underscore templates)."""
    root = packs_dir or PACKS_DIR
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root)):
        if name.startswith("_"):
            continue
        pdir = os.path.join(root, name)
        if not os.path.isdir(pdir):
            continue
        mpath = os.path.join(pdir, "manifest.json")
        if not os.path.isfile(mpath):
            continue
        manifest = _read_json(mpath)
        if not isinstance(manifest, dict):
            continue
        pack_id = str(manifest.get("id") or name).strip()
        if not _SAFE_ID_RE.match(pack_id):
            continue
        info = _summarize_pack(pack_id, pdir, manifest)
        info.pop("dir", None)
        out.append(info)
    out.sort(key=lambda x: (0 if x.get("official_dlc") else 1, x.get("priority", 100), x["id"]))
    return out


def set_pack_enabled(pack_id, enabled, packs_dir=None):
    """Toggle a pack's enabled flag in packs/<pack_id>/manifest.json."""
    pid = str(pack_id or "").strip()
    if not _SAFE_ID_RE.match(pid):
        raise ValueError("无效的扩展包 ID")
    root = packs_dir or PACKS_DIR
    target_dir = None
    target_manifest = None
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            if name.startswith("_"):
                continue
            pdir = os.path.join(root, name)
            mpath = os.path.join(pdir, "manifest.json")
            if not os.path.isfile(mpath):
                continue
            m = _read_json(mpath)
            if isinstance(m, dict) and str(m.get("id") or name).strip() == pid:
                target_dir = pdir
                target_manifest = m
                break
    if not target_dir or not isinstance(target_manifest, dict):
        raise FileNotFoundError(f"未找到扩展包：{pid}")
    target_manifest["enabled"] = bool(enabled)
    mpath = os.path.join(target_dir, "manifest.json")
    tmp = mpath + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(target_manifest, f, ensure_ascii=False, indent=2)
    os.replace(tmp, mpath)
    _BACKEND_CACHE.pop(pid, None)
    libs = target_manifest.get("libraries") or {}
    requires_restart = bool(libs.get("characters"))
    return {
        "ok": True,
        "pack_id": pid,
        "enabled": bool(enabled),
        "requires_restart": requires_restart,
        "packs": list_all_packs(packs_dir=root),
    }


def get_dlc_pages(packs=None):
    """Collect sidebar/rail page entries declared by enabled DLC packs."""
    active_packs = discover_packs() if packs is None else packs
    pages = []
    seen = set()
    for p in active_packs:
        info = _summarize_pack(p["id"], p["dir"], p["manifest"])
        for pg in info["pages"]:
            key = f"{pg['pack_id']}:{pg['id']}"
            if key in seen:
                continue
            seen.add(key)
            pages.append(pg)
    return pages


def _find_enabled_pack(pack_id, packs_dir=None):
    pid = str(pack_id or "").strip()
    if not _SAFE_ID_RE.match(pid):
        return None
    for p in discover_packs(packs_dir=packs_dir):
        if p["id"] == pid:
            return p
    return None


def resolve_pack_ui_file(pack_id, rel_path, packs_dir=None):
    """Safely resolve a static UI asset inside an enabled pack's ui/ directory."""
    pack = _find_enabled_pack(pack_id, packs_dir=packs_dir)
    if not pack:
        return None
    clean_rel = os.path.normpath(str(rel_path or "")).lstrip("\\/")
    if not clean_rel or clean_rel.startswith("..") or os.path.isabs(clean_rel):
        return None
    base = os.path.abspath(os.path.join(pack["dir"], "ui"))
    cand = os.path.abspath(os.path.join(base, clean_rel))
    if cand.startswith(base + os.sep) and os.path.isfile(cand):
        return cand
    return None


def load_pack_backend(pack_id, packs_dir=None):
    """Dynamically load and cache an enabled pack's backend.py module."""
    pack = _find_enabled_pack(pack_id, packs_dir=packs_dir)
    if not pack:
        _BACKEND_CACHE.pop(str(pack_id or ""), None)
        return None
    brel = str(pack["manifest"].get("backend") or "").strip()
    if not brel:
        return None
    clean_rel = os.path.normpath(brel).lstrip("\\/")
    if not clean_rel or clean_rel.startswith("..") or os.path.isabs(clean_rel):
        return None
    pdir = os.path.abspath(pack["dir"])
    bpath = os.path.abspath(os.path.join(pdir, clean_rel))
    if not (bpath.startswith(pdir + os.sep) and os.path.isfile(bpath)):
        return None
    mtime = os.path.getmtime(bpath)
    cached = _BACKEND_CACHE.get(pack["id"])
    if cached and cached.get("path") == bpath and cached.get("mtime") == mtime:
        return cached["module"]
    mod_name = f"studio_dlc_{pack['id']}_backend"
    spec = importlib.util.spec_from_file_location(mod_name, bpath)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    if pdir not in sys.path:
        sys.path.insert(0, pdir)
    spec.loader.exec_module(mod)
    _BACKEND_CACHE[pack["id"]] = {"path": bpath, "mtime": mtime, "module": mod}
    return mod


def dispatch_dlc_api(pack_id, method, subpath, query, body, host_ctx, packs_dir=None):
    """Dispatch /api/dlc/<pack_id>/<subpath> to an enabled pack's backend module."""
    mod = load_pack_backend(pack_id, packs_dir=packs_dir)
    if mod is None:
        return 404, "application/json; charset=utf-8", {"error": f"DLC '{pack_id}' 未安装或已禁用"}
    fn = getattr(mod, "handle_request", None)
    if not callable(fn):
        return 500, "application/json; charset=utf-8", {"error": f"DLC '{pack_id}' 缺少 handle_request 入口"}
    return fn(method, subpath, query, body, host_ctx)


def get_packs_bundle(packs=None):
    """Build unified frontend bundle payload for GET /api/packs/bundle."""
    active_packs = discover_packs() if packs is None else packs
    studios = {
        "deco_types": [],
        "deco_parts": [],
        "deco_reveals": [],
        "cutout_presets": [],
        "species_presets": [],
        "mod_subs": {},
        "modifier_combos": [],
        "expr_presets": [],
        "expr_axes_ext": {},
        "male_fx": {
            "presets": [],
            "single_axes_ext": {},
            "multi_axes_ext": {},
        },
        "insertion": {
            "presets": [],
            "single_axes": [],
            "multi_axes": [],
            "weights": [],
        },
        "full_presets": [],
        "block_snippets": [],
    }
    enables_nsfw_filter = False
    meta_list = []

    for p in active_packs:
        m = p["manifest"]
        if m.get("enables_nsfw_filter"):
            enables_nsfw_filter = True
        meta_list.append({
            "id": p["id"],
            "name": m.get("name") or p["id"],
            "version": m.get("version") or "1.0.0",
            "enables_nsfw_filter": bool(m.get("enables_nsfw_filter")),
        })
        srel = m.get("studios")
        if not srel:
            continue
        sdata = _read_json(os.path.join(p["dir"], srel))
        if not isinstance(sdata, dict):
            continue
        for list_key in ("deco_types", "deco_parts", "deco_reveals", "cutout_presets", "species_presets", "modifier_combos", "expr_presets", "full_presets", "block_snippets"):
            if isinstance(sdata.get(list_key), list):
                studios[list_key].extend(sdata[list_key])
        if isinstance(sdata.get("mod_subs"), dict):
            studios["mod_subs"].update(sdata["mod_subs"])
        if isinstance(sdata.get("expr_axes_ext"), dict):
            for ax_k, opts in sdata["expr_axes_ext"].items():
                if isinstance(opts, list):
                    studios["expr_axes_ext"].setdefault(ax_k, []).extend(opts)
        if isinstance(sdata.get("male_fx"), dict):
            mf = sdata["male_fx"]
            if isinstance(mf.get("presets"), list):
                studios["male_fx"]["presets"].extend(mf["presets"])
            for ext_k in ("single_axes_ext", "multi_axes_ext"):
                if isinstance(mf.get(ext_k), dict):
                    for ax_k, val in mf[ext_k].items():
                        if isinstance(val, dict):
                            cur = studios["male_fx"][ext_k].setdefault(ax_k, {})
                            if val.get("full_axis"):
                                cur["full_axis"] = val["full_axis"]
                            if isinstance(val.get("options"), list):
                                cur.setdefault("options", []).extend(val["options"])
                        elif isinstance(val, list):
                            cur = studios["male_fx"][ext_k].setdefault(ax_k, {})
                            cur.setdefault("options", []).extend(val)
        if isinstance(sdata.get("insertion"), dict):
            ins = sdata["insertion"]
            for ik in ("presets", "single_axes", "multi_axes", "weights"):
                if isinstance(ins.get(ik), list) and ins[ik]:
                    if ik == "presets":
                        studios["insertion"][ik].extend(ins[ik])
                    else:
                        studios["insertion"][ik] = ins[ik]

    guards = get_pack_guards(active_packs)
    has_insertion = bool(studios["insertion"]["presets"] or studios["insertion"]["single_axes"])
    has_male_fx_nsfw = any(bool(p.get("nsfw")) for p in studios["male_fx"]["presets"])

    return {
        "packs": meta_list,
        "all_packs": list_all_packs(),
        "dlc_pages": get_dlc_pages(active_packs),
        "enables_nsfw_filter": enables_nsfw_filter,
        "has_insertion_studio": has_insertion,
        "has_male_fx_nsfw": has_male_fx_nsfw,
        "studios": studios,
        "guards": {
            "entangled_keywords": guards["entangled_keywords"],
            "anti_smile_keywords": guards["anti_smile_keywords"],
            "hand_action_keywords": guards["hand_action_keywords"],
            "futa_detect_keywords": guards["futa_detect_keywords"],
            "futa_dual_keywords": guards["futa_dual_keywords"],
            "futa_strip_keywords": guards["futa_strip_keywords"],
            "futa_duo_inject": guards["futa_duo_inject"],
        },
    }


def resolve_pack_asset(pack_id, rel_path, packs_dir=None):
    """Safely resolve a file inside packs/<pack_id>/assets or pose_skeletons."""
    if not _SAFE_ID_RE.match(str(pack_id or "")):
        return None
    clean_rel = os.path.normpath(str(rel_path or "")).lstrip("\\/")
    if not clean_rel or clean_rel.startswith("..") or os.path.isabs(clean_rel):
        return None
    root = packs_dir or PACKS_DIR
    pdir = os.path.abspath(os.path.join(root, pack_id))
    for sub in ("assets", "pose_skeletons"):
        base = os.path.abspath(os.path.join(pdir, sub))
        cand = os.path.abspath(os.path.join(base, clean_rel))
        if cand.startswith(base + os.sep) and os.path.isfile(cand):
            return cand
    return None


def find_pack_skeleton_path(filename, packs=None):
    """Search enabled packs' pose_skeletons/ folders for a skeleton PNG."""
    safe = os.path.basename(str(filename or ""))
    if not safe:
        return None
    active_packs = discover_packs() if packs is None else packs
    for p in active_packs:
        cand = os.path.join(p["dir"], "pose_skeletons", safe)
        if os.path.isfile(cand):
            return cand
    return None


MAX_PACK_ZIP_BYTES = 64 * 1024 * 1024
MAX_PACK_UNZIP_BYTES = 200 * 1024 * 1024
MAX_PACK_FILES = 2000


def _clean_zip_parts(raw_name):
    norm = str(raw_name or "").replace("\\", "/")
    if not norm or norm.startswith("/") or ":" in norm.split("/")[0]:
        return None
    parts = [p for p in norm.split("/") if p and p != "."]
    if not parts:
        return None
    for p in parts:
        if p == ".." or ":" in p:
            return None
    return parts


def _is_ignored_zip_parts(parts):
    if not parts:
        return True
    if any(p in ("__MACOSX", "__pycache__") for p in parts):
        return True
    if parts[-1] in (".DS_Store", "Thumbs.db"):
        return True
    return False


def import_pack_zip(zip_bytes, packs_dir=None, overwrite=True, initial_disabled_if_nsfw=True):
    """Safely validate and install a studio extension pack (.zip) into packs/<pack_id>/."""
    if not isinstance(zip_bytes, (bytes, bytearray)) or not zip_bytes:
        raise ValueError("未收到有效的 .zip 文件内容")
    if len(zip_bytes) > MAX_PACK_ZIP_BYTES:
        raise ValueError(f"扩展包体积超过限制（最大 {MAX_PACK_ZIP_BYTES // (1024 * 1024)} MB）")

    root = packs_dir or PACKS_DIR
    os.makedirs(root, exist_ok=True)

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), "r")
    except zipfile.BadZipFile:
        raise ValueError("无法解析压缩包：请确认上传的是标准 .zip 文件")

    with zf:
        entries = []
        manifest_candidates = []
        for zi in zf.infolist():
            if zi.is_dir():
                continue
            mode = (zi.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError(f"安全校验失败：压缩包内禁止包含符号链接 ({zi.filename})")
            parts = _clean_zip_parts(zi.filename)
            if parts is None:
                raise ValueError(f"安全校验失败：检测到非法文件路径 ({zi.filename})")
            if _is_ignored_zip_parts(parts):
                continue
            entries.append((zi, parts))
            if parts[-1] == "manifest.json":
                depth = len(parts) - 1
                if depth == 0 or depth == 1 or (depth == 2 and parts[0].lower() == "packs"):
                    manifest_candidates.append((depth, parts[:-1], zi))

        if not manifest_candidates:
            raise ValueError("压缩包内未找到有效的 manifest.json（支持根目录、<pack_id>/ 或 packs/<pack_id>/ 结构）")
        manifest_candidates.sort(key=lambda x: x[0])
        min_depth = manifest_candidates[0][0]
        top_cands = [c for c in manifest_candidates if c[0] == min_depth]
        if len(top_cands) > 1:
            raise ValueError("压缩包内检测到多个并列扩展包，请每次单独导入一个扩展包 .zip")

        _, prefix_parts, manifest_zi = top_cands[0]
        try:
            manifest = json.loads(zf.read(manifest_zi).decode("utf-8-sig"))
        except Exception as e:
            raise ValueError(f"manifest.json 解析失败：{e}")
        if not isinstance(manifest, dict):
            raise ValueError("manifest.json 顶层必须为 JSON 对象")

        fallback_id = prefix_parts[-1] if prefix_parts else ""
        pack_id = str(manifest.get("id") or fallback_id).strip()
        if not pack_id or pack_id.startswith("_") or not _SAFE_ID_RE.match(pack_id):
            raise ValueError(f"无效的扩展包 ID：{pack_id!r}（仅允许字母、数字、下划线和连字符，且不能以 _ 开头）")

        selected = []
        total_bytes = 0
        plen = len(prefix_parts)
        for zi, parts in entries:
            if plen and parts[:plen] != prefix_parts:
                continue
            rel_parts = parts[plen:]
            if not rel_parts:
                continue
            total_bytes += int(zi.file_size or 0)
            if total_bytes > MAX_PACK_UNZIP_BYTES:
                raise ValueError(f"解压后体积超过安全上限（{MAX_PACK_UNZIP_BYTES // (1024 * 1024)} MB）")
            selected.append((zi, rel_parts))
            if len(selected) > MAX_PACK_FILES:
                raise ValueError(f"压缩包内文件数量超过安全上限（{MAX_PACK_FILES} 个）")

        stage_dir = os.path.join(root, f"_import_tmp_{uuid.uuid4().hex[:10]}")
        backup_dir = os.path.join(root, f"_import_bak_{uuid.uuid4().hex[:10]}")
        target_dir = os.path.join(root, pack_id)
        if os.path.exists(target_dir) and not overwrite:
            raise FileExistsError(f"扩展包 {pack_id} 已存在")

        os.makedirs(stage_dir, exist_ok=True)
        extracted_count = 0
        try:
            stage_abs = os.path.abspath(stage_dir)
            for zi, rel_parts in selected:
                dst = os.path.abspath(os.path.join(stage_abs, *rel_parts))
                if not dst.startswith(stage_abs + os.sep):
                    raise ValueError(f"安全校验失败：路径越界 ({zi.filename})")
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with zf.open(zi, "r") as src_f, open(dst, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f, length=1024 * 128)
                extracted_count += 1

            manifest["id"] = pack_id
            is_nsfw_pack = bool(manifest.get("enables_nsfw_filter"))
            needs_age_confirm = False
            if is_nsfw_pack and initial_disabled_if_nsfw:
                manifest["enabled"] = False
                needs_age_confirm = True
            else:
                manifest["enabled"] = True

            m_dst = os.path.join(stage_abs, "manifest.json")
            with open(m_dst, "w", encoding="utf-8") as f:
                json.dump(manifest, f, ensure_ascii=False, indent=2)

            replaced = os.path.exists(target_dir)
            if replaced:
                os.replace(target_dir, backup_dir)
            try:
                os.replace(stage_dir, target_dir)
            except Exception:
                if replaced and os.path.exists(backup_dir) and not os.path.exists(target_dir):
                    os.replace(backup_dir, target_dir)
                raise
            finally:
                if os.path.exists(backup_dir):
                    shutil.rmtree(backup_dir, ignore_errors=True)
        except Exception:
            if os.path.exists(stage_dir):
                shutil.rmtree(stage_dir, ignore_errors=True)
            raise

    _BACKEND_CACHE.pop(pack_id, None)
    info = _summarize_pack(pack_id, target_dir, manifest)
    libs = manifest.get("libraries") or {}
    requires_restart = bool(libs.get("characters"))
    return {
        "ok": True,
        "pack_id": pack_id,
        "name": info["name"],
        "version": info["version"],
        "enabled": info["enabled"],
        "enables_nsfw_filter": info["enables_nsfw_filter"],
        "official_dlc": info["official_dlc"],
        "replaced": replaced,
        "file_count": extracted_count,
        "needs_age_confirm": needs_age_confirm,
        "requires_restart": requires_restart,
        "packs": list_all_packs(packs_dir=root),
    }


def _is_custom_asset_item(kind, item, cat_id=""):
    if not isinstance(item, dict) or item.get("_pack_id"):
        return False
    src = str(item.get("source") or "").strip().lower()
    iid = str(item.get("id") or "").strip().lower()
    if kind == "char_presets":
        return src in ("custom", "manual", "user") or str(cat_id) == "07_自定义收藏角色"
    if kind == "wardrobe":
        return src in ("manual", "custom", "custom_wardrobe", "user") or iid.startswith("custom_")
    if kind == "poses":
        return src in ("custom_pose", "manual", "custom", "user") or iid.startswith("pose_custom_")
    if kind == "scenes":
        return src in ("custom_scene", "manual", "custom", "user") or iid.startswith("scene_custom_")
    if kind == "styles":
        return src in ("custom_style", "manual", "custom", "user") or iid.startswith("style_custom_")
    return False


def _resolve_local_preview_file(preview_url, preview_dirs, item_id=""):
    pv = str(preview_url or "").split("?")[0].strip()
    fname = os.path.basename(pv) if pv else ""
    for d in preview_dirs:
        if not d or not os.path.isdir(d):
            continue
        if fname:
            cand = os.path.join(d, fname)
            if os.path.isfile(cand):
                return cand
        if item_id:
            for ext in (".jpg", ".png", ".webp"):
                cand = os.path.join(d, f"{item_id}{ext}")
                if os.path.isfile(cand):
                    return cand
    return None


_ABS_PATH_RE = re.compile(
    r"(?:[A-Za-z]:\\[^\s\"'`,;]+|/(?:Users|home|Volumes|mnt|var|tmp|opt)/[^\s\"'`,;]+)"
)


def _sanitize_value_for_share(val):
    if isinstance(val, str):
        return _ABS_PATH_RE.sub(lambda m: os.path.basename(m.group(0).replace("\\", "/")) or "<local-path>", val)
    if isinstance(val, list):
        return [_sanitize_value_for_share(x) for x in val]
    if isinstance(val, dict):
        return {k: _sanitize_value_for_share(v) for k, v in val.items()}
    return val


def _item_has_nsfw_text(item, checker):
    if not callable(checker) or not isinstance(item, dict):
        return False
    parts = []
    for k in ("name", "tags", "prompt", "positive", "appearance", "description", "tip", "use_case"):
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            parts.append(v)
    return bool(parts and checker(", ".join(parts)))


def _build_submission_markdown(pid, name, version, author, description, counts, preview_count, skeleton_count, skipped_nsfw, sample_lines):
    lines = [
        f"### Pack Info / 扩展包信息",
        f"- **Pack ID**: `{pid}`",
        f"- **Name**: {name}",
        f"- **Version**: `v{version}`",
        f"- **Author**: {author or 'Anonymous Contributor'}",
    ]
    if description:
        lines.append(f"- **Description**: {description}")
    lines.extend([
        f"- **Contents**: Characters `{counts['char_presets']}` · Wardrobe `{counts['wardrobe']}` · Poses `{counts['poses']}` · Scenes `{counts['scenes']}` · Styles `{counts['styles']}` (Previews: `{preview_count}`, Skeletons: `{skeleton_count}`)",
        f"- **SFW Sanitized**: Yes (`skipped_nsfw={skipped_nsfw}`, local absolute paths stripped)",
        "",
        "### Included Items Preview / 包含条目摘要",
    ])
    if sample_lines:
        lines.extend(sample_lines[:24])
        if len(sample_lines) > 24:
            lines.append(f"- ... and {len(sample_lines) - 24} more item(s)")
    else:
        lines.append("- *(empty)*")
    lines.extend([
        "",
        "### Attach Exported `.zip` / 拖入导出的扩展包",
        f"> Drag and drop `{pid}_v{version}.zip` below before clicking **Submit new issue**.",
    ])
    text = "\n".join(lines)
    return text[:3200]


def export_custom_pack_zip(
    pack_id,
    name="",
    version="1.0.0",
    description="",
    author="",
    core_data=None,
    preview_dirs=None,
    skeleton_dir="",
    selected_ids=None,
    preview_only=False,
    sfw_only=False,
    strip_local_paths=False,
    nsfw_text_checker=None,
):
    """Bundle user-created custom assets (+ previews & skeletons) into a portable packs/<pack_id>/ .zip."""
    pid = re.sub(r"[^A-Za-z0-9_-]+", "_", str(pack_id or "").strip()).strip("_-")
    if not pid or pid.startswith("_") or not _SAFE_ID_RE.match(pid):
        raise ValueError("无效的导出扩展包 ID（仅支持字母、数字、下划线和连字符，且不能以 _ 开头）")
    core_data = core_data or {}
    preview_dirs = preview_dirs or {}
    sel_map = selected_ids if isinstance(selected_ids, dict) else {}

    def _want(kind, item, cat_id=""):
        if kind in sel_map and isinstance(sel_map[kind], list):
            return item.get("id") in set(sel_map[kind])
        return _is_custom_asset_item(kind, item, cat_id=cat_id)

    assets_to_pack = {}  # arc_rel -> src_abs_path
    skels_to_pack = {}   # skel_fname -> src_abs_path
    counts = {"char_presets": 0, "wardrobe": 0, "poses": 0, "scenes": 0, "styles": 0}
    has_nsfw = False
    skipped_nsfw = 0
    sample_lines = []

    def _attach_preview(kind, item_copy):
        pdirs = preview_dirs.get(kind) or []
        if isinstance(pdirs, str):
            pdirs = [pdirs]
        src = _resolve_local_preview_file(item_copy.get("preview"), pdirs, item_copy.get("id", ""))
        if src:
            ext = os.path.splitext(src)[1].lower() or ".jpg"
            arc_fn = f"{kind}_{item_copy.get('id', 'item')}{ext}"
            assets_to_pack[arc_fn] = src
            item_copy["preview"] = f"/api/packs/asset/{pid}/{arc_fn}"
        else:
            item_copy.pop("preview", None)

    out_libs = {}
    for kind, lib_filename in (
        ("char_presets", "char_presets_ext.json"),
        ("wardrobe", "wardrobe_ext.json"),
        ("poses", "poses_ext.json"),
        ("scenes", "scenes_ext.json"),
    ):
        raw_lib = core_data.get(kind) or {}
        exported_cats = []
        for cat in raw_lib.get("categories", []):
            if cat.get("_pack_id"):
                continue
            kept_items = []
            for it in cat.get("items", []):
                if not _want(kind, it, cat_id=cat.get("id", "")):
                    continue
                is_item_nsfw = bool(it.get("nsfw") or cat.get("nsfw") or _item_has_nsfw_text(it, nsfw_text_checker))
                if sfw_only and is_item_nsfw:
                    skipped_nsfw += 1
                    continue
                ic = copy.deepcopy(it)
                ic.pop("_pack_id", None)
                if is_item_nsfw:
                    has_nsfw = True
                if strip_local_paths:
                    ic = _sanitize_value_for_share(ic)
                _attach_preview(kind, ic)
                if kind == "poses" and ic.get("skeleton_file") and skeleton_dir:
                    sf = os.path.basename(str(ic["skeleton_file"]))
                    sp = os.path.join(skeleton_dir, sf)
                    if os.path.isfile(sp):
                        skels_to_pack[sf] = sp
                        ic["skeleton"] = f"/api/packs/asset/{pid}/{sf}"
                        ic["skeleton_file"] = sf
                kept_items.append(ic)
                tag_preview = str(ic.get("tags") or ic.get("appearance") or "").strip()[:90]
                sample_lines.append(f"- `[{kind}]` **{ic.get('name') or ic.get('id')}**: `{tag_preview}`")
            if kept_items:
                cc = {k: v for k, v in cat.items() if k not in ("items", "_pack_id")}
                if strip_local_paths:
                    cc = _sanitize_value_for_share(cc)
                cc["items"] = kept_items
                exported_cats.append(cc)
                counts[kind] += len(kept_items)
        if exported_cats:
            out_libs[kind] = (lib_filename, {"categories": exported_cats})

    raw_styles = core_data.get("styles") or {}
    exported_styles = []
    for s in raw_styles.get("styles", []):
        if not _want("styles", s):
            continue
        is_style_nsfw = bool(s.get("nsfw") or _item_has_nsfw_text(s, nsfw_text_checker))
        if sfw_only and is_style_nsfw:
            skipped_nsfw += 1
            continue
        sc = copy.deepcopy(s)
        sc.pop("_pack_id", None)
        if is_style_nsfw:
            has_nsfw = True
        if strip_local_paths:
            sc = _sanitize_value_for_share(sc)
        _attach_preview("styles", sc)
        exported_styles.append(sc)
        tag_preview = str(sc.get("tags") or "").strip()[:90]
        sample_lines.append(f"- `[styles]` **{sc.get('name') or sc.get('id')}**: `{tag_preview}`")
    if exported_styles:
        counts["styles"] = len(exported_styles)
        out_libs["styles"] = ("styles_ext.json", {"styles": exported_styles})

    total_items = sum(counts.values())
    clean_name = (name or pid).strip()
    clean_ver = (version or "1.0.0").strip()
    clean_author = (author or "").strip()
    clean_desc = (description or "").strip()
    if strip_local_paths:
        clean_name = _sanitize_value_for_share(clean_name)
        clean_author = _sanitize_value_for_share(clean_author)
        clean_desc = _sanitize_value_for_share(clean_desc)

    summary = {
        "ok": True,
        "pack_id": pid,
        "name": clean_name,
        "version": clean_ver,
        "author": clean_author,
        "description": clean_desc,
        "counts": counts,
        "total_items": total_items,
        "preview_count": len(assets_to_pack),
        "skeleton_count": len(skels_to_pack),
        "enables_nsfw_filter": False if sfw_only else has_nsfw,
        "sfw_only": bool(sfw_only),
        "skipped_nsfw_count": skipped_nsfw,
        "submission_markdown": _build_submission_markdown(
            pid, clean_name, clean_ver, clean_author, clean_desc,
            counts, len(assets_to_pack), len(skels_to_pack), skipped_nsfw, sample_lines,
        ),
    }
    if preview_only:
        return None, summary
    if total_items == 0:
        if sfw_only and skipped_nsfw > 0:
            raise ValueError(f"检测到的 {skipped_nsfw} 项自定义资产均触发 SFW 社区过滤，公开社区投稿仅接受全年龄 (SFW) 内容。")
        raise ValueError("当前没有检测到可导出的自定义角色、服设、姿势、场景或画风（请先在各资产馆中添加自定义项）")

    manifest = {
        "id": pid,
        "name": (clean_name or f"自定义扩展包 · {pid}").strip(),
        "version": clean_ver,
        "author": (clean_author or "Studio User").strip(),
        "description": (clean_desc or f"由 Anime Prompt Studio 导出的便携扩展包（共 {total_items} 项自定义资产）").strip(),
        "official_dlc": False,
        "enabled": True,
        "priority": 120,
        "enables_nsfw_filter": False if sfw_only else has_nsfw,
        "libraries": {k: fn for k, (fn, _) in out_libs.items()},
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.writestr(f"{pid}/manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        for _, (fn, payload) in out_libs.items():
            zf.writestr(f"{pid}/{fn}", json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        for arc_fn, src_p in assets_to_pack.items():
            zf.write(src_p, f"{pid}/assets/{arc_fn}")
        for sf, src_p in skels_to_pack.items():
            zf.write(src_p, f"{pid}/pose_skeletons/{sf}")
    return buf.getvalue(), summary
