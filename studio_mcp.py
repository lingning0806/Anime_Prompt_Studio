#!/usr/bin/env python3
"""Zero-dependency MCP (Model Context Protocol) Server for Anime Prompt Studio (8199).

Connect Claude Desktop, Cursor, Antigravity, Codex, or Cherry Studio directly to your
local Anime Prompt Studio backend so AI assistants can inspect assets, add/edit/delete
characters, outfits, poses, scenes, and styles, render test images, bind previews, and
export portable .zip extension packs — without touching core Python/JSON files.

Usage:
    python studio_mcp.py

Optional environment variable:
    STUDIO_API_URL=http://127.0.0.1:8199
"""

import base64
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

def _studio_api_url():
    override = os.environ.get("STUDIO_API_URL")
    if override:
        return override.rstrip("/")
    port = 8199
    site = os.path.dirname(os.path.abspath(__file__))
    if sys.platform == "darwin" and os.path.isfile(os.path.join(site, "studio_mac.py")):
        if site not in sys.path:
            sys.path.insert(0, site)
        import studio_mac
        profile = studio_mac.profile(site)
        if profile and hasattr(studio_mac, "settings"):
            port = int(studio_mac.settings(Path(site)).get("port", port))
        elif profile == "local":
            port = studio_mac.LOCAL_PORT  # compatibility with pre-registration installs
    return f"http://127.0.0.1:{port}"


STUDIO_API_URL = _studio_api_url()
PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "anime-prompt-studio", "version": "2.4.0"}

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _api_request(method, path, payload=None, timeout=180, expect_binary=False):
    url = f"{STUDIO_API_URL}{path}"
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read()
            if expect_binary:
                return raw, dict(resp.headers)
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_raw = e.read().decode("utf-8", errors="replace")
        try:
            err_obj = json.loads(err_raw)
            msg = err_obj.get("error") or err_raw
        except Exception:
            msg = err_raw
        raise RuntimeError(f"HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Cannot connect to Anime Prompt Studio at {STUDIO_API_URL} ({e.reason}). "
            "Please make sure Qwen_Prompt_Helper.py (port 8199) is running."
        )


def _read_image_b64(image_path):
    p = str(image_path or "").strip()
    if not p:
        return ""
    if p.startswith("data:image/"):
        return p
    if not os.path.isfile(p):
        raise FileNotFoundError(f"Image file not found: {p}")
    ext = os.path.splitext(p)[1].lower().lstrip(".") or "png"
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
    with open(p, "rb") as f:
        return f"data:image/{mime};base64," + base64.b64encode(f.read()).decode("ascii")


TOOLS = [
    {
        "name": "studio_health",
        "description": "Check Anime Prompt Studio (8199) health, ComfyUI/Ollama/Camie status, and asset library counts.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "studio_get_schema",
        "description": "Retrieve the live REST API catalog and packs/<pack_id>/manifest.json schema from Anime Prompt Studio.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "studio_list_loras",
        "description": "List local LoRA files available under ComfyUI/models/loras/.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Optional case-insensitive filename filter"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_list_assets",
        "description": "List or search assets in characters, wardrobe, poses, scenes, or styles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["characters", "wardrobe", "poses", "scenes", "styles"],
                    "description": "Asset library to inspect",
                },
                "query": {"type": "string", "description": "Optional search keyword"},
                "limit": {"type": "integer", "description": "Max items to return (default 40)"},
            },
            "required": ["kind"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_add_character",
        "description": "Add a custom character preset (native or LoRA-bound) to the character library.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Display name, e.g. 'Silver Knight (OC)'"},
                "tags": {"type": "string", "description": "Danbooru appearance header tags (without outfit tags)"},
                "gender": {"type": "string", "enum": ["female", "male"], "description": "Character gender"},
                "cat_id": {"type": "string", "description": "Category ID (default: 07_自定义收藏角色)"},
                "lora_name": {"type": "string", "description": "Optional SDXL LoRA path from studio_list_loras"},
                "trigger_token": {"type": "string", "description": "Optional Anima character trigger. Empty clears it."},
                "anima_lora_name": {"type": "string", "description": "Optional Anima LoRA path from studio_list_loras"},
                "extra_neg": {"type": "string", "description": "Optional extra negative prompt tokens"},
                "image_path": {"type": "string", "description": "Optional local preview image path"},
            },
            "required": ["name", "tags"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_add_wardrobe",
        "description": "Add a custom outfit or accessory preset to the wardrobe library.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Display name"},
                "tags": {"type": "string", "description": "Danbooru clothing tags (no hair/eye/pose tags)"},
                "cat_id": {"type": "string", "description": "Target category ID (e.g. '02_礼服裙装', '03_制服职业', '04_日常便服')"},
                "image_path": {"type": "string", "description": "Optional local preview image path"},
            },
            "required": ["name", "tags"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_add_pose",
        "description": "Add a custom pose/camera preset and optionally extract a DWPose skeleton from a local reference image.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "tags": {"type": "string", "description": "Danbooru pose/camera tags"},
                "cat_id": {"type": "string", "description": "Target category ID (default: 06_我的收藏姿势)"},
                "image_path": {"type": "string", "description": "Optional reference image path for preview & DWPose skeleton"},
                "extract_skeleton": {"type": "boolean", "description": "Whether to extract DWPose skeleton via ComfyUI (default true)"},
            },
            "required": ["name", "tags"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_add_scene",
        "description": "Add a custom scene/background/lighting preset to the scene library.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "tags": {"type": "string", "description": "Danbooru background/lighting/weather tags"},
                "cat_id": {"type": "string", "description": "Target category ID (default: 06_my_scenes)"},
                "image_path": {"type": "string", "description": "Optional local preview image path"},
            },
            "required": ["name", "tags"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_add_style",
        "description": "Add a custom art style / artist recipe to the styles library.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Display name"},
                "tags": {"type": "string", "description": "Danbooru style/artist tags"},
                "use_case": {"type": "string", "description": "Short use-case description"},
                "tip": {"type": "string", "description": "Optional recipe usage notes"},
                "image_path": {"type": "string", "description": "Optional local preview image path"},
            },
            "required": ["name", "tags"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_update_asset",
        "description": "Update an existing custom asset (characters, wardrobe, poses, scenes, or styles) by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["characters", "wardrobe", "poses", "scenes", "styles"]},
                "id": {"type": "string", "description": "Item ID to update"},
                "name": {"type": "string"},
                "tags": {"type": "string"},
                "cat_id": {"type": "string"},
                "lora_name": {"type": "string", "description": "SDXL character LoRA path. Empty clears this binding."},
                "trigger_token": {"type": "string", "description": "Optional Anima character trigger. Empty clears it."},
                "anima_lora_name": {"type": "string", "description": "Anima character LoRA path. Empty clears this binding."},
                "extra_neg": {"type": "string"},
                "gender": {"type": "string"},
                "use_case": {"type": "string"},
                "tip": {"type": "string"},
                "image_path": {"type": "string"},
            },
            "required": ["kind", "id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_delete_asset",
        "description": "Delete a custom asset from characters, wardrobe, poses, scenes, or styles by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["characters", "wardrobe", "poses", "scenes", "styles"]},
                "id": {"type": "string", "description": "Item ID to delete"},
            },
            "required": ["kind", "id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_assemble_prompt",
        "description": "Assemble a complete Danbooru prompt instantly without LLM (0-second sync) from character, outfit, scene, and style. Supports 3-mode person_mode ('solo' | 'duo' | 'multi') with auto-inferred or explicit duo_gender ('auto' | 'ff' | 'fm' | 'mm'), plus 100% backward-compatible legacy values ('duo_ff' | 'duo_fm' | 'duo_mm').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "description": "Primary character ID or 'general'"},
                "wardrobe_tags": {"type": "string"},
                "scene_tags": {"type": "string"},
                "style_preset": {"type": "string", "description": "Style ID or 'none'"},
                "person_mode": {
                    "type": "string",
                    "enum": ["solo", "duo", "duo_ff", "duo_fm", "duo_mm", "multi"],
                    "description": "Composition count mode: 'solo', 'duo' (auto-infers 2girls / 1girl,1boy / 2boys from character genders or uses duo_gender), 'multi', or legacy 'duo_ff'/'duo_fm'/'duo_mm'.",
                },
                "duo_gender": {
                    "type": "string",
                    "enum": ["auto", "ff", "fm", "mm"],
                    "description": "Optional duo gender pair when person_mode='duo': 'auto' (infer from primary+secondary gender), 'ff' (2girls), 'fm' (1girl, 1boy), 'mm' (2boys).",
                },
                "second_char_mode": {"type": "string"},
                "base_tags": {"type": "string", "description": "Additional pose/camera/action tags"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_generate_image",
        "description": "Queue a local ComfyUI render. Returns a prompt_id, seed, model warnings and metadata, or an error before submission.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "positive": {"type": "string", "description": "Positive Danbooru prompt"},
                "negative": {"type": "string", "description": "Optional negative prompt (blank uses default)"},
                "checkpoint_name": {"type": "string"},
                "style_id": {"type": "string"},
                "person_mode": {"type": "string", "enum": ["solo", "duo", "duo_ff", "duo_fm", "duo_mm", "multi"]},
                "regional_axis": {"type": "string", "enum": ["lr", "tb"]},
                "regional_pct": {"type": "integer", "minimum": 10, "maximum": 90, "description": "Left or top share (%)"},
                "regional_split": {"type": "boolean"},
                "duo_layout": {"type": "object", "description": "Optional primary/secondary [x,y,width,height] boxes in %, two LoRA weights and isolated refinement.",
                    "properties": {"boxes": {"type":"array","minItems":2,"maxItems":2,"items":{"type":"array","minItems":4,"maxItems":4,"items":{"type":"number","minimum":0,"maximum":100}}},
                                   "weights":{"type":"array","minItems":2,"maxItems":2,"items":{"type":"number","minimum":0,"maximum":1.5}},
                                   "refine":{"enum":["off","primary","secondary","both"]},
                                   "denoise":{"type":"number","minimum":0.15,"maximum":0.85}}, "additionalProperties":False},
                "second_char_side": {"type": "string", "enum": ["left", "right", "front", "back"]},
                "second_char_mode": {"type": "string", "description": "Secondary character ID for multi-person mode"},
                "mode": {"type": "string", "description": "Character mode ID for LoRA binding (default 'general')"},
                "width": {"type": "integer", "description": "Image width (default 832)"},
                "height": {"type": "integer", "description": "Image height (default 1216)"},
                "quality": {"type": "string", "enum": ["draft", "2k"], "description": "draft (fast 1K) or 2k (upscaled + FaceDetailer)"},
                "seed": {"type": "string", "description": "Optional integer seed string"},
            },
            "required": ["positive"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_bind_preview",
        "description": "Bind a rendered ComfyUI output image (filename from studio_generate_image) as an asset's thumbnail preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["char", "wardrobe", "style", "modifier"]},
                "item_id": {"type": "string"},
                "filename": {"type": "string", "description": "ComfyUI output filename"},
                "subfolder": {"type": "string"},
            },
            "required": ["kind", "item_id", "filename"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_export_pack",
        "description": "Export user's custom assets (+ previews & skeletons) into a portable .zip extension pack saved to disk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack_id": {"type": "string", "description": "Pack ID (alphanumeric/underscore/hyphen)"},
                "name": {"type": "string"},
                "version": {"type": "string"},
                "author": {"type": "string"},
                "description": {"type": "string"},
                "output_path": {"type": "string", "description": "Target .zip path on disk (optional; omit for preview summary only)"},
            },
            "required": ["pack_id"],
            "additionalProperties": False,
        },
    },
]


def _handle_tool_call(name, args):
    args = args or {}
    if name == "studio_health":
        return _api_request("GET", "/api/health")
    if name == "studio_get_schema":
        return _api_request("GET", "/api/schema")
    if name == "studio_list_loras":
        res = _api_request("GET", "/api/loras")
        q = str(args.get("query") or "").strip().lower()
        loras = res.get("loras") or []
        if q:
            loras = [x for x in loras if q in x.lower()]
        return {"count": len(loras), "lora_dir": res.get("lora_dir", ""), "loras": loras[:120]}
    if name == "studio_list_assets":
        kind = args.get("kind")
        q = str(args.get("query") or "").strip().lower()
        limit = max(1, min(200, int(args.get("limit") or 40)))
        if kind == "styles":
            data = _api_request("GET", "/api/styles")
            items = data.get("styles") or []
            if q:
                items = [s for s in items if q in (f"{s.get('id','')} {s.get('name','')} {s.get('tags','')}").lower()]
            return {"kind": kind, "total": len(items), "items": items[:limit]}
        if kind == "characters":
            data = _api_request("GET", "/api/char_presets")
            out = []
            for c in (data.get("core_characters") or []):
                out.append({"cat": "CORE", "id": c.get("id"), "name": c.get("label") or c.get("id"), "tags": c.get("header", ""), "lora_name": c.get("lora_name", ""), "anima_lora_name": c.get("anima_lora_name", ""), "trigger_token": c.get("trigger_token", "")})
            for cat in ((data.get("lib") or {}).get("categories") or []):
                for it in (cat.get("items") or []):
                    out.append({"cat": cat.get("id"), "id": it.get("id"), "name": it.get("name"), "tags": it.get("tags", ""), "lora_name": it.get("lora_name", ""), "anima_lora_name": it.get("anima_lora_name", ""), "trigger_token": it.get("trigger_token", ""), "source": it.get("source", "")})
            if q:
                out = [x for x in out if q in (f"{x['id']} {x['name']} {x['tags']}").lower()]
            return {"kind": kind, "total": len(out), "items": out[:limit]}
        ep_map = {"wardrobe": "/api/wardrobe", "poses": "/api/poses", "scenes": "/api/scenes"}
        if kind not in ep_map:
            raise ValueError(f"Unsupported kind: {kind}")
        data = _api_request("GET", ep_map[kind])
        out = []
        for cat in (data.get("categories") or []):
            for it in (cat.get("items") or []):
                out.append({"cat": cat.get("id"), "cat_name": cat.get("name"), "id": it.get("id"), "name": it.get("name"), "tags": it.get("tags", ""), "source": it.get("source", "")})
        if q:
            out = [x for x in out if q in (f"{x['cat']} {x['id']} {x['name']} {x['tags']}").lower()]
        return {"kind": kind, "total": len(out), "items": out[:limit]}

    if name == "studio_add_character":
        return _api_request("POST", "/api/char_presets/add", {
            "cat_id": args.get("cat_id") or "07_自定义收藏角色",
            "name": args["name"],
            "tags": args["tags"],
            "gender": args.get("gender") or "",
            "lora_name": args.get("lora_name") or "",
            "anima_lora_name": args.get("anima_lora_name") or "",
            "trigger_token": args.get("trigger_token") or "",
            "extra_neg": args.get("extra_neg") or "",
            "preview_b64": _read_image_b64(args.get("image_path")),
        })
    if name == "studio_add_wardrobe":
        res = _api_request("POST", "/api/wardrobe/add", {
            "cat_id": args.get("cat_id") or "04_日常便服",
            "name": args["name"],
            "tags": args["tags"],
            "preview_b64": _read_image_b64(args.get("image_path")),
        })
        return {"ok": res.get("ok", True), "item": res.get("item")}
    if name == "studio_add_pose":
        res = _api_request("POST", "/api/poses/add", {
            "cat_id": args.get("cat_id") or "06_我的收藏姿势",
            "name": args["name"],
            "tags": args["tags"],
            "preview_b64": _read_image_b64(args.get("image_path")),
            "extract_skeleton": bool(args.get("extract_skeleton", True)),
        })
        return {"ok": True, "item": res.get("item"), "skeleton_extracted": res.get("skeleton_extracted")}
    if name == "studio_add_scene":
        res = _api_request("POST", "/api/scenes/add", {
            "cat_id": args.get("cat_id") or "06_my_scenes",
            "name": args["name"],
            "tags": args["tags"],
            "preview_b64": _read_image_b64(args.get("image_path")),
        })
        return {"ok": res.get("ok", True), "item": res.get("item")}
    if name == "studio_add_style":
        res = _api_request("POST", "/api/styles/add", {
            "name": args["name"],
            "tags": args["tags"],
            "use_case": args.get("use_case") or "",
            "tip": args.get("tip") or "",
            "preview_b64": _read_image_b64(args.get("image_path")),
        })
        return {"ok": res.get("ok", True), "item": res.get("item")}
    if name == "studio_update_asset":
        kind = args["kind"]
        ep_map = {
            "characters": "/api/char_presets/update",
            "wardrobe": "/api/wardrobe/update",
            "poses": "/api/poses/update",
            "scenes": "/api/scenes/update",
            "styles": "/api/styles/update",
        }
        payload = {k: v for k, v in args.items() if k not in ("kind", "image_path")}
        if args.get("image_path"):
            payload["preview_b64"] = _read_image_b64(args["image_path"])
        res = _api_request("POST", ep_map[kind], payload)
        return {"ok": res.get("ok", True), "item": res.get("item")}
    if name == "studio_delete_asset":
        kind = args["kind"]
        ep_map = {
            "characters": "/api/char_presets/delete",
            "wardrobe": "/api/wardrobe/delete",
            "poses": "/api/poses/delete",
            "scenes": "/api/scenes/delete",
            "styles": "/api/styles/delete",
        }
        res = _api_request("POST", ep_map[kind], {"id": args["id"]})
        return {"ok": res.get("ok", True), "deleted_id": res.get("deleted_id")}
    if name == "studio_assemble_prompt":
        return _api_request("POST", "/api/sync_prompt", {
            "current_prompt": args.get("base_tags") or "",
            "mode": args.get("mode") or "general",
            "wardrobe_tags": args.get("wardrobe_tags") or "",
            "swap_clothes": bool(args.get("wardrobe_tags")),
            "scene_tags": args.get("scene_tags") or "",
            "swap_scene": bool(args.get("scene_tags")),
            "style_preset": args.get("style_preset") or "none",
            "person_mode": args.get("person_mode") or "solo",
            "duo_gender": args.get("duo_gender") or "auto",
            "second_char_mode": args.get("second_char_mode") or "",
        })
    if name == "studio_generate_image":
        return _api_request("POST", "/api/comfy/generate", {
            "positive": args["positive"],
            "negative": args.get("negative") or "",
            "char_mode": args.get("mode") or "general",
            "checkpoint_name": args.get("checkpoint_name") or "",
            "style_id": args.get("style_id") or "twitter_cel_crisp",
            "regional_axis": args.get("regional_axis", "lr"),
            "regional_pct": args.get("regional_pct", 50),
            "duo_layout": args.get("duo_layout"),
            "second_char_side": args.get("second_char_side", ""),
            "regional_split": args.get("regional_split", True),
            "person_mode": args.get("person_mode") or "solo",
            "second_char_mode": args.get("second_char_mode") or "",
            "width": int(args.get("width") or 832),
            "height": int(args.get("height") or 1216),
            "quality_mode": args.get("quality") or "draft",
            "seed": args.get("seed") or "",
        }, timeout=300)
    if name == "studio_bind_preview":
        return _api_request("POST", "/api/preview/bind", {
            "kind": args["kind"],
            "item_id": args["item_id"],
            "filename": args["filename"],
            "subfolder": args.get("subfolder") or "",
        })
    if name == "studio_export_pack":
        out_p = str(args.get("output_path") or "").strip()
        payload = {
            "pack_id": args["pack_id"],
            "name": args.get("name") or "",
            "version": args.get("version") or "1.0.0",
            "author": args.get("author") or "",
            "description": args.get("description") or "",
            "preview_only": not bool(out_p),
        }
        if not out_p:
            return _api_request("POST", "/api/packs/export", payload)
        zbytes, hdrs = _api_request("POST", "/api/packs/export", payload, expect_binary=True)
        os.makedirs(os.path.dirname(os.path.abspath(out_p)), exist_ok=True)
        with open(out_p, "wb") as f:
            f.write(zbytes)
        summary_hdr = hdrs.get("X-Pack-Summary") or hdrs.get("x-pack-summary") or ""
        summary = json.loads(urllib.parse.unquote(summary_hdr)) if summary_hdr else {}
        return {"ok": True, "output_path": os.path.abspath(out_p), "size_bytes": len(zbytes), "summary": summary}
    raise ValueError(f"Unknown tool: {name}")


def _write_message(msg, use_content_length=False):
    raw = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    out = sys.stdout.buffer
    if use_content_length:
        header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
        out.write(header + raw)
    else:
        out.write(raw + b"\n")
    out.flush()


def _read_message():
    inp = sys.stdin.buffer
    line = inp.readline()
    if not line:
        return None, False
    stripped = line.strip()
    if not stripped:
        return {}, False
    if stripped.lower().startswith(b"content-length:"):
        length = int(stripped.split(b":", 1)[1].strip())
        while True:
            h = inp.readline()
            if not h or h in (b"\r\n", b"\n"):
                break
        body = inp.read(length)
        return json.loads(body.decode("utf-8")), True
    return json.loads(stripped.decode("utf-8")), False


def main():
    while True:
        try:
            req, framed = _read_message()
        except Exception as e:
            _write_message({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)}})
            continue
        if req is None:
            break
        if not req:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "notifications/initialized" or req_id is None:
            continue

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                tname = params.get("name", "")
                targs = params.get("arguments") or {}
                try:
                    data = _handle_tool_call(tname, targs)
                    result = {
                        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                        "isError": bool(tname == "studio_generate_image" and data.get("error")),
                    }
                except Exception as te:
                    result = {
                        "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(te)}, ensure_ascii=False)}],
                        "isError": True,
                    }
            else:
                _write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }, use_content_length=framed)
                continue

            _write_message({"jsonrpc": "2.0", "id": req_id, "result": result}, use_content_length=framed)
        except Exception as e:
            _write_message({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": str(e)},
            }, use_content_length=framed)


if __name__ == "__main__":
    main()
