import argparse
import base64
import csv
import difflib
import hashlib
import http.client
import unicodedata
import io
import ipaddress
import json
import os
import random
import re
import shlex
import shutil
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
try:
    import numpy as np
except ImportError:
    np = None
try:
    from PIL import Image
except ImportError:
    Image = None


def _require_imaging(need_numpy=True):
    missing = []
    if Image is None:
        missing.append("pillow")
    if need_numpy and np is None:
        missing.append("numpy")
    if missing:
        raise RuntimeError(f"缺少依赖 {', '.join(missing)}，请先执行: python -m pip install -r requirements.txt")
try:
    import studio_packs
except Exception:
    studio_packs = None

# Bypass system HTTP/HTTPS proxy (e.g. Clash / v2rayN) for localhost ComfyUI & Ollama calls
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_JSON_WRITE_LOCK = threading.Lock()
_STATE_UPDATE_LOCK = threading.Lock()
_COMFY_CAPS_CACHE = {"ts": 0.0, "loras": None, "nodes": {}}

_FAVICON_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    b'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    b'<stop offset="0%" stop-color="#38bdf8"/><stop offset="100%" stop-color="#6366f1"/>'
    b'</linearGradient></defs>'
    b'<rect width="64" height="64" rx="16" fill="#0f172a"/>'
    b'<path d="M32 10l6.2 15.8L54 32l-15.8 6.2L32 54l-6.2-15.8L10 32l15.8-6.2z" fill="url(#g)"/>'
    b'</svg>'
)


def _urlopen_local(req_or_url, timeout=10):
    """Open local ComfyUI / Ollama endpoints while bypassing system proxy."""
    return _LOCAL_OPENER.open(req_or_url, timeout=timeout)


def _safe_subpath(root_dir, *parts):
    """Resolve a path strictly inside root_dir; returns '' if traversal escapes root_dir."""
    root_abs = os.path.abspath(root_dir)
    cleaned = []
    for p in parts:
        s = str(p or "").replace("\\", "/").strip("/")
        if not s:
            continue
        segs = [seg for seg in s.split("/") if seg and seg != "."]
        if any(seg == ".." for seg in segs):
            return ""
        cleaned.extend(segs)
    target = os.path.abspath(os.path.join(root_abs, *cleaned)) if cleaned else root_abs
    try:
        if os.path.commonpath([root_abs, target]) != root_abs:
            return ""
    except ValueError:
        return ""
    return target


def _atomic_write_json(path, data):
    """Thread-safe atomic JSON write to prevent corruption under concurrent requests."""
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    tmp_path = f"{abs_path}.tmp.{threading.get_ident()}.{int(time.time() * 1000)}"
    with _JSON_WRITE_LOCK:
        try:
            with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp_path, abs_path)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import studio_creator as creator
import studio_regions as regions
import studio_workflow
import studio_comics

# Optional Mac companion. Other installations keep their usual startup and routes.
_MAC_PROFILE = ""
if sys.platform == "darwin" and os.path.isfile(os.path.join(BASE_DIR, "studio_mac.py")):
    import studio_mac
    _MAC_PROFILE = studio_mac.profile(BASE_DIR)
try:
    import 提取服设部件库 as wardrobe_extractor
except Exception:
    wardrobe_extractor = None


def _resolve_path(val, default_rel):
    raw = (val or "").strip() if isinstance(val, str) else ""
    if not raw:
        return os.path.join(BASE_DIR, default_rel)
    if os.path.isabs(raw):
        return raw
    return os.path.normpath(os.path.join(BASE_DIR, raw))


def _resolve_repo_path(new_rel: str, legacy_rel: str) -> str:
    """Prefer organized subdir (config/data/assets/docs), transparently falling back to legacy root path."""
    p_new = os.path.join(BASE_DIR, *new_rel.split("/"))
    p_old = os.path.join(BASE_DIR, *legacy_rel.split("/"))
    if os.path.exists(p_new):
        return p_new
    if os.path.exists(p_old):
        return p_old
    return p_new


def _studio_config_path() -> str:
    return _resolve_repo_path("config/studio_config.json", "studio_config.json")


def _models_map_path() -> str:
    return _resolve_repo_path("config/models.json", "models.json")


def _characters_path() -> str:
    return _resolve_repo_path("config/characters.json", "characters.json")


def _patch_studio_state(patch):
    # Concurrent UI actions patch different keys. Serialize the full read/merge/write.
    if not isinstance(patch, dict):
        raise ValueError("工作台状态必须为对象")
    with _STATE_UPDATE_LOCK:
        try:
            with open(STUDIO_STATE_PATH, "r", encoding="utf-8") as f:
                state = json.load(f)
        except FileNotFoundError:
            state = {}
        if not isinstance(state, dict):
            raise ValueError("工作台状态格式异常，已保留原文件")
        state.update(patch)
        _atomic_write_json(STUDIO_STATE_PATH, state)


def _load_studio_config():
    cfg_path = _studio_config_path()
    cfg = {}
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception as e:
            print(f"[warn] failed to load studio_config.json: {e}", flush=True)
    return cfg


def _load_models_mapping():
    m_path = _models_map_path()
    if os.path.isfile(m_path):
        try:
            with open(m_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception as e:
            print(f"[warn] failed to load models.json: {e}", flush=True)
    return {}


def _auto_find_model_file(dirs, exts, preferred_keywords=()):
    cands = []
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        for r, _, fnames in os.walk(d):
            for fn in fnames:
                if fn.lower().endswith(exts):
                    rel = os.path.relpath(os.path.join(r, fn), d).replace("\\", "/")
                    cands.append(rel)
    if not cands:
        return ""
    cands.sort(key=lambda s: s.lower())
    for kw in preferred_keywords:
        kl = kw.lower()
        for c in cands:
            if kl in c.lower():
                return c
    return cands[0]


def _resolve_model_slot(cfg_val, map_val, dirs, exts, preferred_keywords=(), fallback=""):
    raw = str(cfg_val if cfg_val not in (None, "") else (map_val if map_val not in (None, "") else "")).strip()
    if raw and raw.lower() != "auto":
        for d in dirs:
            if d and os.path.isfile(os.path.join(d, raw)):
                return raw
        # Keep explicit user value if ComfyUI dirs are offline/not mounted yet, unless it's clearly placeholder
        return raw
    found = _auto_find_model_file(dirs, exts, preferred_keywords=preferred_keywords)
    return found or fallback


STUDIO_CONFIG = _load_studio_config()
MODELS_MAP = _load_models_mapping()
_OPT_LORAS = MODELS_MAP.get("optional_loras") if isinstance(MODELS_MAP.get("optional_loras"), dict) else {}
_ANIMA_MAP = MODELS_MAP.get("anima_dit") if isinstance(MODELS_MAP.get("anima_dit"), dict) else {}

STUDIO_TITLE = STUDIO_CONFIG.get("studio_title", "星映 · Konstellation Atelier")
COMFY_URL = STUDIO_CONFIG.get("comfy_url", "http://127.0.0.1:8188").rstrip("/")
OLLAMA_URL = STUDIO_CONFIG.get("ollama_url", "http://127.0.0.1:11434").rstrip("/")
AI_PROVIDER = str(STUDIO_CONFIG.get("ai_provider", "ollama") or "ollama").strip().lower()
if AI_PROVIDER not in ("ollama", "openai_compat"):
    AI_PROVIDER = "ollama"
AI_API_BASE = str(STUDIO_CONFIG.get("ai_api_base", "") or "").strip()
AI_API_KEY = str(STUDIO_CONFIG.get("ai_api_key", "") or "").strip()
AI_API_MODEL = str(STUDIO_CONFIG.get("ai_api_model", "") or "").strip()
AI_VISION_MODEL = str(STUDIO_CONFIG.get("ai_vision_model", "") or "").strip()
AI_REASONING_EFFORT_VALUES = ("auto", "none", "low", "medium", "high")
AI_REASONING_EFFORT = str(STUDIO_CONFIG.get("ai_reasoning_effort", "auto") or "auto").strip().lower()
if AI_REASONING_EFFORT not in AI_REASONING_EFFORT_VALUES:
    AI_REASONING_EFFORT = "auto"
AI_API_PROFILES = []
AI_ACTIVE_PROFILE_ID = str(STUDIO_CONFIG.get("ai_active_profile_id", "") or "").strip()
ANIMA_WEIGHT_DTYPE = str(STUDIO_CONFIG.get("anima_weight_dtype", "auto") or "auto").strip().lower()
_COMFY_DEVICE_TYPE = ""

AI_API_PRESETS = [
    {
        "id": "gemini",
        "short_name": "Gemini",
        "label": "Gemini (推荐·文本+看图)",
        "api_base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "text_model": "gemini-2.5-flash",
        "vision_model": "gemini-2.5-flash",
        "models": [
            {"id": "gemini-2.5-flash", "vision": True, "reasoning": True},
            {"id": "gemini-2.5-pro", "vision": True, "reasoning": True},
            {"id": "gemini-2.5-flash-lite", "vision": True, "reasoning": False},
            {"id": "gemini-2.0-flash", "vision": True, "reasoning": False},
        ],
        "note": "官方 OpenAI 兼容端点，免费额度高，文字改词与视觉诊断一体搞定。",
    },
    {
        "id": "deepseek",
        "short_name": "DeepSeek",
        "label": "DeepSeek (直连·极低价)",
        "api_base": "https://api.deepseek.com/v1",
        "text_model": "deepseek-chat",
        "vision_model": "",
        "models": [
            {"id": "deepseek-chat", "vision": False, "reasoning": False},
            {"id": "deepseek-reasoner", "vision": False, "reasoning": True},
        ],
        "note": "国内直连极速改词（注：deepseek-chat 为纯文本模型，看图诊断需配多模态模型或换用 Gemini/硅基流动）。",
    },
    {
        "id": "siliconflow",
        "short_name": "硅基流动",
        "label": "硅基流动 (国内直连·图文全能)",
        "api_base": "https://api.siliconflow.cn/v1",
        "text_model": "Qwen/Qwen2.5-7B-Instruct",
        "vision_model": "Qwen/Qwen2.5-VL-72B-Instruct",
        "models": [
            {"id": "Qwen/Qwen2.5-7B-Instruct", "vision": False, "reasoning": False},
            {"id": "Qwen/Qwen3-32B", "vision": False, "reasoning": True},
            {"id": "deepseek-ai/DeepSeek-V3", "vision": False, "reasoning": False},
            {"id": "deepseek-ai/DeepSeek-R1", "vision": False, "reasoning": True},
            {"id": "Qwen/Qwen2.5-VL-72B-Instruct", "vision": True, "reasoning": False},
        ],
        "note": "国内免代理直连，文本与视觉多模态模型齐全。",
    },
    {
        "id": "openrouter",
        "short_name": "OpenRouter",
        "label": "OpenRouter (聚合多模型)",
        "api_base": "https://openrouter.ai/api/v1",
        "text_model": "google/gemini-2.5-flash",
        "vision_model": "google/gemini-2.5-flash",
        "models": [
            {"id": "google/gemini-2.5-flash", "vision": True, "reasoning": True},
            {"id": "anthropic/claude-sonnet-4", "vision": True, "reasoning": True},
            {"id": "openai/gpt-4.1-mini", "vision": True, "reasoning": False},
            {"id": "openai/o4-mini", "vision": True, "reasoning": True},
            {"id": "deepseek/deepseek-chat-v3-0324", "vision": False, "reasoning": False},
        ],
        "note": "一个 Key 自由切换全球主流文本与视觉大模型。",
    },
    {
        "id": "openai",
        "short_name": "OpenAI",
        "label": "OpenAI",
        "api_base": "https://api.openai.com/v1",
        "text_model": "gpt-4o-mini",
        "vision_model": "gpt-4o-mini",
        "models": [
            {"id": "gpt-4o-mini", "vision": True, "reasoning": False},
            {"id": "gpt-4.1-mini", "vision": True, "reasoning": False},
            {"id": "gpt-4.1", "vision": True, "reasoning": False},
            {"id": "o4-mini", "vision": True, "reasoning": True},
            {"id": "o3", "vision": True, "reasoning": True},
            {"id": "gpt-5-mini", "vision": True, "reasoning": True},
            {"id": "gpt-5", "vision": True, "reasoning": True},
        ],
        "note": "官方标准接口，原生支持图文诊断。",
    },
    {
        "id": "lmstudio",
        "short_name": "LM Studio",
        "label": "本地 LM Studio (免 Key)",
        "api_base": "http://127.0.0.1:1234/v1",
        "text_model": "local-model",
        "vision_model": "",
        "models": [
            {"id": "local-model", "vision": False, "reasoning": False},
        ],
        "note": "本机 LM Studio / vLLM 等本地 OpenAI 兼容服务，API Key 可留空。",
    },
]
COMFY_ROOT = _resolve_path(STUDIO_CONFIG.get("comfy_root"), "ComfyUI")
COMFY_DATA_ROOT = _resolve_path(STUDIO_CONFIG.get("comfy_data_root"), COMFY_ROOT)
if _MAC_PROFILE == "local" and hasattr(studio_mac, "engine_paths"):
    COMFY_ROOT, COMFY_DATA_ROOT = map(str, studio_mac.engine_paths(STUDIO_CONFIG))
COMFY_INSTALL_TYPE = str(
    STUDIO_CONFIG.get("comfy_install_type")
    or ("desktop" if os.path.abspath(COMFY_DATA_ROOT) != os.path.abspath(COMFY_ROOT) else "standard")
).strip() or "standard"
COMFY_INPUT_DIR = _resolve_path(STUDIO_CONFIG.get("comfy_input_dir"), os.path.join(COMFY_DATA_ROOT, "input"))
COMFY_OUTPUT_DIR = _resolve_path(STUDIO_CONFIG.get("comfy_output_dir"), os.path.join(COMFY_DATA_ROOT, "output"))
COMFY_CONTROLNET_DIR = _resolve_path(STUDIO_CONFIG.get("comfy_controlnet_dir"), os.path.join(COMFY_DATA_ROOT, "models", "controlnet"))


def _get_effective_output_dir():
    """Prefer ComfyUI output dir when ComfyUI exists; fallback to studio output/ for pure cloud-API users."""
    if os.path.isdir(COMFY_OUTPUT_DIR) or _is_comfy_root_valid(COMFY_ROOT) or os.path.isdir(os.path.join(COMFY_DATA_ROOT, "models")):
        return os.path.abspath(COMFY_OUTPUT_DIR)
    return os.path.abspath(os.path.join(BASE_DIR, "output"))


def _discover_comfy_desktop_meta(appdata_override=None, extra_drives=None):
    """Discover official ComfyUI Desktop config.json, basePath, installPath, port, and candidate roots."""
    cfg_dirs = []
    if appdata_override:
        cfg_dirs.append(os.path.abspath(appdata_override))
    elif sys.platform == "win32":
        ad = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
        cfg_dirs.append(os.path.join(ad, "ComfyUI"))
    elif sys.platform == "darwin":
        cfg_dirs.append(os.path.expanduser("~/Library/Application Support/ComfyUI"))
    else:
        cfg_dirs.append(os.path.expanduser("~/.config/ComfyUI"))

    base_path = ""
    code_root = ""
    cfg_dir_hit = ""
    extra_yaml = ""
    port = 8000

    for cdir in cfg_dirs:
        if not os.path.isdir(cdir):
            continue
        cfg_file = os.path.join(cdir, "config.json")
        if os.path.isfile(cfg_file):
            cfg_dir_hit = cdir
            try:
                with open(cfg_file, "r", encoding="utf-8") as f:
                    dcfg = json.load(f)
                if isinstance(dcfg, dict):
                    bp = str(dcfg.get("basePath") or dcfg.get("base_path") or "").strip()
                    if bp:
                        base_path = os.path.abspath(os.path.expanduser(bp))
                    ip = str(dcfg.get("installPath") or dcfg.get("comfyUIRoot") or dcfg.get("comfyRoot") or "").strip()
                    if ip:
                        code_root = os.path.abspath(os.path.expanduser(ip))
                    raw_p = dcfg.get("port") or dcfg.get("serverPort")
                    if raw_p and str(raw_p).isdigit():
                        port = int(raw_p)
                    else:
                        largs = dcfg.get("launchArgs")
                        if isinstance(largs, dict) and str(largs.get("port") or "").isdigit():
                            port = int(largs["port"])
                        elif isinstance(largs, list):
                            for idx, tok in enumerate(largs):
                                ts = str(tok or "").strip()
                                if ts == "--port" and idx + 1 < len(largs) and str(largs[idx + 1]).isdigit():
                                    port = int(largs[idx + 1])
                                elif ts.startswith("--port=") and ts.split("=", 1)[1].isdigit():
                                    port = int(ts.split("=", 1)[1])
            except Exception:
                pass
        for yname in ("extra_models_config.yaml", "extra_model_paths.yaml"):
            yp = os.path.join(cdir, yname)
            if os.path.isfile(yp):
                extra_yaml = yp
                break
        if cfg_dir_hit or extra_yaml:
            break

    cands = []
    if code_root:
        cands.append(code_root)
    if base_path:
        cands.append(base_path)
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        cands.append(os.path.join(local_app, "Programs", "@comfyorgcomfyui-electron", "resources", "ComfyUI"))
        drives = list(extra_drives) if extra_drives else ["D:", "C:", "E:", "F:"]
        for drv in drives:
            droot = drv.rstrip("\\/") + "\\"
            cands.extend([
                os.path.join(droot, "Comfy-Desktop", "ComfyUI-Installs", "ComfyUI"),
                os.path.join(droot, "ComfyUI-Desktop", "ComfyUI-Installs", "ComfyUI"),
                os.path.join(droot, "Comfy-Desktop", "ComfyUI"),
                os.path.join(droot, "ComfyUI-Desktop", "ComfyUI"),
            ])
    elif sys.platform == "darwin":
        cands.extend([
            "/Applications/ComfyUI.app/Contents/Resources/ComfyUI",
            os.path.expanduser("~/Applications/ComfyUI.app/Contents/Resources/ComfyUI"),
            os.path.expanduser("~/Documents/ComfyUI"),
        ])

    return {
        "found": bool(cfg_dir_hit or base_path or extra_yaml),
        "base_path": base_path,
        "code_root": code_root,
        "port": port,
        "config_dir": cfg_dir_hit,
        "extra_yaml": extra_yaml,
        "candidates": cands,
    }


def _parse_extra_model_paths(yaml_paths):
    """Zero-dependency parser for ComfyUI extra_model_paths.yaml / extra_models_config.yaml."""
    out = {}
    if isinstance(yaml_paths, str):
        yaml_paths = [yaml_paths]
    known_keys = {
        "checkpoints", "diffusion_models", "unet", "loras", "controlnet",
        "upscale_models", "vae", "text_encoders", "clip", "ultralytics",
        "model_patches", "embeddings",
    }

    def _add_path(k, raw_p, base_dir):
        rp = str(raw_p or "").strip().strip("'\"")
        if not rp or rp.startswith("#"):
            return
        if base_dir and not os.path.isabs(rp):
            cand = os.path.abspath(os.path.join(base_dir, rp))
        else:
            cand = os.path.abspath(os.path.expanduser(rp))
        if os.path.isdir(cand):
            lst = out.setdefault(k, [])
            if cand not in lst:
                lst.append(cand)

    for yp in (yaml_paths or []):
        if not yp or not os.path.isfile(yp):
            continue
        try:
            with open(yp, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
        except Exception:
            continue
        cur_base = ""
        multiline_key = ""
        multiline_indent = -1
        for raw_line in lines:
            no_comment = raw_line.split(" #", 1)[0].rstrip("\r\n")
            stripped = no_comment.strip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(no_comment) - len(no_comment.lstrip(" \t"))
            if multiline_key:
                if indent > multiline_indent and ":" not in stripped:
                    _add_path(multiline_key, stripped.lstrip("- "), cur_base)
                    continue
                multiline_key = ""
                multiline_indent = -1
            if indent == 0 and stripped.endswith(":"):
                cur_base = ""
                continue
            if ":" in stripped:
                key_part, val_part = stripped.split(":", 1)
                k = key_part.strip().lower()
                v = val_part.strip()
                if k == "base_path":
                    bp = v.strip("'\"")
                    if bp:
                        cur_base = os.path.abspath(os.path.expanduser(bp))
                    continue
                if k in known_keys:
                    if v in ("|", "|-", ">", ">-"):
                        multiline_key = k
                        multiline_indent = indent
                    elif v:
                        for part in re.split(r"[\n,;]+", v):
                            _add_path(k, part, cur_base)
    return out


def _get_comfy_model_dirs(kind):
    """Return deduplicated existing directories for a ComfyUI model category across root, Desktop basePath, and extra YAML."""
    k = str(kind or "").strip().lower()
    sub_kinds = [k]
    if k == "checkpoints":
        sub_kinds.append("diffusion_models")
    elif k == "text_encoders":
        sub_kinds.append("clip")
    elif k == "model_patches":
        sub_kinds.append("controlnet")

    dirs = []
    seen = set()

    def _push(d):
        if not d:
            return
        ad = os.path.abspath(d)
        norm = os.path.normcase(ad)
        if norm not in seen and os.path.isdir(ad):
            seen.add(norm)
            dirs.append(ad)

    for base in (COMFY_DATA_ROOT, COMFY_ROOT):
        if not base:
            continue
        for sk in sub_kinds:
            _push(os.path.join(base, "models", sk))

    dmeta = _discover_comfy_desktop_meta()
    yaml_cands = [
        os.path.join(COMFY_ROOT, "extra_model_paths.yaml"),
        os.path.join(COMFY_DATA_ROOT, "extra_model_paths.yaml"),
        dmeta.get("extra_yaml") or "",
    ]
    parsed = _parse_extra_model_paths(yaml_cands)
    for sk in sub_kinds:
        for yd in parsed.get(sk, []):
            _push(yd)
    return dirs


def _probe_comfy_url(preferred_url="", desktop_port=8000):
    """Check preferred ComfyUI URL; if local and offline, auto-probe common Desktop (8000) / standard (8188) ports."""
    pref = str(preferred_url or COMFY_URL or "http://127.0.0.1:8188").strip().rstrip("/")
    cands = [pref]
    parsed = urllib.parse.urlparse(pref)
    host = (parsed.hostname or "").lower()
    if host in ("127.0.0.1", "localhost", "0.0.0.0", ""):
        for p in (desktop_port, 8188, 8000):
            if p:
                u = f"http://127.0.0.1:{int(p)}"
                if u not in cands:
                    cands.append(u)
    for u in cands:
        try:
            with _urlopen_local(f"{u}/system_stats", timeout=0.9) as r:
                if r.status == 200:
                    up = urllib.parse.urlparse(u)
                    return u, True, (up.port or 8188)
        except Exception:
            pass
    pp = parsed.port or 8188
    return pref, False, pp


def _model_slot_dirs(*kinds):
    return [os.path.join(root, "models", kind)
            for root in dict.fromkeys((COMFY_DATA_ROOT, COMFY_ROOT)) for kind in kinds]


def _installed_model(name, *kinds):
    return bool(name) and any(os.path.isfile(os.path.join(d, name)) for d in _model_slot_dirs(*kinds))


CAMIE_ONNX_PATH = _resolve_path(STUDIO_CONFIG.get("camie_onnx_path"), os.path.join("models", "camie_tagger", "camie-tagger-v2.onnx"))
CAMIE_META_PATH = _resolve_path(STUDIO_CONFIG.get("camie_meta_path"), os.path.join("models", "camie_tagger", "camie-tagger-v2-metadata.json"))
CHECKPOINT_NAME = _resolve_model_slot(
    STUDIO_CONFIG.get("checkpoint_name"),
    MODELS_MAP.get("checkpoint_name"),
    _model_slot_dirs("checkpoints", "diffusion_models"),
    (".safetensors", ".ckpt"),
    preferred_keywords=("noobai", "illustrious", "animagine", "pony", "sdxl", "anima"),
    fallback="",
)
PREDICTION_TYPE = str(STUDIO_CONFIG.get("prediction_type") or MODELS_MAP.get("prediction_type") or "auto").strip().lower()
DEFAULT_CHAR_LORA_NAME = str(STUDIO_CONFIG.get("char_lora_name") or _OPT_LORAS.get("char_lora_name") or "").strip()
ANIMA_QWEN3_TE_NAME = _resolve_model_slot(
    STUDIO_CONFIG.get("anima_qwen3_te_name"),
    _ANIMA_MAP.get("text_encoder"),
    _model_slot_dirs("text_encoders", "clip"),
    (".safetensors", ".pt"),
    preferred_keywords=("qwen_3_06b", "qwen3"),
    fallback="",
)
ANIMA_VAE_NAME = _resolve_model_slot(
    STUDIO_CONFIG.get("anima_vae_name"),
    _ANIMA_MAP.get("vae"),
    _model_slot_dirs("vae"),
    (".safetensors", ".pt"),
    preferred_keywords=("qwen_image_vae", "anima_vae"),
    fallback="",
)
ANIMA_LLLITE_DEPTH_NAME = _resolve_model_slot(
    STUDIO_CONFIG.get("anima_lllite_depth_name"),
    _ANIMA_MAP.get("lllite_depth"),
    _model_slot_dirs("model_patches", "controlnet"),
    (".safetensors",),
    preferred_keywords=("anima-lllite-depth", "lllite-depth"),
    fallback="",
)
ANIMA_LLLITE_LINEART_NAME = _resolve_model_slot(
    STUDIO_CONFIG.get("anima_lllite_lineart_name"),
    _ANIMA_MAP.get("lllite_lineart"),
    _model_slot_dirs("model_patches", "controlnet"),
    (".safetensors",),
    preferred_keywords=("anima-lllite-lineart", "lllite-lineart"),
    fallback="",
)
ANIMA_UPSCALE_NAME = _resolve_model_slot(
    STUDIO_CONFIG.get("anima_upscale_name"),
    MODELS_MAP.get("upscaler_name"),
    _model_slot_dirs("upscale_models"),
    (".pth", ".safetensors", ".onnx"),
    preferred_keywords=("realesrgan_x4plus_anime", "realesrgan", "ultrasharp"),
    fallback="",
)
SMOOTH_LORA_NAME = str(STUDIO_CONFIG.get("smooth_lora_name") or _OPT_LORAS.get("smooth_lora_name") or "").strip()
SCENERY_LORA_NAME = str(STUDIO_CONFIG.get("scenery_lora_name") or _OPT_LORAS.get("scenery_lora_name") or "").strip()
APP_VERSION = "2.4.0"
AUTO_START_COMFY = bool(STUDIO_CONFIG.get("auto_start_comfy", True))
COMFY_LAUNCH_ARGS = str(STUDIO_CONFIG.get("comfy_launch_args", "") or "").strip()
_COMFY_LAUNCH_LOCK = threading.Lock()
_COMFY_LAUNCH_PROC = None
_COMFY_LAUNCH_STATE = {
    "state": "idle",
    "pid": None,
    "started_at": 0.0,
    "mode": "",
    "message": "",
    "error": "",
    "log_path": "",
}
UPDATE_REPO = str(STUDIO_CONFIG.get("update_repo", "") or "").strip()
UPDATE_MIRROR = str(STUDIO_CONFIG.get("update_mirror", "") or "").strip()
COMMUNITY_REGISTRY_URL = str(STUDIO_CONFIG.get("community_registry_url", "") or "").strip()
_COMMUNITY_CACHE = {"ts": 0.0, "data": None}
_COMMUNITY_CACHE_LOCK = threading.Lock()
_ANNOUNCEMENTS_CACHE = {"ts": 0.0, "data": None}
_ANNOUNCEMENTS_CACHE_LOCK = threading.Lock()


def _is_safe_remote_https_url(url: str):
    """Validate that a remote pack/registry URL is strictly public HTTPS (blocks SSRF/local paths)."""
    raw = str(url or "").strip()
    if not raw:
        return False, "下载地址不能为空"
    try:
        parsed = urllib.parse.urlparse(raw)
    except Exception:
        return False, "URL 格式无效"
    if parsed.scheme.lower() != "https":
        return False, "出于安全原因，仅允许 https:// 远程地址"
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or host.endswith(".local") or host.endswith(".internal"):
        return False, "不允许访问本地或内网地址"
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
            return False, "不允许访问私网或回环 IP 地址"
    except ValueError:
        pass
    return True, ""


def _resolve_community_registry_urls(repo_override: str = ""):
    urls = []
    if COMMUNITY_REGISTRY_URL:
        urls.append(COMMUNITY_REGISTRY_URL)
    repo = str(repo_override or UPDATE_REPO or "").strip().strip("/")
    if repo and "/" in repo:
        for rel_u in ("data/community_registry.json", "community_registry.json"):
            raw_url = f"https://raw.githubusercontent.com/{repo}/main/{rel_u}"
            if UPDATE_MIRROR:
                urls.append(UPDATE_MIRROR.rstrip("/") + "/" + raw_url)
            urls.append(raw_url)
    return urls


def _sanitize_registry_entries(raw_packs):
    installed_map = {}
    if studio_packs:
        for p in studio_packs.list_all_packs():
            installed_map[p.get("id")] = {
                "version": str(p.get("version") or "1.0.0"),
                "enabled": bool(p.get("enabled")),
            }
    clean = []
    for item in (raw_packs or []):
        if not isinstance(item, dict):
            continue
        pid = str(item.get("id") or "").strip()
        if not pid or pid.startswith("_"):
            continue
        # Official community registry enforces 100% SFW
        if item.get("sfw") is False or item.get("enables_nsfw_filter") is True:
            continue
        check_blob = " ".join(
            str(item.get(k) or "") for k in ("name", "name_en", "name_ja", "description", "description_en", "description_ja")
        ) + " " + " ".join(str(t) for t in (item.get("tags") or []))
        if _is_nsfw_prompt_text(check_blob):
            continue
        dl_url = str(item.get("download_url") or "").strip()
        if dl_url:
            ok_url, _ = _is_safe_remote_https_url(dl_url)
            if not ok_url:
                continue
        inst = installed_map.get(pid)
        ver = str(item.get("version") or "1.0.0")
        has_update = bool(inst and _parse_ver_tuple(ver) > _parse_ver_tuple(inst["version"]))
        clean.append({
            "id": pid,
            "name": str(item.get("name") or pid),
            "name_en": str(item.get("name_en") or ""),
            "name_ja": str(item.get("name_ja") or ""),
            "version": ver,
            "author": str(item.get("author") or "Community"),
            "author_url": str(item.get("author_url") or ""),
            "category": str(item.get("category") or "bundle").lower(),
            "tags": [str(t).strip() for t in (item.get("tags") or []) if str(t).strip()][:12],
            "description": str(item.get("description") or ""),
            "description_en": str(item.get("description_en") or ""),
            "description_ja": str(item.get("description_ja") or ""),
            "download_url": dl_url,
            "homepage_url": str(item.get("homepage_url") or ""),
            "preview_url": str(item.get("preview_url") or ""),
            "sha256": str(item.get("sha256") or "").strip().lower(),
            "size_kb": int(item.get("size_kb") or 0),
            "featured": bool(item.get("featured", False)),
            "sfw": True,
            "installed": bool(inst),
            "installed_version": inst["version"] if inst else "",
            "installed_enabled": inst["enabled"] if inst else False,
            "has_update": has_update,
        })
    return clean


def load_community_registry(force_refresh: bool = False):
    """Fetch SFW community extension pack registry (remote GitHub with local fallback)."""
    now = time.time()
    if not force_refresh:
        with _COMMUNITY_CACHE_LOCK:
            cached = _COMMUNITY_CACHE.get("data")
            if cached is not None and (now - _COMMUNITY_CACHE.get("ts", 0.0)) < 300.0:
                # Re-annotate installed state freshly in case user toggled/imported locally
                out_copy = dict(cached)
                out_copy["packs"] = _sanitize_registry_entries(cached.get("_raw_packs", []))
                out_copy.pop("_raw_packs", None)
                return out_copy

    urls = _resolve_community_registry_urls()
    raw_doc = None
    source = "local"
    used_url = ""
    warning = ""

    for u in urls:
        ok_u, err_u = _is_safe_remote_https_url(u)
        if not ok_u:
            warning = err_u
            continue
        try:
            req = urllib.request.Request(
                u,
                headers={"Accept": "application/json", "User-Agent": f"AnimePromptStudio/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=4.5) as resp:
                data = json.loads(resp.read(2 * 1024 * 1024).decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("packs"), list):
                raw_doc = data
                source = "remote"
                used_url = u
                break
        except Exception as e:
            warning = f"远程社区列表拉取失败，已回退本地缓存：{e}"

    if raw_doc is None:
        local_path = _resolve_repo_path("data/community_registry.json", "community_registry.json")
        if os.path.isfile(local_path):
            try:
                with open(local_path, "r", encoding="utf-8") as f:
                    raw_doc = json.load(f)
                source = "local"
            except Exception as e:
                warning = f"本地 community_registry.json 读取失败：{e}"
                raw_doc = {"schema_version": 1, "packs": []}
        else:
            raw_doc = {"schema_version": 1, "packs": []}

    raw_packs = raw_doc.get("packs") if isinstance(raw_doc, dict) else []
    repo = str(UPDATE_REPO or (raw_doc.get("repo") if isinstance(raw_doc, dict) else "") or "").strip()
    base_payload = {
        "ok": True,
        "source": source,
        "repo": repo,
        "registry_url": used_url or (urls[0] if urls else ""),
        "updated_at": str(raw_doc.get("updated_at") or "") if isinstance(raw_doc, dict) else "",
        "warning": warning if source == "local" and urls else "",
        "feature_issue_url": f"https://github.com/{repo}/issues/new?template=feature-request.yml" if (repo and "/" in repo) else "",
        "_raw_packs": raw_packs if isinstance(raw_packs, list) else [],
    }
    with _COMMUNITY_CACHE_LOCK:
        _COMMUNITY_CACHE["ts"] = now
        _COMMUNITY_CACHE["data"] = base_payload
    out = dict(base_payload)
    out["packs"] = _sanitize_registry_entries(base_payload["_raw_packs"])
    out.pop("_raw_packs", None)
    return out


def install_remote_community_pack(download_url: str, expected_sha256: str = "", age_confirmed: bool = False):
    """Securely download and install a remote SFW community .zip extension pack."""
    if not studio_packs:
        raise RuntimeError("studio_packs 未加载")
    ok_u, err_u = _is_safe_remote_https_url(download_url)
    if not ok_u:
        raise ValueError(err_u)

    urls_to_try = []
    if UPDATE_MIRROR and ("github.com" in download_url or "githubusercontent.com" in download_url):
        m_url = UPDATE_MIRROR.rstrip("/") + "/" + download_url
        ok_m, _ = _is_safe_remote_https_url(m_url)
        if ok_m:
            urls_to_try.append(m_url)
    urls_to_try.append(download_url)

    max_bytes = studio_packs.MAX_PACK_ZIP_BYTES
    zip_bytes = None
    last_err = None
    for u in urls_to_try:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": f"AnimePromptStudio/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                chunks = []
                total = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("远程扩展包体积超过安全限制（最大 64 MB）")
                    chunks.append(chunk)
                zip_bytes = b"".join(chunks)
            break
        except Exception as e:
            last_err = e
    if zip_bytes is None:
        raise RuntimeError(f"远程下载失败：{last_err}")

    exp = str(expected_sha256 or "").strip().lower()
    if exp:
        actual = hashlib.sha256(zip_bytes).hexdigest().lower()
        if actual != exp:
            raise ValueError(f"SHA-256 校验不通过（期望 {exp[:12]}…，实际 {actual[:12]}…），已中止安装")

    out = studio_packs.import_pack_zip(
        zip_bytes,
        overwrite=True,
        initial_disabled_if_nsfw=(not age_confirmed),
    )
    try:
        _fresh_guards = studio_packs.get_pack_guards()
        _PACK_GUARDS.clear()
        _PACK_GUARDS.update(_fresh_guards)
        _HEALTH_CACHE["ts"] = 0.0
    except Exception:
        pass
    return out


def _build_github_submit_urls(repo: str, pack_id: str, name: str, version: str, summary_md: str):
    clean_repo = str(repo or UPDATE_REPO or "").strip().strip("/")
    if not clean_repo or "/" not in clean_repo:
        return "", ""
    title = f"[Community Pack] {name or pack_id} (v{version or '1.0.0'})"
    params = urllib.parse.urlencode({
        "template": "submit-asset-pack.yml",
        "title": title,
        "pack_id": pack_id,
        "pack_name": name or pack_id,
        "pack_version": version or "1.0.0",
        "summary": (summary_md or "")[:2400],
    })
    issue_url = f"https://github.com/{clean_repo}/issues/new?{params}"
    feature_url = f"https://github.com/{clean_repo}/issues/new?template=feature-request.yml"
    return issue_url, feature_url

_PROTECTED_USER_FILES = {
    "studio_config.json", "models.json", "characters.json", "studio_state.json",
    "config/studio_config.json", "config/models.json", "config/characters.json", "config/studio_state.json",
}
_MERGEABLE_PRESET_JSONS = {
    "服装部件库.json", "角色预设库.json", "姿势与镜头库.json", "画风配方库.json", "场景库.json",
    "data/服装部件库.json", "data/角色预设库.json", "data/姿势与镜头库.json", "data/画风配方库.json", "data/场景库.json",
}


def _parse_ver_tuple(v: str):
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))[:4]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def check_github_update():
    """Check GitHub Releases latest version asynchronously (non-blocking, 3.5s timeout)."""
    if not UPDATE_REPO or "/" not in UPDATE_REPO:
        return {
            "enabled": False,
            "current_version": APP_VERSION,
            "latest_version": APP_VERSION,
            "has_update": False,
            "repo": UPDATE_REPO,
            "changelog": "",
            "release_name": f"v{APP_VERSION}",
            "published_at": "",
        }
    api_url = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"AnimePromptStudio/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            rel = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {
            "enabled": True,
            "current_version": APP_VERSION,
            "latest_version": APP_VERSION,
            "has_update": False,
            "repo": UPDATE_REPO,
            "changelog": "",
            "release_name": f"v{APP_VERSION}",
            "published_at": "",
            "html_url": f"https://github.com/{UPDATE_REPO}/releases/latest",
            "error": str(e),
        }

    latest_tag = str(rel.get("tag_name") or "").strip()
    latest_ver = latest_tag.lstrip("vV") or APP_VERSION
    has_update = _parse_ver_tuple(latest_ver) > _parse_ver_tuple(APP_VERSION)
    patch_url = ""
    full_url = ""
    sha256_expected = ""
    assets = rel.get("assets") or []
    full_fallback = ""
    for a in assets:
        aname = str(a.get("name") or "").lower()
        dl = str(a.get("browser_download_url") or "")
        if aname.startswith("patch") and aname.endswith(".zip"):
            patch_url = dl
        elif aname.endswith(".zip"):
            if sys.platform == "win32" and ("windows" in aname or "_win" in aname):
                full_url = dl
            elif sys.platform != "win32" and ("macos" in aname or "_mac" in aname or "linux" in aname):
                full_url = dl
            if not full_fallback:
                full_fallback = dl
    if not full_url:
        full_url = full_fallback
    # Optional latest.json asset for SHA256 verification
    for a in assets:
        if str(a.get("name") or "").lower() == "latest.json":
            try:
                dl_j = str(a.get("browser_download_url") or "")
                req_j = urllib.request.Request(dl_j, headers={"User-Agent": f"AnimePromptStudio/{APP_VERSION}"})
                with urllib.request.urlopen(req_j, timeout=3.0) as rj:
                    meta = json.loads(rj.read().decode("utf-8"))
                    sha256_expected = str(meta.get("patch_sha256") or "")
            except Exception:
                pass
            break
    return {
        "enabled": True,
        "repo": UPDATE_REPO,
        "current_version": APP_VERSION,
        "latest_version": latest_ver,
        "has_update": has_update,
        "release_name": str(rel.get("name") or latest_tag).strip(),
        "published_at": str(rel.get("published_at") or "")[:10],
        "changelog": str(rel.get("body") or "").strip()[:6000],
        "patch_url": patch_url,
        "full_url": full_url,
        "html_url": str(rel.get("html_url") or f"https://github.com/{UPDATE_REPO}/releases/latest"),
        "patch_sha256": sha256_expected,
    }


def fetch_studio_announcements(force: bool = False):
    """Fetch in-app studio announcements from remote GitHub repo (with mirror + 5m cache + local fallback)."""
    now = time.time()
    with _ANNOUNCEMENTS_CACHE_LOCK:
        cached = _ANNOUNCEMENTS_CACHE.get("data")
        if not force and cached is not None and (now - float(_ANNOUNCEMENTS_CACHE.get("ts") or 0.0) < 300.0):
            return cached

    raw_doc = None
    source = "none"
    urls = []
    repo = str(UPDATE_REPO or "").strip().strip("/")
    if repo and "/" in repo:
        for rel_u in ("data/announcements.json", "announcements.json"):
            raw_url = f"https://raw.githubusercontent.com/{repo}/main/{rel_u}"
            if UPDATE_MIRROR:
                urls.append(UPDATE_MIRROR.rstrip("/") + "/" + raw_url)
            urls.append(raw_url)

    for u in urls:
        try:
            req = urllib.request.Request(
                u,
                headers={"Accept": "application/json", "User-Agent": f"AnimePromptStudio/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                raw_doc = json.loads(resp.read().decode("utf-8"))
            source = "remote"
            break
        except Exception:
            continue

    if raw_doc is None:
        local_path = _resolve_repo_path("data/announcements.json", "announcements.json")
        if os.path.isfile(local_path):
            try:
                with open(local_path, "r", encoding="utf-8") as f:
                    raw_doc = json.load(f)
                source = "local"
            except Exception:
                raw_doc = None

    today_str = time.strftime("%Y-%m-%d")
    cur_ver = _parse_ver_tuple(APP_VERSION)
    clean_list = []
    if isinstance(raw_doc, dict):
        items = raw_doc.get("announcements") or []
    elif isinstance(raw_doc, list):
        items = raw_doc
    else:
        items = []

    for item in items:
        if not isinstance(item, dict):
            continue
        aid = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not aid or not title:
            continue
        expires_at = str(item.get("expires_at") or "").strip()
        if expires_at and expires_at < today_str:
            continue
        min_v = str(item.get("min_version") or "").strip()
        if min_v and cur_ver < _parse_ver_tuple(min_v):
            continue
        max_v = str(item.get("max_version") or "").strip()
        if max_v and cur_ver > _parse_ver_tuple(max_v):
            continue
        link_url = str(item.get("link_url") or "").strip()
        if not link_url.startswith(("http://", "https://")):
            link_url = ""
        clean_list.append({
            "id": aid,
            "level": str(item.get("level") or "info").strip().lower(),
            "pinned": bool(item.get("pinned")),
            "date": str(item.get("date") or "")[:10],
            "expires_at": expires_at,
            "title": title,
            "title_en": str(item.get("title_en") or "").strip(),
            "title_ja": str(item.get("title_ja") or "").strip(),
            "body": str(item.get("body") or "").strip()[:3000],
            "body_en": str(item.get("body_en") or "").strip()[:3000],
            "body_ja": str(item.get("body_ja") or "").strip()[:3000],
            "link_url": link_url,
            "link_label": str(item.get("link_label") or "").strip(),
            "link_label_en": str(item.get("link_label_en") or "").strip(),
            "link_label_ja": str(item.get("link_label_ja") or "").strip(),
        })

    result = {
        "ok": True,
        "source": source,
        "current_version": APP_VERSION,
        "updated_at": str(raw_doc.get("updated_at") or "") if isinstance(raw_doc, dict) else "",
        "announcements": clean_list,
    }
    with _ANNOUNCEMENTS_CACHE_LOCK:
        _ANNOUNCEMENTS_CACHE["ts"] = time.time()
        _ANNOUNCEMENTS_CACHE["data"] = result
    return result


def _merge_preset_json(local_path: str, incoming_bytes: bytes):
    """Merge official preset JSON by ID without deleting any user-added custom items."""
    incoming = json.loads(incoming_bytes.decode("utf-8"))
    if not os.path.isfile(local_path):
        with open(local_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(incoming, f, ensure_ascii=False, indent=2)
        return "created"
    with open(local_path, "r", encoding="utf-8") as f:
        local = json.load(f)

    # Case 1: {"categories": [{"id": ..., "items": [{"id": ...}]}]}
    if isinstance(local.get("categories"), list) and isinstance(incoming.get("categories"), list):
        cat_map = {c.get("id"): c for c in local["categories"] if c.get("id")}
        added = 0
        for inc_cat in incoming["categories"]:
            cid = inc_cat.get("id")
            if cid not in cat_map:
                local["categories"].append(inc_cat)
                cat_map[cid] = inc_cat
                added += len(inc_cat.get("items", []))
            else:
                loc_items = cat_map[cid].setdefault("items", [])
                loc_ids = {it.get("id") for it in loc_items}
                for it in inc_cat.get("items", []):
                    if it.get("id") not in loc_ids:
                        loc_items.append(it)
                        loc_ids.add(it.get("id"))
                        added += 1
        _atomic_write_json(local_path, local)
        return f"merged(+{added})"

    # Case 2: {"styles": [{"id": ...}]}
    if isinstance(local.get("styles"), list) and isinstance(incoming.get("styles"), list):
        loc_ids = {s.get("id") for s in local["styles"]}
        added = 0
        for s in incoming["styles"]:
            if s.get("id") not in loc_ids:
                local["styles"].append(s)
                loc_ids.add(s.get("id"))
                added += 1
        _atomic_write_json(local_path, local)
        return f"merged(+{added})"

    return "skipped"


def apply_incremental_patch(patch_url: str, expected_sha256: str = ""):
    """Download and safely apply a patch ZIP: backs up old files, merges presets by ID, never touches user configs."""
    import hashlib
    import io
    import zipfile

    if not patch_url or not patch_url.startswith(("http://", "https://")):
        raise ValueError("无效的补丁下载链接")

    urls_to_try = [patch_url]
    if UPDATE_MIRROR:
        urls_to_try.append(UPDATE_MIRROR.rstrip("/") + "/" + patch_url)

    raw_bytes = None
    last_err = None
    for u in urls_to_try:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": f"AnimePromptStudio/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw_bytes = resp.read()
            break
        except Exception as e:
            last_err = e
    if raw_bytes is None:
        raise RuntimeError(f"下载补丁失败: {last_err}")

    actual_sha = hashlib.sha256(raw_bytes).hexdigest().lower()
    if expected_sha256 and actual_sha != expected_sha256.strip().lower():
        raise RuntimeError(f"补丁 SHA256 校验失败 (expected {expected_sha256[:12]}, got {actual_sha[:12]})")

    ts = time.strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join(BASE_DIR, "_backup", f"pre_update_{ts}")
    updated_files = []
    merged_presets = []
    skipped_files = []

    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        if zf.testzip() is not None:
            raise RuntimeError("补丁压缩包损坏")
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = info.filename.replace("\\", "/").lstrip("/")
            # Strip optional single top-level folder prefix like Anime_Prompt_Studio/
            if rel.startswith("Anime_Prompt_Studio/"):
                rel = rel[len("Anime_Prompt_Studio/"):]
            if not rel or ".." in rel.split("/") or os.path.isabs(rel):
                continue
            base_name = os.path.basename(rel)
            if rel in _PROTECTED_USER_FILES or base_name in _PROTECTED_USER_FILES:
                skipped_files.append(rel)
                continue

            dst = _safe_subpath(BASE_DIR, rel)
            if not dst:
                continue

            data = zf.read(info)
            if rel in _MERGEABLE_PRESET_JSONS:
                # Preserve legacy root preset path if an older installation has not migrated to data/
                legacy_dst = _safe_subpath(BASE_DIR, base_name)
                if not os.path.isfile(dst) and legacy_dst and os.path.isfile(legacy_dst):
                    dst = legacy_dst
                if os.path.isfile(dst):
                    b_dst = os.path.join(backup_dir, rel)
                    os.makedirs(os.path.dirname(b_dst), exist_ok=True)
                    shutil.copy2(dst, b_dst)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                status = _merge_preset_json(dst, data)
                merged_presets.append(f"{rel}:{status}")
                continue

            if os.path.isfile(dst):
                b_dst = os.path.join(backup_dir, rel)
                os.makedirs(os.path.dirname(b_dst), exist_ok=True)
                shutil.copy2(dst, b_dst)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(data)
            if sys.platform != "win32" and (((info.external_attr >> 16) & 0o111) or rel.endswith((".sh", ".command"))):
                try:
                    os.chmod(dst, 0o755)
                except Exception:
                    pass
            updated_files.append(rel)

    return {
        "ok": True,
        "updated_files": updated_files,
        "merged_presets": merged_presets,
        "skipped_protected": skipped_files,
        "backup_dir": backup_dir,
        "sha256": actual_sha,
        "need_restart": True,
    }
_CAMIE_SESSION = None
_CAMIE_GENERAL_IDX = None  # list of (idx, tag_space)

BG_LIGHT_RE = re.compile(
    r"\b(indoors|outdoors|background|window|curtain|curtains|room|bedroom|classroom|library|bookshelf|bookcase|book|books|"
    r"cafe|coffee|cup|mug|table|desk|chair|sofa|couch|bed|pillow|sheet|sheets|lamp|lantern|chandelier|candle|fireplace|"
    r"balcony|corridor|hallway|staircase|stairs|door|arch|pillar|column|stained glass|cathedral|church|castle|mansion|"
    r"street|city|cityscape|building|rooftop|sky|night|starry sky|moon|moonlight|crescent|sunset|sunrise|sunlight|sunbeam|"
    r"lens flare|cloud|clouds|rain|raining|umbrella|snow|snowing|water|ocean|sea|beach|shore|forest|tree|trees|plant|potted plant|"
    r"flower|flowers|petals|grass|reflection|wet|puddle|neon|glowing|backlighting|rim light|lighting|shadow|shadows|"
    r"depth of field|bokeh|blurry background|from above|from below|from side|from behind|dutch angle|foreshortening|wide shot|"
    r"cowboy shot|upper body|full body|close-up|scenery|architecture|wooden|stone|brick|glass|mirror|clock|train|car)\b",
    re.IGNORECASE,
)


def _load_camie():
    global _CAMIE_SESSION, _CAMIE_GENERAL_IDX
    if _CAMIE_SESSION is None:
        import onnxruntime as ort
        _CAMIE_SESSION = ort.InferenceSession(CAMIE_ONNX_PATH, providers=["CPUExecutionProvider"])
        with open(CAMIE_META_PATH, "r", encoding="utf-8") as f:
            meta = json.load(f)
        tm = meta["dataset_info"]["tag_mapping"]
        idx_to_tag = tm["idx_to_tag"]
        tag_to_cat = tm["tag_to_category"]
        gen = []
        for idx_str, tag_raw in idx_to_tag.items():
            if tag_to_cat.get(tag_raw) == "general":
                gen.append((int(idx_str), tag_raw.replace("_", " ")))
        _CAMIE_GENERAL_IDX = gen
    return _CAMIE_SESSION, _CAMIE_GENERAL_IDX


def run_camie_from_b64(image_b64, threshold=0.48, bg_threshold=0.28, strip_appearance=True, strip_clothing=False, intent="compact", max_tags=38):
    _require_imaging(need_numpy=True)
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    img_bytes = base64.b64decode(image_b64)
    sess, gen_tags = _load_camie()

    img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    bg = Image.new("RGBA", img.size, (124, 116, 104, 255))
    bg.paste(img, (0, 0), img)
    rgb = bg.convert("RGB")
    w, h = rgb.size
    side = max(w, h)
    sq = Image.new("RGB", (side, side), (124, 116, 104))
    sq.paste(rgb, ((side - w) // 2, (side - h) // 2))
    sq = sq.resize((512, 512), Image.LANCZOS)

    arr = np.array(sq, dtype=np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    arr = (arr - mean) / std
    arr = np.transpose(arr, (2, 0, 1))[None, ...]  # (1, 3, 512, 512)

    outs = sess.run(None, {sess.get_inputs()[0].name: arr})
    logits = outs[1][0] if len(outs) > 1 else outs[0][0]
    probs = 1.0 / (1.0 + np.exp(-np.clip(logits, -30.0, 30.0)))

    main_hits = []
    bg_hits = []
    tattoo_hits = []
    framing_hits = []
    tattoo_boost_re = re.compile(
        r"\b(tattoo|heart tattoo|body markings|facial mark|brand|seal|mark on)\b",
        re.IGNORECASE,
    )
    framing_boost_re = re.compile(
        r"^(faceless|faceless male|faceless female|head out of frame|out of frame|feet out of frame|partially visible|disembodied|"
        r"pov|pov hands|solo focus|male focus|female focus|1boy|2girls|2boys|couple|multiple boys|multiple girls|"
        r"against wall|hand on wall|hands on wall|leaning forward|leaning back|bent over|arched back|"
        r"cowboy shot|from behind|from side|from above|from below|looking back|holding hands|"
        r"dark-skinned male|muscular male|tall male|skindentation|"
        r"wet|wet clothes|wet hair|water drop|water droplets|dripping|wet spot|stain|puddle|shiny skin|sweat|sweatdrop)$",
        re.IGNORECASE,
    )
    framing_thresh = min(float(threshold), 0.26)
    for idx, tag_name in gen_tags:
        p = float(probs[idx])
        if p >= threshold:
            main_hits.append((tag_name, p))
        elif p >= 0.22 and tattoo_boost_re.search(tag_name):
            tattoo_hits.append((tag_name, p))
        elif p >= framing_thresh and framing_boost_re.search(tag_name):
            framing_hits.append((tag_name, p))
        elif p >= bg_threshold and BG_LIGHT_RE.search(tag_name):
            bg_hits.append((tag_name, p))

    main_hits.sort(key=lambda x: x[1], reverse=True)
    tattoo_hits.sort(key=lambda x: x[1], reverse=True)
    framing_hits.sort(key=lambda x: x[1], reverse=True)
    bg_hits.sort(key=lambda x: x[1], reverse=True)

    combined = []
    seen = set()
    for t, _ in main_hits + framing_hits + tattoo_hits + bg_hits:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            combined.append(t)

    if strip_appearance:
        cleaned = [t for t in combined if not WD14_APPEARANCE_STRIP.search(t) and t.lower() not in ("1girl", "solo")]
    else:
        cleaned = combined

    if intent == "keep_all":
        if strip_clothing:
            cleaned = [t for t in cleaned if not CLOTHING_STRIP_RE.search(t)]
        return ", ".join(cleaned), ", ".join(combined), len(cleaned), len(bg_hits)

    if intent == "pose_only":
        cleaned = [t for t in cleaned if POSE_TAG_KEEP_RE.search(t) and not CLOTHING_STRIP_RE.search(t)]
    elif intent == "scenery_only":
        cleaned = [t for t in cleaned if BG_LIGHT_RE.search(t) and not CLOTHING_STRIP_RE.search(t) and not POSE_TAG_KEEP_RE.search(t)]
    elif intent == "outfit_only":
        cleaned = [t for t in combined if CLOTHING_STRIP_RE.search(t) and not WD14_APPEARANCE_STRIP.search(t)]
    else:
        if strip_clothing:
            cleaned = [t for t in cleaned if not CLOTHING_STRIP_RE.search(t)]

    # Always rescue tattoo/body-marking and partial-frame/faceless/interaction tags even past max_tags in compact mode
    tattoo_re = _PERSONAL_MARK_RE
    rescued_special = [t for t in cleaned if tattoo_re.search(t) or framing_boost_re.search(t)]

    # Cap conflicting "xxx background" tags to max 2 and cap total tag count to avoid CLIP dilution
    final_cleaned = []
    bg_cnt = 0
    for t in cleaned:
        if t.lower().endswith(" background"):
            bg_cnt += 1
            if bg_cnt > 2:
                continue
        final_cleaned.append(t)
        if max_tags and len(final_cleaned) >= int(max_tags):
            break
    seen_low = {x.lower() for x in final_cleaned}
    for rt in rescued_special:
        if rt.lower() not in seen_low:
            seen_low.add(rt.lower())
            final_cleaned.append(rt)
    return ", ".join(final_cleaned), ", ".join(combined), len(final_cleaned), len(bg_hits)

CLOTHING_STRIP_RE = re.compile(
    r"\b(dress|gown|sundress|nightgown|negligee|camisole|shirt|t-shirt|blouse|top|crop top|halterneck|turtleneck|"
    r"sweater|cardigan|hoodie|sweatshirt|vest|blazer|jacket|coat|trench coat|cloak|cape|capelet|shawl|bolero|"
    r"skirt|miniskirt|pencil skirt|pleated skirt|hakama|pants|jeans|shorts|buruma|dolphin shorts|trousers|"
    r"uniform|school uniform|serafuku|sailor|military uniform|gym uniform|tennis uniform|cheerleader|maid|apron|headdress|"
    r"nurse|nun|habit|veil|wimple|miko|kimono|yukata|obi|china dress|qipao|cheongsam|playboy bunny|bodysuit|leotard|"
    r"swimsuit|bikini|sukumizu|sarong|lingerie|underwear|panties|bra|bralette|no panties|no pants|torn clothes|shiny clothes|"
    r"suit|skirt suit|double-breasted|necktie|bowtie|cravat|scarf|choker|collar|sailor collar|mandarin collar|ruffles|frills|lace trim|"
    r"sleeves|long sleeves|short sleeves|puff sleeves|sleeveless|off-shoulder|off shoulder|strapless|spaghetti straps|buttons|"
    r"pantyhose|tights|stockings|thighhighs|socks|knee-high|kneehighs|legwear|garter|thigh strap|zettai ryouiki|"
    r"shoes|boots|ankle boots|high heels|heels|loafers|sneakers|sandals|zori|tabi|no shoes|barefoot|"
    r"gloves|opera gloves|wrist cuffs|wristband|hat|sun hat|nurse cap|headband|ribbon|bow|belt|lanyard|stethoscope|"
    r"glasses|eyewear|spectacles|semi-rimless|under-rim|alternate costume|costume|outfit|(?<!wet )(?<!translucent )(?<!see-through )(?<!stain on )clothes|clothing|clothed|"
    r"embroidery|filigree|peplum|brooch|medallion|tassel|cravat|jacquard|bodice|tulle|velvet|chiffon|corset|"
    r"beret|headwear|fur trim|beanie|scarf|muffler|ascot|underbust|"
    r"keyhole|cutout|swallowtail|wing-like|back train|train skirt|headset|microphone|thighhigh|tailcoat|slip|robe|sandals|mules|"
    r"mesh|upper chest|neckline|sash|ribbons?|jabot|waistcoat|piping|cuffs?|arm bands|waist chains?|hem|lining|lapel|badge|overskirt|pleats|"
    r"bare shoulders|mock-neck|stand-collar|stand-lapel|high-slit|trench-lab|pocket watch chain|"
    r"see-through black|see-through white|see-through lace|see-through mesh|see-through neckline|see-through sleeves|"
    r"constellation hem|constellation lining|constellation embroidery|constellation lapel|constellation chest)\b",
    re.IGNORECASE,
)

PORT = int(STUDIO_CONFIG.get("port", 8199))
RUNTIME_BIND_HOST = "127.0.0.1"
RUNTIME_BIND_PORT = PORT
MANUAL_PATH = _resolve_repo_path("docs/NoobAI_Danbooru_提示词手册.md", "NoobAI_Danbooru_提示词手册.md")
WARDROBE_PATH = _resolve_repo_path("data/服装部件库.json", "服装部件库.json")
STYLES_PATH = _resolve_repo_path("data/画风配方库.json", "画风配方库.json")
STYLE_PREVIEW_DIR = _resolve_repo_path("assets/style_previews", "style_previews")
WARDROBE_PREVIEW_DIR = _resolve_repo_path("assets/wardrobe_previews", "wardrobe_previews")
CHAR_PREVIEW_DIR = _resolve_repo_path("assets/char_previews", "char_previews")
POSE_LIB_PATH = _resolve_repo_path("data/姿势与镜头库.json", "姿势与镜头库.json")
SCENE_LIB_PATH = _resolve_repo_path("data/场景库.json", "场景库.json")
CHAR_LIB_PATH = _resolve_repo_path("data/角色预设库.json", "角色预设库.json")
POSE_PREVIEW_DIR = _resolve_repo_path("assets/pose_previews", "pose_previews")
SCENE_PREVIEW_DIR = _resolve_repo_path("assets/scene_previews", "scene_previews")
POSE_SKELETON_DIR = _resolve_repo_path("assets/pose_skeletons", "pose_skeletons")
STUDIO_WEB_DIR = os.path.join(BASE_DIR, "studio_web")
STUDIO_STATE_PATH = _resolve_repo_path("config/studio_state.json", "studio_state.json")
STUDIO_LAST_REF_PATH = _resolve_repo_path("config/studio_last_ref.jpg", "studio_last_ref.jpg")
CONTROLNET_UNION_NAME = _resolve_model_slot(
    STUDIO_CONFIG.get("controlnet_union_name"),
    MODELS_MAP.get("controlnet_union_name"),
    [COMFY_CONTROLNET_DIR],
    (".safetensors", ".pt"),
    preferred_keywords=("controlnet-union", "union", "promax"),
    fallback="",
)

_PACK_GUARDS = studio_packs.get_pack_guards() if studio_packs else {
    "entangled_keywords": [], "personal_mark_keywords": [], "anti_smile_keywords": [],
    "hand_action_keywords": [], "futa_detect_keywords": [], "futa_dual_keywords": [],
    "futa_strip_keywords": [], "futa_duo_inject": {}, "futa_neg_guards": {},
    "duo_fm_extra_bleed_rules": [], "trigger_aliases": {},
    "solo_override_names": [], "replace_char_names": [], "vision_char_hints": {}, "outfit_bleed_guards": [],
}


def _load_characters_config():
    core_default = "general"
    core_chars = [
        {
            "id": "general",
            "label": "🌐 通用 Danbooru 模式（开箱即用）",
            "short_label": "🌐 通用",
            "header": "",
            "multi_header": "",
            "lora_name": "",
            "extra_neg": "",
            "is_char_mode": False,
        },
        {
            "id": "my_oc",
            "label": "🌙 示例 OC（示例 · 可在角色预设馆新建/自定义）",
            "short_label": "🌙 示例OC",
            "header": "masterpiece, best quality, newest, absurdres, highres, 1girl, solo, silver hair, long hair, blue eyes",
            "multi_header": "masterpiece, best quality, newest, absurdres, highres, silver hair, long hair, blue eyes",
            "lora_name": DEFAULT_CHAR_LORA_NAME,
            "extra_neg": "",
            "is_char_mode": True,
        },
        {
            "id": "scenery",
            "label": "🌄 纯背景与光影",
            "short_label": "🌄 纯背景",
            "header": "",
            "multi_header": "",
            "lora_name": "",
            "extra_neg": "",
            "is_char_mode": False,
        },
    ]
    char_path = _characters_path()
    if os.path.isfile(char_path):
        try:
            with open(char_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            chars = data.get("characters") or []
            if chars:
                core_default = data.get("default_mode", chars[0]["id"])
                core_chars = chars
        except Exception as e:
            print(f"[warn] failed to load characters.json: {e}", flush=True)
    if studio_packs:
        return studio_packs.merge_characters_config(core_default, core_chars)
    return core_default, core_chars


DEFAULT_CHAR_MODE, CHARACTERS_LIST = _load_characters_config()
CHARACTERS_MAP = {c["id"]: c for c in CHARACTERS_LIST}

PERSON_MODE_COUNT_TAGS = {
    "solo": "",
    "duo_ff": "2girls",
    "duo_fm": "1girl, 1boy",
    "duo_mm": "2boys",
    "multi": "3girls, multiple girls",
}
_QUALITY_PREFIX_LOW = {"masterpiece", "best quality", "newest", "absurdres", "highres"}
_COUNT_STRIP_LOW = {"1girl", "solo", "2girls", "3girls", "4girls", "1boy", "2boys", "multiple girls", "multiple boys", "multiple people"}

_MALE_TAG_RE = re.compile(
    r"\b(1boy|2boys|multiple boys|faceless male|muscular male|dark-skinned male|tall male|slender male|mature male|fat man|older man|bishounen)\b",
    re.IGNORECASE,
)
_DUO_TAG_RE = re.compile(r"\b(2girls|3girls|4girls|multiple girls|2boys|multiple boys)\b", re.IGNORECASE)


def _strip_count_tokens(hdr):
    toks = [t.strip() for t in str(hdr or "").split(",") if t.strip()]
    return ", ".join(t for t in toks if t.lower() not in _COUNT_STRIP_LOW)


def _infer_char_gender(item, cat_gender=""):
    g = str((item or {}).get("gender") or cat_gender or "").strip().lower()
    if g in ("male", "female", "duo", "neutral"):
        return g
    if item and item.get("is_char_mode") is False:
        return "neutral"
    cid = str((item or {}).get("id") or "").strip().lower()
    if cid in ("scenery", "general"):
        return "neutral"
    tags_blob = f"{(item or {}).get('tags') or ''} {(item or {}).get('header') or ''}"
    if _DUO_TAG_RE.search(tags_blob):
        return "duo"
    if _MALE_TAG_RE.search(tags_blob) and not re.search(r"\b1girl\b", tags_blob, re.IGNORECASE):
        return "male"
    return "female"


for _c_item in CHARACTERS_LIST:
    _c_item["gender"] = _infer_char_gender(_c_item)


def _load_core_char_lib():
    if os.path.isfile(CHAR_LIB_PATH):
        try:
            with open(CHAR_LIB_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"version": "1.0", "categories": []}


def load_char_lib():
    core = _load_core_char_lib()
    return studio_packs.merge_category_library(core, "char_presets") if studio_packs else core


def _get_char_preset_map():
    out = {}
    for cat in load_char_lib().get("categories", []):
        cat_gender = cat.get("gender", "")
        cat_nsfw = bool(cat.get("nsfw", False))
        for it in cat.get("items", []):
            cid = (it.get("id") or "").strip()
            if cid:
                raw_tags = (it.get("tags") or "").strip()
                hdr = f"masterpiece, best quality, newest, absurdres, highres, {raw_tags}" if raw_tags else ""
                prev = (it.get("preview") or "").strip()
                if not prev and os.path.isfile(os.path.join(CHAR_PREVIEW_DIR, f"{cid}.jpg")):
                    prev = f"/char_preview/{cid}.jpg"
                out[cid] = {
                    "id": cid,
                    "label": it.get("name", cid),
                    "short_label": it.get("name", cid).split(" (")[0],
                    "header": hdr,
                    "multi_header": _strip_count_tokens(hdr),
                    "anima_lora_name": (it.get("anima_lora_name") or "").strip(),
                    "trigger_token": str(it.get("trigger_token") or "").strip(),
                    "lora_name": (it.get("lora_name") or "").strip(),
                    "extra_neg": (it.get("extra_neg") or "").strip(),
                    "preview": prev,
                    "gender": _infer_char_gender(it, cat_gender),
                    "nsfw": bool(it.get("nsfw", cat_nsfw)),
                    "is_char_mode": True,
                    "is_preset_lib": True,
                    "editable": not (cat.get("_pack_id") or it.get("_pack_id")) and
                                (it.get("source") == "custom" or cat.get("id") == "07_自定义收藏角色"),
                    "cat_id": cat.get("id", ""),
                    "cat_name": cat.get("name", ""),
                }
    return out


def _save_preview_jpg(preview_b64, dst_dir, item_id, url_prefix, max_size=(512, 720)):
    raw = _decode_b64_img(preview_b64) if preview_b64 else None
    if not raw:
        return ""
    os.makedirs(dst_dir, exist_ok=True)
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im.thumbnail(max_size, Image.LANCZOS)
    dst = os.path.join(dst_dir, f"{item_id}.jpg")
    im.save(dst + ".tmp", "JPEG", quality=88, optimize=True)
    os.replace(dst + ".tmp", dst)
    return f"{url_prefix}/{item_id}.jpg"


def list_local_loras():
    """Prefer server paths. Scan configured roots only for an offline picker."""
    caps = _refresh_comfy_caps()
    online = caps.get("loras")
    model_only = caps["models"].get("LoraLoaderModelOnly")
    if online is not None or model_only is not None:
        return sorted(set(online or ()) | set(model_only or ()), key=str.casefold)
    return list(_model_files(_get_comfy_model_dirs("loras"), (".safetensors", ".pt", ".ckpt")))


_CHAR_APPEARANCE_KEEP_RE = re.compile(
    r"^(1girl|1boy|solo|2girls|2boys)$|"
    r"\b(hair|bangs|ahoge|twintails|ponytail|braid|braids|bun|hair bun|bob cut|hime cut|sidelocks|drill hair|ringlets|"
    r"eyes|pupils|heterochromia|eyelashes|eyebrows|mole|freckles|scar|glasses|eyewear|"
    r"ears|elf ears|pointy ears|animal ears|cat ears|fox ears|wolf ears|rabbit ears|dog ears|horns|demon horns|dragon horns|"
    r"halo|wings|angel wings|demon wings|tail|cat tail|fox tail|dragon tail|"
    r"skin|pale skin|dark skin|tan|tanned|breasts|flat chest|small breasts|medium breasts|large breasts|"
    r"petite|tall|muscular|slender|mature female|mature male|bishounen|fang|fangs|sharp teeth|pointed ears|facial mark)\b",
    re.IGNORECASE,
)


def extract_char_appearance_only(image_b64, threshold=0.42):
    """Extract clean character appearance/identity tags from a portrait image via Camie v2."""
    raw_tags = run_camie_from_b64(
        image_b64,
        threshold=float(threshold or 0.42),
        bg_threshold=0.99,
        strip_appearance=False,
        strip_clothing=True,
        intent="keep_all",
        max_tags=64,
    )
    toks = [t.strip() for t in str(raw_tags or "").replace("\n", ",").split(",") if t.strip()]
    kept, seen = [], set()
    has_boy = any(t.lower() in ("1boy", "male focus", "2boys") for t in toks)
    gender = "male" if (has_boy and not any(t.lower() == "1girl" for t in toks)) else "female"
    for t in toks:
        tl = t.lower()
        if tl in seen:
            continue
        if CLOTHING_STRIP_RE.search(t) or BG_LIGHT_RE.search(t):
            continue
        if _CHAR_APPEARANCE_KEEP_RE.search(t):
            seen.add(tl)
            kept.append(t)
    head = "1boy, solo" if gender == "male" else "1girl, solo"
    body = [t for t in kept if t.lower() not in ("1girl", "1boy", "solo", "2girls", "2boys")]
    tags_out = ", ".join([head] + body[:24]) if body else head
    return {"tags": tags_out, "raw_tags": raw_tags, "gender": gender}


def extract_wardrobe_from_image(image_b64, threshold=0.42):
    """Extract pure clothing/outfit tags from a reference image via Camie v2."""
    raw_tags = run_camie_from_b64(
        image_b64,
        threshold=float(threshold or 0.42),
        bg_threshold=0.99,
        strip_appearance=True,
        strip_clothing=False,
        intent="outfit_only",
        max_tags=36,
    )
    cleaned = _clean_wardrobe_tags(raw_tags)
    return {"tags": cleaned, "raw_tags": raw_tags}


def add_char_preset(cat_id, name, tags, lora_name="", extra_neg="", gender="", preview_b64="", anima_lora_name="", trigger_token=""):
    name = (name or "").strip()
    tags = (tags or "").strip()
    if not name or not tags:
        raise ValueError("角色名称和提示词不能为空")
    data = _load_core_char_lib()
    cats = data.setdefault("categories", [])
    target = next((c for c in cats if c.get("id") == cat_id), None)
    if target is None:
        target = {"id": cat_id or "07_自定义收藏角色", "name": "⭐ 我的自定义角色", "items": []}
        cats.append(target)
    slug = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_") or f"custom_{int(time.time())}"
    cid = f"char_{slug}"
    existing_ids = {it.get("id") for c in cats for it in c.get("items", [])}
    if cid in existing_ids:
        cid = f"{cid}_{int(time.time()) % 10000}"
    eff_gender = _infer_char_gender({"id": cid, "tags": tags, "gender": gender}, target.get("gender", ""))
    prev_url = _save_preview_jpg(preview_b64, CHAR_PREVIEW_DIR, cid, "/char_preview") if preview_b64 else ""
    item = {
        "id": cid,
        "name": name,
        "gender": eff_gender,
        "tags": tags,
        "lora_name": (lora_name or "").strip(),
        "anima_lora_name": (anima_lora_name or "").strip(),
        "trigger_token": str(trigger_token or "").strip(),
        "extra_neg": (extra_neg or "").strip(),
        "source": "custom",
    }
    if prev_url:
        item["preview"] = prev_url
    target.setdefault("items", []).append(item)
    _atomic_write_json(CHAR_LIB_PATH, data)
    return {"ok": True, "item": item, "lib": load_char_lib()}


def update_char_preset(item_id, name=None, tags=None, lora_name=None, extra_neg=None, gender=None, cat_id=None, preview_b64="", anima_lora_name=None, trigger_token=None):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少角色 ID")
    data = _load_core_char_lib()
    found_cat, found_item = None, None
    for c in data.get("categories", []):
        for it in c.get("items", []):
            if it.get("id") == iid:
                found_cat, found_item = c, it
                break
        if found_item:
            break
    if not found_item:
        raise FileNotFoundError(f"未找到可编辑的核心库角色：{iid}")
    if name is not None and str(name).strip():
        found_item["name"] = str(name).strip()
    if tags is not None and str(tags).strip():
        found_item["tags"] = str(tags).strip()
    if trigger_token is not None:
        found_item["trigger_token"] = str(trigger_token).strip()
    if anima_lora_name is not None:
        found_item["anima_lora_name"] = str(anima_lora_name).strip()
    if lora_name is not None:
        found_item["lora_name"] = str(lora_name).strip()
    if extra_neg is not None:
        found_item["extra_neg"] = str(extra_neg).strip()
    if gender is not None and str(gender).strip():
        found_item["gender"] = _infer_char_gender({"id": iid, "tags": found_item.get("tags", ""), "gender": gender})
    if preview_b64:
        pv = _save_preview_jpg(preview_b64, CHAR_PREVIEW_DIR, iid, "/char_preview")
        if pv:
            found_item["preview"] = pv
    if cat_id and cat_id != found_cat.get("id"):
        dst_cat = next((c for c in data.get("categories", []) if c.get("id") == cat_id), None)
        if dst_cat is not None:
            found_cat["items"] = [x for x in found_cat.get("items", []) if x.get("id") != iid]
            dst_cat.setdefault("items", []).append(found_item)
    _atomic_write_json(CHAR_LIB_PATH, data)
    return {"ok": True, "item": found_item, "lib": load_char_lib()}


def delete_char_preset(item_id):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少角色 ID")
    data = _load_core_char_lib()
    removed = False
    for c in data.get("categories", []):
        before = len(c.get("items", []))
        c["items"] = [it for it in c.get("items", []) if it.get("id") != iid]
        if len(c["items"]) < before:
            removed = True
    if not removed:
        raise FileNotFoundError(f"未找到可删除的核心库角色：{iid}")
    _atomic_write_json(CHAR_LIB_PATH, data)
    return {"ok": True, "deleted_id": iid, "lib": load_char_lib()}


def is_custom_char_mode(mode):
    c = CHARACTERS_MAP.get(mode) or _get_char_preset_map().get(mode)
    if c is not None:
        return bool(c.get("is_char_mode", bool((c.get("header") or "").strip())))
    return False


def get_character_header(mode, is_multi=False):
    c = CHARACTERS_MAP.get(mode) or _get_char_preset_map().get(mode)
    if c is not None:
        hdr = (c.get("header") or "").strip()
        if not hdr:
            return ""
        if is_multi:
            return (c.get("multi_header") or _strip_count_tokens(hdr)).strip()
        return hdr
    return ""


def _get_char_gender(cid):
    c = CHARACTERS_MAP.get(cid) or _get_char_preset_map().get(cid) or {}
    return _infer_char_gender(c) if c else ""


def _resolve_effective_person_mode(person_mode="solo", prim_mode="", sec_mode="", duo_gender="auto"):
    """Resolve UI/API person_mode + optional duo_gender into canonical backend mode:
    'solo' | 'duo_ff' | 'duo_fm' | 'duo_mm' | 'multi'.
    100% backward compatible with legacy 'duo_ff' / 'duo_fm' / 'duo_mm'.
    """
    pm = str(person_mode or "solo").strip().lower()
    if pm in ("solo", "multi", "duo_ff", "duo_fm", "duo_mm"):
        return pm
    if pm == "duo":
        dg = str(duo_gender or "auto").strip().lower()
        if dg in ("ff", "duo_ff"):
            return "duo_ff"
        if dg in ("fm", "duo_fm"):
            return "duo_fm"
        if dg in ("mm", "duo_mm"):
            return "duo_mm"
        pg = _get_char_gender(prim_mode) if prim_mode else ""
        sg = _get_char_gender(sec_mode) if sec_mode else ""
        if pg == "male" and sg == "male":
            return "duo_mm"
        if (pg == "male" and sg == "female") or (pg == "female" and sg == "male"):
            return "duo_fm"
        if pg == "male" or sg == "male":
            return "duo_fm"
        return "duo_ff"
    return "solo"


def _resolve_person_count_tags(pm, prim_mode="", sec_mode="", duo_gender="auto"):
    mode = _resolve_effective_person_mode(pm, prim_mode, sec_mode, duo_gender=duo_gender)
    if mode == "multi":
        pg = _get_char_gender(prim_mode) if prim_mode else ""
        sg = _get_char_gender(sec_mode) if sec_mode else ""
        if pg == "male" and sg == "male":
            return "multiple boys, multiple people"
        if pg == "male" or sg == "male":
            return "multiple people, 1boy"
        return "3girls, multiple girls"
    return PERSON_MODE_COUNT_TAGS.get(mode, "")


def get_composed_character_header(mode, is_multi=False, person_mode="solo", second_char_mode="", duo_gender="auto"):
    pm = _resolve_effective_person_mode(person_mode, mode, second_char_mode, duo_gender=duo_gender)
    eff_multi = bool(is_multi) or (pm != "solo")
    sec_mode = str(second_char_mode or "").strip() if eff_multi else ""
    if not eff_multi and not sec_mode:
        return get_character_header(mode, is_multi=False)

    if mode == "scenery" and not sec_mode:
        return get_character_header(mode, is_multi=True)

    prim_hdr = get_character_header(mode, is_multi=True)
    sec_hdr = get_character_header(sec_mode, is_multi=True) if (sec_mode and sec_mode not in ("scenery", "general")) else ""

    out = []
    seen = set()

    def _add(tok):
        s = tok.strip()
        if not s:
            return
        k = s.lower()
        if k not in seen:
            seen.add(k)
            out.append(s)

    # 1. Quality prefix (preserve primary's quality tags or default standard)
    prim_tokens = [t.strip() for t in prim_hdr.split(",") if t.strip()]
    qual_tokens = [t for t in prim_tokens if t.lower() in _QUALITY_PREFIX_LOW]
    if not qual_tokens:
        qual_tokens = ["masterpiece", "best quality", "newest", "absurdres", "highres"]
    for qt in qual_tokens:
        _add(qt)

    # 2. Explicit person count tag (gender-aware in multi mode)
    cnt_str = _resolve_person_count_tags(pm, mode, sec_mode)
    if cnt_str:
        for ct in cnt_str.split(","):
            _add(ct)

    # 3. Primary character traits (without quality / count tokens)
    for t in prim_tokens:
        if t.lower() in _QUALITY_PREFIX_LOW or t.lower() in _COUNT_STRIP_LOW:
            continue
        _add(t)

    # 4. Optional second character traits (without quality / count tokens)
    if sec_hdr:
        for t in sec_hdr.split(","):
            s = t.strip()
            if not s or s.lower() in _QUALITY_PREFIX_LOW or s.lower() in _COUNT_STRIP_LOW:
                continue
            _add(s)

    return ", ".join(out)


MULTI_PERSON_RE = re.compile(
    r"(双人|两人|两个人|三人|多人|闺蜜|合影|合照|情侣|和男生|和女生|和男主|和女主|和朋友|和另一个|和她|和他|"
    r"\b2girls\b|\b3girls\b|\b2boys\b|\bmultiple girls\b|\bmultiple boys\b|\bmultiple people\b|\bcouple\b|\byuri\b)",
    re.IGNORECASE,
)

_SOLO_EXTRA_NAMES = "|".join(re.escape(x) for x in _PACK_GUARDS.get("solo_override_names", []) if x)
SOLO_OVERRIDE_RE = re.compile(
    r"(改成单人|只要单人|变成单人|单人构图|只要一个人|只有一个人|"
    + (_SOLO_EXTRA_NAMES + "|" if _SOLO_EXTRA_NAMES else "")
    + r"去掉另一个|删掉另一个|去掉男生|去掉女生|不要双人|不要多人|\bsolo\b)",
    re.IGNORECASE,
)

MULTI_CONFLICT_TAGS = {"2girls", "3girls", "4girls", "1boy", "2boys", "multiple girls", "multiple boys", "multiple people", "couple", "yuri"}


def _load_core_styles():
    if os.path.exists(STYLES_PATH):
        with open(STYLES_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"styles": [{"id": "none", "name": "纯净无画师词", "tags": "", "tip": ""}]}


def load_styles():
    core = _load_core_styles()
    return studio_packs.merge_styles_library(core) if studio_packs else core


def add_style_item(name, tags, use_case="", tip="", preview_b64="", nsfw=False):
    name = (name or "").strip()
    tags = (tags or "").strip()
    if not name or not tags:
        raise ValueError("画风名称和画风/画师词条不能为空")
    data = _load_core_styles()
    styles = data.setdefault("styles", [])
    slug = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")
    sid = f"style_custom_{slug}_{int(time.time()) % 10000}" if slug else f"style_custom_{int(time.time() * 1000)}"
    existing = {s.get("id") for s in styles}
    if sid in existing:
        sid = f"style_custom_{int(time.time() * 1000)}"
    prev_url = _save_preview_jpg(preview_b64, STYLE_PREVIEW_DIR, sid, "/style_preview") if preview_b64 else ""
    new_style = {
        "id": sid,
        "name": name,
        "tags": tags,
        "use_case": (use_case or "自定义画风配方").strip(),
        "tip": (tip or "").strip(),
        "source": "custom_style",
        "nsfw": bool(nsfw),
    }
    if prev_url:
        new_style["preview"] = prev_url
    styles.append(new_style)
    _atomic_write_json(STYLES_PATH, data)
    return {"ok": True, "item": new_style, "styles": load_styles().get("styles", [])}


def update_style_item(style_id, name=None, tags=None, use_case=None, tip=None, preview_b64="", nsfw=None):
    sid = str(style_id or "").strip()
    if not sid or sid == "none":
        raise ValueError("无效的画风 ID")
    data = _load_core_styles()
    target = next((s for s in data.get("styles", []) if s.get("id") == sid), None)
    if not target:
        raise FileNotFoundError(f"未找到可编辑的核心画风：{sid}")
    if name is not None and str(name).strip():
        target["name"] = str(name).strip()
    if tags is not None:
        target["tags"] = str(tags).strip()
    if use_case is not None:
        target["use_case"] = str(use_case).strip()
    if tip is not None:
        target["tip"] = str(tip).strip()
    if nsfw is not None:
        target["nsfw"] = bool(nsfw)
    if preview_b64:
        pv = _save_preview_jpg(preview_b64, STYLE_PREVIEW_DIR, sid, "/style_preview")
        if pv:
            target["preview"] = pv
    _atomic_write_json(STYLES_PATH, data)
    return {"ok": True, "item": target, "styles": load_styles().get("styles", [])}


def delete_style_item(style_id):
    sid = str(style_id or "").strip()
    if not sid or sid == "none":
        raise ValueError("无法删除内置默认画风")
    data = _load_core_styles()
    before = len(data.get("styles", []))
    data["styles"] = [s for s in data.get("styles", []) if s.get("id") != sid]
    if len(data["styles"]) == before:
        raise FileNotFoundError(f"未找到可删除的核心画风：{sid}")
    _atomic_write_json(STYLES_PATH, data)
    return {"ok": True, "deleted_id": sid, "styles": load_styles().get("styles", [])}


def get_style_tags(style_id):
    for s in load_styles().get("styles", []):
        if s["id"] == style_id:
            return s.get("tags", "")
    return ""


def is_multi_person_request(*texts):
    # Check latest explicit user instruction first for solo override
    for t in reversed(texts):
        if t and SOLO_OVERRIDE_RE.search(t):
            return False
    joined = " ".join(t or "" for t in texts)
    if re.search(r"\b1girl\b", joined, re.IGNORECASE) and re.search(r"\b1boy\b", joined, re.IGNORECASE):
        return True
    return bool(MULTI_PERSON_RE.search(joined))

CONFLICT_PATTERNS = re.compile(
    r"\b(black|brown|blonde|yellow|red|pink|purple|green|blue|orange|grey|gray|white)\s+(hair|eyes)\b"
    r"|\b(short hair|medium hair|twintails|ponytail|braid|bob cut)\b",
    re.IGNORECASE,
)


def load_manual_text():
    if os.path.exists(MANUAL_PATH):
        try:
            with open(MANUAL_PATH, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    return "Output ONLY standard English Danbooru tags separated by commas on ONE single line."


def _load_core_wardrobe():
    if os.path.exists(WARDROBE_PATH):
        with open(WARDROBE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"categories": []}


def load_wardrobe():
    core = _load_core_wardrobe()
    return studio_packs.merge_category_library(core, "wardrobe") if studio_packs else core


def _load_core_scene_lib():
    if os.path.exists(SCENE_LIB_PATH):
        with open(SCENE_LIB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"categories": []}


def load_scene_lib():
    core = _load_core_scene_lib()
    return studio_packs.merge_category_library(core, "scenes") if studio_packs else core


_SCENE_TAG_KEEP_RE = re.compile(
    r"\b(indoors|outdoors|scenery|background|bedroom|bed|sheets|pillow|hotel|bathroom|bath|onsen|hot spring|"
    r"dungeon|chains|classroom|school|desk|blackboard|chalkboard|library|bookshelf|book|infirmary|curtain|"
    r"castle|gothic|pillar|arch|balcony|throne|cathedral|stained glass|church|opera|chandelier|carpet|"
    r"nightclub|club|bar|cocktail|neon|laser|spotlight|street|city|skyline|rooftop|alley|puddle|rain|snow|"
    r"planetarium|dome|observatory|telescope|armillary|starry sky|milky way|constellation|night sky|moon|moonlight|"
    r"sunset|sunrise|golden hour|dusk|twilight|blue hour|night|day|sunlight|sunbeams|god rays|window|blinds|"
    r"light|lighting|lamp|candle|candelabra|lantern|torch|rim light|backlighting|shadows|bokeh|depth of field|"
    r"fog|mist|steam|haze|clouds|sky|water|ocean|sea|forest|trees|garden|flowers|petals|cherry blossoms|"
    r"sparkle|dust motes|stardust|lens flare|vignette|reflection|mirror|studio|architecture|room|hall|corridor|stairs|wall|floor)\b",
    re.IGNORECASE,
)


def extract_scene_tags_only(raw_tags):
    """Extract environment, lighting, weather, props, and atmosphere tags from a reference tag list."""
    toks = [t.strip() for t in str(raw_tags or "").replace("\n", ",").split(",") if t.strip()]
    out, seen = [], set()
    for t in toks:
        tl = t.lower()
        if tl in seen:
            continue
        if WD14_APPEARANCE_STRIP.search(t) or CLOTHING_STRIP_RE.search(t):
            continue
        if _SCENE_TAG_KEEP_RE.search(t) or tl.endswith(" background") or tl.endswith(" lighting") or tl.endswith(" light"):
            seen.add(tl)
            out.append(t)
    return ", ".join(out)


def add_scene_item(cat_id, name, tags, preview_b64="", nsfw=False):
    data = _load_core_scene_lib()
    name = (name or "").strip()
    tags = (tags or "").strip()
    if not name or not tags:
        raise ValueError("场景名称和词条不能为空")
    item_id = f"scene_custom_{int(time.time() * 1000)}"
    preview_url = ""
    raw_bytes = _decode_b64_img(preview_b64) if preview_b64 else None
    if raw_bytes:
        os.makedirs(SCENE_PREVIEW_DIR, exist_ok=True)
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        im.thumbnail((480, 672), Image.LANCZOS)
        dst = os.path.join(SCENE_PREVIEW_DIR, f"{item_id}.jpg")
        im.save(dst + ".tmp", "JPEG", quality=88, optimize=True)
        os.replace(dst + ".tmp", dst)
        preview_url = f"/scene_preview/{item_id}.jpg"
    target_cat = None
    for c in data.get("categories", []):
        if c.get("id") == cat_id or c.get("name") == cat_id:
            target_cat = c
            break
    if target_cat is None:
        target_cat = {"id": "06_my_scenes", "name": "06_我的收藏场景", "nsfw": False, "items": []}
        data.setdefault("categories", []).append(target_cat)
    new_item = {
        "id": item_id,
        "name": name,
        "tags": tags,
        "source": "custom_scene",
        "preview": preview_url,
        "nsfw": bool(nsfw),
    }
    target_cat.setdefault("items", []).append(new_item)
    _atomic_write_json(SCENE_LIB_PATH, data)
    return {"ok": True, "item": new_item, "scenes": load_scene_lib()}


def update_scene_item(item_id, name=None, tags=None, cat_id=None, preview_b64="", nsfw=None):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少场景 ID")
    data = _load_core_scene_lib()
    found_cat, found_item = None, None
    for c in data.get("categories", []):
        for it in c.get("items", []):
            if it.get("id") == iid:
                found_cat, found_item = c, it
                break
        if found_item:
            break
    if not found_item:
        raise FileNotFoundError(f"未找到可编辑的核心场景：{iid}")
    if name is not None and str(name).strip():
        found_item["name"] = str(name).strip()
    if tags is not None and str(tags).strip():
        found_item["tags"] = str(tags).strip()
    if nsfw is not None:
        found_item["nsfw"] = bool(nsfw)
    if preview_b64:
        pv = _save_preview_jpg(preview_b64, SCENE_PREVIEW_DIR, iid, "/scene_preview")
        if pv:
            found_item["preview"] = pv
    if cat_id and cat_id != found_cat.get("id"):
        dst_cat = next((c for c in data.get("categories", []) if c.get("id") == cat_id), None)
        if dst_cat is not None:
            found_cat["items"] = [x for x in found_cat.get("items", []) if x.get("id") != iid]
            dst_cat.setdefault("items", []).append(found_item)
    _atomic_write_json(SCENE_LIB_PATH, data)
    return {"ok": True, "item": found_item, "scenes": load_scene_lib()}


def delete_scene_item(item_id):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少场景 ID")
    data = _load_core_scene_lib()
    removed = False
    for c in data.get("categories", []):
        before = len(c.get("items", []))
        c["items"] = [it for it in c.get("items", []) if it.get("id") != iid]
        if len(c["items"]) < before:
            removed = True
    if not removed:
        raise FileNotFoundError(f"未找到可删除的核心场景：{iid}")
    _atomic_write_json(SCENE_LIB_PATH, data)
    return {"ok": True, "deleted_id": iid, "scenes": load_scene_lib()}


_WARDROBE_POSE_STRIP_RE = re.compile(
    r"\b(1girl|solo|1boy|2girls|3girls|2boys|hetero|sex|solo focus|multiple girls|multiple boys|"
    r"standing|sitting|lying|kneeling|crouching|squatting|leaning|bent over|all fours|on back|on stomach|"
    r"from behind|from above|from below|from side|high angle|low angle|dutch angle|cowboy shot|upper body|full body|close-up|portrait|"
    r"looking at viewer|looking away|looking back|looking up|looking down|open mouth|closed eyes|wink|blush|smile|smiling|"
    r"holding|arms up|hands up|legs up|crossed legs|spread legs|clothes lift|shirt lift|hoodie lift|lifting own clothes)\b"
    r"|\b\w+\s+background\b",
    re.IGNORECASE,
)


def _clean_wardrobe_tags(raw_tags):
    toks = [t.strip() for t in str(raw_tags or "").replace("\n", ",").split(",") if t.strip()]
    kept = [t for t in toks if not _WARDROBE_POSE_STRIP_RE.search(t)]
    return ", ".join(kept) if kept else ", ".join(toks)


def add_wardrobe_item(cat_id, name, tags, preview_b64=""):
    name = (name or "").strip()
    tags = (tags or "").strip()
    if not name or not tags:
        raise ValueError("服设名称和标签不能为空")
    data = _load_core_wardrobe()
    cats = data.get("categories", [])
    target = None
    for c in cats:
        if c["id"] == cat_id or c["name"] == cat_id:
            target = c
            break
    if target is None:
        target = {"id": cat_id, "name": cat_id, "multi": ("外搭" in cat_id or "袜" in cat_id or "配饰" in cat_id), "items": []}
        cats.append(target)
    item_id = f"custom_{int(time.time()*1000)}"
    cleaned_tags = _clean_wardrobe_tags(tags)
    new_item = {"id": item_id, "name": name, "tags": cleaned_tags, "source": "manual"}
    if preview_b64:
        pv = _save_preview_jpg(preview_b64, WARDROBE_PREVIEW_DIR, item_id, "/wardrobe_preview")
        if pv:
            new_item["preview"] = pv
    target["items"].append(new_item)
    _atomic_write_json(WARDROBE_PATH, data)
    wb = load_wardrobe()
    return {"ok": True, "item": new_item, "categories": wb.get("categories", []), "wardrobe": wb}


def update_wardrobe_item(item_id, name=None, tags=None, cat_id=None, preview_b64=""):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少服设 ID")
    data = _load_core_wardrobe()
    found_cat, found_item = None, None
    for c in data.get("categories", []):
        for it in c.get("items", []):
            if it.get("id") == iid:
                found_cat, found_item = c, it
                break
        if found_item:
            break
    if not found_item:
        raise FileNotFoundError(f"未找到可编辑的核心服设：{iid}")
    if name is not None and str(name).strip():
        found_item["name"] = str(name).strip()
    if tags is not None and str(tags).strip():
        found_item["tags"] = _clean_wardrobe_tags(tags)
    if preview_b64:
        pv = _save_preview_jpg(preview_b64, WARDROBE_PREVIEW_DIR, iid, "/wardrobe_preview")
        if pv:
            found_item["preview"] = pv
    if cat_id and cat_id != found_cat.get("id"):
        dst_cat = next((c for c in data.get("categories", []) if c.get("id") == cat_id), None)
        if dst_cat is not None:
            found_cat["items"] = [x for x in found_cat.get("items", []) if x.get("id") != iid]
            dst_cat.setdefault("items", []).append(found_item)
    _atomic_write_json(WARDROBE_PATH, data)
    wb = load_wardrobe()
    return {"ok": True, "item": found_item, "categories": wb.get("categories", []), "wardrobe": wb}


def delete_wardrobe_item(item_id):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少服设 ID")
    data = _load_core_wardrobe()
    removed = False
    for c in data.get("categories", []):
        before = len(c.get("items", []))
        c["items"] = [it for it in c.get("items", []) if it.get("id") != iid]
        if len(c["items"]) < before:
            removed = True
    if not removed:
        raise FileNotFoundError(f"未找到可删除的核心服设：{iid}")
    _atomic_write_json(WARDROBE_PATH, data)
    wb = load_wardrobe()
    return {"ok": True, "deleted_id": iid, "categories": wb.get("categories", []), "wardrobe": wb}


POSE_TAG_KEEP_RE = re.compile(
    r"\b(full body|cowboy shot|upper body|portrait|close-up|wide shot|dutch angle|foreshortening|perspective|"
    r"from above|from below|from behind|from side|high angle|low angle|profile|back|"
    r"standing|sitting|lying|kneeling|crouching|squatting|leaning|leaning forward|leaning back|arched back|"
    r"on back|on stomach|on side|wariza|seiza|indian style|crossed legs|legs together|legs apart|legs up|"
    r"knees up|knees to chest|hugging own legs|bent knees|all fours|contrapposto|tiptoes|floating|jumping|walking|running|"
    r"looking at viewer|looking away|looking back|looking up|looking down|looking to the side|glancing|eye contact|"
    r"head tilt|head rest|chin rest|finger to chin|finger to mouth|finger to cheek|finger to lips|shushing|index finger raised|"
    r"hand on hip|hands on hips|arms behind back|arms behind head|hand to own mouth|hand to own cheek|hand on own chest|hand on own face|"
    r"arms up|hand up|reaching|outstretched|peace sign|v|v over eye|double v|pointing|thumbs up|heart hands|salute|"
    r"wink|one eye closed|closed eyes|half-closed eyes|jitome|narrowed eyes|"
    r"hair tucking|tucking hair|hand in own hair|holding skirt|lifting skirt|holding|arms on table|crossed arms|clasped hands|hand to own chin|"
    r"smile|gentle smile|grin|smug|smirk|blush|shy|parted lips|open mouth|closed mouth|pout|frown|expressionless|serious|sleepy|seductive smile|"
    r"tongue|tongue out|sticking tongue out|heart-shaped pupils|"
    r"1boy|2girls|2boys|couple|solo focus|male focus|faceless|faceless male|faceless female|head out of frame|out of frame|"
    r"pov|pov hands|against wall|hand on wall|hands on wall|bent over|grabbing|trembling|sweat)\b",
    re.IGNORECASE,
)



# ── RuiC-PoseAtlas 3D Multi-Angle Index & Thumbnails ──
POSE_ATLAS_DIR = _resolve_repo_path("assets/pose_atlas", "pose_atlas")
POSE_ATLAS_THUMBS_DIR = os.path.join(POSE_ATLAS_DIR, "thumbs")
POSE_ATLAS_INDEX_FILE = os.path.join(POSE_ATLAS_DIR, "poses.json")
_POSE_ATLAS_CACHE = None

def load_pose_atlas_index():
    global _POSE_ATLAS_CACHE
    if _POSE_ATLAS_CACHE is not None:
        return _POSE_ATLAS_CACHE
    if not os.path.isfile(POSE_ATLAS_INDEX_FILE):
        return {"groups": [], "poses": [], "total_views": 0}
    try:
        with open(POSE_ATLAS_INDEX_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for p in data.get("poses", []):
            for v in (p.get("variants") or p.get("views") or []):
                th = v.get("thumb") or ""
                if th:
                    v["thumb_url"] = f"/api/pose_atlas/thumb/{os.path.basename(th)}"
        _POSE_ATLAS_CACHE = data
        return data
    except Exception as e:
        return {"groups": [], "poses": [], "error": str(e)}

def get_pose_atlas_thumb_path(name):
    safe = os.path.basename(urllib.parse.unquote(name or ""))
    p = os.path.join(POSE_ATLAS_THUMBS_DIR, safe)
    return p if os.path.isfile(p) else ""

_CAPS_LOCK = threading.Lock()
_MODEL_INPUTS = {
    "CheckpointLoaderSimple": "ckpt_name", "UNETLoader": "unet_name",
    "CLIPLoader": "clip_name", "VAELoader": "vae_name",
    "LoraLoader": "lora_name", "LoraLoaderModelOnly": "lora_name",
    "ControlNetLoader": "control_net_name", "ModelPatchLoader": "name",
    "UpscaleModelLoader": "model_name", "UltralyticsDetectorProvider": "model_name",
    "DepthAnythingPreprocessor": "ckpt_name",
}


def _model_choices(info, cls):
    inputs = info.get(cls, {}).get("input", {})
    key = _MODEL_INPUTS[cls]
    spec = inputs.get("required", {}).get(key) or inputs.get("optional", {}).get(key)
    if not isinstance(spec, list) or not spec:
        return None
    choices = spec[0]
    if choices == "COMBO" and len(spec) > 1 and isinstance(spec[1], dict):
        choices = spec[1].get("options")
    if isinstance(choices, list) and all(isinstance(x, str) for x in choices):
        return tuple(dict.fromkeys(choices))
    return None


def _refresh_comfy_caps(force=False):
    global _COMFY_CAPS_CACHE
    with _CAPS_LOCK:
        url = COMFY_URL
        cached = _COMFY_CAPS_CACHE
        if not force and cached.get("url") == url and 0 <= time.time() - cached["ts"] < 30:
            return cached
        # One full registry replaces the serial per-node probes. Never retain stale negatives.
        fresh = {"url": url, "nodes": {}, "models": {}, "loras": None}
        try:
            with _urlopen_local(f"{url}/object_info", timeout=2.5) as r:
                info = json.loads(r.read())
            if isinstance(info, dict) and info and all(isinstance(v, dict) and "input" in v for v in info.values()):
                models = {cls: _model_choices(info, cls) for cls in _MODEL_INPUTS}
                fresh.update(nodes=dict.fromkeys(info, True), models=models,
                             workflow_choices=studio_workflow.catalogue(info),
                             loras=models["LoraLoader"], checkpoints=models["CheckpointLoaderSimple"],
                             unets=models["UNETLoader"])
        except urllib.error.HTTPError as exc:
            exc.close()
        except (OSError, ValueError, AttributeError, TypeError, http.client.HTTPException):
            pass
        fresh["ts"] = time.time()
        _COMFY_CAPS_CACHE = fresh
        return fresh


def _is_anima_checkpoint(ckpt_name, caps=None):
    # Never route a complete checkpoint (including Animagine XL) to the DiT loader.
    if caps and ckpt_name in (caps.get("checkpoints") or ()):
        return False
    leaf = str(ckpt_name or "").replace("\\", "/").rsplit("/", 1)[-1]
    return bool(re.search(r"anima(?!gine|l|tion|ted)", leaf, re.I))


def _anima_aux_ready():
    return _installed_model(ANIMA_QWEN3_TE_NAME, "text_encoders", "clip") and _installed_model(ANIMA_VAE_NAME, "vae")


_MODEL_FILES_LOCK = threading.Lock()
_MODEL_FILES_CACHE = {}


def _model_files(directories, suffixes):
    """Metadata-only, per-root cache for offline pickers and setup. Never submit from this cache."""
    found = set()
    with _MODEL_FILES_LOCK:
        for root in directories:
            root = os.path.abspath(root)
            now = time.monotonic()
            cached = _MODEL_FILES_CACHE.get(root)
            if not cached or now - cached[0] >= 120:
                names = set()
                stack = [root]
                while stack:
                    path = stack.pop()
                    try:
                        if getattr(os.stat(path), "st_flags", 0) & 0x40000000:
                            continue
                        with os.scandir(path) as entries:
                            for f in entries:
                                if f.name.startswith("."):
                                    continue
                                try:
                                    if f.is_dir(follow_symlinks=False):
                                        if not getattr(os.path, "isjunction", lambda p: False)(f.path):
                                            stack.append(f.path)
                                    elif f.name.lower().endswith((".safetensors", ".ckpt", ".pt", ".pth", ".onnx")):
                                        if f.is_file() and not getattr(f.stat(), "st_flags", 0) & 0x40000000:
                                            names.add(os.path.relpath(f.path, root).replace(os.sep, "/"))
                                except OSError:
                                    continue
                    except OSError:
                        continue
                if len(_MODEL_FILES_CACHE) >= 64:
                    _MODEL_FILES_CACHE.clear()
                cached = _MODEL_FILES_CACHE[root] = (now, names)
            found.update(f for f in cached[1] if f.lower().endswith(suffixes))
    return sorted(found, key=lambda f: (f.casefold(), f))


def _reset_model_files():
    with _MODEL_FILES_LOCK:
        _MODEL_FILES_CACHE.clear()


def _get_available_checkpoints(comfy_online=None):
    caps = {} if comfy_online is False else _refresh_comfy_caps()
    out = []
    ckpts = caps.get("checkpoints")
    if ckpts is not None:
        out.extend(ckpts)
    else:
        unet_dirs = set(_get_comfy_model_dirs("diffusion_models"))
        dirs = [d for d in _get_comfy_model_dirs("checkpoints") if d not in unet_dirs]
        out.extend(_model_files(dirs, (".safetensors", ".ckpt")))
    # Also surface locally installed Anima 2.9B DiT models from diffusion_models/ when TE+VAE are ready
    if _anima_aux_ready():
        unets = caps.get("unets")
        if unets is None:
            unets = _model_files(_get_comfy_model_dirs("diffusion_models"), (".safetensors",))
        for u in unets:
            if _is_anima_checkpoint(u) and u not in out:
                out.append(u)
    if not out and CHECKPOINT_NAME:
        out.append(CHECKPOINT_NAME)
    return out


def _model_key(name):
    return unicodedata.normalize("NFC", name.replace("\\", "/")).casefold()


class _CharacterBindingError(ValueError):
    def __init__(self, message, repair=None):
        super().__init__(message)
        self.repair = repair


def _resolve_model_name(name, choices, role="", warnings=None, repair=None):
    """Keep server spelling. An empty role denotes an optional model."""
    name = (name or "").strip()
    if not name:
        return ""
    if choices is None:
        return name if role else ""
    if name in choices:
        return name
    key = _model_key(name)
    matches = [x for x in choices if _model_key(x) == key]
    if not matches:
        filename = key.rsplit("/", 1)[-1]
        matches = [x for x in choices if _model_key(x).rsplit("/", 1)[-1] == filename]
        if len(matches) == 1 and "/" in key and role and warnings is not None:
            warnings.append(f"{role} LoRA 路径已变更，本次使用 {matches[0]}（原 {name}），请更新角色绑定")
    if len(matches) == 1:
        return matches[0]
    if not role:
        return ""
    reason = "重名，可选路径为 " + "、".join(sorted(matches)) if matches else "在 ComfyUI 中未找到"
    hint = ("请在角色预设馆选择完整相对路径或清空绑定。" if repair else
            "请检查 config/characters.json 或对应扩展包的角色绑定，修改后重启星映。")
    if not matches:
        hint += "如需补装，请将模型放入 models/loras，刷新 ComfyUI 后等待 30 秒再试。"
    raise _CharacterBindingError(f"{role} LoRA「{name}」{reason}。{hint}", repair)


def _resolve_character_lora(cfg, field, slot, cid, choices, warnings):
    repair = {"id": cid, "field": field} if cfg.get("editable") else None
    display = cfg.get("label") or cid
    arch = "Anima" if field == "anima_lora_name" else "SDXL"
    return _resolve_model_name(cfg.get(field), choices, f"{slot} {display} · {arch}", warnings, repair)


@lru_cache(maxsize=96)
def _anima_blocks(path, size, modified_ns, inode):
    """Inspect only the JSON header. File identity and timestamp invalidate the cache."""
    with open(path, "rb") as stream:
        length = int.from_bytes(stream.read(8), "little")
        if not 0 < length <= min(size - 8, 4 * 1024 * 1024):
            return None
        header = json.loads(stream.read(length))
    if not isinstance(header, dict):
        return None
    # The separate llm_adapter.blocks hierarchy is unrelated to the DiT depth.
    indices = set()
    for key in header:
        match = re.match(r"^(?:(?:net\.|diffusion_model\.)?blocks\.|lora_unet_blocks_)(\d{1,3})[._]", key)
        if match:
            indices.add(int(match[1]))
    return frozenset(indices) or None


def _local_anima_blocks(category, name):
    # Use only paths advertised by this local server. No directory scan or network probes.
    if not _is_localhost_url(COMFY_URL) or not name.lower().endswith(".safetensors"):
        return None
    for root in dict.fromkeys((COMFY_DATA_ROOT, COMFY_ROOT)):
        path = _safe_subpath(os.path.join(root, "models", category), name)
        if not path:
            return None
        try:
            st = os.stat(path)
            if not stat.S_ISREG(st.st_mode) or getattr(st, "st_flags", 0) & 0x40000000:
                return None
            return _anima_blocks(path, st.st_size, st.st_mtime_ns, st.st_ino)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            return None
    return None


def _check_anima_binding(ckpt, roles, snapshot, choices, warnings):
    if ckpt not in (snapshot.get("unets") or ()):
        return
    blocks = _local_anima_blocks("diffusion_models", ckpt)
    if not blocks or len(blocks) != max(blocks) + 1:
        return
    for slot, cfg, name in roles:
        if not name or name not in (choices or ()):
            continue
        needed = _local_anima_blocks("loras", name)
        if needed and not needed.issubset(blocks):
            label = cfg.get("label") or cfg.get("id") or ""
            repair = {"id": cfg["id"], "field": "anima_lora_name"} if cfg.get("editable") else None
            raise _CharacterBindingError(
                f"{slot} {label} 的 LoRA「{name}」需要至少 {max(needed) + 1} 层，"
                f"底模「{ckpt}」只有 {len(blocks)} 层。请选择匹配的 Anima 底模或更换角色绑定。", repair)
    health = _HEALTH_CACHE.get("data") or {}
    if (len(blocks) == 40 and warnings is not None and health.get("comfy_url") == COMFY_URL
            and health.get("comfy_version") == "0.28.0"):
        warnings.append("原版 ComfyUI 0.28.0 只加载 28 层。使用 40 层 Anima 时请确认已安装兼容补丁，或使用支持 40 层的版本。")


def _preflight_prompt(prompt, snapshot):
    nodes = snapshot["nodes"]
    if not nodes:
        return
    errors = []
    for node in prompt.values():
        cls = node["class_type"]
        if not nodes.get(cls):
            errors.append(f"缺少节点 {cls}，请安装或启用对应节点并重启 ComfyUI")
            continue
        choices = snapshot["models"].get(cls)
        if choices is None:
            continue
        key = _MODEL_INPUTS[cls]
        value = node["inputs"].get(key)
        if isinstance(value, str) and value not in choices:
            if not value and cls in ("CLIPLoader", "VAELoader"):
                slot = ("文本编码器 models/text_encoders/qwen_3_06b_base.safetensors"
                        if cls == "CLIPLoader" else "VAE models/vae/qwen_image_vae.safetensors")
                errors.append(f"{cls} 未配置 Anima {slot}，请安装后重启星映")
            else:
                errors.append(f"{cls}.{key} 找不到「{value}」，请重新选择或安装该模型并刷新 ComfyUI")
    if errors:
        raise ValueError("生成预检失败，" + "。".join(dict.fromkeys(errors)) + "。刷新后请等待 30 秒再试。")


def _is_vpred_checkpoint(ckpt_name):
    if PREDICTION_TYPE in ("v_prediction", "vpred", "v-pred"):
        return True
    if PREDICTION_TYPE in ("eps", "epsilon"):
        return False
    low = str(ckpt_name or "").lower()
    return any(tok in low for tok in ("vpred", "v-pred", "v_pred"))

def _pick_ollama_model(requested, avail):
    if not avail:
        return requested
    if any(m == requested or m.startswith(requested) for m in avail):
        return requested
    for pref in ("gemma3:12b", "qwen2.5vl:7b", "qwen2.5:7b", "qwen2.5:3b"):
        if any(m == pref or m.startswith(pref) for m in avail):
            return pref
    return avail[0]


def _load_core_pose_lib():
    if os.path.exists(POSE_LIB_PATH):
        with open(POSE_LIB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"categories": []}


def load_pose_lib():
    core = _load_core_pose_lib()
    return studio_packs.merge_category_library(core, "poses") if studio_packs else core


def extract_pose_tags_only(raw_tags):
    parts = [p.strip() for p in (raw_tags or "").split(",") if p.strip()]
    kept = []
    seen = set()
    for p in parts:
        pl = p.lower()
        if pl in seen:
            continue
        if POSE_TAG_KEEP_RE.search(pl):
            seen.add(pl)
            kept.append(p)
    return ", ".join(kept)


def extract_dwpose_skeleton_bytes(img_bytes):
    """Run ComfyUI DWPreprocessor on raw image bytes and return DWPose skeleton PNG bytes.
    Automatically falls back to bbox_detector='None' if yolox_l.onnx returns a blank black image
    (common on stylized anime portraits or framed illustrations).
    """
    os.makedirs(COMFY_INPUT_DIR, exist_ok=True)
    tmp_name = f"web8199_dwpose_in_{int(time.time()*1000)}.png"
    tmp_path = os.path.join(COMFY_INPUT_DIR, tmp_name)
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    im.save(tmp_path, "PNG")
    last_bytes = None
    for bbox_det in ("yolox_l.onnx", "None"):
        wf = {
            "1": {"class_type": "LoadImage", "inputs": {"image": tmp_name}},
            "2": {
                "class_type": "DWPreprocessor",
                "inputs": {
                    "image": ["1", 0],
                    "detect_hand": "enable",
                    "detect_body": "enable",
                    "detect_face": "enable",
                    "resolution": 768,
                    "bbox_detector": bbox_det,
                    "pose_estimator": "dw-ll_ucoco_384.onnx",
                },
            },
            "3": {"class_type": "SaveImage", "inputs": {"images": ["2", 0], "filename_prefix": "web8199_dwpose_tmp"}},
        }
        req = urllib.request.Request(
            f"{COMFY_URL}/prompt",
            data=json.dumps({"prompt": wf}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with _urlopen_local(req, timeout=20) as r:
            pid = json.loads(r.read().decode("utf-8"))["prompt_id"]
        deadline = time.time() + 45
        got_bytes = None
        while time.time() < deadline:
            time.sleep(0.4)
            with _urlopen_local(f"{COMFY_URL}/history/{pid}", timeout=10) as r:
                hist = json.loads(r.read().decode("utf-8"))
            if pid in hist:
                outs = hist[pid].get("outputs", {})
                for node_out in outs.values():
                    if node_out.get("images"):
                        ii = node_out["images"][0]
                        qs = urllib.parse.urlencode({
                            "filename": ii["filename"],
                            "subfolder": ii.get("subfolder", ""),
                            "type": ii.get("type", "output"),
                        })
                        with _urlopen_local(f"{COMFY_URL}/view?{qs}", timeout=20) as ir:
                            got_bytes = ir.read()
                        break
                break
        if got_bytes:
            last_bytes = got_bytes
            try:
                arr = np.array(Image.open(io.BytesIO(got_bytes)).convert("RGB"))
                if int(arr.max()) >= 20:
                    return got_bytes
            except Exception:
                return got_bytes
    if last_bytes is not None:
        return last_bytes
    raise RuntimeError("DWPose 未返回骨架图")


def add_pose_item(cat_id, name, tags, preview_b64="", extract_skeleton=True):
    data = _load_core_pose_lib()
    cats = data.get("categories", [])
    target = None
    for c in cats:
        if c["id"] == cat_id or c["name"] == cat_id:
            target = c
            break
    if target is None:
        target = {"id": cat_id, "name": cat_id, "multi": ("镜头" in cat_id or "叠层" in cat_id), "items": []}
        cats.append(target)
    item_id = f"pose_custom_{int(time.time()*1000)}"
    item = {"id": item_id, "name": name.strip(), "tags": tags.strip(), "source": "custom_pose"}
    skel_ok = False
    if preview_b64:
        img_bytes = _decode_b64_img(preview_b64)
        if img_bytes:
            os.makedirs(POSE_PREVIEW_DIR, exist_ok=True)
            im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            im.thumbnail((480, 640), Image.LANCZOS)
            prev_fname = f"{item_id}.jpg"
            im.save(os.path.join(POSE_PREVIEW_DIR, prev_fname), "JPEG", quality=90)
            item["preview"] = f"/pose_preview/{prev_fname}"
            if extract_skeleton:
                try:
                    os.makedirs(POSE_SKELETON_DIR, exist_ok=True)
                    skel_bytes = extract_dwpose_skeleton_bytes(img_bytes)
                    skel_fname = f"{item_id}_dwpose.png"
                    with open(os.path.join(POSE_SKELETON_DIR, skel_fname), "wb") as sf:
                        sf.write(skel_bytes)
                    item["skeleton"] = f"/pose_skeleton/{skel_fname}"
                    item["skeleton_file"] = skel_fname
                    skel_ok = True
                except Exception:
                    pass
    target["items"].append(item)
    _atomic_write_json(POSE_LIB_PATH, data)
    return {"pose_lib": load_pose_lib(), "item": item, "skeleton_extracted": skel_ok}


def update_pose_item(item_id, name=None, tags=None, cat_id=None, preview_b64=""):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少姿势 ID")
    data = _load_core_pose_lib()
    found_cat, found_item = None, None
    for c in data.get("categories", []):
        for it in c.get("items", []):
            if it.get("id") == iid:
                found_cat, found_item = c, it
                break
        if found_item:
            break
    if not found_item:
        raise FileNotFoundError(f"未找到可编辑的核心姿势：{iid}")
    if name is not None and str(name).strip():
        found_item["name"] = str(name).strip()
    if tags is not None and str(tags).strip():
        found_item["tags"] = str(tags).strip()
    if preview_b64:
        pv = _save_preview_jpg(preview_b64, POSE_PREVIEW_DIR, iid, "/pose_preview", max_size=(480, 640))
        if pv:
            found_item["preview"] = pv
    if cat_id and cat_id != found_cat.get("id"):
        dst_cat = next((c for c in data.get("categories", []) if c.get("id") == cat_id), None)
        if dst_cat is not None:
            found_cat["items"] = [x for x in found_cat.get("items", []) if x.get("id") != iid]
            dst_cat.setdefault("items", []).append(found_item)
    _atomic_write_json(POSE_LIB_PATH, data)
    return {"ok": True, "item": found_item, "pose_lib": load_pose_lib()}


def delete_pose_item(item_id):
    iid = str(item_id or "").strip()
    if not iid:
        raise ValueError("缺少姿势 ID")
    data = _load_core_pose_lib()
    removed = False
    for c in data.get("categories", []):
        before = len(c.get("items", []))
        c["items"] = [it for it in c.get("items", []) if it.get("id") != iid]
        if len(c["items"]) < before:
            removed = True
    if not removed:
        raise FileNotFoundError(f"未找到可删除的核心姿势：{iid}")
    _atomic_write_json(POSE_LIB_PATH, data)
    return {"ok": True, "deleted_id": iid, "pose_lib": load_pose_lib()}


def build_studio_api_schema():
    """Self-describing REST API & Pack schema for scripts and external AI Agents."""
    return {
        "name": "Anime Prompt Studio API",
        "version": APP_VERSION,
        "base_url": f"http://127.0.0.1:{PORT}",
        "mcp_server": "studio_mcp.py",
        "diy_guide": "docs/AI_DIY_GUIDE.md",
        "endpoints": [
            {"method": "GET", "path": "/api/health", "desc": "Check ComfyUI / Ollama / Camie / library counts"},
            {"method": "GET", "path": "/api/schema", "desc": "Return this self-describing API & pack specification"},
            {"method": "GET", "path": "/api/loras", "desc": "List local LoRA files under ComfyUI/models/loras/"},
            {"method": "GET", "path": "/api/char_presets", "desc": "List core characters and character preset library"},
            {"method": "POST", "path": "/api/char_presets/extract_appearance", "body": {"image_b64": "data:image/..."}, "desc": "Extract pure appearance tags + gender from portrait"},
            {"method": "POST", "path": "/api/char_presets/add", "body": {"cat_id": "07_自定义收藏角色", "name": "...", "tags": "1girl, solo, ...", "lora_name": "", "anima_lora_name": "", "trigger_token": "", "extra_neg": "", "gender": "female", "preview_b64": ""}, "desc": "Add custom character preset"},
            {"method": "POST", "path": "/api/char_presets/update", "body": {"id": "char_...", "name": "...", "tags": "...", "lora_name": "", "anima_lora_name": "", "trigger_token": "", "extra_neg": "", "gender": "", "preview_b64": ""}, "desc": "Update custom character preset"},
            {"method": "POST", "path": "/api/char_presets/delete", "body": {"id": "char_..."}, "desc": "Delete custom character preset"},
            {"method": "GET", "path": "/api/wardrobe", "desc": "List wardrobe & accessory categories"},
            {"method": "POST", "path": "/api/wardrobe/extract_tags", "body": {"image_b64": "data:image/..."}, "desc": "Extract pure outfit tags from reference image"},
            {"method": "POST", "path": "/api/wardrobe/add", "body": {"cat_id": "01_泳装", "name": "...", "tags": "...", "preview_b64": ""}, "desc": "Add custom wardrobe item"},
            {"method": "POST", "path": "/api/wardrobe/update", "body": {"id": "custom_...", "name": "...", "tags": "...", "cat_id": "", "preview_b64": ""}, "desc": "Update custom wardrobe item"},
            {"method": "POST", "path": "/api/wardrobe/delete", "body": {"id": "custom_..."}, "desc": "Delete custom wardrobe item"},
            {"method": "GET", "path": "/api/poses", "desc": "List poses & DWPose skeleton library"},
            {"method": "POST", "path": "/api/poses/add", "body": {"cat_id": "06_我的收藏姿势", "name": "...", "tags": "...", "preview_b64": "", "extract_skeleton": True}, "desc": "Add pose + optional DWPose skeleton"},
            {"method": "POST", "path": "/api/poses/update", "body": {"id": "pose_custom_...", "name": "...", "tags": "...", "preview_b64": ""}, "desc": "Update custom pose"},
            {"method": "POST", "path": "/api/poses/delete", "body": {"id": "pose_custom_..."}, "desc": "Delete custom pose"},
            {"method": "GET", "path": "/api/scenes", "desc": "List scene & lighting library"},
            {"method": "POST", "path": "/api/scenes/add", "body": {"cat_id": "06_my_scenes", "name": "...", "tags": "...", "preview_b64": ""}, "desc": "Add custom scene"},
            {"method": "POST", "path": "/api/scenes/update", "body": {"id": "scene_custom_...", "name": "...", "tags": "...", "preview_b64": ""}, "desc": "Update custom scene"},
            {"method": "POST", "path": "/api/scenes/delete", "body": {"id": "scene_custom_..."}, "desc": "Delete custom scene"},
            {"method": "GET", "path": "/api/styles", "desc": "List style / artist recipes"},
            {"method": "POST", "path": "/api/styles/add", "body": {"name": "...", "tags": "...", "use_case": "...", "tip": "...", "preview_b64": ""}, "desc": "Add custom style recipe"},
            {"method": "POST", "path": "/api/styles/update", "body": {"id": "style_custom_...", "name": "...", "tags": "...", "use_case": "...", "tip": "...", "preview_b64": ""}, "desc": "Update custom style recipe"},
            {"method": "POST", "path": "/api/styles/delete", "body": {"id": "style_custom_..."}, "desc": "Delete custom style recipe"},
            {"method": "POST", "path": "/api/sync_prompt", "body": {"mode": "general", "wardrobe_tags": "", "style_preset": "none", "scene_tags": "", "person_mode": "solo|duo|duo_ff|duo_fm|duo_mm|multi", "duo_gender": "auto|ff|fm|mm"}, "desc": "Zero-AI instant prompt assembly (supports 3-mode solo/duo/multi + auto duo_gender & legacy duo_ff/duo_fm/duo_mm)"},
            {"method": "POST", "path": "/api/gallery/upscale", "body": {"filename": "image.png", "subfolder": ""}, "desc": "Queue a separate 2x copy when gallery metadata reports can_upscale"},
            {"method": "POST", "path": "/api/comfy/generate", "body": {"positive": "...", "negative": "", "width": 832, "height": 1216, "quality_mode": "draft", "char_mode": "general", "person_mode": "solo", "second_char_mode": "", "regional_split": True, "regional_axis": "lr", "regional_pct": 50}, "desc": "Render image via local ComfyUI"},
            {"method": "POST", "path": "/api/preview/bind", "body": {"kind": "char|wardrobe|style|modifier", "item_id": "...", "filename": "..."}, "desc": "Bind rendered image as asset preview thumbnail"},
            {"method": "GET", "path": "/api/packs/list", "desc": "List installed extension packs / DLCs"},
            {"method": "GET", "path": "/api/packs/community", "desc": "Browse SFW community extension pack registry (local + remote GitHub)"},
            {"method": "POST", "path": "/api/packs/import", "desc": "Install .zip extension pack into packs/<pack_id>/"},
            {"method": "POST", "path": "/api/packs/install_remote", "body": {"download_url": "https://...", "sha256": ""}, "desc": "Securely download, SHA-256 verify, and install a community pack"},
            {"method": "POST", "path": "/api/packs/export", "body": {"pack_id": "my_pack", "name": "...", "version": "1.0.0", "preview_only": False, "sfw_only": False, "strip_local_paths": False}, "desc": "Export custom assets (+ previews/skeletons) as portable .zip"},
            {"method": "POST", "path": "/api/packs/prepare_submit", "body": {"pack_id": "my_pack", "name": "...", "version": "1.0.0", "author": "", "repo": ""}, "desc": "Prepare SFW-sanitized community submission summary & pre-filled GitHub Issue URL"},
            {"method": "POST", "path": "/api/packs/toggle", "body": {"pack_id": "...", "enabled": True}, "desc": "Enable or disable a pack with hot-reload"},
            {"method": "GET", "path": "/api/setup/diagnostics", "desc": "Run zero-foundation environment diagnostics (ComfyUI, checkpoints, upscaler, ControlNet, Camie, nodes, Ollama)"},
            {"method": "POST", "path": "/api/setup/scan_comfy", "body": {"custom_root": ""}, "desc": "Auto-locate local ComfyUI directory & persist to studio_config.json"},
            {"method": "POST", "path": "/api/setup/download", "body": {"item_ids": ["upscaler_anime_4x"], "mirror": True}, "desc": "1-click resumable download (HTTP Range + hf-mirror/HuggingFace) for whitelisted starter/optional models"},
            {"method": "POST", "path": "/api/setup/cancel", "desc": "Cancel active download while keeping .part file for resume"},
            {"method": "POST", "path": "/api/setup/install_node", "body": {"node_id": "node_impact_pack"}, "desc": "1-click git clone & pip install for whitelisted ComfyUI custom nodes"},
            {"method": "GET", "path": "/api/ai/config", "desc": "Read active AI provider & multi-slot profile settings (API keys always masked)"},
            {"method": "POST", "path": "/api/ai/config", "body": {"action": "update_profile", "profile_id": "gemini", "ai_provider": "openai_compat", "ai_api_base": "https://...", "ai_api_key": "", "ai_api_model": "gemini-2.5-flash", "ai_vision_model": "", "ai_reasoning_effort": "auto"}, "desc": "Create, switch, update, or delete OpenAI-compatible AI provider slots & reasoning effort"},
            {"method": "POST", "path": "/api/ai/models", "body": {"profile_id": "gemini", "ai_api_base": "https://...", "ai_api_key": ""}, "desc": "Discover available models from upstream /models endpoint and cache on slot"},
            {"method": "POST", "path": "/api/ai/test", "body": {"profile_id": "gemini", "ai_api_base": "https://...", "ai_api_key": "", "ai_api_model": "gemini-2.5-flash", "ai_reasoning_effort": "auto"}, "desc": "Test connectivity and reasoning parameter compatibility of an OpenAI-compatible API endpoint"},
        ],
        "pack_manifest_example": {
            "id": "my_custom_pack",
            "name": "My Custom Pack",
            "version": "1.0.0",
            "author": "Creator",
            "description": "Custom characters, outfits, poses and style recipes",
            "official_dlc": False,
            "enabled": True,
            "priority": 120,
            "enables_nsfw_filter": False,
            "libraries": {
                "char_presets": "char_presets_ext.json",
                "wardrobe": "wardrobe_ext.json",
                "poses": "poses_ext.json",
                "scenes": "scenes_ext.json",
                "styles": "styles_ext.json",
            },
        },
    }


def _check_ollama_alive():
    try:
        with _urlopen_local(f"{OLLAMA_URL}/api/tags", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def get_available_models():
    try:
        tmo = 1.2 if _is_localhost_url(OLLAMA_URL) else 3.0
        with _urlopen_local(f"{OLLAMA_URL}/api/tags", timeout=tmo) as r:
            data = json.loads(r.read().decode("utf-8"))
        return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


def get_all_style_tags_lower():
    out = set()
    for s in load_styles().get("styles", []):
        for t in s.get("tags", "").split(","):
            t = t.strip().lower()
            if t:
                out.add(t)
    return out


_STRIP_PROTECT_GENERIC_LOW = {
    "pov", "pov hands", "head out of frame", "out of frame",
    "faceless", "faceless male", "dark-skinned male", "muscular male",
    "tall male", "slender male", "mature male", "broad shoulders",
    "fat man", "older man", "handsome", "bishounen", "glasses",
    "tanned", "hood", "mask", "earring", "earrings", "stubble",
    "facial hair", "pale skin", "sharp eyes", "messy hair",
    "narrow eyes", "mole under eye", "undercut",
}


_SPATIAL_ANCHOR_LOW = {
    "girl at top", "girl at bottom", "boy at top", "boy at bottom",
    "girl on left", "girl on right",
    "boy on left", "boy on right",
    "girl in foreground", "girl in background",
    "boy in foreground", "boy in background",
    "closer to viewer", "standing behind", "behind her",
    "foreground and background depth",
    "second character on left", "second character on right",
    "second character in front", "second character behind",
}


def _extract_side_and_notes(second_char_extra="", second_char_side=""):
    """Extract normalized spatial mode ('left'|'right'|'front'|'back'|'') and clean extra note tokens."""
    side = str(second_char_side or "").strip().lower()
    if side not in ("left", "right", "front", "back"):
        side = ""
    notes = []
    seen_n = set()
    for raw_tok in str(second_char_extra or "").split(","):
        tok = raw_tok.strip(" `\"'.")
        if not tok:
            continue
        low = tok.lower()
        if low == "second character on left":
            if not side:
                side = "left"
            continue
        if low == "second character on right":
            if not side:
                side = "right"
            continue
        if low == "second character behind":
            if not side:
                side = "front"
            continue
        if low == "second character in front":
            if not side:
                side = "back"
            continue
        if low in _SPATIAL_ANCHOR_LOW:
            continue
        if low not in seen_n:
            seen_n.add(low)
            notes.append(tok)
    return side, notes


def strip_fixed_parts(full_prompt, style_preset, strip_counts=False, prev_modes=None):
    preset_map = _get_char_preset_map()
    prev_set = {str(m or "").strip() for m in (prev_modes or []) if str(m or "").strip()}
    header_low = set()
    for c in list(CHARACTERS_LIST) + list(preset_map.values()):
        cid = str(c.get("id") or "").strip()
        is_prev = cid in prev_set
        for h in (c.get("header") or "", c.get("multi_header") or ""):
            for t in h.split(","):
                tl = t.strip().lower()
                if not tl:
                    continue
                if (not is_prev) and (tl in _STRIP_PROTECT_GENERIC_LOW):
                    continue
                header_low.add(tl)
    if strip_counts:
        header_low.update(_COUNT_STRIP_LOW)
        header_low.update(_SPATIAL_ANCHOR_LOW)
    all_style_low = get_all_style_tags_lower()
    body = []
    for t in full_prompt.split(","):
        s = t.strip()
        if not s:
            continue
        if s.lower() in header_low or s.lower() in all_style_low:
            continue
        body.append(s)
    return ", ".join(body)


def _char_traits_tokens(char_id):
    cid = str(char_id or "").strip()
    if not cid or cid in ("scenery", "general"):
        return []
    raw_hdr = get_character_header(cid, is_multi=True)
    return [
        t.strip() for t in raw_hdr.split(",")
        if t.strip() and t.strip().lower() not in _QUALITY_PREFIX_LOW and t.strip().lower() not in _COUNT_STRIP_LOW
    ]


def _clean_wardrobe_list(w_str, char_id="", style_low=None):
    style_low = style_low or set()
    out = []
    local_seen = set()
    w_s = str(w_str or "").strip()
    if not w_s:
        return out
    if char_id and char_id in _get_char_preset_map() and "alternate costume" not in w_s.lower():
        out.append("alternate costume")
        local_seen.add("alternate costume")
    for wt in w_s.split(","):
        wt = wt.strip(" `\"'.")
        if not wt:
            continue
        k = wt.lower()
        if k not in local_seen and k not in style_low:
            local_seen.add(k)
            out.append(wt)
    return out


def clean_and_assemble(
    raw, mode, style_preset, wardrobe_tags="", is_multi=False,
    person_mode="solo", second_char_mode="", second_wardrobe_tags="", second_char_extra="",
    second_char_side="", strip_raw_clothing=True, duo_gender="auto",
):
    raw = raw.replace("\n", ", ").strip(" ,`\"'")
    tags = []
    seen = set()
    pm = _resolve_effective_person_mode(person_mode, mode, second_char_mode, duo_gender=duo_gender)
    eff_multi = bool(is_multi) or (pm != "solo")
    sec_mode = str(second_char_mode or "").strip() if eff_multi else ""
    if sec_mode == mode or sec_mode in ("scenery", "general"):
        sec_mode = ""
    sec_w_str = str(second_wardrobe_tags or "").strip() if eff_multi else ""
    eff_side, sec_notes = _extract_side_and_notes(second_char_extra if eff_multi else "", second_char_side if eff_multi else "")
    active_hdr = get_composed_character_header(mode, is_multi=eff_multi, person_mode=pm, second_char_mode=sec_mode, duo_gender=duo_gender)
    header_low = {t.strip().lower() for t in active_hdr.split(",") if t.strip()}
    style_str = get_style_tags(style_preset)
    style_low = {t.strip().lower() for t in style_str.split(",") if t.strip()}
    is_char_mode = is_custom_char_mode(mode) or bool(sec_mode)

    has_wardrobe = bool(wardrobe_tags.strip()) and mode != "scenery"
    wardrobe_out = _clean_wardrobe_list(wardrobe_tags, mode, style_low) if has_wardrobe else []

    sec_w_out = _clean_wardrobe_list(sec_w_str, sec_mode, style_low) if (eff_multi and sec_w_str) else []
    sec_notes_out = []
    _sn_seen = {x.lower() for x in sec_w_out}
    for st_tok in sec_notes:
        k = st_tok.lower()
        if k not in _sn_seen and k not in style_low:
            _sn_seen.add(k)
            sec_notes_out.append(st_tok)
    sec_block_out = sec_w_out + sec_notes_out

    use_dual_spatial = (
        eff_multi
        and pm in ("duo_ff", "duo_fm", "duo_mm")
        and (bool(wardrobe_out) or bool(sec_block_out) or bool(eff_side) or bool(sec_mode))
    )

    if not use_dual_spatial:
        for t in wardrobe_out:
            seen.add(t.lower())
        for t in sec_block_out:
            seen.add(t.lower())
    else:
        for t in wardrobe_out + sec_block_out:
            seen.add(t.lower())

    bg_count = 0
    for t in raw.split(","):
        t = t.strip(" `\"'.")
        if not t or re.search(r"[\u4e00-\u9fff]", t):
            continue
        if eff_multi and t.lower() in ("solo", "1girl", "1boy"):
            continue
        if pm != "solo" and t.lower() in _COUNT_STRIP_LOW:
            continue
        if pm == "duo_mm" and t.lower() in ("female focus", "two girls together", "yuri"):
            continue
        if use_dual_spatial and t.lower() in _SPATIAL_ANCHOR_LOW:
            continue
        if (not eff_multi) and is_char_mode:
            _tl_c = t.lower()
            if _get_char_gender(mode) == "male":
                if _tl_c in (MULTI_CONFLICT_TAGS - {"1boy"}) or _tl_c == "1girl":
                    continue
            elif _tl_c in MULTI_CONFLICT_TAGS:
                continue
        if is_char_mode and (t.lower() in header_low or (not sec_mode and not sec_notes_out and CONFLICT_PATTERNS.search(t))):
            continue
        if strip_raw_clothing and (has_wardrobe or bool(sec_w_str)) and CLOTHING_STRIP_RE.search(t):
            continue
        key = t.lower()
        if key.endswith(" background"):
            bg_count += 1
            if bg_count > 2:
                continue
        if key not in seen and key not in style_low:
            seen.add(key)
            tags.append(t)

    # Strip conflicting mild-smile / direct-gaze tags from base poses when explicit negative/dark/tongue/averted expression is active
    _all_active_low = ", ".join(wardrobe_out + sec_block_out + tags).lower()
    _anti_smile_list = [
        "tongue out", "sticking tongue out",
        "disgusted", "contempt", "shaded face", "gloom (expression)",
        "frown", "grimace", "scowl", "pout", "puffed cheeks",
        "annoyed", "tearing up", "expressionless", "calm cool expression",
        "yandere", "straight mouth", "biting lip",
    ] + list(_PACK_GUARDS.get("anti_smile_keywords", []))
    if any(k in _all_active_low for k in _anti_smile_list):
        _TONGUE_CONFLICT_RE = re.compile(
            r"^\(?\s*(?:closed mouth|parted lips|gentle smile|soft smile|subtle gentle smile|"
            r"playful smile|gentle playful smile|shy smile|slight shy smile|relaxed smile|"
            r"cheerful smile|thoughtful gentle smile|seductive smile|smile|biting lip|pout|"
            r"serene expression|calm expression|calm cool expression|soft expression)"
            r"(?::[\d.]+)?\s*\)?$",
            re.IGNORECASE,
        )
        tags = [t for t in tags if not _TONGUE_CONFLICT_RE.match(t.strip())]
    if any(k in _all_active_low for k in ("looking away", "averted gaze", "closed eyes")):
        tags = [t for t in tags if not re.match(r"^\(?\s*looking at viewer(?::[\d.]+)?\s*\)?$", t.strip(), re.IGNORECASE)]

    # Strip passive/resting hand tags from whole-body poses when an explicit high-weight hand gesture is stacked
    _hand_extra = "|".join(re.escape(x) for x in _PACK_GUARDS.get("hand_action_keywords", []) if x)
    _HAND_ACTION_ACTIVE_RE = re.compile(
        r"\b(finger to chin|hair tucking|tucking hair|head rest|resting chin on both hands|chin rest|peace sign|double v|horizontal v|"
        r"finger to mouth|shushing|biting own finger|finger on lower lip|heart hands|finger heart|reaching towards viewer|outstretched hand|skirt hold|"
        r"holding own skirt|lifting own skirt|skirt lift|hand on hip|akimbo|arms behind back|hands behind back|adjusting eyewear|"
        r"hand on glasses|waving|hands clasped|beckoning|covering breasts|one hand covering|hands in own hair|twirling hair|cupping own face|"
        r"hand up|holding " + ("|" + _hand_extra if _hand_extra else "") + r")\b",
        re.IGNORECASE,
    )
    if _HAND_ACTION_ACTIVE_RE.search(", ".join(wardrobe_out + sec_block_out)):
        _PASSIVE_HAND_CONFLICT_RE = re.compile(
            r"^\(?\s*(?:relaxed hands|arms relaxed|hands at sides|arms at sides|"
            r"hands resting on lap|hands on thighs|propping head on hand|chin resting on hands|"
            r"one hand supporting body behind)"
            r"(?::[\d.]+)?\s*\)?$",
            re.IGNORECASE,
        )
        tags = [t for t in tags if not _PASSIVE_HAND_CONFLICT_RE.match(t.strip())]

    # Pack-driven duo trait adaptation (only active when an installed pack declares futa_detect_keywords)
    _fd_kw = _PACK_GUARDS.get("futa_detect_keywords") or []
    if _fd_kw and pm in ("solo", "duo_ff"):
        _fd_re = re.compile(r"\b(" + "|".join(re.escape(x) for x in _fd_kw) + r")\b", re.IGNORECASE)
        _prim_fd = bool(_fd_re.search(", ".join(wardrobe_out)))
        _sec_fd = bool(_fd_re.search(", ".join(sec_block_out)))
        if _prim_fd or _sec_fd or bool(_fd_re.search(", ".join(tags))):
            _fs_kw = _PACK_GUARDS.get("futa_strip_keywords") or []
            if _fs_kw:
                _fs_re = re.compile(r"^\(?\s*(?:" + "|".join(re.escape(x) for x in _fs_kw) + r")(?::[\d.]+)?\s*\)?$", re.IGNORECASE)
                tags = [t for t in tags if not _fs_re.match(t.strip())]
            if pm == "duo_ff":
                _inj = _PACK_GUARDS.get("futa_duo_inject") or {}
                _s_tok = _inj.get("single", "")
                _d_tok = _inj.get("dual", "")
                _joined_fd = ", ".join(wardrobe_out + sec_block_out + tags).lower()
                _s_base = re.sub(r"^\((.+?):[\d.]+\)$", r"\1", _s_tok).lower()
                _d_base = re.sub(r"^\((.+?):[\d.]+\)$", r"\1", _d_tok).lower()
                if (_s_base and _s_base not in _joined_fd) and (_d_base and _d_base not in _joined_fd):
                    tags.insert(0, _d_tok if (_prim_fd and _sec_fd) else _s_tok)

    # Dual-char spatial ordering (duo_ff / duo_fm): order strictly LEFT -> RIGHT with per-character dedup
    # so outfits stay bound to their character and never invert when secondCharSide === 'left'!
    if use_dual_spatial:
        prim_raw_hdr = get_character_header(mode, is_multi=True)
        qual_toks = [t.strip() for t in prim_raw_hdr.split(",") if t.strip().lower() in _QUALITY_PREFIX_LOW]
        if not qual_toks:
            qual_toks = ["masterpiece", "best quality", "newest", "absurdres", "highres"]
        count_toks = [t.strip() for t in PERSON_MODE_COUNT_TAGS.get(pm, "").split(",") if t.strip()]

        prim_traits = _char_traits_tokens(mode)
        sec_traits = _char_traits_tokens(sec_mode)

        def _dedup_local(tok_list):
            res, loc = [], set()
            for x in tok_list:
                s = str(x or "").strip()
                if not s:
                    continue
                k = s.lower()
                if k not in loc and k not in style_low:
                    loc.add(k)
                    res.append(s)
            return res

        prim_unit = _dedup_local(prim_traits + wardrobe_out)
        sec_unit = _dedup_local(sec_traits + sec_block_out)
        is_depth_mode = eff_side in ("front", "back")
        sec_on_left = (eff_side == "left")
        _entangled_blob = ", ".join(tags + sec_block_out + wardrobe_out)
        _is_entangled_duo = False if is_depth_mode else bool(_ENTANGLED_DUO_RE.search(_entangled_blob))
        use_anchors = (not _is_entangled_duo) and (
            bool(eff_side) or bool(wardrobe_out and sec_w_out) or (pm in ("duo_ff", "duo_mm") and bool(wardrobe_out or sec_w_out) and bool(sec_mode))
        )

        if pm == "duo_mm":
            prim_role, sec_role = "boy", "boy"
        elif pm == "duo_fm":
            if _get_char_gender(mode) == "male" and _get_char_gender(sec_mode) != "male":
                prim_role, sec_role = "boy", "girl"
            else:
                prim_role, sec_role = "girl", "boy"
        else:
            prim_role = "girl"
            sec_role = "girl"

        if eff_side == "front":
            # Primary in foreground, Secondary behind
            first_anchors = [f"{prim_role} in foreground", "closer to viewer"] if use_anchors else []
            second_anchors = [f"{sec_role} in background", "standing behind"] if use_anchors else []
            first_unit, second_unit = prim_unit, sec_unit
        elif eff_side == "back":
            # Secondary in foreground, Primary behind
            first_anchors = [f"{sec_role} in foreground", "closer to viewer"] if use_anchors else []
            second_anchors = [f"{prim_role} in background", "standing behind"] if use_anchors else []
            first_unit, second_unit = sec_unit, prim_unit
        elif sec_on_left:
            first_anchors = [f"{sec_role} on left"] if use_anchors else []
            second_anchors = [f"{prim_role} on right"] if use_anchors else []
            first_unit, second_unit = sec_unit, prim_unit
        else:
            first_anchors = [f"{prim_role} on left"] if use_anchors else []
            second_anchors = [f"{sec_role} on right"] if use_anchors else []
            first_unit, second_unit = prim_unit, sec_unit

        out_parts = [", ".join(qual_toks + count_toks)]
        first_seg = first_anchors + first_unit
        second_seg = second_anchors + second_unit
        if first_seg:
            out_parts.append(", ".join(first_seg))
        if second_seg:
            out_parts.append(", ".join(second_seg))
        if is_depth_mode and use_anchors:
            out_parts.append("foreground and background depth")
        if tags:
            out_parts.append(", ".join(tags))
        if style_str:
            out_parts.append(style_str)
        ordered_tags = wardrobe_out + sec_block_out + tags
        return ", ".join(out_parts), ordered_tags

    # Multi-char fallback (e.g. 3+ girls) when secondary outfit/notes exist
    if eff_multi and sec_block_out:
        prim_hdr_only = get_composed_character_header(mode, is_multi=True, person_mode=pm, second_char_mode="")
        sec_hdr_toks = _char_traits_tokens(sec_mode)
        ordered_tags = wardrobe_out + sec_block_out + tags
        out_parts = []
        if prim_hdr_only:
            out_parts.append(prim_hdr_only)
        if wardrobe_out:
            out_parts.append(", ".join(wardrobe_out))
        if sec_hdr_toks:
            out_parts.append(", ".join(sec_hdr_toks))
        if sec_block_out:
            out_parts.append(", ".join(sec_block_out))
        if tags:
            out_parts.append(", ".join(tags))
        if style_str:
            out_parts.append(style_str)
        return ", ".join(out_parts), ordered_tags

    # Put locked wardrobe FIRST (inside high-weight first 75 CLIP tokens) before pose/scene tags!
    ordered_tags = wardrobe_out + tags
    body_str = ", ".join(ordered_tags)
    out_parts = []
    if (is_char_mode or pm != "solo") and active_hdr:
        out_parts.append(active_hdr)
    if body_str:
        out_parts.append(body_str)
    if style_str:
        out_parts.append(style_str)
    return ", ".join(out_parts), ordered_tags


def build_system_prompt(mode, is_refine=False):
    manual_text = load_manual_text()
    if is_refine:
        extra = (
            "\n\nREFINEMENT MODE RULES:\n"
            "- You are given the CURRENT Danbooru prompt and the user's Chinese FEEDBACK about what went wrong or what to tweak.\n"
            "- KEEP all good tags from the current prompt that are NOT contradicted by the feedback.\n"
            "- ONLY add, replace, remove, or adjust weights (e.g. `(tag:1.15)`) to fix the exact issues mentioned.\n"
            "- Output the complete updated body tags on ONE single line (no Chinese, no explanations).\n"
        )
        if is_custom_char_mode(mode):
            extra += "- NEVER output hair color, hair length, or eye color tags.\n"
        elif mode == "scenery":
            extra += "- Output ONLY scenery/lighting/camera depth tags, NO character tags.\n"
        return "You are an expert NoobAI-XL Danbooru prompt debugger and refiner.\nFollow this reference manual strictly:\n" + manual_text + extra

    if mode == "scenery":
        return (
            "You are an expert NoobAI-XL Danbooru background and lighting prompt engineer.\n"
            "Follow this reference manual strictly:\n" + manual_text
            + "\n\nMODE RULE: Output ONLY scenery, architecture, props, weather, time-of-day, lighting, and camera depth tags. NEVER output character tags.\n"
        )
    elif is_custom_char_mode(mode):
        return (
            "You are an expert NoobAI-XL Danbooru prompt engineer for an anime character.\n"
            "Follow this reference manual strictly:\n" + manual_text
            + "\n\nMODE RULE: NEVER output hair color, hair length, or eye color tags. If LOCKED OUTFIT TAGS are provided, keep them intact and do NOT invent conflicting outfits.\n"
        )
    else:
        return (
            "You are an expert NoobAI-XL Danbooru prompt engineer.\n"
            "Follow this reference manual strictly:\n" + manual_text
        )


def comfy_get_queue():
    """Return (running_prompt_ids, pending_prompt_ids) from ComfyUI /queue."""
    try:
        with _urlopen_local(f"{COMFY_URL}/queue", timeout=3) as r:
            q = json.loads(r.read().decode("utf-8"))
        running = [str(item[1]) for item in (q.get("queue_running") or []) if isinstance(item, list) and len(item) > 1]
        pending = [str(item[1]) for item in (q.get("queue_pending") or []) if isinstance(item, list) and len(item) > 1]
        return running, pending
    except Exception:
        return [], []


def free_comfy_vram():
    """Ask idle ComfyUI to release GPU VRAM before Ollama runs on GPU (never disrupts active renders)."""
    try:
        running, pending = comfy_get_queue()
        if running or pending:
            return
        req = urllib.request.Request(
            f"{COMFY_URL}/free",
            data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with _urlopen_local(req, timeout=3) as r:
            r.read()
    except Exception:
        pass


def _read_comfy_mem_stats():
    """Read free/total VRAM and RAM (in GB) from ComfyUI /system_stats."""
    out = {"vram_free_gb": None, "vram_total_gb": None, "ram_free_gb": None, "ram_total_gb": None}
    try:
        with _urlopen_local(f"{COMFY_URL}/system_stats", timeout=3) as r:
            d = json.loads(r.read().decode("utf-8"))
        sys_info = d.get("system") or {}
        if sys_info.get("ram_free") is not None:
            out["ram_free_gb"] = round(float(sys_info["ram_free"]) / (1024 ** 3), 2)
        if sys_info.get("ram_total") is not None:
            out["ram_total_gb"] = round(float(sys_info["ram_total"]) / (1024 ** 3), 2)
        devs = d.get("devices") or []
        if devs and isinstance(devs[0], dict):
            if devs[0].get("vram_free") is not None:
                out["vram_free_gb"] = round(float(devs[0]["vram_free"]) / (1024 ** 3), 2)
            if devs[0].get("vram_total") is not None:
                out["vram_total_gb"] = round(float(devs[0]["vram_total"]) / (1024 ** 3), 2)
    except Exception:
        pass
    return out


_OLLAMA_UNLOAD_CACHE = {"ts": 0.0, "dirty": True}


def unload_ollama_vram(force=False):
    """Immediately unload all loaded Ollama models from VRAM before ComfyUI renders."""
    now = time.time()
    if not force:
        if AI_PROVIDER != "ollama" and not _OLLAMA_UNLOAD_CACHE["dirty"]:
            return []
        if not _OLLAMA_UNLOAD_CACHE["dirty"] and (now - float(_OLLAMA_UNLOAD_CACHE["ts"] or 0.0)) < 45.0:
            return []
    unloaded = []
    try:
        with _urlopen_local(f"{OLLAMA_URL}/api/ps", timeout=2) as r:
            ps = json.loads(r.read().decode("utf-8"))
        for m in ps.get("models", []):
            name = m.get("name") or m.get("model")
            if not name:
                continue
            req = urllib.request.Request(
                f"{OLLAMA_URL}/api/generate",
                data=json.dumps({"model": name, "keep_alive": 0}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with _urlopen_local(req, timeout=5) as ur:
                ur.read()
            unloaded.append(name)
        _OLLAMA_UNLOAD_CACHE["ts"] = time.time()
        _OLLAMA_UNLOAD_CACHE["dirty"] = bool(unloaded)
    except Exception:
        _OLLAMA_UNLOAD_CACHE["ts"] = time.time()
        _OLLAMA_UNLOAD_CACHE["dirty"] = False
    return unloaded


def free_loaded_models(target="all"):
    """Quickly unload ComfyUI and/or Ollama models from VRAM & RAM and return before/after stats."""
    tgt = str(target or "all").strip().lower()
    if tgt not in ("all", "comfy", "ollama"):
        tgt = "all"
    before = _read_comfy_mem_stats()
    comfy_freed = False
    ollama_unloaded = []
    if tgt in ("all", "comfy"):
        try:
            req = urllib.request.Request(
                f"{COMFY_URL}/free",
                data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with _urlopen_local(req, timeout=5) as r:
                r.read()
            comfy_freed = True
        except Exception:
            pass
    if tgt in ("all", "ollama"):
        ollama_unloaded = unload_ollama_vram(force=True)
    time.sleep(0.35)
    after = _read_comfy_mem_stats()
    return {
        "ok": True,
        "target": tgt,
        "comfy_freed": comfy_freed,
        "ollama_unloaded": ollama_unloaded,
        "before": before,
        "after": after,
    }


def _mask_api_key(key):
    s = str(key or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "•" * len(s)
    return s[:4] + "••••" + s[-4:]


def _is_localhost_url(url):
    try:
        host = (urllib.parse.urlparse(str(url or "")).hostname or "").strip().lower()
        return host in ("127.0.0.1", "localhost", "::1")
    except Exception:
        return False


def _normalize_openai_chat_url(base_url):
    raw = str(base_url or "").strip().rstrip("/")
    if not raw:
        raise ValueError("请先填写 OpenAI 兼容 API Base URL（例如 https://api.deepseek.com/v1）")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("API Base URL 必须以 http:// 或 https:// 开头")
    if raw.endswith("/chat/completions"):
        return raw
    if raw.endswith("/v1") or raw.endswith("/openai") or raw.endswith("/v1beta/openai"):
        return raw + "/chat/completions"
    if "/v1/" in raw or "/v4/" in raw or "/api/" in raw:
        return raw + "/chat/completions"
    return raw + "/v1/chat/completions"


def _normalize_openai_models_url(base_url):
    raw = str(base_url or "").strip().rstrip("/")
    if not raw:
        raise ValueError("请先填写 OpenAI 兼容 API Base URL（例如 https://api.deepseek.com/v1）")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("API Base URL 必须以 http:// 或 https:// 开头")
    if raw.endswith("/chat/completions"):
        raw = raw[: -len("/chat/completions")].rstrip("/")
    if raw.endswith("/models"):
        return raw
    if raw.endswith("/v1") or raw.endswith("/openai") or raw.endswith("/v1beta/openai") or raw.endswith("/v1beta"):
        return raw + "/models"
    if "/v1/" in raw or "/v4/" in raw or "/api/" in raw:
        return raw + "/models"
    return raw + "/v1/models"


def _normalize_reasoning_effort(val):
    s = str(val or "").strip().lower()
    return s if s in AI_REASONING_EFFORT_VALUES else "auto"


def _infer_model_caps(model_id):
    mid = str(model_id or "").strip()
    s = mid.lower()
    is_audio_or_img_only = bool(re.search(r"(tts|whisper|embedding|moderation|transcribe|realtime|audio|dall-e|imagen|veo)", s))
    vision = (not is_audio_or_img_only) and bool(
        re.search(r"(gemini-2\.|gemini-3|gpt-4o|gpt-4\.1|gpt-4\.5|gpt-5|claude-3|claude-4|(^|/)(o3|o4)|vl|vision|pixtral|llava|internvl|grok-2-vision)", s)
    )
    reasoning = (not is_audio_or_img_only) and bool(
        re.search(r"((^|/)(o1|o3|o4|gpt-5|qwq)|reasoner|deepseek-r1|-r1($|-)|thinking|gemini-2\.5-(pro|flash(?!-lite))|gemini-3|qwen3|claude-3\.7|claude-4)", s)
    )
    return {"id": mid, "vision": vision, "reasoning": reasoning}


_PRESET_BY_ID = {p["id"]: p for p in AI_API_PRESETS}


def _find_ai_profile(profile_id):
    pid = str(profile_id or "").strip()
    if not pid:
        return None
    for p in AI_API_PROFILES:
        if p.get("id") == pid:
            return p
    return None


def _sync_active_profile_globals():
    global AI_API_BASE, AI_API_KEY, AI_API_MODEL, AI_VISION_MODEL, AI_REASONING_EFFORT, AI_ACTIVE_PROFILE_ID
    prof = _find_ai_profile(AI_ACTIVE_PROFILE_ID)
    if prof is None and AI_API_PROFILES:
        prof = AI_API_PROFILES[0]
        AI_ACTIVE_PROFILE_ID = prof["id"]
    if prof is not None:
        AI_API_BASE = str(prof.get("api_base") or "").strip().rstrip("/")
        AI_API_KEY = str(prof.get("api_key") or "").strip()
        AI_API_MODEL = str(prof.get("model") or "").strip()
        AI_VISION_MODEL = str(prof.get("vision_model") or "").strip()
        AI_REASONING_EFFORT = _normalize_reasoning_effort(prof.get("reasoning_effort"))


def _init_ai_profiles():
    global AI_API_PROFILES, AI_ACTIVE_PROFILE_ID
    raw_list = STUDIO_CONFIG.get("ai_profiles")
    profiles = []
    seen_ids = set()
    if isinstance(raw_list, list):
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)
            preset = _PRESET_BY_ID.get(pid)
            is_builtin = bool(preset) or bool(item.get("builtin", False) and item.get("preset_id") in _PRESET_BY_ID)
            fetched = [str(x).strip() for x in (item.get("fetched_models") or []) if str(x).strip()][:200]
            profiles.append({
                "id": pid,
                "name": str(item.get("name") or (preset.get("short_name") if preset else pid)).strip()[:40],
                "builtin": is_builtin,
                "preset_id": preset["id"] if preset else str(item.get("preset_id") or ""),
                "api_base": str(item.get("api_base") if "api_base" in item else (preset.get("api_base") if preset else "")).strip().rstrip("/"),
                "api_key": str(item.get("api_key") or "").strip(),
                "model": str(item.get("model") if "model" in item else (preset.get("text_model") if preset else "")).strip(),
                "vision_model": str(item.get("vision_model") if "vision_model" in item else (preset.get("vision_model") if preset else "")).strip(),
                "reasoning_effort": _normalize_reasoning_effort(item.get("reasoning_effort") or "auto"),
                "fetched_models": fetched,
            })

    # Ensure all built-in presets exist as slots
    for preset in AI_API_PRESETS:
        pid = preset["id"]
        if pid in seen_ids:
            continue
        seen_ids.add(pid)
        profiles.append({
            "id": pid,
            "name": preset.get("short_name") or preset.get("label") or pid,
            "builtin": True,
            "preset_id": pid,
            "api_base": str(preset.get("api_base") or "").strip().rstrip("/"),
            "api_key": "",
            "model": str(preset.get("text_model") or "").strip(),
            "vision_model": str(preset.get("vision_model") or "").strip(),
            "reasoning_effort": "auto",
            "fetched_models": [],
        })

    # Order: built-ins in AI_API_PRESETS order first, then user custom slots
    order_map = {p["id"]: idx for idx, p in enumerate(AI_API_PRESETS)}
    profiles.sort(key=lambda x: (0, order_map[x["id"]]) if x["id"] in order_map else (1, 0))
    AI_API_PROFILES = profiles

    # Migrate legacy top-level config into matching or custom slot when ai_profiles was absent
    had_profiles_cfg = isinstance(raw_list, list) and len(raw_list) > 0
    leg_base = str(STUDIO_CONFIG.get("ai_api_base") or "").strip().rstrip("/")
    leg_key = str(STUDIO_CONFIG.get("ai_api_key") or "").strip()
    leg_model = str(STUDIO_CONFIG.get("ai_api_model") or "").strip()
    leg_vis = str(STUDIO_CONFIG.get("ai_vision_model") or "").strip()
    leg_eff = _normalize_reasoning_effort(STUDIO_CONFIG.get("ai_reasoning_effort") or "auto")
    if not had_profiles_cfg and (leg_base or leg_key or leg_model):
        matched = None
        for p in AI_API_PROFILES:
            if leg_base and p.get("api_base", "").rstrip("/").lower() == leg_base.lower():
                matched = p
                break
        if matched is None:
            matched = {
                "id": "custom_legacy",
                "name": "自定义 API",
                "builtin": False,
                "preset_id": "",
                "api_base": leg_base,
                "api_key": leg_key,
                "model": leg_model,
                "vision_model": leg_vis,
                "reasoning_effort": leg_eff,
                "fetched_models": [],
            }
            AI_API_PROFILES.append(matched)
        else:
            if leg_key:
                matched["api_key"] = leg_key
            if leg_model:
                matched["model"] = leg_model
            if leg_vis:
                matched["vision_model"] = leg_vis
            matched["reasoning_effort"] = leg_eff
        AI_ACTIVE_PROFILE_ID = matched["id"]

    if not _find_ai_profile(AI_ACTIVE_PROFILE_ID):
        AI_ACTIVE_PROFILE_ID = "gemini" if _find_ai_profile("gemini") else (AI_API_PROFILES[0]["id"] if AI_API_PROFILES else "")
    _sync_active_profile_globals()


_init_ai_profiles()


def _get_public_ai_profiles():
    out = []
    for p in AI_API_PROFILES:
        preset = _PRESET_BY_ID.get(p.get("preset_id") or p.get("id"))
        rec_models = list(preset.get("models") or []) if preset else []
        fetched_raw = [str(m).strip() for m in (p.get("fetched_models") or []) if str(m).strip()][:200]
        api_key = str(p.get("api_key") or "").strip()
        api_base = str(p.get("api_base") or "").strip()
        model = str(p.get("model") or "").strip()
        is_ready = bool(api_base and model and (api_key or _is_localhost_url(api_base)))
        out.append({
            "id": p.get("id"),
            "name": p.get("name") or p.get("id"),
            "builtin": bool(p.get("builtin")),
            "preset_id": p.get("preset_id") or "",
            "api_base": api_base,
            "model": model,
            "vision_model": str(p.get("vision_model") or "").strip(),
            "reasoning_effort": _normalize_reasoning_effort(p.get("reasoning_effort")),
            "has_api_key": bool(api_key),
            "api_key_masked": _mask_api_key(api_key),
            "configured": bool(api_base and model),
            "ready": is_ready,
            "fetched_models": fetched_raw,
            "recommended_models": rec_models,
            "note": (preset.get("note") if preset else "自定义 OpenAI 兼容 API 槽位"),
        })
    return out


def _is_openai_compat_ready():
    return AI_PROVIDER == "openai_compat" and bool(AI_API_BASE.strip()) and bool(AI_API_MODEL.strip())


def _get_ai_status_summary(ollama_models=None):
    if ollama_models is None:
        ollama_models = get_available_models()
    api_ok = bool(AI_API_BASE.strip()) and bool(AI_API_MODEL.strip())
    ollama_ok = bool(ollama_models)
    active_prof = _find_ai_profile(AI_ACTIVE_PROFILE_ID)
    active_name = (active_prof.get("name") if active_prof else "") or "API"
    effort = _normalize_reasoning_effort(AI_REASONING_EFFORT)
    if AI_PROVIDER == "openai_compat":
        return {
            "ai_provider": "openai_compat",
            "ai_ready": api_ok,
            "ai_label": f"{active_name} · {AI_API_MODEL}" if api_ok else f"{active_name} 未配置",
            "ai_api_configured": api_ok,
            "ai_api_base": AI_API_BASE,
            "ai_api_model": AI_API_MODEL,
            "ai_vision_model": AI_VISION_MODEL,
            "ai_reasoning_effort": effort,
            "ai_active_profile_id": AI_ACTIVE_PROFILE_ID,
            "ai_active_profile_name": active_name,
            "ai_profiles": _get_public_ai_profiles(),
            "ai_api_key_masked": _mask_api_key(AI_API_KEY),
            "ai_has_api_key": bool(AI_API_KEY),
        }
    return {
        "ai_provider": "ollama",
        "ai_ready": ollama_ok,
        "ai_label": f"Ollama · {len(ollama_models)} 模型" if ollama_ok else "Ollama 未连接",
        "ai_api_configured": api_ok,
        "ai_api_base": AI_API_BASE,
        "ai_api_model": AI_API_MODEL,
        "ai_vision_model": AI_VISION_MODEL,
        "ai_reasoning_effort": effort,
        "ai_active_profile_id": AI_ACTIVE_PROFILE_ID,
        "ai_active_profile_name": active_name,
        "ai_profiles": _get_public_ai_profiles(),
        "ai_api_key_masked": _mask_api_key(AI_API_KEY),
        "ai_has_api_key": bool(AI_API_KEY),
    }


def get_ai_config_public():
    out = _get_ai_status_summary()
    out["ok"] = True
    out["ollama_url"] = OLLAMA_URL
    out["presets"] = AI_API_PRESETS
    return out


def _persist_ai_config():
    cfg = dict(STUDIO_CONFIG)
    cfg["ai_provider"] = AI_PROVIDER
    cfg["ai_api_base"] = AI_API_BASE
    cfg["ai_api_key"] = AI_API_KEY
    cfg["ai_api_model"] = AI_API_MODEL
    cfg["ai_vision_model"] = AI_VISION_MODEL
    cfg["ai_reasoning_effort"] = AI_REASONING_EFFORT
    cfg["ai_active_profile_id"] = AI_ACTIVE_PROFILE_ID
    cfg["ai_profiles"] = AI_API_PROFILES
    _atomic_write_json(_studio_config_path(), cfg)
    STUDIO_CONFIG.update({
        "ai_provider": AI_PROVIDER,
        "ai_api_base": AI_API_BASE,
        "ai_api_key": AI_API_KEY,
        "ai_api_model": AI_API_MODEL,
        "ai_vision_model": AI_VISION_MODEL,
        "ai_reasoning_effort": AI_REASONING_EFFORT,
        "ai_active_profile_id": AI_ACTIVE_PROFILE_ID,
        "ai_profiles": AI_API_PROFILES,
    })
    _HEALTH_CACHE["ts"] = 0.0


def update_ai_config(payload):
    global AI_PROVIDER, AI_ACTIVE_PROFILE_ID, AI_API_PROFILES
    body = payload if isinstance(payload, dict) else {}
    action = str(body.get("action") or "").strip().lower()

    if "ai_provider" in body and body.get("ai_provider") is not None:
        prov = str(body.get("ai_provider") or "").strip().lower()
        if prov not in ("ollama", "openai_compat"):
            raise ValueError("ai_provider 仅支持 ollama 或 openai_compat")
        AI_PROVIDER = prov

    if action == "create_profile":
        raw_name = str(body.get("profile_name") or body.get("name") or "").strip()
        custom_count = sum(1 for p in AI_API_PROFILES if not p.get("builtin")) + 1
        name = raw_name[:40] if raw_name else f"自定义中转 #{custom_count}"
        from_id = str(body.get("from_preset_id") or "").strip()
        tpl = _PRESET_BY_ID.get(from_id)
        api_base = str(body.get("ai_api_base") if "ai_api_base" in body else (tpl.get("api_base") if tpl else "")).strip().rstrip("/")
        if api_base:
            _normalize_openai_chat_url(api_base)
        api_model = str(body.get("ai_api_model") if "ai_api_model" in body else (tpl.get("text_model") if tpl else "")).strip()
        vis_model = str(body.get("ai_vision_model") if "ai_vision_model" in body else (tpl.get("vision_model") if tpl else "")).strip()
        raw_k = str(body.get("ai_api_key") or "").strip()
        api_key = "" if ("••" in raw_k) else raw_k
        effort = _normalize_reasoning_effort(body.get("ai_reasoning_effort") or "auto")
        new_id = f"custom_{uuid.uuid4().hex[:8]}"
        AI_API_PROFILES.append({
            "id": new_id,
            "name": name,
            "builtin": False,
            "preset_id": from_id if tpl else "",
            "api_base": api_base,
            "api_key": api_key,
            "model": api_model,
            "vision_model": vis_model,
            "reasoning_effort": effort,
            "fetched_models": [],
        })
        AI_ACTIVE_PROFILE_ID = new_id
        if "ai_provider" not in body:
            AI_PROVIDER = "openai_compat"
    elif action == "switch_profile":
        pid = str(body.get("profile_id") or "").strip()
        prof = _find_ai_profile(pid)
        if prof is None:
            raise ValueError(f"未找到 API 槽位：{pid}")
        AI_ACTIVE_PROFILE_ID = prof["id"]
    elif action == "delete_profile":
        pid = str(body.get("profile_id") or "").strip()
        prof = _find_ai_profile(pid)
        if prof is None:
            raise ValueError(f"未找到 API 槽位：{pid}")
        if prof.get("builtin"):
            raise ValueError("内置预设槽位不可删除，可直接编辑覆盖其模型或 Key")
        AI_API_PROFILES = [p for p in AI_API_PROFILES if p.get("id") != pid]
        if AI_ACTIVE_PROFILE_ID == pid:
            fallback = next((p for p in AI_API_PROFILES if p.get("api_key") or not p.get("builtin")), None)
            if fallback is None:
                fallback = _find_ai_profile("gemini") or (AI_API_PROFILES[0] if AI_API_PROFILES else None)
            AI_ACTIVE_PROFILE_ID = fallback["id"] if fallback else ""
    else:
        target_id = str(body.get("profile_id") or AI_ACTIVE_PROFILE_ID or "").strip()
        prof = _find_ai_profile(target_id)
        if prof is None and AI_API_PROFILES:
            prof = AI_API_PROFILES[0]
            target_id = prof["id"]
        if prof is not None:
            if not prof.get("builtin") and ("profile_name" in body or "name" in body):
                nm = str(body.get("profile_name") if "profile_name" in body else body.get("name") or "").strip()
                if nm:
                    prof["name"] = nm[:40]
            if "ai_api_base" in body:
                api_base = str(body.get("ai_api_base") or "").strip().rstrip("/")
                if api_base:
                    _normalize_openai_chat_url(api_base)
                prof["api_base"] = api_base
            if body.get("clear_api_key"):
                prof["api_key"] = ""
            elif "ai_api_key" in body:
                raw_k = str(body.get("ai_api_key") or "").strip()
                if raw_k and "••" not in raw_k:
                    prof["api_key"] = raw_k
            if "ai_api_model" in body:
                prof["model"] = str(body.get("ai_api_model") or "").strip()
            if "ai_vision_model" in body:
                prof["vision_model"] = str(body.get("ai_vision_model") or "").strip()
            if "ai_reasoning_effort" in body:
                prof["reasoning_effort"] = _normalize_reasoning_effort(body.get("ai_reasoning_effort"))
            if isinstance(body.get("fetched_models"), list):
                prof["fetched_models"] = [str(x).strip() for x in body.get("fetched_models") if str(x).strip()][:200]
            AI_ACTIVE_PROFILE_ID = prof["id"]

    _sync_active_profile_globals()
    _persist_ai_config()
    return get_ai_config_public()


def _resolve_profile_credentials(body):
    pid = str(body.get("profile_id") or "").strip()
    prof = _find_ai_profile(pid) if pid and pid != "__new__" else None
    if prof is not None:
        use_base = str(body.get("ai_api_base") if "ai_api_base" in body else prof.get("api_base") or "").strip().rstrip("/")
        saved_key = str(prof.get("api_key") or "").strip()
        fallback_model = str(prof.get("model") or "").strip()
        fallback_effort = _normalize_reasoning_effort(prof.get("reasoning_effort"))
    elif pid == "__new__":
        use_base = str(body.get("ai_api_base") or "").strip().rstrip("/")
        saved_key = ""
        fallback_model = ""
        fallback_effort = "auto"
    else:
        use_base = str(body.get("ai_api_base") if "ai_api_base" in body else AI_API_BASE).strip().rstrip("/")
        saved_key = AI_API_KEY if (not use_base or use_base == AI_API_BASE.rstrip("/")) else ""
        fallback_model = AI_API_MODEL
        fallback_effort = AI_REASONING_EFFORT

    raw_k = str(body.get("ai_api_key") or "").strip() if "ai_api_key" in body else ""
    use_key = saved_key if (not raw_k or "••" in raw_k) else raw_k
    use_model = str(body.get("ai_api_model") if "ai_api_model" in body else fallback_model).strip()
    use_effort = _normalize_reasoning_effort(body.get("ai_reasoning_effort") if "ai_reasoning_effort" in body else fallback_effort)
    return prof, use_base, use_key, use_model, use_effort


def fetch_ai_api_models(payload=None):
    body = payload if isinstance(payload, dict) else {}
    prof, use_base, use_key, _, _ = _resolve_profile_credentials(body)
    models_url = _normalize_openai_models_url(use_base)
    headers = {
        "Accept": "application/json",
        "User-Agent": f"Anime-Prompt-Studio/{APP_VERSION}",
    }
    if use_key:
        headers["Authorization"] = f"Bearer {use_key}"
    req = urllib.request.Request(models_url, headers=headers, method="GET")
    opener = _urlopen_local if _is_localhost_url(models_url) else urllib.request.urlopen
    try:
        with opener(req, timeout=10) as resp:
            raw_data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RuntimeError(f"拉取模型列表失败 (HTTP {e.code})，请先检查 API Key 是否有效。")
        raise RuntimeError(f"接口不支持 /models 列表或返回错误 (HTTP {e.code})，可继续使用推荐列表或手动输入模型名。")
    except urllib.error.URLError as e:
        raise RuntimeError(f"无法连接至 {models_url}：{e.reason}")

    raw_ids = []
    if isinstance(raw_data, dict):
        if isinstance(raw_data.get("data"), list):
            for item in raw_data["data"]:
                mid = str(item.get("id") if isinstance(item, dict) else item or "").strip()
                if mid:
                    raw_ids.append(mid)
        elif isinstance(raw_data.get("models"), list):
            for item in raw_data["models"]:
                if isinstance(item, dict):
                    mid = str(item.get("id") or item.get("name") or "").strip()
                else:
                    mid = str(item or "").strip()
                if mid.startswith("models/"):
                    mid = mid[len("models/"):]
                if mid:
                    raw_ids.append(mid)
    elif isinstance(raw_data, list):
        for item in raw_data:
            mid = str(item.get("id") if isinstance(item, dict) else item or "").strip()
            if mid:
                raw_ids.append(mid)

    seen = set()
    dedup = []
    for mid in raw_ids:
        if mid not in seen:
            seen.add(mid)
            dedup.append(mid)

    noise_re = re.compile(r"(embedding|text-embedding|tts|whisper|moderation|dall-e|imagen|veo|realtime|transcribe|rerank|bge-)", re.IGNORECASE)
    filtered = [m for m in dedup if not noise_re.search(m)]
    final_ids = filtered if filtered else dedup

    # Prioritize active model + built-in recommended IDs, then alphabetical
    priority = []
    if prof and prof.get("model"):
        priority.append(prof["model"])
    preset = _PRESET_BY_ID.get((prof.get("preset_id") or prof.get("id")) if prof else "")
    if preset:
        for rm in (preset.get("models") or []):
            if rm.get("id"):
                priority.append(rm["id"])
    prio_rank = {mid: idx for idx, mid in enumerate(priority)}
    final_ids.sort(key=lambda m: (0, prio_rank[m]) if m in prio_rank else (1, m.lower()))
    final_ids = final_ids[:200]

    if prof is not None and body.get("save", True):
        prof["fetched_models"] = final_ids
        _persist_ai_config()

    return {
        "ok": True,
        "profile_id": prof.get("id") if prof else "",
        "url": models_url,
        "count": len(final_ids),
        "models": [_infer_model_caps(m) for m in final_ids],
    }


def _strip_llm_think_tags(text):
    s = str(text or "")
    s = re.sub(r"<think>[\s\S]*?</think>", "", s, flags=re.IGNORECASE)
    return s.strip()


def _call_openai_compat_chat(
    messages,
    model="",
    max_tokens=320,
    temperature=0.25,
    json_mode=False,
    timeout=120,
    base_url=None,
    api_key=None,
    reasoning_effort=None,
    return_meta=False,
):
    use_base = AI_API_BASE if base_url is None else str(base_url).strip()
    use_key = AI_API_KEY if api_key is None else str(api_key).strip()
    use_model = (str(model or "").strip() or AI_API_MODEL).strip()
    use_effort = _normalize_reasoning_effort(AI_REASONING_EFFORT if reasoning_effort is None else reasoning_effort)
    if not use_base or not use_model:
        raise RuntimeError("云端/兼容 API 尚未配置 Base URL 或模型名，请在右侧「✨ AI 助手」或「🩺 环境体检」中填写并保存。")
    endpoint = _normalize_openai_chat_url(use_base)

    headers = {
        "Content-Type": "application/json",
        "User-Agent": f"Anime-Prompt-Studio/{APP_VERSION}",
    }
    if use_key:
        headers["Authorization"] = f"Bearer {use_key}"

    base_tokens = max(16, int(max_tokens or 320))
    if base_tokens <= 32:
        # Connectivity ping should stay fast & small even on high effort
        eff_tokens = 256 if use_effort in ("low", "medium", "high") else base_tokens
    else:
        bonus_map = {"none": 0, "low": 1024, "medium": 2048, "high": 4096}
        if use_effort in bonus_map:
            eff_tokens = base_tokens + bonus_map[use_effort]
        elif _infer_model_caps(use_model).get("reasoning"):
            eff_tokens = base_tokens + 1024
        else:
            eff_tokens = base_tokens

    payload = {
        "model": use_model,
        "messages": messages,
        "temperature": float(temperature),
        "max_tokens": int(eff_tokens),
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if use_effort != "auto":
        payload["reasoning_effort"] = use_effort

    reasoning_fallback = False
    opener = _urlopen_local if _is_localhost_url(endpoint) else urllib.request.urlopen

    def _send(p):
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(p).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with opener(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    data = None
    for _ in range(5):
        try:
            data = _send(payload)
            break
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="ignore")[:400]
            except Exception:
                pass
            el = err_body.lower()
            if e.code == 400:
                if "max_completion_tokens" in el and "max_tokens" in payload:
                    payload["max_completion_tokens"] = payload.pop("max_tokens")
                    continue
                if "temperature" in el and "temperature" in payload:
                    payload.pop("temperature", None)
                    continue
                if "reasoning_effort" in payload and any(k in el for k in ("reasoning", "effort", "unknown", "unsupported", "unrecognized", "extra_forbidden")):
                    payload.pop("reasoning_effort", None)
                    reasoning_fallback = True
                    continue
                if "response_format" in payload:
                    payload.pop("response_format", None)
                    continue
                if "reasoning_effort" in payload:
                    payload.pop("reasoning_effort", None)
                    reasoning_fallback = True
                    continue
                raise RuntimeError(f"API 参数不兼容 (HTTP 400)：{err_body or e.reason}")
            if e.code in (401, 403):
                raise RuntimeError(f"API 鉴权失败 (HTTP {e.code})，请检查 API Key 是否正确或余额是否充足。")
            if e.code == 404:
                raise RuntimeError(f"API 路径或模型名不存在 (HTTP 404)：请确认 Base URL 与模型名 `{use_model}` 正确。")
            if e.code == 429:
                raise RuntimeError("API 请求频率或额度受限 (HTTP 429)，请稍后重试或检查账户额度。")
            raise RuntimeError(f"API 调用失败 (HTTP {e.code})：{err_body or e.reason}")
        except urllib.error.URLError as e:
            raise RuntimeError(f"无法连接到 API 地址（{use_base}）：{e.reason}")

    if data is None:
        raise RuntimeError("API 调用重试后仍失败，请检查模型参数或网络。")

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("API 返回为空（缺少 choices 字段）")
    msg = choices[0].get("message") or {}
    content = msg.get("content", "")
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(str(part.get("text") or ""))
            elif isinstance(part, str):
                parts.append(part)
        content = "\n".join(parts)
    cleaned = _strip_llm_think_tags(content)
    if not cleaned and choices[0].get("finish_reason") == "length" and msg.get("reasoning_content"):
        raise RuntimeError("模型推理消耗了全部输出预算，未留下正文；请将「推理强度」调至「低」或「关」后重试。")
    if return_meta:
        return cleaned, f"API:{use_model}", {"reasoning_effort": use_effort, "reasoning_fallback": reasoning_fallback}
    return cleaned, f"API:{use_model}"


def test_ai_api_connection(payload=None):
    body = payload if isinstance(payload, dict) else {}
    _, use_base, use_key, use_model, use_effort = _resolve_profile_credentials(body)
    t0 = time.time()
    reply, used, meta = _call_openai_compat_chat(
        [
            {"role": "system", "content": "Reply with OK."},
            {"role": "user", "content": "Ping"},
        ],
        model=use_model,
        max_tokens=16,
        temperature=0.0,
        json_mode=False,
        timeout=30,
        base_url=use_base,
        api_key=use_key,
        reasoning_effort=use_effort,
        return_meta=True,
    )
    return {
        "ok": True,
        "latency_ms": int((time.time() - t0) * 1000),
        "model": used,
        "reasoning_effort": meta.get("reasoning_effort", use_effort),
        "reasoning_fallback": bool(meta.get("reasoning_fallback")),
        "reply": (reply or "OK")[:60],
    }


IMAGE_ENGINE = str(STUDIO_CONFIG.get("image_engine", "comfyui") or "comfyui").strip().lower()
if IMAGE_ENGINE not in ("comfyui", "cloud_api"):
    IMAGE_ENGINE = "comfyui"

IMAGE_API_PRESETS = [
    {
        "id": "modelscope",
        "short_name": "魔搭 ModelScope",
        "label": "魔搭 ModelScope (Qwen-Image / Z-Image)",
        "api_base": "https://api-inference.modelscope.cn/v1",
        "protocol": "modelscope_async",
        "default_model": "Qwen/Qwen-Image-2.1-Turbo",
        "models": [
            "Qwen/Qwen-Image-2.1-Turbo",
            "Qwen/Qwen-Image-2.1",
            "Tongyi-MAI/Z-Image-Turbo",
            "krea/Krea-2-Turbo",
        ],
        "note": "支持魔搭异步生图队列（X-ModelScope-Async-Mode），中文自然语言与二次元出图免本地显卡。",
    },
    {
        "id": "siliconflow_img",
        "short_name": "硅基流动",
        "label": "硅基流动 SiliconFlow (Kolors / FLUX)",
        "api_base": "https://api.siliconflow.cn/v1",
        "protocol": "openai_images",
        "default_model": "Kwai-Kolors/Kolors",
        "models": [
            "Kwai-Kolors/Kolors",
            "black-forest-labs/FLUX.1-schnell",
            "Qwen/Qwen-Image",
        ],
        "note": "标准 OpenAI Images 接口，支持 Kolors / FLUX / Qwen-Image。",
    },
    {
        "id": "openai_img",
        "short_name": "OpenAI / 兼容",
        "label": "OpenAI / 兼容中转 (/images/generations)",
        "api_base": "https://api.openai.com/v1",
        "protocol": "openai_images",
        "default_model": "gpt-image-1",
        "models": [
            "gpt-image-1",
            "dall-e-3",
        ],
        "note": "通用 OpenAI /v1/images/generations 协议或兼容中转站。",
    },
]
_IMG_PRESET_BY_ID = {p["id"]: p for p in IMAGE_API_PRESETS}
IMAGE_API_PROFILES = []
IMAGE_ACTIVE_PROFILE_ID = str(STUDIO_CONFIG.get("image_active_profile_id", "") or "").strip()


def _normalize_img_protocol(proto):
    s = str(proto or "openai_images").strip().lower()
    return "modelscope_async" if s == "modelscope_async" else "openai_images"


def _find_image_profile(pid):
    t = str(pid or "").strip()
    if not t:
        return None
    for p in IMAGE_API_PROFILES:
        if p.get("id") == t:
            return p
    return None


def _init_image_api_profiles():
    global IMAGE_API_PROFILES, IMAGE_ACTIVE_PROFILE_ID
    raw_list = STUDIO_CONFIG.get("image_api_profiles")
    profiles = []
    seen = set()
    if isinstance(raw_list, list):
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            if not pid or pid in seen:
                continue
            seen.add(pid)
            preset = _IMG_PRESET_BY_ID.get(pid)
            is_builtin = bool(preset) or bool(item.get("builtin", False) and item.get("preset_id") in _IMG_PRESET_BY_ID)
            profiles.append({
                "id": pid,
                "name": str(item.get("name") or (preset.get("short_name") if preset else pid)).strip()[:40],
                "builtin": is_builtin,
                "preset_id": preset["id"] if preset else str(item.get("preset_id") or ""),
                "api_base": str(item.get("api_base") if "api_base" in item else (preset.get("api_base") if preset else "")).strip().rstrip("/"),
                "api_key": str(item.get("api_key") or "").strip(),
                "model": str(item.get("model") if "model" in item else (preset.get("default_model") if preset else "")).strip(),
                "protocol": _normalize_img_protocol(item.get("protocol") or (preset.get("protocol") if preset else "openai_images")),
            })
    for preset in IMAGE_API_PRESETS:
        pid = preset["id"]
        if pid in seen:
            continue
        seen.add(pid)
        profiles.append({
            "id": pid,
            "name": preset["short_name"],
            "builtin": True,
            "preset_id": pid,
            "api_base": preset["api_base"].rstrip("/"),
            "api_key": "",
            "model": preset["default_model"],
            "protocol": preset["protocol"],
        })
    order = {p["id"]: i for i, p in enumerate(IMAGE_API_PRESETS)}
    profiles.sort(key=lambda x: (0, order[x["id"]]) if x["id"] in order else (1, 0))
    IMAGE_API_PROFILES = profiles
    if not _find_image_profile(IMAGE_ACTIVE_PROFILE_ID):
        IMAGE_ACTIVE_PROFILE_ID = "modelscope" if _find_image_profile("modelscope") else (profiles[0]["id"] if profiles else "")


_init_image_api_profiles()


def _get_public_image_profiles():
    out = []
    for p in IMAGE_API_PROFILES:
        preset = _IMG_PRESET_BY_ID.get(p.get("preset_id") or p.get("id"))
        key = str(p.get("api_key") or "").strip()
        base = str(p.get("api_base") or "").strip()
        model = str(p.get("model") or "").strip()
        out.append({
            "id": p.get("id"),
            "name": p.get("name") or p.get("id"),
            "builtin": bool(p.get("builtin")),
            "preset_id": p.get("preset_id") or "",
            "api_base": base,
            "model": model,
            "protocol": _normalize_img_protocol(p.get("protocol")),
            "has_api_key": bool(key),
            "api_key_masked": _mask_api_key(key),
            "configured": bool(base and model and (key or _is_localhost_url(base))),
            "recommended_models": list(preset.get("models") or []) if preset else [],
            "note": (preset.get("note") if preset else "自定义云端生图 API 槽位"),
        })
    return out


def get_image_api_config_public():
    active = _find_image_profile(IMAGE_ACTIVE_PROFILE_ID)
    return {
        "ok": True,
        "image_engine": IMAGE_ENGINE,
        "image_active_profile_id": IMAGE_ACTIVE_PROFILE_ID,
        "image_active_profile_name": (active.get("name") if active else "") or "云端生图",
        "image_api_profiles": _get_public_image_profiles(),
        "image_api_presets": IMAGE_API_PRESETS,
        "image_bridge_url": f"http://127.0.0.1:{RUNTIME_BIND_PORT}/v1",
    }


def _persist_image_api_config():
    cfg = dict(STUDIO_CONFIG)
    cfg["image_engine"] = IMAGE_ENGINE
    cfg["image_active_profile_id"] = IMAGE_ACTIVE_PROFILE_ID
    cfg["image_api_profiles"] = IMAGE_API_PROFILES
    _atomic_write_json(_studio_config_path(), cfg)
    STUDIO_CONFIG.update({
        "image_engine": IMAGE_ENGINE,
        "image_active_profile_id": IMAGE_ACTIVE_PROFILE_ID,
        "image_api_profiles": IMAGE_API_PROFILES,
    })
    _HEALTH_CACHE["ts"] = 0.0


def update_image_api_config(payload):
    global IMAGE_ENGINE, IMAGE_ACTIVE_PROFILE_ID, IMAGE_API_PROFILES
    body = payload if isinstance(payload, dict) else {}
    action = str(body.get("action") or "").strip().lower()

    if body.get("image_engine") is not None:
        eng = str(body.get("image_engine") or "").strip().lower()
        if eng not in ("comfyui", "cloud_api"):
            raise ValueError("image_engine 仅支持 comfyui 或 cloud_api")
        IMAGE_ENGINE = eng

    if action == "create_profile":
        name = str(body.get("profile_name") or body.get("name") or "").strip() or f"自定义生图 #{sum(1 for x in IMAGE_API_PROFILES if not x.get('builtin')) + 1}"
        pid = f"img_custom_{uuid.uuid4().hex[:8]}"
        new_p = {
            "id": pid,
            "name": name[:40],
            "builtin": False,
            "preset_id": str(body.get("preset_id") or "").strip(),
            "api_base": str(body.get("api_base") or "").strip().rstrip("/"),
            "api_key": str(body.get("api_key") or "").strip(),
            "model": str(body.get("model") or "").strip(),
            "protocol": _normalize_img_protocol(body.get("protocol") or "openai_images"),
        }
        IMAGE_API_PROFILES.append(new_p)
        IMAGE_ACTIVE_PROFILE_ID = pid
    elif action == "delete_profile":
        target_id = str(body.get("profile_id") or "").strip()
        prof = _find_image_profile(target_id)
        if not prof:
            raise ValueError("未找到目标生图槽位")
        if prof.get("builtin"):
            raise ValueError("内置预设槽位不可删除")
        IMAGE_API_PROFILES = [p for p in IMAGE_API_PROFILES if p.get("id") != target_id]
        if IMAGE_ACTIVE_PROFILE_ID == target_id:
            IMAGE_ACTIVE_PROFILE_ID = "modelscope" if _find_image_profile("modelscope") else (IMAGE_API_PROFILES[0]["id"] if IMAGE_API_PROFILES else "")
    elif action == "switch_profile":
        target_id = str(body.get("profile_id") or "").strip()
        if not _find_image_profile(target_id):
            raise ValueError("未找到目标生图槽位")
        IMAGE_ACTIVE_PROFILE_ID = target_id
    else:
        target_id = str(body.get("profile_id") or IMAGE_ACTIVE_PROFILE_ID or "modelscope").strip()
        prof = _find_image_profile(target_id)
        if not prof:
            raise ValueError("未找到目标生图槽位")
        IMAGE_ACTIVE_PROFILE_ID = target_id
        if body.get("profile_name") is not None or body.get("name") is not None:
            nm = str(body.get("profile_name") if body.get("profile_name") is not None else body.get("name") or "").strip()
            if nm and not prof.get("builtin"):
                prof["name"] = nm[:40]
        if "api_base" in body:
            prof["api_base"] = str(body.get("api_base") or "").strip().rstrip("/")
        if "api_key" in body and str(body.get("api_key") or "").strip():
            prof["api_key"] = str(body.get("api_key") or "").strip()
        if body.get("clear_key"):
            prof["api_key"] = ""
        if "model" in body:
            prof["model"] = str(body.get("model") or "").strip()
        if "protocol" in body:
            prof["protocol"] = _normalize_img_protocol(body.get("protocol"))

    _persist_image_api_config()
    return get_image_api_config_public()


def _normalize_image_api_base(base_url):
    b = str(base_url or "").strip().rstrip("/")
    if not b:
        return ""
    if not b.endswith("/v1") and ("modelscope.cn" in b.lower() or "siliconflow" in b.lower() or "openai.com" in b.lower()):
        b = b + "/v1"
    return b


def _save_cloud_png_with_meta(img_bytes, positive, negative, seed, width, height, prefix="CloudImg"):
    _require_imaging(need_numpy=False)
    from PIL import PngImagePlugin
    out_dir = _get_effective_output_dir()
    os.makedirs(out_dir, exist_ok=True)
    im = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    pnginfo = PngImagePlugin.PngInfo()
    meta_graph = {
        "1": {"class_type": "CLIPTextEncode", "inputs": {"text": str(positive or "")}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": str(negative or "")}},
        "3": {"class_type": "EmptyLatentImage", "inputs": {"width": int(width or im.width), "height": int(height or im.height)}},
        "4": {"class_type": "KSampler", "inputs": {"positive": ["1", 0], "negative": ["2", 0], "seed": int(seed or 0)}},
    }
    pnginfo.add_text("prompt", json.dumps(meta_graph, ensure_ascii=False))
    fname = f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}.png"
    dst = os.path.join(out_dir, fname)
    im.save(dst, format="PNG", pnginfo=pnginfo)
    return fname, dst


def _download_remote_bytes(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": f"AnimePromptStudio/{APP_VERSION}"})
    if _is_localhost_url(url):
        with _LOCAL_OPENER.open(req, timeout=timeout) as r:
            return r.read()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _call_cloud_image_generate(body):
    t0 = time.time()
    payload = body if isinstance(body, dict) else {}
    pid = str(payload.get("profile_id") or IMAGE_ACTIVE_PROFILE_ID or "modelscope").strip()
    prof = _find_image_profile(pid) or (IMAGE_API_PROFILES[0] if IMAGE_API_PROFILES else None)
    if not prof:
        raise RuntimeError("未找到可用的云端生图配置槽位")

    base = _normalize_image_api_base(payload.get("api_base") or prof.get("api_base") or "")
    key = str(payload.get("api_key") or prof.get("api_key") or "").strip()
    model = str(payload.get("model") or prof.get("model") or "").strip()
    proto = _normalize_img_protocol(payload.get("protocol") or prof.get("protocol"))
    if not base or not model:
        raise RuntimeError("请先在「☁️ 云端生图 API」填写 API 地址与模型名")
    if not key and not _is_localhost_url(base):
        raise RuntimeError("请先填写云端生图 API Key")

    positive = str(payload.get("positive") or payload.get("prompt") or "").strip()
    if not positive:
        raise RuntimeError("请先填写正向提示词")
    negative = str(payload.get("negative") or payload.get("negative_prompt") or "").strip()
    w = max(512, min(2048, int(payload.get("width") or 832)))
    h = max(512, min(2048, int(payload.get("height") or 1216)))
    seed = int(payload.get("seed") or 0) or random.randint(1, 2**31 - 1)

    headers = {"Content-Type": "application/json", "User-Agent": f"AnimePromptStudio/{APP_VERSION}"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if proto == "modelscope_async":
        headers["X-ModelScope-Async-Mode"] = "true"

    opener = _LOCAL_OPENER if _is_localhost_url(base) else urllib.request.build_opener()
    gen_url = f"{base}/images/generations"

    def _post_json(req_body):
        req = urllib.request.Request(gen_url, data=json.dumps(req_body, ensure_ascii=False).encode("utf-8"), headers=headers)
        with opener.open(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))

    req_body = {"model": model, "prompt": positive, "size": f"{w}x{h}", "n": 1}
    if negative:
        req_body["negative_prompt"] = negative
    try:
        res_data = _post_json(req_body)
    except urllib.error.HTTPError as e:
        if e.code == 400 and "negative_prompt" in req_body:
            req_body.pop("negative_prompt", None)
            res_data = _post_json(req_body)
        else:
            eb = e.read().decode("utf-8", "ignore")[:300]
            raise RuntimeError(f"云端生图请求失败 (HTTP {e.code})：{eb or e.reason}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"无法连接云端生图接口 ({base})：{e.reason}")

    img_bytes = None
    # ModelScope async task_id polling
    if proto == "modelscope_async" and isinstance(res_data, dict) and res_data.get("task_id") and not res_data.get("data") and not res_data.get("images"):
        task_id = str(res_data["task_id"])
        task_url = f"{base}/tasks/{urllib.parse.quote(task_id)}"
        t_hdrs = {"User-Agent": f"AnimePromptStudio/{APP_VERSION}", "X-ModelScope-Task-Type": "image_generation"}
        if key:
            t_hdrs["Authorization"] = f"Bearer {key}"
        deadline = time.time() + 120.0
        while time.time() < deadline:
            t_req = urllib.request.Request(task_url, headers=t_hdrs)
            with opener.open(t_req, timeout=30) as tr:
                td = json.loads(tr.read().decode("utf-8"))
            st = str(td.get("task_status") or td.get("status") or "").upper()
            if st in ("SUCCEED", "SUCCEEDED", "SUCCESS"):
                outs = td.get("output_images") or td.get("images") or []
                if outs:
                    first = outs[0]
                    if isinstance(first, dict):
                        if first.get("b64_json"):
                            img_bytes = base64.b64decode(first["b64_json"])
                        elif first.get("url"):
                            img_bytes = _download_remote_bytes(first["url"])
                    elif isinstance(first, str):
                        img_bytes = _download_remote_bytes(first)
                break
            if st in ("FAILED", "ERROR", "CANCELED", "CANCELLED"):
                raise RuntimeError(f"魔搭异步任务失败 ({st})：{td.get('message') or td.get('error') or ''}")
            time.sleep(1.0)
        if img_bytes is None:
            raise RuntimeError("魔搭异步生图超时（120s）或未返回图片地址")
    else:
        arr = res_data.get("data") or res_data.get("images") or []
        if isinstance(arr, list) and arr:
            first = arr[0]
            if isinstance(first, dict):
                if first.get("b64_json"):
                    img_bytes = base64.b64decode(first["b64_json"])
                elif first.get("url"):
                    img_bytes = _download_remote_bytes(first["url"])
            elif isinstance(first, str):
                img_bytes = _download_remote_bytes(first)
        elif res_data.get("output_images"):
            first = res_data["output_images"][0]
            img_bytes = _download_remote_bytes(first if isinstance(first, str) else first.get("url", ""))

    if not img_bytes:
        raise RuntimeError("云端生图接口未返回有效图片数据")

    fname, _ = _save_cloud_png_with_meta(img_bytes, positive, negative, seed, w, h, prefix="CloudImg")
    q = urllib.parse.urlencode({"filename": fname, "subfolder": "", "type": "output"})
    return {
        "ok": True,
        "image": {"filename": fname, "subfolder": "", "type": "output", "url": f"/api/comfy/image?{q}"},
        "model": model,
        "profile_name": prof.get("name") or pid,
        "seed": seed,
        "width": w,
        "height": h,
        "elapsed": round(time.time() - t0, 2),
    }


def _comfy_uses_mps():
    global _COMFY_DEVICE_TYPE
    if _COMFY_DEVICE_TYPE:
        return "mps" in _COMFY_DEVICE_TYPE.lower()
    try:
        with _urlopen_local(f"{COMFY_URL}/system_stats", timeout=1.2) as r:
            if r.status == 200:
                stats = json.loads(r.read().decode("utf-8"))
                devs = stats.get("devices") or []
                if devs:
                    dev_type = str(devs[0].get("type") or devs[0].get("name") or "").lower()
                    _COMFY_DEVICE_TYPE = dev_type
                    return "mps" in dev_type
    except Exception:
        pass
    return sys.platform == "darwin" and _is_localhost_url(COMFY_URL)


def _resolve_anima_weight_dtype():
    if ANIMA_WEIGHT_DTYPE in ("default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"):
        return ANIMA_WEIGHT_DTYPE
    # Apple Silicon MPS does not reliably support fp8_e4m3fn; use fp8_e4m3fn_fast on CUDA (RTX 40/50 hardware FP8 Tensor Core speedup)
    return "default" if _comfy_uses_mps() else "fp8_e4m3fn_fast"


def call_ollama(model_name, sys_prompt, user_prompt, cpu_only):
    if AI_PROVIDER == "openai_compat":
        return _call_openai_compat_chat(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            model=AI_API_MODEL,
            max_tokens=260,
            temperature=0.25,
            json_mode=False,
            timeout=120,
        )
    if not cpu_only:
        free_comfy_vram()
    _OLLAMA_UNLOAD_CACHE["dirty"] = True
    avail = get_available_models()
    if not avail:
        raise RuntimeError("本地 Ollama (11434) 未启动，请先启动 Ollama、切换为云端 API，或直接点击「0秒直拼装配」")
    chosen = _pick_ollama_model(model_name, avail)

    payload = {
        "model": chosen,
        "system": sys_prompt,
        "prompt": user_prompt,
        "stream": False,
        "keep_alive": "10m",
        "options": {
            "temperature": 0.25,
            "num_predict": 260,
            "num_ctx": 2048,
            "num_gpu": 0 if cpu_only else -1,
        },
    }
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with _urlopen_local(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("response", ""), chosen


_DANBOORU_VOCAB = None
_DANBOORU_VOCAB_LIST = None

BARE_JUNK_TAGS = {
    "hair", "face", "body", "clothes", "clothing", "outfit", "pose", "posture",
    "detail", "details", "lighting", "light", "background", "image", "picture",
    "character", "girl", "woman", "person", "style", "quality", "color", "colors",
    "hand", "leg", "eye", "head", "arm", "skin", "art", "drawing", "illustration",
    "tag", "tags", "scene", "setting", "atmosphere", "effect", "effects",
}

SYNONYM_MAP = {
    "backlight": "backlighting",
    "backlit": "backlighting",
    "moonlight backlit": "moonlight, backlighting",
    "backlight contour light": "backlighting, rim light",
    "contour light": "rim light",
    "rim lighting": "rim light",
    "cold blue moonlight": "moonlight, blue theme",
    "rainy night": "rain, night",
    "shy expression": "shy, blush",
    "gentle expression": "gentle smile",
    "soft lighting": "soft light",
    "warm lighting": "warm lighting",
    "dramatic lighting": "dramatic lighting",
    "cinematic lighting": "cinematic lighting",
}

KNOWN_GOOD_EXTRAS = {
    "scnr", "rim light", "soft light", "warm sunlight", "soft shadows",
    "cinematic lighting", "dramatic lighting", "natural lighting", "warm lighting",
    "high contrast", "muted palette", "cel shading", "flat color", "clean lineart",
    "sharp ink lineart", "hatching", "cross-hatching shadows", "depth of field",
    "foreshortening", "cowboy shot", "upper body", "close-up", "full body",
    "from above", "from below", "from side", "from behind", "hand on chin",
    "hand on thigh", "looking back", "looking at viewer", "gentle smile",
    "light blush", "star-shaped pupils", "pale lavender tint", "blue theme",
    "golden hour", "sunset", "moonlight", "backlighting", "opera balcony",
} | {c.get("trigger_token", "").strip().lower() for c in CHARACTERS_LIST if c.get("trigger_token")}


def load_danbooru_vocab():
    global _DANBOORU_VOCAB, _DANBOORU_VOCAB_LIST
    if _DANBOORU_VOCAB is None:
        vocab = set(KNOWN_GOOD_EXTRAS)
        candidates = [_resolve_repo_path("data/selected_tags.csv", "selected_tags.csv")]
        if wardrobe_extractor is not None and getattr(wardrobe_extractor, "WD14_CSV", ""):
            candidates.append(wardrobe_extractor.WD14_CSV)
        loaded_csv = False
        for csv_path in candidates:
            if csv_path and os.path.isfile(csv_path):
                with open(csv_path, "r", encoding="utf-8") as f:
                    reader = csv.reader(f)
                    next(reader, None)
                    for row in reader:
                        if len(row) >= 3:
                            vocab.add(row[1].replace("_", " ").strip().lower())
                loaded_csv = True
                break
        if not loaded_csv and os.path.isfile(CAMIE_META_PATH):
            try:
                with open(CAMIE_META_PATH, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                tm = meta.get("dataset_info", {}).get("tag_mapping", {})
                for tag_raw in tm.get("idx_to_tag", {}).values():
                    vocab.add(tag_raw.replace("_", " ").strip().lower())
            except Exception:
                pass
        _DANBOORU_VOCAB = vocab
        _DANBOORU_VOCAB_LIST = sorted(vocab)
    return _DANBOORU_VOCAB, _DANBOORU_VOCAB_LIST


def ground_danbooru_tags(tag_list):
    """Validate & calibrate tags against the 10,861 official WD14 Danbooru vocabulary."""
    vocab, vocab_list = load_danbooru_vocab()
    grounded = []
    calibrated = []
    dropped = []
    seen = set()

    def _emit(t_str):
        k = t_str.lower()
        if k not in seen:
            seen.add(k)
            grounded.append(t_str)

    for raw_t in tag_list:
        t = re.sub(r"\(\s*tag\s*:\s*", "(", str(raw_t), flags=re.IGNORECASE).strip(" `\"'.")
        if not _is_clean_tag(t):
            continue
        weight = None
        base = t
        m_w = re.match(r"^\((.+?):([\d.]+)\)$", t)
        if m_w:
            base = m_w.group(1).strip()
            weight = m_w.group(2).strip()
        low = base.lower()

        if low in BARE_JUNK_TAGS:
            dropped.append(base)
            continue

        # 1. Exact synonym expansion
        if low in SYNONYM_MAP:
            repls = [x.strip() for x in SYNONYM_MAP[low].split(",") if x.strip()]
            for r in repls:
                _emit(f"({r}:{weight})" if weight and len(repls) == 1 else r)
            if low != SYNONYM_MAP[low]:
                calibrated.append(f"{base} → {SYNONYM_MAP[low]}")
            continue

        # 2. Exact match in 10,861 official Danbooru vocab
        if low in vocab:
            _emit(f"({base}:{weight})" if weight else base)
            continue

        # 3. Fuzzy match for minor spelling/form differences (e.g. close Danbooru canonical form)
        close = difflib.get_close_matches(low, vocab_list, n=1, cutoff=0.86)
        if close and close[0] not in BARE_JUNK_TAGS:
            _emit(f"({close[0]}:{weight})" if weight else close[0])
            calibrated.append(f"{base} → {close[0]}")
            continue

        # 4. Long non-canonical phrase (>=4 words): extract canonical 2-grams/1-grams inside it
        words = low.split()
        if len(words) >= 4:
            found_subs = []
            i = 0
            while i < len(words):
                if i + 1 < len(words):
                    bg = f"{words[i]} {words[i+1]}"
                    if bg in vocab and bg not in BARE_JUNK_TAGS:
                        found_subs.append(bg)
                        i += 2
                        continue
                if words[i] in vocab and words[i] not in BARE_JUNK_TAGS and len(words[i]) >= 3:
                    found_subs.append(words[i])
                i += 1
            if found_subs:
                for fs in found_subs:
                    _emit(fs)
                calibrated.append(f"{base} → {', '.join(found_subs)}")
                continue

        # 5. Short valid descriptive phrase (<=3 words, not junk): keep as-is
        _emit(f"({base}:{weight})" if weight else base)

    return grounded, calibrated, dropped


def parse_patch_json(raw):
    """Safely parse {"reason":"...", "remove":[...], "add":[...]} without EVER leaking JSON syntax."""
    reason, remove_list, add_list = "", [], []
    m_json = re.search(r"\{[\s\S]*\}", raw)
    if m_json:
        try:
            obj = json.loads(m_json.group(0))
            if isinstance(obj.get("reason"), str):
                reason = obj["reason"].strip()
            if isinstance(obj.get("remove"), list):
                remove_list = [str(x).strip() for x in obj["remove"] if str(x).strip()]
            if isinstance(obj.get("add"), list):
                add_list = [str(x).strip() for x in obj["add"] if str(x).strip()]
            return reason, remove_list, add_list
        except Exception:
            pass
    m_rsn = re.search(r'"reason"\s*:\s*"([^"]+)"', raw)
    if m_rsn:
        reason = m_rsn.group(1).strip()
    m_rem = re.search(r'"remove"\s*:\s*\[([^\]]*)', raw)
    if m_rem:
        remove_list = [s.strip() for s in re.findall(r'"([^"]+)"', m_rem.group(1)) if s.strip()]
    m_add = re.search(r'"add"\s*:\s*\[([^\]]*)', raw)
    if m_add:
        add_list = [s.strip() for s in re.findall(r'"([^"]+)"', m_add.group(1)) if s.strip()]
    return reason, remove_list, add_list


def _is_clean_tag(t):
    if not t:
        return False
    if any(ch in t for ch in ("{", "}", "[", "]", '"')):
        return False
    if re.search(r"[\u4e00-\u9fff]", t):
        return False
    return True


def load_learned_rules():
    txt = load_manual_text()
    hdr = "## 5. 实战反馈沉淀 (User Learned Rules)"
    if hdr in txt:
        return txt.split(hdr, 1)[1].strip()
    return ""


def rewrite_prompt(
    base_tags, zh_inst, wardrobe_tags, mode, model_name, style_preset, cpu_only,
    person_mode="solo", second_char_mode="", second_wardrobe_tags="", second_char_extra="",
    second_char_side="", duo_gender="auto",
):
    pm = _resolve_effective_person_mode(person_mode, mode, second_char_mode, duo_gender=duo_gender)
    multi = (pm != "solo") or is_multi_person_request(base_tags, zh_inst)
    has_wardrobe = bool(wardrobe_tags.strip()) and mode != "scenery"
    has_base = bool(base_tags.strip()) and mode != "scenery"
    learned = load_learned_rules()

    # 0.01s Fast-Path: when reference tags already exist and user only wants a pure character swap / keep pose
    inst_clean = (zh_inst or "").strip()
    _swap_names = "|".join(re.escape(x) for x in (_PACK_GUARDS.get("replace_char_names") or ["主角", "角色"]))
    if has_base and (
        not inst_clean
        or re.match(
            r"^(把)?(人|角色|人物)?(换成|改为|替换为)?(" + _swap_names + r")[，,、\s]*((动作|姿势|构图|背景|其余|其他|衣服)?(不动|不变|保持不变|照旧|保留)[，,、\s]*)*[。！!]?$",
            inst_clean,
        )
    ):
        final_str, _ = clean_and_assemble(
            base_tags, mode, style_preset, wardrobe_tags=wardrobe_tags,
            is_multi=multi, person_mode=pm, second_char_mode=second_char_mode,
            second_wardrobe_tags=second_wardrobe_tags, second_char_extra=second_char_extra,
            second_char_side=second_char_side,
        )
        return final_str, "0秒极速直拼(免调大模型)", multi

    if AI_PROVIDER == "openai_compat":
        chosen = f"API:{AI_API_MODEL}"
        def _call_fast(sys_p, usr_p, max_tok=280, json_mode=False):
            txt, _ = _call_openai_compat_chat(
                [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}],
                model=AI_API_MODEL,
                max_tokens=max_tok,
                temperature=0.2,
                json_mode=json_mode,
                timeout=120,
            )
            return txt
    else:
        avail = get_available_models()
        if not avail:
            raise RuntimeError("本地 Ollama (11434) 未启动，请先启动 Ollama、切换为云端 API，或直接点击「0秒直拼装配」")
        chosen = _pick_ollama_model(model_name, avail)

        def _call_fast(sys_p, usr_p, max_tok=280, json_mode=False):
            if not cpu_only:
                free_comfy_vram()
            _OLLAMA_UNLOAD_CACHE["dirty"] = True
            payload = {
                "model": chosen,
                "system": sys_p,
                "prompt": usr_p,
                "stream": False,
                "keep_alive": "10m",
                "options": {
                    "temperature": 0.2,
                    "num_predict": max_tok,
                    "num_ctx": 2048,
                    "num_gpu": 0 if cpu_only else -1,
                },
            }
            if json_mode:
                payload["format"] = "json"
            req = urllib.request.Request(
                f"{OLLAMA_URL}/api/generate",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with _urlopen_local(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8")).get("response", "").strip()

    # FAST PATH 1: Has reference base_tags -> Patch Mode (no echoing 50+ WD14 tags!)
    if has_base:
        old_tags = [t.strip() for t in base_tags.replace("\n", ",").split(",") if t.strip()]
        sys_p = (
            "You are an expert NoobAI-XL Danbooru prompt engineer.\n"
            "Given REFERENCE TAGS and user's Chinese INSTRUCTION, output ONLY a compact JSON object on ONE line:\n"
            '{"remove": ["reference tag(s) that conflict with the instruction or outfit"], "add": ["new canonical English Danbooru tag(s) from the instruction"]}\n'
            "STRICT RULES:\n"
            "- Output ONLY valid JSON on ONE line. NO markdown, NO Chinese, NO explanations.\n"
            "- NEVER add `tag:` prefix or generic placeholders.\n"
        )
        if is_custom_char_mode(mode):
            sys_p += "- NEVER add hair color, hair length, or eye color tags.\n"
        if has_wardrobe:
            sys_p += "- OUTFIT IS LOCKED EXTERNALLY: remove any conflicting clothing/dress/swimsuit tags from REFERENCE TAGS, and do NOT add new clothing tags in 'add'.\n"
        if multi:
            sys_p += "- Multi-character scene: add accurate count tags (`2girls`, `1girl, 1boy`, `2boys`) and remove `solo`.\n"
        if learned:
            sys_p += f"- User learned rules:\n{learned}\n"

        usr_p = f"REFERENCE TAGS:\n{', '.join(old_tags)}\n\nCHINESE INSTRUCTION:\n{zh_inst.strip() or 'Keep the good pose/framing tags and remove any unwanted noise.'}"
        raw = _call_fast(sys_p, usr_p, max_tok=280, json_mode=True)

        _, remove_list, add_list = parse_patch_json(raw)
        rem_set = {r.lower() for r in remove_list}
        kept = [t for t in old_tags if t.lower() not in rem_set]
        grounded_adds, _, _ = ground_danbooru_tags(add_list)
        merged = ", ".join(grounded_adds + kept)
        final_str, _ = clean_and_assemble(
            merged, mode, style_preset, wardrobe_tags=wardrobe_tags,
            is_multi=multi, person_mode=pm, second_char_mode=second_char_mode,
            second_wardrobe_tags=second_wardrobe_tags, second_char_extra=second_char_extra,
            second_char_side=second_char_side,
        )
        return final_str, chosen, multi

    # FAST PATH 2: Pure Chinese -> compact direct translation (never echo locked wardrobe!)
    sys_p = (
        "You are an expert NoobAI-XL Danbooru prompt engineer.\n"
        "Translate the user's Chinese scene/pose/expression request into concise canonical English Danbooru tags on ONE single line.\n"
        "Order: framing/angle -> pose/action -> expression -> background -> lighting.\n"
        "STRICT RULES: Output ONLY comma-separated English Danbooru tags. NO Chinese, NO explanations, NO `tag:` prefix.\n"
    )
    if mode == "scenery":
        sys_p += "- Output ONLY scenery, architecture, weather, lighting, and camera depth tags. NO character tags.\n"
    elif is_custom_char_mode(mode):
        sys_p += "- NEVER output hair color, hair length, or eye color tags.\n"
    if has_wardrobe:
        sys_p += "- OUTFIT IS LOCKED EXTERNALLY: Do NOT output any clothing, dress, swimsuit, shoes, or accessory tags. Focus ONLY on framing, pose, expression, background, and lighting.\n"
    if multi:
        sys_p += "- Multi-character scene: include accurate count tags (`2girls`, `1girl, 1boy`, `2boys`) and NEVER output `solo`.\n"
    if learned:
        sys_p += f"- User learned rules:\n{learned}\n"

    usr_p = f"Chinese instruction:\n{zh_inst.strip() or 'upper body, looking at viewer, gentle smile, soft daylight'}"
    raw = _call_fast(sys_p, usr_p, max_tok=130)
    final_str, _ = clean_and_assemble(
        raw, mode, style_preset, wardrobe_tags=wardrobe_tags,
        is_multi=multi, person_mode=pm, second_char_mode=second_char_mode,
        second_wardrobe_tags=second_wardrobe_tags, second_char_extra=second_char_extra,
        second_char_side=second_char_side,
    )
    return final_str, chosen, multi


def refine_prompt(
    current_prompt, feedback, prev_feedbacks, mode, model_name, style_preset, cpu_only,
    protected_tags=None, wardrobe_tags="", person_mode="solo", second_char_mode="",
    second_wardrobe_tags="", second_char_extra="", second_char_side="", duo_gender="auto",
):
    pm = _resolve_effective_person_mode(person_mode, mode, second_char_mode, duo_gender=duo_gender)
    multi = (pm != "solo") or is_multi_person_request(current_prompt, feedback, " ".join(prev_feedbacks or []))
    old_body = strip_fixed_parts(current_prompt, style_preset, strip_counts=(pm != "solo"))
    old_tags = [t.strip() for t in old_body.split(",") if t.strip()]
    protected_list = [str(x).strip() for x in (protected_tags or []) if str(x).strip()]
    wants_wardrobe_swap = bool(wardrobe_tags.strip()) and bool(
        re.search(r"(服设|服装|衣服|换装|套装|穿搭|衣橱|当前选择|选的|礼服|泳装|女仆|常服)", feedback or "")
    )

    # Structured CoT Patch Mode: output "reason" FIRST, then conservative "remove" and grounded "add"
    sys_prompt = (
        "You are an expert NoobAI-XL Danbooru prompt surgeon.\n"
        "Given CURRENT TAGS and user's Chinese FEEDBACK, output ONLY a compact JSON object with THREE fields in this exact order:\n"
        '{"reason": "一句简短中文推理：说明用户真正想改什么，哪些词需要删，要加哪些具体英文标签", '
        '"remove": ["exact tag(s) from CURRENT TAGS that DIRECTLY contradict NEW FEEDBACK"], '
        '"add": ["1 to 4 concrete canonical English Danbooru tag(s) to add; ONLY leave [] if the user ONLY asked to delete something"]}\n'
        "STRICT RULES:\n"
        "- Think briefly in 'reason' (in Chinese, 1 sentence) BEFORE filling 'remove' and 'add'.\n"
        "- CRITICAL: Whenever NEW FEEDBACK asks to change, replace, enhance, or make something 'more X' (e.g. more smug/arrogant/playful/dramatic, change pose/angle/lighting), 'add' MUST contain 1-4 concrete new English Danbooru tags (NEVER leave 'add' as [] when replacing or enhancing!).\n"
        "- Only leave 'add' empty `[]` if the user PURELY asks to delete/remove an unwanted element with no replacement.\n"
        "- NEVER add bare generic nouns like `hair`, `face`, `body`, `pose`, `detail`, `lighting`, `clothes`.\n"
        "- BE CONSERVATIVE WITH 'remove': ONLY remove tags that DIRECTLY conflict with NEW FEEDBACK. NEVER remove unrelated tags or PROTECTED TAGS unless explicitly asked.\n"
        "- NEVER remove pose, body action, camera angle, expression, or background tags (like `legs up`, `lying`, `sitting`, `from above`, `looking back`, `thighs`) when the user ONLY asks to change clothes!\n"
        "- NEVER remove the character's main dress, corset, skirt, brooch, sleeves, or outfit tags when the user only asks to add legwear/stockings/gloves/accessories or adjust pose/action/expression!\n"
        "- Use ONLY canonical Danbooru tags in 'add' (e.g. `cowboy shot`, `backlighting`, `rim light`, `(hand on chin:1.15)`). NEVER write `tag:` prefix.\n"
    )
    if wants_wardrobe_swap:
        sys_prompt += (
            "- WARDROBE SWAP ACTIVE: The system will automatically inject the user's SELECTED WARDROBE TAGS after your edit. "
            "So ONLY put old conflicting clothing/legwear/outfit tags into 'remove', keep all pose/camera/background tags untouched, and DO NOT repeat wardrobe tags in 'add' (leave 'add' empty `[]` unless user also asked for non-clothing edits).\n"
        )
    if is_custom_char_mode(mode):
        sys_prompt += "- NEVER add hair color, hair length, or eye color tags.\n"
    elif mode == "scenery":
        sys_prompt += "- Output ONLY scenery/lighting/camera tags, NO character tags.\n"
    if multi:
        sys_prompt += "- Multi-character scene: add accurate count tags (`2girls`, `1girl, 1boy`, `2boys`) and remove `solo`.\n"

    prompt_parts = [f"CURRENT TAGS:\n{old_body}"]
    if wants_wardrobe_swap:
        prompt_parts.append(f"SELECTED WARDROBE TAGS (system will auto-inject these):\n{wardrobe_tags.strip()}")
    if protected_list:
        prompt_parts.append(f"PROTECTED TAGS (from previous user rounds — KEEP unless explicitly contradicted):\n{', '.join(protected_list)}")
    if prev_feedbacks:
        hist = "\n".join(f"- Round {i+1}: {fb}" for i, fb in enumerate(prev_feedbacks[-3:]))
        prompt_parts.append(f"PREVIOUS ROUNDS (already applied — DO NOT undo these):\n{hist}")
    prompt_parts.append(f"NEW FEEDBACK TO APPLY NOW:\n{feedback.strip()}")

    # Use smaller num_predict since JSON patch is tiny (20-50 tokens)
    if AI_PROVIDER == "openai_compat":
        raw, chosen = _call_openai_compat_chat(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "\n\n".join(prompt_parts)},
            ],
            model=AI_API_MODEL,
            max_tokens=280,
            temperature=0.2,
            json_mode=True,
            timeout=120,
        )
    else:
        if not cpu_only:
            free_comfy_vram()
        _OLLAMA_UNLOAD_CACHE["dirty"] = True
        avail = get_available_models()
        if not avail:
            raise RuntimeError("本地 Ollama (11434) 未启动，请先启动 Ollama、切换为云端 API，或直接点击「0秒直拼装配」")
        chosen = _pick_ollama_model(model_name, avail)
        payload = {
            "model": chosen,
            "system": sys_prompt,
            "prompt": "\n\n".join(prompt_parts),
            "format": "json",
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "temperature": 0.2,
                "num_predict": 280,
                "num_ctx": 2048,
                "num_gpu": 0 if cpu_only else -1,
            },
        }
        req = urllib.request.Request(
            f"{OLLAMA_URL}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with _urlopen_local(req, timeout=180) as resp:
            raw = json.loads(resp.read().decode("utf-8")).get("response", "").strip()

    def _norm_key(s):
        s = s.strip().lower()
        m = re.match(r"^\((.+?):[\d.]+\)$", s)
        return m.group(1).strip() if m else s

    reason, remove_list, add_list = parse_patch_json(raw)

    # Hard guard: unless user explicitly asked to swap/remove the main outfit, NEVER let LLM wipe out the main dress/outfit!
    explicit_outfit_edit = wants_wardrobe_swap or bool(
        re.search(r"(换衣|换装|换套|换服|替换服|去掉衣|删掉衣|脱掉|脱衣|全裸|换裙|换礼服|换制服)", feedback or "")
    )
    main_outfit_guard_re = re.compile(
        r"\b(dress|gown|corset|bodice|shirt|blouse|skirt|miniskirt|uniform|serafuku|blazer|jacket|coat|"
        r"kimono|yukata|qipao|china dress|swimsuit|sukumizu|maid|apron|brooch|medallion|cravat|sleeves|boots)\b",
        re.IGNORECASE,
    )
    if not explicit_outfit_edit:
        remove_list = [r for r in remove_list if not main_outfit_guard_re.search(r)]

    rem_keys = {_norm_key(r) for r in remove_list} | {r.lower() for r in remove_list}
    kept_tags = []
    for t in old_tags:
        if t.lower() not in rem_keys and _norm_key(t) not in rem_keys:
            kept_tags.append(t)

    # Hard vocabulary grounding against 10,861 official Danbooru tags
    grounded_adds, calibrated, dropped_junk = ground_danbooru_tags(add_list)

    # Safety net: if model forgot to fill "add" on a non-delete-only request (e.g. "表情更傲慢戏谑"),
    # run a tiny 60-token fallback call to extract concrete Danbooru tags so edits NEVER silently drop!
    fb_str = (feedback or "").strip()
    is_pure_delete = bool(re.match(r"^(只|仅)?(删掉?|去掉|移除|不要|去除|取消)", fb_str)) and not bool(
        re.search(r"(换成|改为|改成|替换成|添加|加上|增加|更|变成)", fb_str)
    )
    reason_wants_add = bool(re.search(r"(添加|加入|增加|换成|改为|替换|更|加一个)", reason or ""))
    if not grounded_adds and not wants_wardrobe_swap and (reason_wants_add or not is_pure_delete):
        fb_payload = {
            "model": chosen,
            "system": (
                "Translate the user's Chinese modification request into 2 to 4 concrete canonical English Danbooru tags "
                "(e.g. smug, smirk, half-closed eyes, teasing, looking down). Output ONLY comma-separated English tags on ONE line. NO Chinese, NO JSON, NO explanation."
            ),
            "prompt": f"Chinese request: {fb_str}\nExisting tags to avoid repeating: {', '.join(kept_tags[:25])}",
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0.25, "num_predict": 60, "num_ctx": 1024, "num_gpu": 0 if cpu_only else -1},
        }
        try:
            if AI_PROVIDER == "openai_compat":
                fb_raw, _ = _call_openai_compat_chat(
                    [
                        {"role": "system", "content": fb_payload["system"]},
                        {"role": "user", "content": fb_payload["prompt"]},
                    ],
                    model=AI_API_MODEL,
                    max_tokens=60,
                    temperature=0.25,
                    json_mode=False,
                    timeout=30,
                )
            else:
                fb_req = urllib.request.Request(
                    f"{OLLAMA_URL}/api/generate",
                    data=json.dumps(fb_payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with _urlopen_local(fb_req, timeout=30) as fb_resp:
                    fb_raw = json.loads(fb_resp.read().decode("utf-8")).get("response", "").strip()
            fb_raw = fb_raw.split("\n")[0].strip(" `\"'.")
            fb_cands = [x.strip() for x in fb_raw.split(",") if x.strip()]
            g2, c2, d2 = ground_danbooru_tags(fb_cands)
            if g2:
                grounded_adds = g2
                calibrated.extend(c2)
                dropped_junk.extend(d2)
        except Exception:
            pass

    merged_body = ", ".join(kept_tags + grounded_adds)
    # Re-evaluate multi-person state AFTER applying removals/additions so switching multi->solo unlocks immediately!
    if SOLO_OVERRIDE_RE.search(feedback or ""):
        multi = False
    else:
        multi = bool(MULTI_PERSON_RE.search(merged_body)) or bool(MULTI_PERSON_RE.search(feedback or ""))
    inject_w = wardrobe_tags if wants_wardrobe_swap else ""
    inject_sec_w = second_wardrobe_tags if wants_wardrobe_swap else ""
    final_str, new_tags = clean_and_assemble(
        merged_body, mode, style_preset, wardrobe_tags=inject_w,
        is_multi=multi, person_mode=pm, second_char_mode=second_char_mode,
        second_wardrobe_tags=inject_sec_w, second_char_extra=second_char_extra if wants_wardrobe_swap else "",
        second_char_side=second_char_side if wants_wardrobe_swap else "",
    )

    old_set = {t.lower() for t in old_tags}
    new_set = {t.lower() for t in new_tags}
    added = [t for t in new_tags if t.lower() not in old_set]
    removed = [t for t in old_tags if t.lower() not in new_set]
    return final_str, chosen, added, removed, multi, reason, calibrated, dropped_junk


def append_manual_rule(rule_text):
    rule_text = rule_text.strip()
    if not rule_text:
        return False
    with open(MANUAL_PATH, "r", encoding="utf-8") as f:
        content = f.read()
    section_hdr = "## 5. 实战反馈沉淀 (User Learned Rules)"
    if section_hdr not in content:
        content = content.rstrip() + f"\n\n{section_hdr}\n"
    content = content.rstrip() + f"\n- {rule_text}\n"
    with open(MANUAL_PATH, "w", encoding="utf-8") as f:
        f.write(content)
    return True


WD14_APPEARANCE_STRIP = re.compile(
    r"\b(black|brown|blonde|yellow|red|pink|purple|green|blue|orange|grey|gray|white|aqua|cyan|multicolored|two-tone|gradient)\s+(hair|eyes)\b"
    r"|\b(short hair|medium hair|long hair|very long hair|twintails|ponytail|braid|bob cut|hime cut|drill hair|bun|hair bun|double bun|ahoge)\b"
    r"|\b(dark skin|tanned|tanlines|tan|elf ears|pointy ears|animal ears|cat ears|fox ears|rabbit ears|horns|wings|tail|halo)\b"
    r"|\b(signature|watermark|username|artist name|dated|english text|japanese text|chinese text|web address|patreon username|twitter username|virtual youtuber|original)\b",
    re.IGNORECASE,
)


def run_wd14_from_b64(image_b64, threshold=0.40, strip_appearance=True):
    _require_imaging(need_numpy=True)
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    img_bytes = base64.b64decode(image_b64)
    sess, tags = wardrobe_extractor._load_wd14()
    img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    bg.paste(img, (0, 0), img)
    rgb = bg.convert("RGB")
    w, h = rgb.size
    side = max(w, h)
    sq = Image.new("RGB", (side, side), (255, 255, 255))
    sq.paste(rgb, ((side - w) // 2, (side - h) // 2))
    sq = sq.resize((448, 448), Image.BICUBIC)
    arr = np.expand_dims(np.array(sq, dtype=np.float32)[:, :, ::-1], axis=0)
    probs = sess.run(None, {sess.get_inputs()[0].name: arr})[0][0]

    raw_list = []
    for (tag_name, cat_id), prob in zip(tags, probs):
        if cat_id == 0 and prob >= threshold:
            raw_list.append((tag_name, float(prob)))
    raw_list.sort(key=lambda x: x[1], reverse=True)
    raw_tags = [t for t, _ in raw_list]

    if strip_appearance:
        cleaned = [t for t in raw_tags if not WD14_APPEARANCE_STRIP.search(t) and t.lower() not in ("1girl", "solo")]
    else:
        cleaned = raw_tags
    return ", ".join(cleaned), ", ".join(raw_tags), len(cleaned)


# Style -> optimal LoRA strengths (ep08, smooth_lighting, scenery)
STYLE_LORA_MAP = {
    "twitter_cel_crisp": (0.76, 0.0, 0.0),
    "hatching_sharp_manga": (0.76, 0.0, 0.0),
    "pop_vibrant_cover": (0.74, 0.0, 0.0),
    "wuwa_luminous": (0.74, 0.45, 0.0),
    "cinematic_dusk": (0.68, 0.50, 0.45),
    "gothic_oil_painterly": (0.66, 0.50, 0.35),
    "watercolor_lightnovel": (0.72, 0.35, 0.0),
    "dreamy_lightnovel_sunbeam": (0.72, 0.45, 0.35),
    "retro_90s_film": (0.72, 0.35, 0.40),
    "none": (0.75, 0.0, 0.0),
}

DEFAULT_NEG_PROMPT = (
    "lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, "
    "cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, "
    "username, blurry, artist name, monochrome yellow tint, sepia, muddy colors, "
    "extra hair ornaments, crown, tiara, butterfly hair ornament, veil"
)


def _get_style_lora_weights(style_id):
    for s in load_styles().get("styles", []):
        if s.get("id") == style_id:
            lw = s.get("lora_weights")
            if isinstance(lw, (list, tuple)) and len(lw) >= 3:
                return float(lw[0]), float(lw[1]), float(lw[2])
            break
    return STYLE_LORA_MAP.get(style_id, (0.74, 0.40, 0.0))


_ENTANGLED_DUO_BASE = [
    "faceless", "head out of frame", "torso out of frame", "pov", "male pov",
    "solo focus", "headless", "disembodied", "from behind",
    "sitting on lap", "on lap", "squatting on lap", "bodies overlapping", "back-to-chest",
    "hug from behind", "grabbing from behind", "spooning", "wall slam", "kabedon",
    "pinned", "against wall", "princess carry", "carrying", "bridal carry",
    "grabbing waist", "grabbing hips", "intimate embrace", "embracing", "cuddling", "kissing",
    "lap pillow", "chin grab", "intertwined fingers", "arms around neck", "arms around waist",
]
_ENTANGLED_DUO_RE = re.compile(
    r"\b(" + "|".join(re.escape(x) for x in (_ENTANGLED_DUO_BASE + list(_PACK_GUARDS.get("entangled_keywords", []))) if x) + r")\b",
    re.IGNORECASE,
)
# For duo_ff (2girls), ONLY truly stacked/overlapping front-back poses disable L/R regional isolation;
# never let Camie tagger artifacts like "feet out of frame" / "solo focus" / "cowboy shot" silently kill L/R isolation!
_NO_LR_SPLIT_DUO_FF_BASE = [
    "sitting on lap", "on lap", "squatting on lap", "bodies overlapping", "back-to-chest",
    "hug from behind", "spooning", "princess carry", "bridal carry", "lap pillow",
]
_NO_LR_SPLIT_DUO_FF_RE = re.compile(
    r"\b(" + "|".join(re.escape(x) for x in (_NO_LR_SPLIT_DUO_FF_BASE + list(_PACK_GUARDS.get("entangled_keywords", []))) if x) + r")\b",
    re.IGNORECASE,
)

_NEG_CONFLICT_PROTECTED_LOW = {
    "lowres", "worst quality", "low quality", "normal quality", "bad anatomy", "bad hands",
    "bad feet", "extra fingers", "missing fingers", "extra digit", "fewer digits", "cropped",
    "jpeg artifacts", "signature", "watermark", "username", "blurry", "artist name", "text",
    "error", "ugly", "3d", "photorealistic", "realistic", "monochrome", "greyscale", "sepia",
    "muddy colors", "monochrome yellow tint", "solo", "single person", "1girl solo", "1boy", "male focus",
}


def _scrub_neg_conflicts(neg_prompt, pos_prompt):
    """Remove clothing/accessory/appearance tokens from negative prompt if explicitly requested in positive prompt."""
    pos_low = str(pos_prompt or "").lower()
    if not neg_prompt or not pos_low:
        return str(neg_prompt or "").strip()
    kept = []
    for raw_t in str(neg_prompt).split(","):
        t = raw_t.strip()
        if not t:
            continue
        bare = _bare_danbooru_tok(t).lower()
        if not bare or bare in _NEG_CONFLICT_PROTECTED_LOW:
            kept.append(t)
            continue
        # Match whole word/stem (e.g. neg "collar" conflicts with pos "collared button-up shirt"; neg "shirt" with "tucked-in shirt")
        pat = re.escape(bare)
        if bare in ("collar", "shirt", "skirt", "dress", "jacket", "blazer", "coat", "glasses", "eyewear", "necktie", "bow tie", "hair bow", "ribbon", "veil", "crown", "tiara", "hat"):
            conflict = bool(re.search(r"\b" + pat + r"(?:ed|s|es)?\b", pos_low))
        else:
            conflict = bool(re.search(r"\b" + pat + r"\b", pos_low))
        if conflict:
            continue
        kept.append(t)
    return ", ".join(kept)
# Appearance / clothing tokens that must NEVER leak into global shared_toks during duo L/R isolation
_DUO_PERSONAL_TRAIT_RE = re.compile(
    r"\b("
    r"(?:white|silver|grey|gray|black|blonde|golden|brown|red|pink|blue|purple|violet|green|orange|aqua|teal|multicolored|two-tone|gradient|streaked)\s+(?:hair|eyes|braid|twintails|ponytail)|"
    r"long hair|short hair|medium hair|very long hair|twin braids|twintails|ponytail|high ponytail|side ponytail|bob cut|hime cut|ahoge|hair over one eye|bangs|drill hair|hair bun|double bun|braid|"
    r"heterochromia|gradient eyes|empty eyes|heart-shaped pupils|slit pupils|glowing eyes|glasses|eyewear|bespectacled|"
    r"dress|gown|uniform|school uniform|serafuku|sailor|blazer|vest|cardigan|sweater|hoodie|jacket|coat|kimono|yukata|cheongsam|china dress|qipao|maid|bikini|swimsuit|sukumizu|leotard|bodysuit|"
    r"shirt|blouse|camisole|tank top|crop top|skirt|pleated skirt|miniskirt|shorts|pants|jeans|trousers|"
    r"lingerie|bra|panties|underwear|corset|bustier|nightgown|pajamas|apron|cape|cloak|robe|armor|suit|"
    r"pantyhose|stockings|thighhighs|kneehighs|socks|garter|leggings|gloves|fingerless gloves|choker|collar|necktie|bowtie|ribbon|hair ribbon|hairpin|hair ornament|headband|hat|beret|cap|veil|crown|tiara|earrings|necklace|bracelet|anklet|"
    r"shoes|boots|high heels|loafers|mary janes|sandals|barefoot|no shoes"
    r")\b",
    re.IGNORECASE,
)
_CROSS_NEG_SKIP_LOW = {
    "1girl", "2girls", "1boy", "solo", "girl", "boy", "female", "male",
    "alternate costume", "unblemished skin", "masterpiece", "best quality",
    "newest", "absurdres", "highres", "looking at viewer", "smile", "blush",
    "girl on left", "girl on right", "boy on left", "boy on right",
    "two girls together", "standing", "sitting", "full body", "upper body",
    "cowboy shot", "medium shot", "close-up",
}

_PERSONAL_MARK_BASE = [
    "tattoo", "body markings", "facial mark", "chest tattoo", "stomach tattoo",
    "arm tattoo", "shoulder tattoo", "thigh tattoo", "back tattoo", "neck tattoo",
    "flower tattoo", "butterfly tattoo", "cheek tattoo", "lower stomach tattoo",
    "hip tattoo", "lower back tattoo", "ankle jewelry", "anklet",
    "glowing tattoo", "glowing through clothes", "light shining through clothes",
    "tattoo visible through clothes", "tattoo visible through pantyhose",
    "navel piercing", "lip piercing", "ear piercing", "piercing",
    "demon horns", "dragon horns", "horns", "demon wings", "angel wings",
    "black wings", "feathered wings", "wings", "cat ears", "fox ears",
    "wolf ears", "rabbit ears", "bunny ears", "animal ears", "pointy ears",
    "elf ears", "demon tail", "fox tail", "cat tail", "wolf tail",
    "dragon tail", "tail", "halo",
]
_PERSONAL_MARK_RE = re.compile(
    r"\b(" + "|".join(re.escape(x) for x in (_PERSONAL_MARK_BASE + list(_PACK_GUARDS.get("personal_mark_keywords", []))) if x) + r")\b",
    re.IGNORECASE,
)


def _apply_duo_feature_anti_bleed(
    pos_prompt, neg_prompt, person_mode="solo",
    wardrobe_tags="", second_wardrobe_tags="", second_char_extra="",
    char_mode="", second_char_mode="", duo_gender="auto",
):
    """Prevent primary character's tattoos/piercings/species/pack-extended traits from bleeding onto secondary partner."""
    pm = _resolve_effective_person_mode(person_mode, char_mode, second_char_mode, duo_gender=duo_gender)
    if pm not in ("solo", "duo_fm", "duo_ff", "duo_mm"):
        return neg_prompt, []
    prim_blob = str(wardrobe_tags or "").strip()
    sec_blob = f"{second_wardrobe_tags or ''}, {second_char_extra or ''}".lower()
    pos_low = str(pos_prompt or "").lower()
    inspect_blob = (prim_blob or pos_low).lower()

    guards = []
    labels = []

    # Pack-driven solo/duo_ff specialized trait guards (only active when installed pack provides rules)
    _fd_kw = _PACK_GUARDS.get("futa_detect_keywords") or []
    if _fd_kw:
        _fd_re = re.compile(r"\b(" + "|".join(re.escape(x) for x in _fd_kw) + r")\b", re.IGNORECASE)
        has_prim_fd = bool(_fd_re.search(prim_blob.lower()))
        has_sec_fd = bool(_fd_re.search(sec_blob))
        has_any_fd = has_prim_fd or has_sec_fd or bool(_fd_re.search(pos_low))
        _fneg = _PACK_GUARDS.get("futa_neg_guards") or {}
        if has_any_fd and pm == "solo" and _fneg.get("solo"):
            guards.extend(_fneg["solo"])
            labels.append("单人主体护栏")
        elif has_any_fd and pm == "duo_ff":
            _dual_kw = _PACK_GUARDS.get("futa_dual_keywords") or []
            _dual_re = re.compile(r"\b(" + "|".join(re.escape(x) for x in _dual_kw) + r")\b", re.IGNORECASE) if _dual_kw else None
            wants_dual = bool(_dual_re and _dual_re.search(f"{prim_blob}, {sec_blob}, {pos_low}".lower())) or (has_prim_fd and has_sec_fd)
            if wants_dual and _fneg.get("duo_dual"):
                guards.extend(_fneg["duo_dual"])
                labels.append("双人护栏")
            elif (not wants_dual) and _fneg.get("duo_single"):
                guards.extend(_fneg["duo_single"])
                labels.append("单侧特性避让")

    if pm == "duo_fm":
        # Dynamically target secondary character's actual gender so male-primary + female-secondary never suppresses primary's traits!
        sec_is_female = (_get_char_gender(char_mode) == "male") and (_get_char_gender(second_char_mode) != "male")
        sg_adj, sg_noun = ("female", "girl") if sec_is_female else ("male", "boy")

        has_prim_tattoo = bool(re.search(r"\b(tattoo|body markings|facial mark)\b", inspect_blob))
        has_sec_tattoo = bool(re.search(r"\b(tattoo|body markings|facial mark)\b", sec_blob))
        if has_prim_tattoo and not has_sec_tattoo:
            guards.extend([f"{sg_adj} tattoo", f"tattooed {sg_adj}", f"{sg_noun} tattoo", f"tattoo on {sg_noun}"])
            labels.append("纹身/印记")

        has_prim_piercing = bool(re.search(r"\b(piercing|piercings)\b", inspect_blob))
        has_sec_piercing = bool(re.search(r"\b(piercing|piercings)\b", sec_blob))
        if has_prim_piercing and not has_sec_piercing:
            guards.extend([f"{sg_adj} piercing", f"pierced {sg_adj}"])
            labels.append("穿环")

        has_prim_horns = bool(re.search(r"\b(horns|demon horns|dragon horns)\b", inspect_blob))
        has_sec_horns = bool(re.search(r"\b(horns|demon|dragon)\b", sec_blob))
        if has_prim_horns and not has_sec_horns:
            guards.extend([f"{sg_adj} horns", f"{sg_noun} with horns", f"demon {sg_noun}"])
            labels.append("角")

        has_prim_wings = bool(re.search(r"\b(wings|demon wings|angel wings)\b", inspect_blob))
        has_sec_wings = bool(re.search(r"\b(wings|angel|demon)\b", sec_blob))
        if has_prim_wings and not has_sec_wings:
            guards.extend([f"{sg_adj} wings", f"winged {sg_noun}"])
            labels.append("翼")

        has_prim_ears = bool(re.search(r"\b(cat ears|fox ears|wolf ears|rabbit ears|bunny ears|animal ears|kemonomimi)\b", inspect_blob))
        has_sec_ears = bool(re.search(r"\b(animal ears|cat ears|fox ears|wolf ears|rabbit ears|bunny ears|kemonomimi)\b", sec_blob))
        if has_prim_ears and not has_sec_ears:
            guards.extend([f"{sg_adj} animal ears", f"kemonomimi {sg_noun}", f"{sg_adj} tail"])
            labels.append("兽耳")

        has_prim_elf = bool(re.search(r"\b(pointy ears|elf ears)\b", inspect_blob))
        has_sec_elf = bool(re.search(r"\b(pointy ears|elf ears|elf)\b", sec_blob))
        if has_prim_elf and not has_sec_elf:
            guards.extend([f"{sg_adj} pointy ears", f"elf {sg_noun}"])
            labels.append("尖耳")

        if not sec_is_female:
            for rule in (_PACK_GUARDS.get("duo_fm_extra_bleed_rules") or []):
                p_kw = rule.get("prim_any") or []
                s_kw = rule.get("sec_any") or []
                if not p_kw:
                    continue
                p_re = re.compile(r"\b(" + "|".join(re.escape(x) for x in p_kw) + r")\b", re.IGNORECASE)
                s_re = re.compile(r"\b(" + "|".join(re.escape(x) for x in s_kw) + r")\b", re.IGNORECASE) if s_kw else None
                if p_re.search(inspect_blob) and not (s_re and s_re.search(sec_blob)):
                    guards.extend(rule.get("add_neg") or [])
                    lbl = rule.get("label") or ""
                    if lbl and lbl not in labels:
                        labels.append(lbl)

    if not guards:
        return neg_prompt, []
    existing = {t.strip().lower() for t in str(neg_prompt or "").split(",") if t.strip()}
    add_toks = [g for g in guards if g.lower() not in existing]
    if not add_toks:
        return neg_prompt, labels
    new_neg = (str(neg_prompt or "").strip().rstrip(", ") + ", " + ", ".join(add_toks)).lstrip(", ")
    return new_neg, labels


def _bare_danbooru_tok(tok):
    return re.sub(r"^\(\s*|\s*(?::[\d.]+)?\s*\)$", "", str(tok or "").strip()).strip()


def _build_cross_side_neg(base_neg, other_unit, my_unit, other_trigger="", my_trigger=""):
    """Build per-region negative prompt that repels the OTHER character's hair/eyes/outfit/trigger."""
    my_low = {_bare_danbooru_tok(t).lower() for t in (my_unit or []) if _bare_danbooru_tok(t)}
    if my_trigger:
        my_low.add(str(my_trigger).strip().lower())
    existing = {_bare_danbooru_tok(t).lower() for t in str(base_neg or "").split(",") if t.strip()}
    add_toks = []
    seen = set()

    def _try_add(raw):
        bare = _bare_danbooru_tok(raw)
        if not bare:
            return
        low = bare.lower()
        if low in _CROSS_NEG_SKIP_LOW or low in my_low or low in existing or low in seen:
            return
        if len(low) < 3:
            return
        seen.add(low)
        add_toks.append(bare)

    if other_trigger and str(other_trigger).strip().lower() not in my_low:
        _try_add(other_trigger)
    for t in (other_unit or []):
        bare = _bare_danbooru_tok(t)
        if not bare:
            continue
        _try_add(bare)
        if len(add_toks) >= 22:
            break
    if not add_toks:
        return str(base_neg or "").strip()
    return (str(base_neg or "").strip().rstrip(", ") + ", " + ", ".join(add_toks)).lstrip(", ")


def _split_percent(value):
    try:
        return max(10, min(90, round(float(value)))) if not isinstance(value, bool) else 50
    except (TypeError, ValueError, OverflowError):
        return 50


def _preset_trigger(cfg):
    if cfg.get("is_preset_lib") and cfg.get("anima_lora_name"):
        return str(cfg.get("trigger_token") or "").strip()
    return ""


def _build_dual_regional_prompts(
    pos_prompt, neg_prompt, char_mode, second_char_mode="", person_mode="solo",
    wardrobe_tags="", second_wardrobe_tags="", second_char_extra="", second_char_side="",
    regional_split=True, duo_gender="auto", regional_axis="lr", regional_pct=50, anima=False,
):
    """Build isolated 3-layer (Global Base + Left + Right) regional prompts & cross-side anti-bleed negatives."""
    if not regional_split:
        return None
    pm = _resolve_effective_person_mode(person_mode, char_mode, second_char_mode, duo_gender=duo_gender)
    if pm not in ("duo_ff", "duo_fm", "duo_mm"):
        return None
    eff_side, sec_notes = _extract_side_and_notes(second_char_extra, second_char_side)
    is_depth_mode = eff_side in ("front", "back")
    check_blob = " , ".join(
        str(x or "") for x in (pos_prompt, wardrobe_tags, second_wardrobe_tags, second_char_extra)
    )
    if not is_depth_mode:
        block_re = _NO_LR_SPLIT_DUO_FF_RE if pm in ("duo_ff", "duo_mm") else _ENTANGLED_DUO_RE
        if block_re.search(check_blob):
            return None

    sec_mode = str(second_char_mode or "").strip()
    if sec_mode == char_mode or sec_mode in ("general", "scenery"):
        sec_mode = ""

    prim_cfg = CHARACTERS_MAP.get(char_mode) or _get_char_preset_map().get(char_mode) or {}
    sec_cfg = (CHARACTERS_MAP.get(sec_mode) or _get_char_preset_map().get(sec_mode) or {}) if sec_mode else {}
    prim_traits = _char_traits_tokens(char_mode)
    sec_traits = _char_traits_tokens(sec_mode)
    if anima:
        prompt_tags = {_bare_danbooru_tok(t).casefold(): t.strip() for t in pos_prompt.split(",")}
        for cfg, traits in ((prim_cfg, prim_traits), (sec_cfg, sec_traits)):
            token = _preset_trigger(cfg)
            if token:
                traits[:] = [t for t in traits if _bare_danbooru_tok(t).casefold() != token.casefold()]
                traits.insert(0, prompt_tags.get(token.casefold(), token))
    prim_w = _clean_wardrobe_list(wardrobe_tags, char_mode)
    sec_w = _clean_wardrobe_list(second_wardrobe_tags, sec_mode)

    # Require at least some character/outfit differentiation between the two sides
    if not (prim_w or sec_w or sec_mode or sec_notes):
        return None

    prim_unit = []
    _ps = set()
    for t in prim_traits + prim_w:
        k = _bare_danbooru_tok(t).lower()
        if k and k not in _ps:
            _ps.add(k)
            prim_unit.append(t)

    sec_unit = []
    _ss = set()
    for t in sec_traits + sec_w + sec_notes:
        k = _bare_danbooru_tok(t).lower()
        if k and k not in _ss:
            _ss.add(k)
            sec_unit.append(t)

    if prim_unit == sec_unit or (not prim_unit and not sec_unit):
        return None

    # Extract shared scene/pose/lighting/style tokens from the user's actual positive prompt
    strip_low = set(_QUALITY_PREFIX_LOW) | set(_COUNT_STRIP_LOW) | set(_SPATIAL_ANCHOR_LOW) | {"alternate costume"}
    for _ch in CHARACTERS_LIST:
        for _k in ("trigger_token", "id"):
            _tr = (_ch.get(_k) or "").strip().lower()
            if _tr:
                strip_low.add(_tr)
    for t in prim_unit + sec_unit:
        tl_u = t.lower()
        strip_low.add(tl_u)
        strip_low.add(_bare_danbooru_tok(tl_u))
    prim_has_mark = any(_PERSONAL_MARK_RE.search(t) for t in prim_unit)
    sec_has_mark = any(_PERSONAL_MARK_RE.search(t) for t in sec_unit)

    qual_toks = []
    count_toks = []
    shared_toks = []
    _q_seen, _c_seen, _sh_seen = set(), set(), set()
    for raw_t in str(pos_prompt or "").split(","):
        t = raw_t.strip()
        if not t:
            continue
        tl = t.lower()
        bare_tl = _bare_danbooru_tok(tl)
        if bare_tl in _QUALITY_PREFIX_LOW:
            if bare_tl not in _q_seen:
                _q_seen.add(bare_tl)
                qual_toks.append(t)
            continue
        if bare_tl in _COUNT_STRIP_LOW or bare_tl in ("1girl, 1boy", "2girls", "2boys", "two girls together", "two boys together"):
            if pm == "duo_mm" and bare_tl in ("1girl", "2girls", "3girls", "4girls", "multiple girls", "two girls together"):
                continue
            if bare_tl not in _c_seen:
                _c_seen.add(bare_tl)
                count_toks.append(t)
            continue
        if tl in strip_low or bare_tl in strip_low:
            continue
        # Never let personal marks/tattoos/species OR unowned hair/eyes/clothing leak into shared_toks!
        if prim_has_mark and (not sec_has_mark) and _PERSONAL_MARK_RE.search(bare_tl):
            continue
        if _DUO_PERSONAL_TRAIT_RE.search(bare_tl):
            continue
        if tl not in _sh_seen:
            _sh_seen.add(tl)
            shared_toks.append(t)
    if prim_has_mark and not sec_has_mark:
        if "unblemished skin" not in {x.lower() for x in sec_unit}:
            sec_unit.append("unblemished skin")

    if not qual_toks:
        qual_toks = ["masterpiece", "best quality", "newest", "absurdres", "highres"]
    if not count_toks:
        if pm == "duo_ff":
            count_toks = ["(2girls:1.25)"]
        elif pm == "duo_mm":
            count_toks = ["(2boys:1.25)"]
        else:
            count_toks = ["(1girl, 1boy:1.25)"]

    if pm == "duo_mm":
        prim_role, sec_role = "boy", "boy"
        prim_one, sec_one = "1boy", "1boy"
    elif pm == "duo_fm":
        if _get_char_gender(char_mode) == "male" and _get_char_gender(sec_mode) != "male":
            prim_role, sec_role = "boy", "girl"
            prim_one, sec_one = "1boy", "1girl"
        else:
            prim_role, sec_role = "girl", "boy"
            prim_one, sec_one = "1girl", "1boy"
    else:
        prim_role, sec_role = "girl", "girl"
        prim_one, sec_one = "1girl", "1girl"

    prim_trig = (prim_cfg.get("trigger_token") or "").strip()
    sec_trig = (sec_cfg.get("trigger_token") or "").strip()

    # Legacy depth presets keep their left/right composition unless explicitly rotated.
    if eff_side == "front":
        axis = "lr"
        sec_in_region_a = False  # Region A (Left-Front) = Primary, Region B (Right-Back) = Secondary
        reg_a_anchors = [f"{prim_role} on left", f"{prim_role} in foreground", "closer to viewer"]
        reg_b_anchors = [f"{sec_role} on right", f"{sec_role} in background", "standing behind"]
        reg_a_one, reg_b_one = prim_one, sec_one
        reg_a_unit, reg_b_unit = prim_unit, sec_unit
        reg_a_trig, reg_b_trig = prim_trig, sec_trig
        side_label = "主前/副后"
    elif eff_side == "back":
        axis = "lr"
        sec_in_region_a = True  # Region A (Left-Front) = Secondary, Region B (Right-Back) = Primary
        reg_a_anchors = [f"{sec_role} on left", f"{sec_role} in foreground", "closer to viewer"]
        reg_b_anchors = [f"{prim_role} on right", f"{prim_role} in background", "standing behind"]
        reg_a_one, reg_b_one = sec_one, prim_one
        reg_a_unit, reg_b_unit = sec_unit, prim_unit
        reg_a_trig, reg_b_trig = sec_trig, prim_trig
        side_label = "副前/主后"
    elif eff_side == "left":
        axis = "lr"
        sec_in_region_a = True
        reg_a_anchors = [f"{sec_role} on left"]
        reg_b_anchors = [f"{prim_role} on right"]
        reg_a_one, reg_b_one = sec_one, prim_one
        reg_a_unit, reg_b_unit = sec_unit, prim_unit
        reg_a_trig, reg_b_trig = sec_trig, prim_trig
        side_label = "副左/主右"
    else:
        axis = "lr"
        sec_in_region_a = False
        reg_a_anchors = [f"{prim_role} on left"]
        reg_b_anchors = [f"{sec_role} on right"]
        reg_a_one, reg_b_one = prim_one, sec_one
        reg_a_unit, reg_b_unit = prim_unit, sec_unit
        reg_a_trig, reg_b_trig = prim_trig, sec_trig
        side_label = "主左/副右"

    if regional_axis == "tb":
        axis = "tb"
        reg_a_anchors[0] = reg_a_anchors[0].replace("on left", "at top")
        reg_b_anchors[0] = reg_b_anchors[0].replace("on right", "at bottom")
        side_label = side_label.replace("左", "上").replace("右", "下")
    pct = _split_percent(regional_pct)

    def _assemble_toks(tok_list):
        out, seen_r = [], set()
        for tok in tok_list:
            s = str(tok or "").strip()
            if not s:
                continue
            k = _bare_danbooru_tok(s).lower()
            if k and k not in seen_r:
                seen_r.add(k)
                out.append(s)
        return ", ".join(out)

    # Region prompts use 1girl/1boy (NOT 2girls!) so each region focuses strictly on its own single character;
    # Global unmasked base_pos carries (2girls:1.25) + shared scene/pose/lighting/style to unify the frame.
    left_pos = _assemble_toks(qual_toks + [reg_a_one] + reg_a_anchors + reg_a_unit + shared_toks)
    right_pos = _assemble_toks(qual_toks + [reg_b_one] + reg_b_anchors + reg_b_unit + shared_toks)
    base_extra = ["foreground and background depth"] if is_depth_mode else []
    base_pos = _assemble_toks(qual_toks + count_toks + base_extra + shared_toks)
    face_pos = _assemble_toks(qual_toks + ["detailed face", "detailed eyes", "beautiful eyes", "clean lineart"])
    left_neg = _build_cross_side_neg(_scrub_neg_conflicts(neg_prompt, left_pos), reg_b_unit, reg_a_unit, other_trigger=reg_b_trig, my_trigger=reg_a_trig)
    right_neg = _build_cross_side_neg(_scrub_neg_conflicts(neg_prompt, right_pos), reg_a_unit, reg_b_unit, other_trigger=reg_a_trig, my_trigger=reg_b_trig)

    return {
        "axis": axis,
        "left_pos": left_pos,
        "right_pos": right_pos,
        "left_neg": left_neg,
        "right_neg": right_neg,
        "base_pos": base_pos,
        "base_neg": _scrub_neg_conflicts(neg_prompt, pos_prompt),
        "face_pos": face_pos,
        "sec_on_left": sec_in_region_a,
        "pct": pct,
        "side_label": f"{side_label} · {'上' if axis == 'tb' else '左'} {pct}%",
    }


def _attach_regional_lr_conditioning(
    prompt, clip_ref, width, height, regional_cfg,
    left_lora="", left_lora_w=0.0, right_lora="", right_lora_w=0.0,
    model_only_lora=False, use_hooks=False,
):
    """Attach native ComfyUI 3-layer (Region A + Region B + Unmasked Base) regional conditioning (L/R or Front/Back T/B) with Hook LoRAs."""
    mw = max(64, int(width))
    mh = max(64, int(height))
    axis = regional_cfg.get("axis", "lr")
    extent = mh if axis == "tb" else mw
    center = extent * _split_percent(regional_cfg.get("pct")) // 100
    # Keep the entire transition inside both edges, even on small canvases.
    limit = 2 * min(center, extent - center) - 2
    if axis == "tb":
        # Upper/lower regions use an 11% transition.
        feather_px = min(limit, mh // 4, max(32, int(round(mh * 0.11))))
        top_h = center + feather_px // 2
        prompt["40"] = {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": mw, "height": top_h}}
        prompt["41"] = {"class_type": "FeatherMask", "inputs": {"mask": ["40", 0], "left": 0, "top": 0, "right": 0, "bottom": feather_px}}
    else:
        # Preserve the original 16% transition for side-by-side compositions.
        feather_px = min(limit, mw // 3, max(48, int(round(mw * 0.16))))
        left_w = center + feather_px // 2
        prompt["40"] = {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": left_w, "height": mh}}
        prompt["41"] = {"class_type": "FeatherMask", "inputs": {"mask": ["40", 0], "left": 0, "top": 0, "right": feather_px, "bottom": 0}}
    prompt["42"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": mw, "height": mh}}
    prompt["43"] = {"class_type": "MaskComposite", "inputs": {"destination": ["42", 0], "source": ["41", 0], "x": 0, "y": 0, "operation": "add"}}
    prompt["44"] = {"class_type": "InvertMask", "inputs": {"mask": ["43", 0]}}

    if use_hooks:
        left_clip = clip_ref
        right_clip = clip_ref
        left_hook_ref = None
        right_hook_ref = None
        if left_lora and left_lora_w > 0:
            if model_only_lora:
                prompt["40Lh"] = {"class_type": "CreateHookLoraModelOnly", "inputs": {"lora_name": left_lora, "strength_model": float(left_lora_w)}}
                left_hook_ref = ["40Lh", 0]
            else:
                prompt["40Lh"] = {"class_type": "CreateHookLora", "inputs": {"lora_name": left_lora, "strength_model": float(left_lora_w), "strength_clip": float(left_lora_w)}}
                prompt["40Lc"] = {"class_type": "SetClipHooks", "inputs": {"clip": clip_ref, "apply_to_conds": True, "schedule_clip": False, "hooks": ["40Lh", 0]}}
                left_hook_ref = ["40Lh", 0]
                left_clip = ["40Lc", 0]
        if right_lora and right_lora_w > 0:
            if model_only_lora:
                prompt["40Rh"] = {"class_type": "CreateHookLoraModelOnly", "inputs": {"lora_name": right_lora, "strength_model": float(right_lora_w)}}
                right_hook_ref = ["40Rh", 0]
            else:
                prompt["40Rh"] = {"class_type": "CreateHookLora", "inputs": {"lora_name": right_lora, "strength_model": float(right_lora_w), "strength_clip": float(right_lora_w)}}
                prompt["40Rc"] = {"class_type": "SetClipHooks", "inputs": {"clip": clip_ref, "apply_to_conds": True, "schedule_clip": False, "hooks": ["40Rh", 0]}}
                right_hook_ref = ["40Rh", 0]
                right_clip = ["40Rc", 0]

        prompt["45"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["left_pos"], "clip": left_clip}}
        prompt["46"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["right_pos"], "clip": right_clip}}
        prompt["49bp"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["base_pos"], "clip": clip_ref}}
        prompt["49bn"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["base_neg"], "clip": clip_ref}}

        # Normalized sum=1.00 (0.68 regional + 0.32 global base) + unified unmasked base_neg avoids V-Pred CFG blowout & split sky lighting
        in_47 = {
            "positive_NEW": ["45", 0], "negative_NEW": ["49bn", 0],
            "strength": 0.68, "set_cond_area": "default", "mask": ["43", 0],
        }
        if left_hook_ref:
            in_47["hooks"] = left_hook_ref
        prompt["47"] = {"class_type": "PairConditioningSetProperties", "inputs": in_47}

        in_48 = {
            "positive": ["47", 0], "negative": ["47", 1],
            "positive_NEW": ["46", 0], "negative_NEW": ["49bn", 0],
            "strength": 0.68, "set_cond_area": "default", "mask": ["44", 0],
        }
        if right_hook_ref:
            in_48["hooks"] = right_hook_ref
        prompt["48"] = {"class_type": "PairConditioningSetPropertiesAndCombine", "inputs": in_48}

        prompt["49"] = {
            "class_type": "PairConditioningSetPropertiesAndCombine",
            "inputs": {
                "positive": ["48", 0], "negative": ["48", 1],
                "positive_NEW": ["49bp", 0], "negative_NEW": ["49bn", 0],
                "strength": 0.32, "set_cond_area": "default",
            },
        }
        return ["49", 0], ["49bn", 0]

    # Standard 3-layer positive (0.68 regional + 0.32 global base = 1.00) + unified unmasked base_neg
    prompt["45"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["left_pos"], "clip": clip_ref}}
    prompt["46"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["right_pos"], "clip": clip_ref}}
    prompt["49bp"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["base_pos"], "clip": clip_ref}}
    prompt["49bn"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_cfg["base_neg"], "clip": clip_ref}}
    prompt["47"] = {"class_type": "ConditioningSetMask", "inputs": {"conditioning": ["45", 0], "mask": ["43", 0], "strength": 0.68, "set_cond_area": "default"}}
    prompt["48"] = {"class_type": "ConditioningSetMask", "inputs": {"conditioning": ["46", 0], "mask": ["44", 0], "strength": 0.68, "set_cond_area": "default"}}
    prompt["49a"] = {"class_type": "ConditioningCombine", "inputs": {"conditioning_1": ["47", 0], "conditioning_2": ["48", 0]}}
    prompt["49b"] = {"class_type": "ConditioningSetAreaStrength", "inputs": {"conditioning": ["49bp", 0], "strength": 0.32}}
    prompt["49"] = {"class_type": "ConditioningCombine", "inputs": {"conditioning_1": ["49a", 0], "conditioning_2": ["49b", 0]}}
    return ["49", 0], ["49bn", 0]


def _stage_i2i_input_image(init_image_path, target_w, target_h):
    """Fit a local image to target_w x target_h and stage into ComfyUI input dir for VAEEncode img2img."""
    import uuid as _uuid
    from PIL import Image as _Image, ImageOps as _ImageOps
    fp = str(init_image_path or "").strip()
    if not fp or not os.path.isfile(fp):
        return ""
    os.makedirs(COMFY_INPUT_DIR, exist_ok=True)
    fname = f"web8199_i2i_{_uuid.uuid4().hex[:8]}.png"
    dst = os.path.join(COMFY_INPUT_DIR, fname)
    with _Image.open(fp) as im:
        im_rgb = _ImageOps.exif_transpose(im).convert("RGB")
        if im_rgb.size != (int(target_w), int(target_h)):
            im_rgb = _ImageOps.fit(im_rgb, (int(target_w), int(target_h)), method=_Image.LANCZOS)
        im_rgb.save(dst, "PNG")
    # Prune stale temporary i2i files (keep newest 16)
    try:
        old = sorted(
            [os.path.join(COMFY_INPUT_DIR, f) for f in os.listdir(COMFY_INPUT_DIR) if f.startswith("web8199_i2i_") and f.endswith(".png")],
            key=os.path.getmtime,
        )
        for stale in old[:-16]:
            try:
                os.remove(stale)
            except Exception:
                pass
    except Exception:
        pass
    return fname


def _build_anima_api_prompt(
    pos_prompt, neg, active_ckpt, width, height, seed,
    quality_mode="2k", anima_lora="", sec_anima_lora="", caps=None, lora_loader="LoraLoader",
    use_pose_cn=False, pose_skeleton_file="", pose_ref_b64="",
    pose_cn_strength=0.65, pose_cn_end=0.80, pose_cn_type="depth",
    pose_atlas_thumb="", is_multi=False, regional_pair=None, anti_bleed=None,
    init_image_path="", denoise=1.0,
):
    caps = caps or {}
    # Anima 2.9B (40-block DiT) native workflow (fp8_e4m3fn on CUDA 8GB VRAM; auto default/bf16 on Apple Silicon MPS)
    anima_dtype = _resolve_anima_weight_dtype()
    prompt = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": active_ckpt, "weight_dtype": anima_dtype}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": ANIMA_QWEN3_TE_NAME, "type": "stable_diffusion"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": ANIMA_VAE_NAME}},
    }
    # Some Anima LoRAs also modify Qwen. Route the patched encoder to all text nodes.
    cur_model, cur_clip = ["1", 0], ["2", 0]
    names = list(dict.fromkeys(x for x in (anima_lora, sec_anima_lora) if x))
    strength = (0.64 if regional_pair else 0.70) if len(names) == 2 else (0.68 if is_multi else 0.85)
    applied_char_w = 0.0
    for nid, name in zip(("4", "4b"), names):
        inputs = {"model": cur_model, "lora_name": name, "strength_model": strength}
        if lora_loader == "LoraLoader":
            inputs.update(clip=cur_clip, strength_clip=strength)
            cur_clip = [nid, 1]
        prompt[nid] = {"class_type": lora_loader, "inputs": inputs}
        cur_model = [nid, 0]
        applied_char_w = strength if len(names) == 1 else f"{strength}+{strength}"

    prompt["5"] = {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": cur_model, "shift": 3.0}}
    cur_model = ["5", 0]

    # Align width/height to multiple of 16 for Wan21/QwenImage 3D latent
    w16 = max(256, (int(width) // 16) * 16)
    h16 = max(256, (int(height) // 16) * 16)

    # Native Anima LLLite Lineart (for PoseAtlas B&W mannequins) & Depth (for shaded ref images)
    cn_active = False
    cn_source = ""
    cn_softened = ""
    depth_patch_ok = _installed_model(ANIMA_LLLITE_DEPTH_NAME, "model_patches")
    lineart_patch_ok = _installed_model(ANIMA_LLLITE_LINEART_NAME, "model_patches")
    if use_pose_cn and caps.get("AnimaLLLiteApply") and caps.get("ModelPatchLoader") and (depth_patch_ok or lineart_patch_ok):
        os.makedirs(COMFY_INPUT_DIR, exist_ok=True)
        atlas_path = get_pose_atlas_thumb_path(pose_atlas_thumb) if pose_atlas_thumb else ""
        if atlas_path and lineart_patch_ok:
            # PoseAtlas thumbs are native black-lines-on-white-background mannequins:
            # fit onto white (w16 x h16) canvas without stretching and feed directly to Anima LLLite Lineart!
            im = Image.open(atlas_path).convert("RGB")
            scale = min(w16 / float(max(1, im.width)), h16 / float(max(1, im.height)))
            nw = max(64, int(round(im.width * scale)))
            nh = max(64, int(round(im.height * scale)))
            im_rs = im.resize((nw, nh), Image.LANCZOS)
            canvas = Image.new("RGB", (w16, h16), (255, 255, 255))
            canvas.paste(im_rs, ((w16 - nw) // 2, (h16 - nh) // 2))
            src_img_name = "web8199_anima_atlas_lineart.png"
            canvas.save(os.path.join(COMFY_INPUT_DIR, src_img_name), "PNG")
            cn_source = "atlas"
            # Duo 3D mannequins look robotic if Lineart traces outlines too late; soften early end so Anima draws organic anime anatomy
            max_s, max_e = (0.46, 0.45) if is_multi else (0.65, 0.65)
            eff_str = round(min(float(pose_cn_strength), max_s), 2)
            eff_end = round(min(float(pose_cn_end), max_e), 2)
            if is_multi:
                cn_softened = f"{eff_str}/{eff_end}"
            prompt["30a"] = {"class_type": "LoadImage", "inputs": {"image": src_img_name}}
            prompt["31"] = {"class_type": "ModelPatchLoader", "inputs": {"name": ANIMA_LLLITE_LINEART_NAME}}
            prompt["32"] = {
                "class_type": "AnimaLLLiteApply",
                "inputs": {
                    "model": cur_model,
                    "model_patch": ["31", 0],
                    "image": ["30a", 0],
                    "strength": eff_str,
                    "start_percent": 0.0,
                    "end_percent": eff_end,
                },
            }
            cur_model = ["32", 0]
            cn_active = "lineart"
        elif depth_patch_ok:
            src_img_name = ""
            if atlas_path:
                im = Image.open(atlas_path).convert("RGB")
                scale = min(w16 / float(max(1, im.width)), h16 / float(max(1, im.height)))
                nw = max(64, int(round(im.width * scale)))
                nh = max(64, int(round(im.height * scale)))
                canvas = Image.new("RGB", (w16, h16), (255, 255, 255))
                canvas.paste(im.resize((nw, nh), Image.LANCZOS), ((w16 - nw) // 2, (h16 - nh) // 2))
                src_img_name = "web8199_anima_atlas_depth.png"
                canvas.save(os.path.join(COMFY_INPUT_DIR, src_img_name), "PNG")
                cn_source = "atlas"
            elif pose_ref_b64:
                raw_bytes = _decode_b64_img(pose_ref_b64)
                if raw_bytes:
                    src_img_name = "web8199_anima_ref_depth.png"
                    Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(os.path.join(COMFY_INPUT_DIR, src_img_name), "PNG")
                    cn_source = "ref"
            if src_img_name:
                eff_str = round(min(float(pose_cn_strength), 0.50), 2) if (is_multi and cn_source == "atlas") else float(pose_cn_strength)
                eff_end = round(min(float(pose_cn_end), 0.48), 2) if (is_multi and cn_source == "atlas") else float(pose_cn_end)
                if is_multi and cn_source == "atlas":
                    cn_softened = f"{eff_str}/{eff_end}"
                prompt["30a"] = {"class_type": "LoadImage", "inputs": {"image": src_img_name}}
                prompt["30"] = {
                    "class_type": "DepthAnythingPreprocessor",
                    "inputs": {
                        "image": ["30a", 0],
                        "ckpt_name": "depth_anything_vitl14.pth",
                        "resolution": max(int(width), int(height)),
                    },
                }
                prompt["31"] = {"class_type": "ModelPatchLoader", "inputs": {"name": ANIMA_LLLITE_DEPTH_NAME}}
                prompt["32"] = {
                    "class_type": "AnimaLLLiteApply",
                    "inputs": {
                        "model": cur_model,
                        "model_patch": ["31", 0],
                        "image": ["30", 0],
                        "strength": eff_str,
                        "start_percent": 0.0,
                        "end_percent": eff_end,
                    },
                }
                cur_model = ["32", 0]
                cn_active = "depth"

    prompt["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos_prompt, "clip": cur_clip}}
    prompt["8"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": cur_clip}}
    anima_pos, anima_neg = ["7", 0], ["8", 0]
    regional_label = ""
    if regional_pair:
        regional_label = regional_pair["side_label"]
        anima_pos, anima_neg = _attach_regional_lr_conditioning(prompt, cur_clip, w16, h16, regional_pair)
    use_tiled_vae = (not _comfy_uses_mps()) and (w16 * h16 >= 786432)
    eff_denoise = max(0.12, min(1.0, float(denoise if denoise is not None else 1.0)))
    i2i_staged = _stage_i2i_input_image(init_image_path, w16, h16) if (init_image_path and eff_denoise < 0.99) else ""
    if i2i_staged:
        prompt["14a"] = {"class_type": "LoadImage", "inputs": {"image": i2i_staged}}
        if use_tiled_vae:
            prompt["14"] = {
                "class_type": "VAEEncodeTiled",
                "inputs": {
                    "pixels": ["14a", 0], "vae": ["3", 0],
                    "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8,
                },
            }
        else:
            prompt["14"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["14a", 0], "vae": ["3", 0]}}
    else:
        prompt["14"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": w16, "height": h16, "length": 1, "batch_size": 1}}
        eff_denoise = 1.0
    q_low = str(quality_mode or "draft").strip().lower()
    anima_steps = 16 if q_low in ("turbo", "fast") else (20 if q_low == "draft" else 26)
    prompt["15"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": cur_model, "seed": seed, "steps": anima_steps, "cfg": 4.0,
            "sampler_name": "euler", "scheduler": "simple",
            "positive": anima_pos, "negative": anima_neg, "latent_image": ["14", 0], "denoise": round(eff_denoise, 3),
        },
    }
    if use_tiled_vae:
        prompt["16"] = {
            "class_type": "VAEDecodeTiled",
            "inputs": {
                "samples": ["15", 0], "vae": ["3", 0],
                "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8,
            },
        }
    else:
        prompt["16"] = {"class_type": "VAEDecode", "inputs": {"samples": ["15", 0], "vae": ["3", 0]}}

    if q_low not in ("draft", "turbo", "fast") and _installed_model(ANIMA_UPSCALE_NAME, "upscale_models"):
        prompt["20"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": ANIMA_UPSCALE_NAME}}
        prompt["21"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["20", 0], "image": ["16", 0]}}
        prompt["22"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["21", 0], "upscale_method": "lanczos", "scale_by": 0.5}}
        prompt["26"] = {"class_type": "SaveImage", "inputs": {"images": ["22", 0], "filename_prefix": "Web8199_Anima_2K"}}
    else:
        prompt["26"] = {"class_type": "SaveImage", "inputs": {"images": ["16", 0], "filename_prefix": "Web8199_Anima_1K"}}

    return prompt, seed, {
        "ep08": applied_char_w,
        "char_lora": applied_char_w,
        "smooth": 0.0,
        "scenery": 0.0,
        "pose_cn": cn_active,
        "pose_cn_source": cn_source,
        "pose_cn_softened": cn_softened,
        "prediction": "anima_flow",
        "face_detailer": False,
        "arch": "anima",
        "regional_split": regional_label,
        "anti_bleed": anti_bleed or [],
    }


def _reinforce_multi_person_prompts(pos_prompt, neg_prompt, person_mode="solo", second_char_mode="", char_mode="", duo_gender="auto"):
    """Ensure multi-person renders actually produce 2+ characters even with solo-trained OC LoRAs.
    Never misclassify solo male (`1boy` without `1girl` in solo mode) as multi-person!
    """
    pm = _resolve_effective_person_mode(person_mode, char_mode, second_char_mode, duo_gender=duo_gender)
    pos = str(pos_prompt or "").strip()
    neg = str(neg_prompt or "").strip()
    has_girl_and_boy = bool(re.search(r"\b1girl\b", pos, re.IGNORECASE) and re.search(r"\b1boy\b", pos, re.IGNORECASE))
    has_multi_in_pos = has_girl_and_boy or bool(
        re.search(r"\b(2girls|3girls|4girls|2boys|multiple girls|multiple boys|multiple people|couple|yuri)\b", pos, re.IGNORECASE)
    )
    is_multi = (pm != "solo") or has_multi_in_pos
    if not is_multi:
        return pos, neg, False

    # 1. Clean stale `solo` (and `solo focus` in duo_ff / duo_mm) from positive and reinforce count tags
    toks = [t.strip() for t in pos.split(",") if t.strip()]
    cleaned_pos = []
    for t in toks:
        if re.fullmatch(r"\(?\s*solo\s*(?::[\d.]+)?\s*\)?", t, re.IGNORECASE):
            continue
        if pm in ("duo_ff", "duo_mm") and re.fullmatch(r"\(?\s*solo focus\s*(?::[\d.]+)?\s*\)?", t, re.IGNORECASE):
            continue
        if pm == "duo_mm" and re.fullmatch(r"\(?\s*(?:1girl|2girls|3girls|4girls|multiple girls|female focus|two girls together)\s*(?::[\d.]+)?\s*\)?", t, re.IGNORECASE):
            continue
        cleaned_pos.append(t)
    pos_low = ", ".join(cleaned_pos).lower()

    # Detect partial-frame / headless / faceless / POV / entangled compositions so we don't force a full head or block cropped framing
    has_partial_partner = bool(
        _ENTANGLED_DUO_RE.search(pos_low)
        or re.search(r"\b(dark-skinned male|muscular male|tall male|male focus)\b", pos_low, re.IGNORECASE)
    )

    if pm == "duo_mm" or (pm == "solo" and "2boys" in pos_low):
        out_pos = []
        replaced_2b = False
        for t in cleaned_pos:
            if t.lower() == "2boys":
                out_pos.append("(2boys:1.25)")
                replaced_2b = True
            else:
                out_pos.append(t)
        if not replaced_2b and "2boys" not in pos_low:
            out_pos.insert(0, "(2boys:1.25)")
        if (not has_partial_partner) and "two people" not in pos_low and "multiple boys" not in pos_low and "two boys together" not in pos_low:
            out_pos.append("two boys together")
        pos = ", ".join(out_pos)
    elif pm == "duo_fm" or (pm == "solo" and has_girl_and_boy):
        # Emphasize 1girl, 1boy + ensure partner presence ONLY when not already partial/faceless/described
        out_pos = []
        replaced_boy = False
        for t in cleaned_pos:
            tl = t.lower()
            if tl == "1boy":
                out_pos.append("(1boy:1.25)")
                replaced_boy = True
            else:
                out_pos.append(t)
        if not replaced_boy and "1boy" not in pos_low:
            out_pos.insert(0, "(1girl, 1boy:1.25)")
        if not has_partial_partner:
            if "couple" not in pos_low and "two people" not in pos_low:
                out_pos.append("two people")
            prim_is_male = (_get_char_gender(char_mode) == "male")
            if (not second_char_mode) and (not prim_is_male) and not re.search(r"\b(male focus|boy|man|handsome|suit|short black hair|dark hair)\b", pos_low):
                out_pos.append("male partner, short dark hair")
        pos = ", ".join(out_pos)
    elif pm == "duo_ff" or (pm == "solo" and "2girls" in pos_low):
        out_pos = []
        replaced_2g = False
        for t in cleaned_pos:
            if t.lower() == "2girls":
                out_pos.append("(2girls:1.25)")
                replaced_2g = True
            else:
                out_pos.append(t)
        if not replaced_2g and "2girls" not in pos_low:
            out_pos.insert(0, "(2girls:1.25)")
        if (not has_partial_partner) and "two people" not in pos_low and "multiple girls" not in pos_low:
            out_pos.append("two girls together")
        pos = ", ".join(out_pos)
    elif pm == "multi":
        pg = _get_char_gender(char_mode) if char_mode else ""
        sg = _get_char_gender(second_char_mode) if second_char_mode else ""
        has_male = (pg == "male") or (sg == "male") or bool(re.search(r"\b(1boy|2boys|multiple boys)\b", pos_low))
        if pg == "male" and sg == "male":
            out_pos = [("(multiple boys:1.25)" if t.lower() == "multiple boys" else t) for t in cleaned_pos]
            if "multiple boys" not in pos_low and "multiple people" not in pos_low:
                out_pos.insert(0, "(multiple boys, multiple people:1.25)")
        elif has_male:
            out_pos = [("(multiple people:1.25)" if t.lower() == "multiple people" else t) for t in cleaned_pos]
            if "multiple people" not in pos_low:
                out_pos.insert(0, "(multiple people:1.25)")
            if not re.search(r"\b(1boy|2boys|multiple boys)\b", pos_low):
                out_pos.insert(1, "1boy")
        else:
            out_pos = [("(multiple girls:1.25)" if t.lower() == "multiple girls" else t) for t in cleaned_pos]
            if "multiple girls" not in pos_low and "3girls" not in pos_low:
                out_pos.insert(0, "(3girls, multiple girls:1.25)")
        pos = ", ".join(out_pos)
    else:
        pos = ", ".join(cleaned_pos)

    # 2. Strip any accidental multi-person locks from negative, and add solo lock to counter solo-trained OC LoRAs
    neg_toks = [t.strip() for t in neg.split(",") if t.strip()]
    neg_toks = [t for t in neg_toks if t.lower() not in MULTI_CONFLICT_TAGS]
    if has_partial_partner:
        neg_toks = [t for t in neg_toks if t.lower() != "cropped"]
    neg_low = {t.lower() for t in neg_toks}
    if pm == "duo_mm":
        solo_guards = ("solo", "single person", "1boy solo", "1girl", "2girls", "multiple girls")
    elif pm == "duo_fm":
        solo_guards = ("solo", "single person", "1girl solo", "1boy solo")
    else:
        solo_guards = ("solo", "single person", "1girl solo")
    for guard in solo_guards:
        if guard not in neg_low:
            neg_toks.append(guard)
            neg_low.add(guard)
    return pos, ", ".join(neg_toks), True


def build_05b_api_prompt(
    pos_prompt, neg_prompt, style_id, width, height, seed,
    quality_mode="2k", char_mode=None,
    use_pose_cn=False, pose_skeleton_file="", pose_ref_b64="",
    pose_cn_strength=0.65, pose_cn_end=0.80, pose_cn_type="openpose",
    pose_atlas_thumb="", checkpoint_name="", second_char_mode="",
    person_mode="solo", wardrobe_tags="", second_wardrobe_tags="",
    second_char_extra="", second_char_side="", regional_split=True,
    duo_gender="auto", init_image_path="", denoise=1.0, snapshot=None, warnings=None,
    regional_axis="lr", regional_pct=50, duo_layout=None,
):
    char_mode = char_mode or DEFAULT_CHAR_MODE
    sec_mode = (second_char_mode or "").strip()
    if str(person_mode or "solo").strip().lower() == "solo" or sec_mode == char_mode or sec_mode in ("general", "scenery"):
        sec_mode = ""
    eff_pm = _resolve_effective_person_mode(person_mode, char_mode, sec_mode, duo_gender=duo_gender)
    # Infer a character from pasted triggers only in general mode.
    if not sec_mode and char_mode == "general":
        _pl = (pos_prompt or "").lower()
        _matched_cands = []
        for _ch in CHARACTERS_LIST:
            _trig = (_ch.get("trigger_token") or "").strip().lower()
            if _trig and _trig in _pl:
                _matched_cands.append(_ch)
        if _matched_cands:
            _cur_trig = (CHARACTERS_MAP.get(char_mode) or {}).get("trigger_token", "").strip().lower()
            if not (_cur_trig and _cur_trig in _pl):
                _picked = next((c for c in _matched_cands if c.get("variant_keyword") and c["variant_keyword"].lower() in _pl), None)
                if not _picked:
                    _picked = next((c for c in _matched_cands if not c.get("variant_keyword")), _matched_cands[0])
                char_mode = _picked["id"]
    active_ckpt = (checkpoint_name or "").strip() or CHECKPOINT_NAME
    ep08_w, smooth_w, scenery_w = _get_style_lora_weights(style_id)
    seed = int(seed) if seed and int(seed) > 0 else random.randint(1, 2**48 - 1)
    neg = (neg_prompt or "").strip() or DEFAULT_NEG_PROMPT
    pos_prompt, neg, is_multi = _reinforce_multi_person_prompts(
        pos_prompt, neg, person_mode=eff_pm, second_char_mode=sec_mode, char_mode=char_mode, duo_gender=duo_gender,
    )
    char_cfg = CHARACTERS_MAP.get(char_mode) or _get_char_preset_map().get(char_mode) or {}
    sec_char_cfg = (CHARACTERS_MAP.get(sec_mode) or _get_char_preset_map().get(sec_mode) or {}) if sec_mode else {}
    extra_neg = (char_cfg.get("extra_neg") or "").strip()
    pos_low = (pos_prompt or "").lower()
    wants_animal_ears = bool(re.search(r"\b(bunny|rabbit ear|cat ear|fox ear|wolf ear|animal ear|kemonomimi)\b", pos_low))
    wants_elf_ears = bool(re.search(r"\b(pointy ears|elf ears|elf|demon|vampire)\b", pos_low))
    if extra_neg and not sec_mode:
        filtered_neg = []
        for tok in extra_neg.split(","):
            t = tok.strip()
            tl = t.lower()
            if not t:
                continue
            if wants_animal_ears and tl in ("animal ears", "rabbit ears", "bunny ears"):
                continue
            if wants_elf_ears and tl in ("pointy ears", "elf ears"):
                continue
            filtered_neg.append(t)
        if filtered_neg:
            neg += ", " + ", ".join(filtered_neg)
    elif sec_mode:
        # In dual-char mode avoid cross-character color/hairpin suppression; only keep ear-artifact guards if unrequested
        safe_guards = []
        for cfg_item in (char_cfg, sec_char_cfg):
            for tok in (cfg_item.get("extra_neg") or "").split(","):
                t = tok.strip()
                if t.lower() in ("pointy ears", "elf ears") and not wants_elf_ears and t not in safe_guards:
                    safe_guards.append(t)
        if safe_guards:
            neg += ", " + ", ".join(safe_guards)
    neg, anti_bleed_labels = _apply_duo_feature_anti_bleed(
        pos_prompt, neg, person_mode=eff_pm,
        wardrobe_tags=wardrobe_tags, second_wardrobe_tags=second_wardrobe_tags,
        second_char_extra=second_char_extra,
        char_mode=char_mode, second_char_mode=sec_mode, duo_gender=duo_gender,
    )
    snapshot = snapshot or _refresh_comfy_caps()
    anima = _is_anima_checkpoint(active_ckpt, snapshot)
    layout = regions.layout(duo_layout)
    if layout.get("boxes"):
        regional_axis, second_char_side = regions.placement(layout["boxes"])
    regional_pair = _build_dual_regional_prompts(
        pos_prompt, neg, char_mode, second_char_mode=sec_mode, person_mode=eff_pm,
        wardrobe_tags=wardrobe_tags, second_wardrobe_tags=second_wardrobe_tags,
        second_char_extra=second_char_extra, second_char_side=second_char_side,
        regional_split=regional_split, duo_gender=duo_gender,
        regional_axis=regional_axis, regional_pct=regional_pct, anima=anima,
    )
    # Pack-driven outfit/LoRA bleed guards
    if (not is_multi) and (not sec_mode):
        for _g in (_PACK_GUARDS.get("outfit_bleed_guards") or []):
            _cmodes = _g.get("char_modes") or []
            if _cmodes and char_mode not in _cmodes:
                continue
            _m_all = _g.get("match_all") or []
            _m_any = _g.get("match_any") or []
            _ok_all = all(k.lower() in pos_low for k in _m_all) if _m_all else True
            _ok_any = any(k.lower() in pos_low for k in _m_any) if _m_any else True
            if (_m_all or _m_any) and _ok_all and _ok_any and _g.get("add_neg"):
                neg += ", " + _g["add_neg"]

    neg = _scrub_neg_conflicts(neg, pos_prompt)
    field = "anima_lora_name" if anima else "lora_name"
    model_only = anima and not snapshot["nodes"].get("LoraLoader") and snapshot["nodes"].get("LoraLoaderModelOnly")
    loader = "LoraLoaderModelOnly" if model_only else "LoraLoader"
    choices = snapshot["models"].get(loader)
    char_lora = sec_char_lora = ""
    weights = layout.get("weights", [None, None])
    if weights[0] != 0 and (anima or ep08_w > 0 or weights[0]):
        if field in char_cfg:
            char_lora = _resolve_character_lora(char_cfg, field, "主角", char_mode, choices, warnings)
        elif not anima and char_cfg and char_mode not in ("general", "scenery"):
            char_lora = _resolve_model_name(DEFAULT_CHAR_LORA_NAME, choices)
    if sec_mode and weights[1] != 0 and (anima or ep08_w > 0 or weights[1]):
        sec_char_lora = _resolve_character_lora(sec_char_cfg, field, "副角", sec_mode, choices, warnings)
    if anima:
        roles = (("主角", char_cfg, char_lora), ("副角", sec_char_cfg, sec_char_lora))
        _check_anima_binding(active_ckpt, roles, snapshot, choices, warnings)
        # An explicitly bound preset can still be used with a hand-written scene.
        # Leave weighted tokens alone. Never infer the LoRA version from a shared token.
        seen = {_bare_danbooru_tok(t).casefold() for t in pos_prompt.split(",")}
        missing = []
        for _, cfg, binding in roles:
            token = _preset_trigger(cfg) if binding else ""
            if token and token.casefold() not in seen:
                missing.append(token)
                seen.add(token.casefold())
        if missing:
            pos_prompt = ", ".join(missing + [pos_prompt]).strip(", ")
        if model_only and (char_lora or sec_char_lora) and warnings is not None:
            warnings.append("ComfyUI 缺少 LoraLoader，当前只能加载扩散模型部分，无法加载文本编码器部分。")
        result = _build_anima_api_prompt(
            pos_prompt, neg, active_ckpt, width, height, seed,
            quality_mode=quality_mode, anima_lora=char_lora, sec_anima_lora=sec_char_lora, caps=snapshot["nodes"],
            lora_loader=loader,
            use_pose_cn=use_pose_cn, pose_skeleton_file=pose_skeleton_file,
            pose_ref_b64=pose_ref_b64, pose_cn_strength=pose_cn_strength,
            pose_cn_end=pose_cn_end, pose_cn_type=pose_cn_type,
            pose_atlas_thumb=pose_atlas_thumb, is_multi=is_multi,
            regional_pair=regional_pair, anti_bleed=anti_bleed_labels,
            init_image_path=init_image_path, denoise=denoise,
        )

        return regions.finish(result, layout, regional_pair, (char_lora, sec_char_lora), width, height)

    use_vpred = _is_vpred_checkpoint(active_ckpt)
    prompt = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": active_ckpt}},
    }
    if use_vpred:
        prompt["2"] = {"class_type": "ModelSamplingDiscrete", "inputs": {"model": ["1", 0], "sampling": "v_prediction", "zsnr": True}}
        prompt["3"] = {"class_type": "RescaleCFG", "inputs": {"model": ["2", 0], "multiplier": 0.7}}
        cur_model, cur_clip = ["3", 0], ["1", 1]
    else:
        cur_model, cur_clip = ["1", 0], ["1", 1]

    # NOTE: Experimental CreateHookLora triggers Half/BFloat16 mismatch & CPU RAM OOM on 32GB laptops.
    # Use rock-solid standard LoraLoader (balanced 0.62 dual weight) + 3-layer ConditioningSetMask + per-region cross-side negatives!
    hooks_avail = False
    use_regional_hooks = False
    applied_char_w = 0.0
    applied_smooth_w = 0.0
    applied_scenery_w = 0.0
    has_p_lora = bool(char_lora)
    has_s_lora = bool(sec_char_lora and sec_char_lora != char_lora)
    reg_left_lora, reg_left_w = "", 0.0
    reg_right_lora, reg_right_w = "", 0.0
    if has_p_lora and has_s_lora:
        dual_w = round(min(ep08_w, 0.62 if regional_pair else 0.70), 2)
        prompt["4"] = {"class_type": "LoraLoader", "inputs": {
            "model": cur_model, "clip": cur_clip,
            "lora_name": char_lora,
            "strength_model": dual_w, "strength_clip": dual_w,
        }}
        prompt["4b"] = {"class_type": "LoraLoader", "inputs": {
            "model": ["4", 0], "clip": ["4", 1],
            "lora_name": sec_char_lora,
            "strength_model": dual_w, "strength_clip": dual_w,
        }}
        cur_model, cur_clip = ["4b", 0], ["4b", 1]
        applied_char_w = f"{dual_w}+{dual_w}"
    elif has_p_lora:
        eff_w = round(min(ep08_w, 0.64 if regional_pair else 0.68), 2) if is_multi else ep08_w
        prompt["4"] = {"class_type": "LoraLoader", "inputs": {
            "model": cur_model, "clip": cur_clip,
            "lora_name": char_lora,
            "strength_model": eff_w, "strength_clip": eff_w,
        }}
        cur_model, cur_clip = ["4", 0], ["4", 1]
        applied_char_w = eff_w
    elif has_s_lora:
        eff_w = round(min(ep08_w, 0.64 if regional_pair else 0.68), 2) if is_multi else ep08_w
        prompt["4"] = {"class_type": "LoraLoader", "inputs": {
            "model": cur_model, "clip": cur_clip,
            "lora_name": sec_char_lora,
            "strength_model": eff_w, "strength_clip": eff_w,
        }}
        cur_model, cur_clip = ["4", 0], ["4", 1]
        applied_char_w = eff_w
    smooth_lora = _resolve_model_name(SMOOTH_LORA_NAME, choices) if smooth_w > 0 else ""
    if smooth_lora:
        prompt["5"] = {"class_type": "LoraLoader", "inputs": {
            "model": cur_model, "clip": cur_clip,
            "lora_name": smooth_lora,
            "strength_model": smooth_w, "strength_clip": smooth_w,
        }}
        cur_model, cur_clip = ["5", 0], ["5", 1]
        applied_smooth_w = smooth_w
    scenery_lora = _resolve_model_name(SCENERY_LORA_NAME, choices) if scenery_w > 0 else ""
    if scenery_lora:
        prompt["6"] = {"class_type": "LoraLoader", "inputs": {
            "model": cur_model, "clip": cur_clip,
            "lora_name": scenery_lora,
            "strength_model": scenery_w, "strength_clip": scenery_w,
        }}
        cur_model, cur_clip = ["6", 0], ["6", 1]
        applied_scenery_w = scenery_w
    # Optional per-style LoRA hook (gracefully auto-loads only if the LoRA file exists locally)
    try:
        _st_entry = next((s for s in load_styles().get("styles", []) if s.get("id") == style_id), None)
        if _st_entry and _st_entry.get("optional_style_lora"):
            _cands = _st_entry.get("optional_style_lora")
            if isinstance(_cands, str):
                _cands = [_cands]
            _opt_w = float(_st_entry.get("optional_style_lora_strength", 0.80))
            for _cand_lora in _cands:
                _cand_lora = _resolve_model_name(_cand_lora, choices)
                if _cand_lora and _opt_w > 0:
                    prompt["6b"] = {"class_type": "LoraLoader", "inputs": {
                        "model": cur_model, "clip": cur_clip,
                        "lora_name": _cand_lora,
                        "strength_model": _opt_w, "strength_clip": _opt_w,
                    }}
                    cur_model, cur_clip = ["6b", 0], ["6b", 1]
                    break
    except Exception:
        pass

    prompt["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos_prompt, "clip": cur_clip}}
    prompt["8"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": cur_clip}}

    base_pos, base_neg = ["7", 0], ["8", 0]
    regional_label = ""
    if regional_pair:
        regional_label = regional_pair["side_label"] + ("·Hook隔离" if use_regional_hooks else "")
        base_pos, base_neg = _attach_regional_lr_conditioning(
            prompt, cur_clip, width, height, regional_pair,
            left_lora=reg_left_lora, left_lora_w=reg_left_w,
            right_lora=reg_right_lora, right_lora_w=reg_right_w,
            model_only_lora=False, use_hooks=hooks_avail,
        )

    pass1_pos, pass1_neg = base_pos, base_neg
    cn_active = False
    cn_source = ""
    cn_softened = ""
    cn_type = "depth" if str(pose_cn_type).lower() == "depth" else "openpose"
    if use_pose_cn:
        os.makedirs(COMFY_INPUT_DIR, exist_ok=True)
        skel_ready = None
        atlas_path = get_pose_atlas_thumb_path(pose_atlas_thumb) if pose_atlas_thumb else ""

        def _prep_atlas_to_comfy(dst_fname):
            im = Image.open(atlas_path).convert("RGB")
            # Upscale cleanly so DWPreprocessor / DepthAnything gets sharp limb geometry
            target_h = max(768, min(1216, int(height)))
            if im.height < target_h:
                scale = target_h / float(max(1, im.height))
                im = im.resize((max(64, int(im.width * scale)), target_h), Image.LANCZOS)
            im.save(os.path.join(COMFY_INPUT_DIR, dst_fname), "PNG")
            return dst_fname

        if cn_type == "depth":
            if atlas_path:
                raw_name = _prep_atlas_to_comfy("web8199_active_atlas_depth.png")
                prompt["30a"] = {"class_type": "LoadImage", "inputs": {"image": raw_name}}
                prompt["30"] = {
                    "class_type": "DepthAnythingPreprocessor",
                    "inputs": {
                        "image": ["30a", 0],
                        "ckpt_name": "depth_anything_vitl14.pth",
                        "resolution": max(int(width), int(height)),
                    },
                }
                skel_ready = ["30", 0]
                cn_source = "atlas"
            elif pose_ref_b64:
                raw_bytes = _decode_b64_img(pose_ref_b64)
                if raw_bytes:
                    raw_name = "web8199_active_depth_raw.png"
                    Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(os.path.join(COMFY_INPUT_DIR, raw_name), "PNG")
                    prompt["30a"] = {"class_type": "LoadImage", "inputs": {"image": raw_name}}
                    prompt["30"] = {
                        "class_type": "DepthAnythingPreprocessor",
                        "inputs": {
                            "image": ["30a", 0],
                            "ckpt_name": "depth_anything_vitl14.pth",
                            "resolution": max(int(width), int(height)),
                        },
                    }
                    skel_ready = ["30", 0]
                    cn_source = "ref"
        else:
            if pose_skeleton_file:
                src_skel = os.path.join(POSE_SKELETON_DIR, os.path.basename(pose_skeleton_file))
                if not os.path.isfile(src_skel) and studio_packs:
                    src_skel = studio_packs.find_pack_skeleton_path(pose_skeleton_file) or src_skel
                if os.path.isfile(src_skel):
                    dst_name = "web8199_active_pose_skel.png"
                    with open(src_skel, "rb") as sf, open(os.path.join(COMFY_INPUT_DIR, dst_name), "wb") as df:
                        df.write(sf.read())
                    prompt["30"] = {"class_type": "LoadImage", "inputs": {"image": dst_name}}
                    skel_ready = ["30", 0]
                    cn_source = "skeleton"
            if skel_ready is None and atlas_path:
                raw_name = _prep_atlas_to_comfy("web8199_active_atlas_pose.png")
                prompt["30a"] = {"class_type": "LoadImage", "inputs": {"image": raw_name}}
                # For duo 3D mannequins, disable hand/face stick extraction so DWPreprocessor transfers natural body layout without rigid doll heads/fingers
                dw_detail = "disable" if is_multi else "enable"
                prompt["30"] = {
                    "class_type": "DWPreprocessor",
                    "inputs": {
                        "image": ["30a", 0],
                        "detect_hand": dw_detail, "detect_body": "enable", "detect_face": dw_detail,
                        "resolution": max(int(width), int(height)),
                        "bbox_detector": "yolox_l.onnx",
                        "pose_estimator": "dw-ll_ucoco_384.onnx",
                    },
                }
                skel_ready = ["30", 0]
                cn_source = "atlas"
            if skel_ready is None and pose_ref_b64:
                raw_bytes = _decode_b64_img(pose_ref_b64)
                if raw_bytes:
                    raw_name = "web8199_active_pose_raw.png"
                    Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(os.path.join(COMFY_INPUT_DIR, raw_name), "PNG")
                    prompt["30a"] = {"class_type": "LoadImage", "inputs": {"image": raw_name}}
                    prompt["30"] = {
                        "class_type": "DWPreprocessor",
                        "inputs": {
                            "image": ["30a", 0],
                            "detect_hand": "enable", "detect_body": "enable", "detect_face": "enable",
                            "resolution": max(int(width), int(height)),
                            "bbox_detector": "yolox_l.onnx",
                            "pose_estimator": "dw-ll_ucoco_384.onnx",
                        },
                    }
                    skel_ready = ["30", 0]
                    cn_source = "ref"
        if skel_ready is not None:
            eff_cn_str = float(pose_cn_strength)
            eff_cn_end = float(pose_cn_end)
            if is_multi and cn_source == "atlas":
                # Auto-soften duo 3D mannequin ControlNet so early steps place bodies while mid/late steps draw fluid anime anatomy & contact
                max_s, max_e = (0.50, 0.46) if cn_type == "depth" else (0.52, 0.48)
                eff_cn_str = round(min(eff_cn_str, max_s), 2)
                eff_cn_end = round(min(eff_cn_end, max_e), 2)
                cn_softened = f"{eff_cn_str}/{eff_cn_end}"
            elif is_multi and cn_source == "skeleton":
                eff_cn_str = round(min(eff_cn_str, 0.56), 2)
                eff_cn_end = round(min(eff_cn_end, 0.54), 2)
                cn_softened = f"{eff_cn_str}/{eff_cn_end}"
            prompt["31"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": CONTROLNET_UNION_NAME}}
            prompt["32"] = {"class_type": "SetUnionControlNetType", "inputs": {"control_net": ["31", 0], "type": cn_type}}
            prompt["33"] = {
                "class_type": "ControlNetApplyAdvanced",
                "inputs": {
                    "positive": base_pos, "negative": base_neg,
                    "control_net": ["32", 0], "image": skel_ready,
                    "strength": eff_cn_str,
                    "start_percent": 0.0,
                    "end_percent": eff_cn_end,
                    "vae": ["1", 2],
                },
            }
            pass1_pos, pass1_neg = ["33", 0], ["33", 1]
            cn_active = cn_type

    eff_denoise = max(0.12, min(1.0, float(denoise if denoise is not None else 1.0)))
    i2i_staged = _stage_i2i_input_image(init_image_path, int(width), int(height)) if (init_image_path and eff_denoise < 0.99) else ""
    if i2i_staged:
        prompt["14a"] = {"class_type": "LoadImage", "inputs": {"image": i2i_staged}}
        prompt["14"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["14a", 0], "vae": ["1", 2]}}
    else:
        prompt["14"] = {"class_type": "EmptyLatentImage", "inputs": {"width": int(width), "height": int(height), "batch_size": 1}}
        eff_denoise = 1.0
    q_low = str(quality_mode or "draft").strip().lower()
    sdxl_steps = 20 if q_low in ("turbo", "fast") else (24 if q_low == "draft" else 28)
    prompt["15"] = {"class_type": "KSampler", "inputs": {
        "model": cur_model, "seed": seed, "steps": sdxl_steps, "cfg": 5.0,
        "sampler_name": "euler", "scheduler": "normal",
        "positive": pass1_pos, "negative": pass1_neg, "latent_image": ["14", 0], "denoise": round(eff_denoise, 3),
    }}

    face_detailer_used = False
    if q_low in ("draft", "turbo", "fast"):
        prompt["16"] = {"class_type": "VAEDecode", "inputs": {"samples": ["15", 0], "vae": ["1", 2]}}
        prefix_1k = "Web8199_Turbo" if q_low in ("turbo", "fast") else "Web8199_Draft"
        prompt["26"] = {"class_type": "SaveImage", "inputs": {"images": ["16", 0], "filename_prefix": prefix_1k}}
    else:
        prompt["16a"] = {"class_type": "VAEDecode", "inputs": {"samples": ["15", 0], "vae": ["1", 2]}}
        prompt["20a"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["16a", 0], "upscale_method": "lanczos", "scale_by": 1.5}}
        prompt["20"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20a", 0], "vae": ["1", 2]}}
        prompt["22"] = {"class_type": "KSampler", "inputs": {
            "model": cur_model, "seed": (seed + 1) % (2**48), "steps": 18, "cfg": 4.8,
            "sampler_name": "euler", "scheduler": "normal",
            "positive": base_pos, "negative": base_neg, "latent_image": ["20", 0], "denoise": 0.35,
        }}
        prompt["23"] = {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": ["1", 2]}}
        caps = snapshot["nodes"]
        has_fd = bool(caps.get("FaceDetailer") and caps.get("UltralyticsDetectorProvider"))
        yolo_ok = _installed_model("bbox/face_yolov8m.pt", "ultralytics")
        if has_fd and yolo_ok:
            # In regional dual-char mode, NEVER feed mixed global ["7", 0] to FaceDetailer (it would blend both faces into one!).
            # Use character-neutral face quality prompt + gentler denoise (0.24) to sharpen eyes while preserving each girl's identity.
            if regional_pair:
                prompt["25p"] = {"class_type": "CLIPTextEncode", "inputs": {"text": regional_pair["face_pos"], "clip": cur_clip}}
                fd_pos_ref = ["25p", 0]
                fd_denoise = 0.24
            else:
                fd_pos_ref = ["7", 0]
                fd_denoise = 0.36
            prompt["24"] = {"class_type": "UltralyticsDetectorProvider", "inputs": {"model_name": "bbox/face_yolov8m.pt"}}
            prompt["25"] = {"class_type": "FaceDetailer", "inputs": {
                "image": ["23", 0], "model": cur_model, "clip": cur_clip, "vae": ["1", 2],
                "guide_size": 512, "guide_size_for": True, "max_size": 768,
                "seed": (seed + 2) % (2**48), "steps": 20, "cfg": 4.8,
                "sampler_name": "euler", "scheduler": "normal",
                "positive": fd_pos_ref, "negative": ["8", 0],
                "denoise": fd_denoise, "feather": 5, "noise_mask": True, "force_inpaint": True,
                "bbox_threshold": 0.45, "bbox_dilation": 10, "bbox_crop_factor": 3.0,
                "sam_detection_hint": "center-1", "sam_dilation": 0, "sam_threshold": 0.93,
                "sam_bbox_expansion": 0, "sam_mask_hint_threshold": 0.7,
                "sam_mask_hint_use_negative": "False", "drop_size": 10,
                "bbox_detector": ["24", 0], "wildcard": "", "cycle": 1,
                "inpaint_model": False, "noise_mask_feather": 20,
                "tiled_encode": False, "tiled_decode": False,
            }}
            prompt["26"] = {"class_type": "SaveImage", "inputs": {"images": ["25", 0], "filename_prefix": "Web8199_2K"}}
            face_detailer_used = True
        else:
            prompt["26"] = {"class_type": "SaveImage", "inputs": {"images": ["23", 0], "filename_prefix": "Web8199_2K"}}

    result = prompt, seed, {
        "ep08": applied_char_w,
        "char_lora": applied_char_w,
        "smooth": applied_smooth_w,
        "scenery": applied_scenery_w,
        "pose_cn": cn_active,
        "pose_cn_source": cn_source,
        "pose_cn_softened": cn_softened,
        "prediction": "v_prediction" if use_vpred else "eps",
        "face_detailer": face_detailer_used,
        "regional_split": regional_label,
        "anti_bleed": anti_bleed_labels,
    }
    return regions.finish(result, layout, regional_pair, (char_lora, sec_char_lora), width, height)


_STUDIO_WS_CLIENT_ID = f"studio8199_{os.getpid()}_{random.randint(1000, 9999)}"
_COMFY_WS_LOCK = threading.Lock()
_COMFY_WS_STARTED = False
_COMFY_LIVE_PROGRESS = {
    "prompt_id": "",
    "node": "",
    "value": 0,
    "max": 0,
    "pct": 0,
    "label": "",
    "preview_seq": 0,
    "preview_bytes": b"",
    "preview_mime": "image/jpeg",
    "updated_at": 0.0,
}


def _compute_live_progress_pct(node_id, val, max_v, quality_mode, has_fd, is_anima=False):
    frac = max(0.0, min(1.0, float(val) / float(max_v))) if max_v and max_v > 0 else 0.0
    nid = str(node_id or "")
    if quality_mode != "2k" or is_anima:
        return f"去噪采样 {val}/{max_v}", int(round(12 + frac * 83))
    if nid == "22":
        end_p = 78 if has_fd else 95
        return f"② 高清重绘 {val}/{max_v}", int(round(48 + frac * (end_p - 48)))
    if nid == "25":
        return f"③ 面部精修 {val}/{max_v}", int(round(78 + frac * 18))
    return f"① 构图去噪 {val}/{max_v}", int(round(12 + frac * 35))


def _ws_recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("WebSocket closed")
        buf.extend(chunk)
    return bytes(buf)


def _ws_send_frame(sock, opcode, payload=b""):
    mask_key = os.urandom(4)
    length = len(payload)
    hdr = bytearray([0x80 | (opcode & 0x0F)])
    if length < 126:
        hdr.append(0x80 | length)
    elif length < 65536:
        hdr.append(0x80 | 126)
        hdr.extend(struct.pack("!H", length))
    else:
        hdr.append(0x80 | 127)
        hdr.extend(struct.pack("!Q", length))
    hdr.extend(mask_key)
    masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    sock.sendall(bytes(hdr) + masked)


def _handle_comfy_ws_json(msg):
    mtype = msg.get("type")
    d = msg.get("data") or {}
    with _COMFY_JOB_LOCK:
        job = dict(_COMFY_LAST_JOB)
    active_pid = job.get("prompt_id") or ""
    msg_pid = d.get("prompt_id") or ""
    if active_pid and msg_pid and msg_pid != active_pid:
        return
    qmode = job.get("quality_mode", "draft")
    has_fd = bool(job.get("face_detailer", False))
    is_anima = bool(job.get("is_anima", False))
    now = time.time()

    if mtype == "progress" and int(d.get("max") or 0) > 0:
        val = int(d.get("value") or 0)
        mx = int(d.get("max") or 1)
        nid = str(d.get("node") or "")
        lbl, pct = _compute_live_progress_pct(nid, val, mx, qmode, has_fd, is_anima=is_anima)
        with _COMFY_JOB_LOCK:
            _COMFY_LIVE_PROGRESS.update({
                "prompt_id": msg_pid or active_pid,
                "node": nid,
                "value": val,
                "max": mx,
                "pct": pct,
                "label": lbl,
                "updated_at": now,
            })
    elif mtype == "progress_state" and isinstance(d.get("nodes"), dict):
        for nid, nd in d["nodes"].items():
            if not isinstance(nd, dict):
                continue
            mx = int(nd.get("max") or 0)
            val = int(nd.get("value") or 0)
            if nd.get("state") == "running" and mx > 0:
                lbl, pct = _compute_live_progress_pct(str(nid), val, mx, qmode, has_fd, is_anima=is_anima)
                with _COMFY_JOB_LOCK:
                    _COMFY_LIVE_PROGRESS.update({
                        "prompt_id": msg_pid or active_pid,
                        "node": str(nid),
                        "value": val,
                        "max": mx,
                        "pct": pct,
                        "label": lbl,
                        "updated_at": now,
                    })
                break
    elif mtype == "executing":
        node = d.get("node")
        with _COMFY_JOB_LOCK:
            cur_pct = int(_COMFY_LIVE_PROGRESS.get("pct") or 0)
            if node is None:
                _COMFY_LIVE_PROGRESS.update({
                    "prompt_id": msg_pid or active_pid,
                    "node": "",
                    "pct": 100,
                    "label": "保存成图",
                    "updated_at": now,
                })
            else:
                nid = str(node)
                if nid in ("1", "2", "3", "4", "4b", "5", "6"):
                    lbl, pct = f"加载模型/LoRA (#{nid})", max(cur_pct, 7)
                elif nid in ("7", "8"):
                    lbl, pct = "编码提示词", max(cur_pct, 10)
                elif nid in ("30a", "30", "31", "32", "33"):
                    lbl, pct = "应用 ControlNet 锁姿", max(cur_pct, 10)
                elif nid in ("15",):
                    lbl, pct = "开始去噪采样", max(cur_pct, 11)
                elif nid in ("16",):
                    lbl, pct = "VAE 图像解码", max(cur_pct, 95 if (qmode != "2k" or is_anima) else 46)
                elif nid in ("20", "20a", "21", "22"):
                    lbl, pct = ("② 2x 超分放大" if is_anima else "② 高清重绘"), max(cur_pct, 96 if is_anima else 48)
                elif nid in ("24", "25"):
                    lbl, pct = "③ 面部精修", max(cur_pct, 78)
                elif nid in ("26",):
                    lbl, pct = "保存成图", max(cur_pct, 98)
                else:
                    lbl, pct = f"执行节点 #{nid}", max(cur_pct, 8)
                _COMFY_LIVE_PROGRESS.update({
                    "prompt_id": msg_pid or active_pid,
                    "node": nid,
                    "pct": pct,
                    "label": lbl,
                    "updated_at": now,
                })


def _comfy_ws_bridge_loop():
    parsed = urllib.parse.urlparse(COMFY_URL)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    while True:
        sock = None
        try:
            sock = socket.create_connection((host, port), timeout=10)
            sock.settimeout(30.0)
            ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
            req = (
                f"GET /ws?clientId={urllib.parse.quote(_STUDIO_WS_CLIENT_ID)} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {ws_key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            sock.sendall(req.encode("ascii"))
            hdr_buf = bytearray()
            while b"\r\n\r\n" not in hdr_buf:
                ch = sock.recv(1024)
                if not ch:
                    raise ConnectionError("Handshake EOF")
                hdr_buf.extend(ch)
                if len(hdr_buf) > 16384:
                    raise ConnectionError("Handshake too large")
            status_line = hdr_buf.split(b"\r\n", 1)[0].decode("ascii", "ignore")
            if "101" not in status_line:
                raise ConnectionError(f"WS handshake rejected: {status_line}")

            # Handle any trailing bytes already received after HTTP header
            sep_idx = hdr_buf.index(b"\r\n\r\n") + 4
            leftover = bytearray(hdr_buf[sep_idx:])

            def _read_n(n):
                if len(leftover) >= n:
                    out = bytes(leftover[:n])
                    del leftover[:n]
                    return out
                out = bytes(leftover)
                leftover.clear()
                return out + _ws_recv_exact(sock, n - len(out))

            sock.settimeout(60.0)
            frag_opcode = None
            frag_chunks = []
            while True:
                try:
                    b1, b2 = _read_n(2)
                except socket.timeout:
                    _ws_send_frame(sock, 0x9, b"hb")
                    continue
                fin = (b1 & 0x80) != 0
                opcode = b1 & 0x0F
                masked = (b2 & 0x80) != 0
                plen = b2 & 0x7F
                if plen == 126:
                    plen = struct.unpack("!H", _read_n(2))[0]
                elif plen == 127:
                    plen = struct.unpack("!Q", _read_n(8))[0]
                mkey = _read_n(4) if masked else b""
                data = _read_n(plen) if plen > 0 else b""
                if masked:
                    data = bytes(b ^ mkey[i % 4] for i, b in enumerate(data))

                if opcode == 0x8:  # close
                    break
                if opcode == 0x9:  # ping
                    _ws_send_frame(sock, 0xA, data[:125])
                    continue
                if opcode == 0xA:  # pong
                    continue

                if opcode in (0x1, 0x2):
                    if fin:
                        msg_op, full_data = opcode, data
                    else:
                        frag_opcode = opcode
                        frag_chunks = [data]
                        continue
                elif opcode == 0x0 and frag_opcode is not None:
                    frag_chunks.append(data)
                    if not fin:
                        continue
                    msg_op = frag_opcode
                    full_data = b"".join(frag_chunks)
                    frag_opcode = None
                    frag_chunks = []
                else:
                    continue

                if msg_op == 0x1:
                    try:
                        _handle_comfy_ws_json(json.loads(full_data.decode("utf-8", "ignore")))
                    except Exception:
                        pass
                elif msg_op == 0x2 and len(full_data) > 8:
                    try:
                        ev_type, img_type = struct.unpack(">II", full_data[:8])
                        if ev_type == 1:
                            mime = "image/png" if img_type == 2 else "image/jpeg"
                            with _COMFY_JOB_LOCK:
                                _COMFY_LIVE_PROGRESS["preview_bytes"] = full_data[8:]
                                _COMFY_LIVE_PROGRESS["preview_mime"] = mime
                                _COMFY_LIVE_PROGRESS["preview_seq"] = int(_COMFY_LIVE_PROGRESS.get("preview_seq") or 0) + 1
                                _COMFY_LIVE_PROGRESS["updated_at"] = time.time()
                    except Exception:
                        pass
        except Exception:
            time.sleep(2.0)
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass


def _ensure_comfy_ws_bridge():
    global _COMFY_WS_STARTED
    with _COMFY_WS_LOCK:
        if _COMFY_WS_STARTED:
            return
        _COMFY_WS_STARTED = True
        threading.Thread(target=_comfy_ws_bridge_loop, name="comfy-ws-bridge", daemon=True).start()


def comfy_submit_prompt(prompt_dict, client_id="", extra_pnginfo=None):
    _ensure_comfy_ws_bridge()
    if STUDIO_CONFIG.get("unload_ollama_before_render", True):
        unload_ollama_vram()
    payload = {"prompt": prompt_dict, "client_id": _STUDIO_WS_CLIENT_ID}
    if extra_pnginfo:
        payload["extra_data"] = {"extra_pnginfo": extra_pnginfo}
    req = urllib.request.Request(
        f"{COMFY_URL}/prompt",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with _urlopen_local(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            err_body = e.read().decode("utf-8", "ignore")
            err_json = json.loads(err_body)
            parts = []
            top_msg = (err_json.get("error") or {}).get("message") or ""
            if top_msg:
                parts.append(top_msg)
            node_errs = err_json.get("node_errors") or {}
            for nid, ne in list(node_errs.items())[:3]:
                ct = ne.get("class_type", nid)
                msgs = [x.get("details") or x.get("message") or "" for x in (ne.get("errors") or [])]
                parts.append(f"[{ct}] {'; '.join(m for m in msgs if m)}")
            detail = " | ".join(p for p in parts if p) or err_body[:240]
        except Exception:
            detail = str(e)
        finally:
            e.close()
        raise RuntimeError(f"ComfyUI 拒绝工作流 (HTTP {e.code})：{detail}")
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError("无法确认 ComfyUI 是否已接收任务。请检查服务连接和队列，确认未入队后再重试。") from exc


_COMFY_JOB_LOCK = threading.Lock()
_COMFY_LAST_JOB = {
    "prompt_id": "",
    "client_id": "",
    "seed": 0,
    "quality_mode": "draft",
    "face_detailer": False,
    "is_anima": False,
    "meta_badge": "",
    "started_at": 0.0,
    "cancelled": False,
}


def _record_comfy_job(prompt_id, client_id="", seed=0, quality_mode="draft", face_detailer=False, meta_badge="", is_anima=False):
    with _COMFY_JOB_LOCK:
        _COMFY_LAST_JOB.update({
            "prompt_id": str(prompt_id or ""),
            "client_id": str(client_id or ""),
            "seed": int(seed or 0),
            "quality_mode": str(quality_mode or "draft"),
            "face_detailer": bool(face_detailer),
            "is_anima": bool(is_anima),
            "meta_badge": str(meta_badge or ""),
            "started_at": time.time(),
            "cancelled": False,
        })
        _COMFY_LIVE_PROGRESS.update({
            "prompt_id": str(prompt_id or ""),
            "node": "",
            "value": 0,
            "max": 0,
            "pct": 5,
            "label": "提交至 ComfyUI",
            "preview_bytes": b"",
            "updated_at": time.time(),
        })


def comfy_interrupt(clear_queue=False):
    """Immediately interrupt the active ComfyUI render and optionally clear pending queue."""
    with _COMFY_JOB_LOCK:
        _COMFY_LAST_JOB["cancelled"] = True
    errors = []
    try:
        req = urllib.request.Request(
            f"{COMFY_URL}/interrupt",
            data=b"{}",
            headers={"Content-Type": "application/json"},
        )
        with _urlopen_local(req, timeout=5) as r:
            r.read()
    except Exception as e:
        errors.append(f"interrupt: {e}")
    if clear_queue:
        try:
            req_q = urllib.request.Request(
                f"{COMFY_URL}/queue",
                data=json.dumps({"clear": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with _urlopen_local(req_q, timeout=5) as r:
                r.read()
        except Exception as e:
            errors.append(f"clear_queue: {e}")
    if errors:
        raise RuntimeError("；".join(errors))
    return {"ok": True, "interrupted": True, "cleared_queue": bool(clear_queue)}


def _get_live_progress_snapshot(prompt_id=""):
    with _COMFY_JOB_LOCK:
        lp = dict(_COMFY_LIVE_PROGRESS)
    if prompt_id and lp.get("prompt_id") and lp["prompt_id"] != prompt_id:
        return {}
    return {
        "progress_pct": int(lp.get("pct") or 0),
        "progress_label": lp.get("label") or "",
        "progress_value": int(lp.get("value") or 0),
        "progress_max": int(lp.get("max") or 0),
        "progress_node": lp.get("node") or "",
        "preview_seq": int(lp.get("preview_seq") or 0) if lp.get("preview_bytes") else 0,
    }


def comfy_get_active_job():
    """Inspect ComfyUI live queue + last tracked job so workbench can seamlessly resume after navigation."""
    running, pending = comfy_get_queue()
    with _COMFY_JOB_LOCK:
        job = dict(_COMFY_LAST_JOB)
    pid = job.get("prompt_id") or ""
    if pid and (pid in running or pid in pending):
        out = {
            "active": True,
            "state": "running" if pid in running else "queued",
            "prompt_id": pid,
            "client_id": job.get("client_id", ""),
            "seed": job.get("seed", 0),
            "quality_mode": job.get("quality_mode", "draft"),
            "face_detailer": bool(job.get("face_detailer", False)),
            "meta_badge": job.get("meta_badge", ""),
            "started_at": job.get("started_at", 0.0),
            "queue_remaining": len(running) + len(pending),
        }
        out.update(_get_live_progress_snapshot(pid))
        return out
    if running or pending:
        ext_pid = running[0] if running else pending[0]
        return {
            "active": True,
            "state": "running" if running else "queued",
            "prompt_id": ext_pid,
            "client_id": "",
            "seed": 0,
            "quality_mode": "draft",
            "face_detailer": False,
            "meta_badge": "ComfyUI 后台渲染中",
            "started_at": 0.0,
            "queue_remaining": len(running) + len(pending),
        }
    if pid:
        try:
            st = comfy_check_status(pid)
            if st.get("done"):
                return {
                    "active": False,
                    "done": True,
                    "prompt_id": pid,
                    "seed": job.get("seed", 0),
                    "meta_badge": job.get("meta_badge", ""),
                    "interrupted": bool(st.get("interrupted") or job.get("cancelled")),
                    "error": st.get("error", ""),
                    "images": st.get("images") or [],
                }
        except Exception:
            pass
    return {"active": False, "queue_remaining": 0}


def comfy_check_status(prompt_id):
    with _urlopen_local(f"{COMFY_URL}/history/{prompt_id}", timeout=10) as r:
        hist = json.loads(r.read().decode("utf-8"))
    if prompt_id not in hist:
        running, pending = comfy_get_queue()
        prog = _get_live_progress_snapshot(prompt_id)
        if prompt_id in running:
            return {"done": False, "state": "running", **prog}
        if prompt_id in pending:
            return {"done": False, "state": "queued", **prog}
        with _COMFY_JOB_LOCK:
            job = dict(_COMFY_LAST_JOB)
        if job.get("prompt_id") == prompt_id:
            if job.get("cancelled"):
                return {"done": True, "interrupted": True, "images": []}
            if time.time() - float(job.get("started_at") or 0) < 3.0:
                return {"done": False, "state": "submitting", **prog}
        # Guard against TOCTOU race: job may have moved from queue_running -> history between the two HTTP calls!
        time.sleep(0.25)
        try:
            with _urlopen_local(f"{COMFY_URL}/history/{prompt_id}", timeout=10) as r2:
                hist = json.loads(r2.read().decode("utf-8"))
        except Exception:
            hist = {}
        if prompt_id not in hist:
            return {"done": True, "interrupted": True, "images": []}
    entry = hist[prompt_id]
    status_info = entry.get("status", {})
    msgs = status_info.get("messages") or []
    was_interrupted = any(isinstance(m, list) and m and m[0] == "execution_interrupted" for m in msgs)
    if was_interrupted:
        return {"done": True, "interrupted": True, "images": []}
    if status_info.get("status_str") == "error":
        return {"done": True, "error": "ComfyUI 渲染出错，请检查终端日志"}
    outputs = entry.get("outputs", {})
    images = []
    for node_id, out in outputs.items():
        for im in out.get("images", []):
            images.append(im)
    if not images:
        with _COMFY_JOB_LOCK:
            cancelled = (_COMFY_LAST_JOB.get("prompt_id") == prompt_id and _COMFY_LAST_JOB.get("cancelled"))
        if cancelled:
            return {"done": True, "interrupted": True, "images": []}
    return {"done": True, "images": images}


def _png_model_loras(graph, link):
    """Return upstream LoRAs in load order, ignoring unconnected nodes and cycles."""
    names, visited = [], set()
    while isinstance(link, list) and link and str(link[0]) not in visited:
        node_id = str(link[0])
        visited.add(node_id)
        node = graph.get(node_id)
        if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
            break
        inputs = node["inputs"]
        if node.get("class_type") in ("LoraLoader", "LoraLoaderModelOnly"):
            name = inputs.get("lora_name")
            if isinstance(name, str) and name and inputs.get("strength_model") != 0:
                names.append(name)
        link = inputs.get("model")
    return list(dict.fromkeys(reversed(names)))


def extract_comfy_png_meta(img_bytes):
    """Extract positive prompt, negative prompt, seed, width, height from a ComfyUI PNG."""
    im = Image.open(io.BytesIO(img_bytes))
    info = im.info or {}
    raw_prompt = info.get("prompt")
    if not raw_prompt:
        return {"found": False, "error": "该图片不含 ComfyUI 工作流元数据（仅原生 PNG 支持）"}
    try:
        graph = json.loads(raw_prompt)
    except Exception:
        return {"found": False, "error": "PNG 元数据解析失败"}

    pos_text, neg_text, seed, width, height = "", "", 0, 0, 0

    lora_names = []
    # 1. Try following KSampler positive/negative links first (most accurate)
    for nid, node in graph.items():
        ct = node.get("class_type", "")
        inp = node.get("inputs", {})
        if ct == "KSampler" and not pos_text:
            lora_names = _png_model_loras(graph, inp.get("model"))
            seed = inp.get("seed", 0) if isinstance(inp.get("seed"), int) else 0
            pos_ref = inp.get("positive")
            neg_ref = inp.get("negative")
            if isinstance(pos_ref, list) and str(pos_ref[0]) in graph:
                pnode = graph[str(pos_ref[0])]
                t = pnode.get("inputs", {}).get("text", "")
                if isinstance(t, str):
                    pos_text = t.strip()
            if isinstance(neg_ref, list) and str(neg_ref[0]) in graph:
                nnode = graph[str(neg_ref[0])]
                t = nnode.get("inputs", {}).get("text", "")
                if isinstance(t, str):
                    neg_text = t.strip()
        elif ct in ("EmptyLatentImage", "EmptyHunyuanLatentVideo") and not width:
            width = inp.get("width", 0)
            height = inp.get("height", 0)

    # 2. Fallback: scan CLIPTextEncode nodes if link was indirect
    if not pos_text:
        for nid, node in graph.items():
            if node.get("class_type") == "CLIPTextEncode":
                t = node.get("inputs", {}).get("text", "")
                if isinstance(t, str) and t.strip() and "lowres" not in t.lower()[:60]:
                    pos_text = t.strip()
                    break

    return {
        "found": bool(pos_text),
        "lora_names": lora_names,
        "positive": pos_text,
        "negative": neg_text,
        "seed": seed,
        "width": width,
        "height": height,
    }


def _decode_b64_img(data_url):
    if not data_url:
        return None
    raw = data_url.split(",", 1)[1] if "," in data_url else data_url
    return base64.b64decode(raw)


def _resize_for_vl_b64(img_bytes, max_side=560):
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("ascii")


_VISION_MODEL_RE = re.compile(
    r"(gemma3|vl\b|-vl|vision|minicpm-v|llava|moondream|pixtral|bakllava|internvl|cogvlm|mistral-small3\.1)",
    re.IGNORECASE,
)


def _is_vision_model(name):
    return bool(_VISION_MODEL_RE.search(str(name or "")))


OLLAMA_MODEL_CATALOG = [
    {
        "tier": "轻量 / 4–6GB 显存或纯 CPU",
        "desc": "轻薄本、核显或 4–6GB 入门独显首选，体积小、响应快",
        "models": [
            {"id": "qwen2.5:3b", "size": "1.9 GB", "vision": False, "note": "极速中文改词（纯文本）"},
            {"id": "gemma3:4b", "size": "3.3 GB", "vision": True, "note": "轻量多模态（看图 + 改词全能）"},
            {"id": "qwen2.5vl:3b", "size": "3.2 GB", "vision": True, "note": "轻量中文视觉反推与诊断"},
        ],
    },
    {
        "tier": "主流 8GB 显存（甜点推荐）",
        "desc": "RTX 3060 / 4060 / 4070 / 5070 8GB 全 GPU 流畅运行",
        "models": [
            {"id": "qwen2.5vl:7b", "size": "6.0 GB", "vision": True, "note": "8G 显存黄金多模态（看图 + 改词）"},
            {"id": "minicpm-v:8b", "size": "5.5 GB", "vision": True, "note": "高精度细节看图与中文诊断"},
            {"id": "qwen3:8b", "size": "5.2 GB", "vision": False, "note": "新一代强推理中文改词（纯文本）"},
            {"id": "qwen2.5:7b", "size": "4.7 GB", "vision": False, "note": "经典稳定纯文本改词"},
        ],
    },
    {
        "tier": "进阶 12–16GB 显存 / 8G+大内存接力",
        "desc": "指令遵循与画面诊断精度显著跃升（出图前自动释放显存）",
        "models": [
            {"id": "gemma3:12b", "size": "8.1 GB", "vision": True, "note": "多模态看图 + 精修综合最强"},
            {"id": "llama3.2-vision:11b", "size": "7.9 GB", "vision": True, "note": "英文 Danbooru 视觉理解强"},
            {"id": "qwen2.5:14b", "size": "9.0 GB", "vision": False, "note": "复杂长句指令拆解最强"},
        ],
    },
    {
        "tier": "旗舰 24GB+ 工作站 / 大统一内存 Mac",
        "desc": "RTX 3090 / 4090 / 5090 或 Apple Silicon 32GB+ 顶配体验",
        "models": [
            {"id": "gemma3:27b", "size": "17 GB", "vision": True, "note": "旗舰级多模态审片与提示词大师"},
            {"id": "qwen2.5vl:32b", "size": "21 GB", "vision": True, "note": "旗舰中文视觉理解"},
        ],
    },
]

_DL_LOCK = threading.Lock()
_DL_CANCEL_EVENT = threading.Event()
_DL_STATE = {
    "running": False,
    "kind": "",
    "target": "",
    "progress": 0,
    "detail": "",
    "error": "",
    "done": False,
    "cancelled": False,
}

# Whitelisted zero-foundation open-source SFW model catalog (verified non-gated HuggingFace paths)
STUDIO_SETUP_MODEL_CATALOG = [
    {
        "id": "ckpt_noobai_vpred",
        "tier": "required",
        "category": "checkpoint",
        "name": "NoobAI-XL V-Pred 1.0",
        "size_label": "~6.46 GB",
        "note": "默认首选二次元底模（Danbooru 词库理解最强，原生支持 V-Pred 高对比光影与双人构图）",
        "dest_kind": "checkpoints",
        "files": [
            {
                "label": "NoobAI-XL V-Pred 1.0 底模",
                "filename": "NoobAI-XL-Vpred-v1.0.safetensors",
                "hf_paths": ["Laxhar/noobai-XL-Vpred-1.0/resolve/main/NoobAI-XL-Vpred-v1.0.safetensors"],
            }
        ],
    },
    {
        "id": "ckpt_animagine_xl4",
        "tier": "required",
        "category": "checkpoint",
        "name": "Animagine XL 4.0",
        "size_label": "~6.46 GB",
        "note": "全年龄通用二次元底模（画面干净均衡、EPS 架构兼容性好，适合清爽日系插画）",
        "dest_kind": "checkpoints",
        "files": [
            {
                "label": "Animagine XL 4.0 底模",
                "filename": "animagine-xl-4.0-opt.safetensors",
                "hf_paths": [
                    "cagliostrolab/animagine-xl-4.0/resolve/main/animagine-xl-4.0-opt.safetensors",
                    "cagliostrolab/animagine-xl-4.0/resolve/main/animagine-xl-4.0.safetensors",
                ],
            }
        ],
    },
    {
        "id": "upscaler_anime_4x",
        "tier": "recommended",
        "category": "upscaler",
        "name": "RealESRGAN_x4plus_anime_6B",
        "size_label": "~17 MB",
        "note": "解锁「2K 高清精修」1.5× 动漫线稿高清放大（体积极小，强烈推荐）",
        "dest_kind": "upscalers",
        "files": [
            {
                "label": "4x 动漫高清放大器",
                "filename": "RealESRGAN_x4plus_anime_6B.pth",
                "hf_paths": [
                    "amd/realesrgan-x4plus-anime-6b/resolve/main/RealESRGAN_x4plus_anime_6B.pth",
                    "nateraw/real-esrgan/resolve/main/RealESRGAN_x4plus_anime_6B.pth",
                ],
            }
        ],
    },
    {
        "id": "yolo_face_v8m",
        "tier": "recommended",
        "category": "ultralytics",
        "name": "face_yolov8m.pt（人脸检测）",
        "size_label": "~52 MB",
        "note": "配合 Impact Pack 解锁「2K 自动修脸 (FaceDetailer)」，大幅提升远景与双人面部精细度",
        "dest_kind": "ultralytics",
        "files": [
            {
                "label": "YOLO 人脸检测权重",
                "filename": "face_yolov8m.pt",
                "hf_paths": ["Bingsu/adetailer/resolve/main/face_yolov8m.pt"],
            }
        ],
    },
    {
        "id": "camie_v2",
        "tier": "recommended",
        "category": "camie",
        "name": "Camie-Tagger v2（参考图反推）",
        "size_label": "~430 MB",
        "note": "0 显存 CPU 运行：拖入参考图秒级提取姿势/服设/外貌词条，解锁「拖图建卡」DIY 能力",
        "dest_kind": "camie",
        "files": [
            {
                "label": "Camie v2 词表元数据",
                "filename": "camie-tagger-v2-metadata.json",
                "hf_paths": ["Camais03/camie-tagger-v2/resolve/main/camie-tagger-v2-metadata.json"],
            },
            {
                "label": "Camie v2 ONNX 模型",
                "filename": "camie-tagger-v2.onnx",
                "hf_paths": ["Camais03/camie-tagger-v2/resolve/main/camie-tagger-v2.onnx"],
            },
        ],
    },
    {
        "id": "controlnet_union_promax",
        "tier": "recommended",
        "category": "controlnet",
        "name": "ControlNet Union ProMax (SDXL)",
        "size_label": "~2.5 GB",
        "note": "解锁 3D 人偶 / DWPose 骨架 / Depth 景深锁姿构图（自动重命名落盘至 controlnet 目录）",
        "dest_kind": "controlnet",
        "files": [
            {
                "label": "ControlNet Union ProMax",
                "filename": "controlnet-union-sdxl-1.0-promax.safetensors",
                "hf_paths": ["xinsir/controlnet-union-sdxl-1.0/resolve/main/diffusion_pytorch_model_promax.safetensors"],
            }
        ],
    },
]

STUDIO_SETUP_NODE_CATALOG = [
    {
        "id": "node_impact_pack",
        "name": "ComfyUI-Impact-Pack（2K 自动修脸）",
        "folder": "ComfyUI-Impact-Pack",
        "repo_url": "https://github.com/ltdrdata/ComfyUI-Impact-Pack.git",
        "check_nodes": ["FaceDetailer", "UltralyticsDetectorProvider"],
        "note": "解锁 2K 精修阶段的自动人脸重绘（未装时工作台会自动降级为纯高清放大不报错）",
    },
    {
        "id": "node_controlnet_aux",
        "name": "comfyui_controlnet_aux（骨架/景深提取）",
        "folder": "comfyui_controlnet_aux",
        "repo_url": "https://github.com/Fannovel16/comfyui_controlnet_aux.git",
        "check_nodes": ["DWPreprocessor", "DepthAnythingV2Preprocessor"],
        "note": "解锁拖入参考图时自动提取 DWPose 骨架与 Depth 深度图用于锁姿",
    },
]


def _setup_dest_dir(dest_kind):
    data_base = COMFY_DATA_ROOT if (COMFY_DATA_ROOT and os.path.isdir(COMFY_DATA_ROOT)) else COMFY_ROOT
    if dest_kind == "checkpoints":
        return os.path.join(data_base, "models", "checkpoints")
    if dest_kind == "upscalers":
        return os.path.join(data_base, "models", "upscale_models")
    if dest_kind == "ultralytics":
        return os.path.join(data_base, "models", "ultralytics", "bbox")
    if dest_kind == "controlnet":
        return COMFY_CONTROLNET_DIR
    if dest_kind == "camie":
        return os.path.dirname(os.path.abspath(CAMIE_ONNX_PATH))
    if dest_kind == "custom_nodes":
        return os.path.join(data_base, "custom_nodes")
    return data_base


def _resolve_setup_file_path(item, fspec):
    if item["id"] == "camie_v2":
        if fspec["filename"].endswith(".json"):
            return os.path.abspath(CAMIE_META_PATH)
        return os.path.abspath(CAMIE_ONNX_PATH)
    if item["id"] == "controlnet_union_promax":
        cn_name = CONTROLNET_UNION_NAME or fspec["filename"]
        if not cn_name.lower().endswith(".safetensors"):
            cn_name = fspec["filename"]
        return os.path.abspath(os.path.join(COMFY_CONTROLNET_DIR, cn_name))
    return os.path.abspath(os.path.join(_setup_dest_dir(item["dest_kind"]), fspec["filename"]))


def _is_comfy_root_valid(root_dir):
    if not root_dir or not os.path.isdir(root_dir):
        return False
    return (
        os.path.isfile(os.path.join(root_dir, "main.py"))
        or os.path.isdir(os.path.join(root_dir, "models", "checkpoints"))
        or os.path.isdir(os.path.join(root_dir, "models", "diffusion_models"))
    )


def _detect_comfy_python(root_dir, data_root=""):
    if not root_dir and not data_root:
        return ""
    roots = [r for r in (data_root, root_dir) if r]
    cands = []
    for r in roots:
        parent = os.path.dirname(os.path.abspath(r))
        cands.extend([
            os.path.join(r, ".venv", "Scripts", "python.exe"),
            os.path.join(r, "venv", "Scripts", "python.exe"),
            os.path.join(parent, "python_embeded", "python.exe"),
            os.path.join(parent, "venv", "Scripts", "python.exe"),
            os.path.join(parent, ".venv", "Scripts", "python.exe"),
            os.path.join(r, "venv", "bin", "python"),
            os.path.join(r, ".venv", "bin", "python"),
            os.path.join(parent, "venv", "bin", "python"),
            os.path.join(parent, ".venv", "bin", "python"),
        ])
    for p in cands:
        if os.path.isfile(p):
            return os.path.abspath(p)
    return ""


def _detect_comfy_desktop_executable():
    """Locate official ComfyUI Desktop launcher binary if installed."""
    cands = []
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        cands.extend([
            os.path.join(local_app, "Programs", "@comfyorgcomfyui-electron", "ComfyUI.exe"),
            os.path.join(local_app, "Programs", "ComfyUI", "ComfyUI.exe"),
            os.path.join(os.path.dirname(os.path.abspath(COMFY_ROOT)), "ComfyUI.exe") if COMFY_ROOT else "",
        ])
        for c in cands:
            if c and os.path.isfile(c):
                return os.path.abspath(c)
    elif sys.platform == "darwin":
        for c in ("/Applications/ComfyUI.app", os.path.expanduser("~/Applications/ComfyUI.app")):
            if os.path.isdir(c):
                return os.path.abspath(c)
    return ""


def _inspect_comfy_launch_capability():
    """Inspect whether local ComfyUI is installed and can be auto-started by Strategy A."""
    is_local = _is_localhost_url(COMFY_URL)
    root_valid = _is_comfy_root_valid(COMFY_ROOT) or _is_comfy_root_valid(COMFY_DATA_ROOT)
    desktop_exe = _detect_comfy_desktop_executable()
    comfy_py = _detect_comfy_python(COMFY_ROOT, COMFY_DATA_ROOT)
    main_py = os.path.join(COMFY_ROOT, "main.py") if COMFY_ROOT else ""
    main_exists = bool(main_py and os.path.isfile(main_py))
    inst_type = COMFY_INSTALL_TYPE or ("desktop" if desktop_exe else "standard")
    installed = bool(root_valid or desktop_exe)
    can_launch = bool(is_local and ((inst_type == "desktop" and desktop_exe) or (main_exists and comfy_py) or desktop_exe))
    return {
        "is_local": is_local,
        "comfy_root_valid": root_valid,
        "installed": installed,
        "desktop_exe": desktop_exe,
        "comfy_python": comfy_py,
        "main_py": main_py if main_exists else "",
        "install_type": inst_type,
        "can_launch": can_launch,
    }


def _get_comfy_launch_status(comfy_ok=False):
    cap = _inspect_comfy_launch_capability()
    if comfy_ok:
        if _COMFY_LAUNCH_STATE.get("state") == "starting":
            _COMFY_LAUNCH_STATE["state"] = "running"
            _COMFY_LAUNCH_STATE["message"] = "ComfyUI 已就绪"
        return "running"
    if not cap["is_local"]:
        return "remote"
    if not cap["installed"]:
        return "not_installed"
    st = str(_COMFY_LAUNCH_STATE.get("state") or "idle")
    if st == "starting":
        proc = _COMFY_LAUNCH_PROC
        if proc is not None and proc.poll() is not None:
            rc = proc.returncode
            _COMFY_LAUNCH_STATE["state"] = "failed"
            _COMFY_LAUNCH_STATE["error"] = f"进程提前退出 (code={rc})"
            _COMFY_LAUNCH_STATE["message"] = "ComfyUI 启动失败，请查看 comfy_autostart.log"
            return "failed"
        started_at = float(_COMFY_LAUNCH_STATE.get("started_at") or 0.0)
        if started_at and (time.time() - started_at) > 120.0:
            _COMFY_LAUNCH_STATE["state"] = "failed"
            _COMFY_LAUNCH_STATE["error"] = "启动等待超时 (>120s)"
            _COMFY_LAUNCH_STATE["message"] = "ComfyUI 启动耗时过长，请检查终端或 comfy_autostart.log"
            return "failed"
        return "starting"
    if st == "running":
        # ComfyUI was closed later in the session
        _COMFY_LAUNCH_STATE["state"] = "idle"
        return "idle"
    return st if st in ("idle", "failed") else "idle"


def _watch_comfy_startup(expect_desktop=False):
    global COMFY_URL
    deadline = time.time() + 90.0
    dmeta = _discover_comfy_desktop_meta() if expect_desktop else {}
    desktop_port = int(dmeta.get("port") or 8000) if expect_desktop else 8188
    while time.time() < deadline:
        time.sleep(2.0)
        if expect_desktop:
            probed_url, online, _ = _probe_comfy_url(COMFY_URL, desktop_port=desktop_port)
            if online and probed_url and probed_url != COMFY_URL:
                COMFY_URL = probed_url
        else:
            online = False
            try:
                with _urlopen_local(f"{COMFY_URL}/system_stats", timeout=0.9) as r:
                    online = (r.status == 200)
            except Exception:
                online = False
        if online:
            _HEALTH_CACHE["ts"] = 0.0
            _COMFY_CAPS_CACHE["ts"] = 0.0
            with _COMFY_LAUNCH_LOCK:
                _COMFY_LAUNCH_STATE["state"] = "running"
                _COMFY_LAUNCH_STATE["error"] = ""
                _COMFY_LAUNCH_STATE["message"] = "ComfyUI 已就绪"
            return
        proc = _COMFY_LAUNCH_PROC
        if not expect_desktop and proc is not None and proc.poll() is not None:
            rc = proc.returncode
            _HEALTH_CACHE["ts"] = 0.0
            with _COMFY_LAUNCH_LOCK:
                _COMFY_LAUNCH_STATE["state"] = "failed"
                _COMFY_LAUNCH_STATE["error"] = f"进程退出 (code={rc})"
                _COMFY_LAUNCH_STATE["message"] = "ComfyUI 启动失败，请查看 comfy_autostart.log"
            return


def launch_local_comfyui(reason="manual", force=False):
    """Non-blocking Strategy A background launcher for standard/portable ComfyUI and official Desktop."""
    global _COMFY_LAUNCH_PROC
    if reason == "startup" and not (AUTO_START_COMFY and IMAGE_ENGINE == "comfyui"):
        return {"ok": False, "state": "skipped", "message": "已跳过自动启动"}
    cap = _inspect_comfy_launch_capability()
    if not cap["is_local"]:
        return {"ok": False, "state": "remote", "message": "当前配置为远程 ComfyUI 地址，跳过本机拉起"}

    try:
        with _urlopen_local(f"{COMFY_URL}/system_stats", timeout=0.8) as r:
            if r.status == 200:
                _HEALTH_CACHE["ts"] = 0.0
                with _COMFY_LAUNCH_LOCK:
                    _COMFY_LAUNCH_STATE["state"] = "running"
                    _COMFY_LAUNCH_STATE["error"] = ""
                    _COMFY_LAUNCH_STATE["message"] = "ComfyUI 已在线"
                return {"ok": True, "state": "running", "already_running": True, "message": "ComfyUI 已在线"}
    except Exception:
        pass

    if not cap["installed"]:
        with _COMFY_LAUNCH_LOCK:
            _COMFY_LAUNCH_STATE["state"] = "not_installed"
            _COMFY_LAUNCH_STATE["error"] = ""
            _COMFY_LAUNCH_STATE["message"] = "未检测到本机 ComfyUI，请先安装或定位目录"
        return {
            "ok": False,
            "state": "not_installed",
            "installed": False,
            "message": "未检测到本机 ComfyUI，请先安装或定位目录",
        }

    with _COMFY_LAUNCH_LOCK:
        cur_state = _COMFY_LAUNCH_STATE.get("state")
        started_at = float(_COMFY_LAUNCH_STATE.get("started_at") or 0.0)
        if cur_state == "starting" and not force and (time.time() - started_at) < 90.0:
            proc_alive = (_COMFY_LAUNCH_PROC is None) or (_COMFY_LAUNCH_PROC.poll() is None)
            if proc_alive:
                return {
                    "ok": True,
                    "state": "starting",
                    "already_starting": True,
                    "pid": _COMFY_LAUNCH_STATE.get("pid"),
                    "message": "ComfyUI 正在后台启动中...",
                }

        use_desktop = bool((cap["install_type"] == "desktop" and cap["desktop_exe"]) or (not cap["main_py"] and cap["desktop_exe"]))
        if use_desktop:
            exe = cap["desktop_exe"]
            try:
                if sys.platform == "win32":
                    flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                    p = subprocess.Popen(
                        [exe],
                        cwd=os.path.dirname(exe),
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=flags,
                    )
                elif sys.platform == "darwin":
                    p = subprocess.Popen(["open", exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    p = subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                _COMFY_LAUNCH_PROC = p
                _COMFY_LAUNCH_STATE.update({
                    "state": "starting",
                    "pid": p.pid,
                    "started_at": time.time(),
                    "mode": "desktop",
                    "message": "正在后台拉起 ComfyUI Desktop...",
                    "error": "",
                    "log_path": "",
                })
                _HEALTH_CACHE["ts"] = 0.0
                threading.Thread(target=_watch_comfy_startup, kwargs={"expect_desktop": True}, daemon=True).start()
                return {"ok": True, "state": "starting", "mode": "desktop", "pid": p.pid, "message": "正在后台拉起 ComfyUI Desktop..."}
            except Exception as e:
                _COMFY_LAUNCH_STATE.update({"state": "failed", "error": str(e), "message": f"启动 ComfyUI Desktop 失败：{e}"})
                return {"ok": False, "state": "failed", "error": str(e), "message": f"启动 ComfyUI Desktop 失败：{e}"}

        if not cap["main_py"] or not cap["comfy_python"]:
            _COMFY_LAUNCH_STATE.update({
                "state": "idle",
                "error": "未找到 ComfyUI Python 环境或 main.py",
                "message": "已定位目录但缺少可用 Python / main.py，请手动启动或检查路径",
            })
            return {
                "ok": False,
                "state": "idle",
                "installed": True,
                "can_launch": False,
                "message": "已定位目录但缺少可用 Python / main.py，请手动启动",
            }

        cmd = [cap["comfy_python"], cap["main_py"]]
        extra_args = []
        if COMFY_LAUNCH_ARGS:
            try:
                extra_args = shlex.split(COMFY_LAUNCH_ARGS, posix=(sys.platform != "win32"))
            except Exception:
                extra_args = COMFY_LAUNCH_ARGS.split()
        parsed_cu = urllib.parse.urlparse(COMFY_URL)
        want_port = parsed_cu.port or 8188
        has_port_flag = any(t == "--port" or t.startswith("--port=") for t in extra_args)
        if want_port != 8188 and not has_port_flag:
            cmd.extend(["--port", str(want_port)])
        cmd.extend(extra_args)
        has_preview_flag = any(t == "--preview-method" or t.startswith("--preview-method=") for t in extra_args)
        if not has_preview_flag:
            cmd.extend(["--preview-method", "auto"])

        log_path = os.path.join(BASE_DIR, "comfy_autostart.log")
        try:
            log_fh = open(log_path, "wb")
            try:
                if sys.platform == "win32":
                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                    p = subprocess.Popen(
                        cmd,
                        cwd=COMFY_ROOT,
                        stdin=subprocess.DEVNULL,
                        stdout=log_fh,
                        stderr=subprocess.STDOUT,
                        creationflags=flags,
                    )
                else:
                    p = subprocess.Popen(
                        cmd,
                        cwd=COMFY_ROOT,
                        stdin=subprocess.DEVNULL,
                        stdout=log_fh,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
            finally:
                log_fh.close()
            _COMFY_LAUNCH_PROC = p
            _COMFY_LAUNCH_STATE.update({
                "state": "starting",
                "pid": p.pid,
                "started_at": time.time(),
                "mode": "standard",
                "message": "正在后台拉起本机 ComfyUI...",
                "error": "",
                "log_path": log_path,
            })
            _HEALTH_CACHE["ts"] = 0.0
            threading.Thread(target=_watch_comfy_startup, kwargs={"expect_desktop": False}, daemon=True).start()
            return {"ok": True, "state": "starting", "mode": "standard", "pid": p.pid, "message": "正在后台拉起本机 ComfyUI..."}
        except Exception as e:
            _COMFY_LAUNCH_STATE.update({"state": "failed", "error": str(e), "message": f"启动本机 ComfyUI 失败：{e}", "log_path": log_path})
            return {"ok": False, "state": "failed", "error": str(e), "message": f"启动本机 ComfyUI 失败：{e}"}


def update_comfy_autostart_config(body):
    global AUTO_START_COMFY
    enabled = bool((body or {}).get("auto_start_comfy", True))
    AUTO_START_COMFY = enabled
    STUDIO_CONFIG["auto_start_comfy"] = enabled
    _atomic_write_json(_studio_config_path(), STUDIO_CONFIG)
    _HEALTH_CACHE["ts"] = 0.0
    return {"ok": True, "auto_start_comfy": AUTO_START_COMFY}


def _refresh_runtime_model_globals():
    _reset_model_files()
    global CHECKPOINT_NAME, CONTROLNET_UNION_NAME, ANIMA_UPSCALE_NAME
    ckpt_dirs = _get_comfy_model_dirs("checkpoints")
    if not ckpt_dirs:
        ckpt_dirs = [os.path.join(COMFY_DATA_ROOT, "models", "checkpoints"), os.path.join(COMFY_DATA_ROOT, "models", "diffusion_models")]
    if not CHECKPOINT_NAME or not any(os.path.isfile(os.path.join(d, CHECKPOINT_NAME)) for d in ckpt_dirs):
        found_ck = _auto_find_model_file(
            ckpt_dirs,
            (".safetensors", ".ckpt"),
            preferred_keywords=("noobai", "illustrious", "animagine", "pony", "sdxl", "anima"),
        )
        if found_ck:
            CHECKPOINT_NAME = found_ck
    cn_dirs = _get_comfy_model_dirs("controlnet") or [COMFY_CONTROLNET_DIR]
    found_cn = _auto_find_model_file(
        cn_dirs,
        (".safetensors", ".pth"),
        preferred_keywords=("controlnet-union", "union", "promax"),
    )
    if found_cn:
        CONTROLNET_UNION_NAME = found_cn
    up_dirs = _get_comfy_model_dirs("upscale_models") or [os.path.join(COMFY_DATA_ROOT, "models", "upscale_models")]
    found_up = _auto_find_model_file(
        up_dirs,
        (".pth", ".safetensors", ".onnx"),
        preferred_keywords=("realesrgan_x4plus_anime", "realesrgan", "ultrasharp"),
    )
    if found_up:
        ANIMA_UPSCALE_NAME = found_up
    _HEALTH_CACHE["ts"] = 0.0
    _COMFY_CAPS_CACHE["ts"] = 0.0


def scan_and_configure_comfy(custom_root="", custom_url=""):
    global COMFY_ROOT, COMFY_DATA_ROOT, COMFY_INSTALL_TYPE, COMFY_INPUT_DIR, COMFY_OUTPUT_DIR, COMFY_CONTROLNET_DIR, COMFY_URL
    dmeta = _discover_comfy_desktop_meta()
    cands = []
    if custom_root and str(custom_root).strip():
        cands.append(os.path.abspath(os.path.expanduser(str(custom_root).strip())))
    cands.extend([
        COMFY_ROOT,
        os.path.join(BASE_DIR, "ComfyUI"),
        os.path.abspath(os.path.join(BASE_DIR, "..", "ComfyUI")),
        os.path.abspath(os.path.join(BASE_DIR, "..")),
        os.path.expanduser("~/ComfyUI"),
        os.path.expanduser("~/Documents/ComfyUI"),
    ])
    cands.extend(dmeta.get("candidates") or [])
    if sys.platform == "win32":
        for drv in ("D:", "C:", "E:"):
            cands.append(os.path.join(drv + "\\", "ComfyUI", "ComfyUI"))
            cands.append(os.path.join(drv + "\\", "ComfyUI"))
            cands.append(os.path.join(drv + "\\", "ComfyUI_windows_portable", "ComfyUI"))
    elif sys.platform == "darwin":
        cands.extend([
            os.path.expanduser("~/Documents/ComfyUI"),
            os.path.expanduser("~/Library/Application Support/ComfyUI"),
        ])

    found = ""
    for c in cands:
        if c and _is_comfy_root_valid(c):
            found = os.path.abspath(c)
            break

    url_in = str(custom_url or "").strip().rstrip("/")
    probe_target = url_in or COMFY_URL
    probed_url, probed_online, _ = _probe_comfy_url(probe_target, desktop_port=dmeta.get("port") or 8000)

    if not found and not (url_in or probed_online):
        return {"ok": False, "error": "未能自动定位到本机 ComfyUI 目录，请填写 ComfyUI 路径或先安装 ComfyUI Desktop / 整合包。", "diagnostics": build_setup_diagnostics()}

    if found:
        COMFY_ROOT = found
    data_root = found or COMFY_ROOT
    desktop_bp = dmeta.get("base_path") or ""
    is_desktop = bool(
        dmeta.get("found")
        and (
            (desktop_bp and os.path.isdir(desktop_bp))
            or ("comfy-desktop" in (found or "").lower())
            or ("comfyui-desktop" in (found or "").lower())
            or ("@comfyorgcomfyui-electron" in (found or "").lower())
        )
    )
    if desktop_bp and os.path.isdir(desktop_bp):
        data_root = os.path.abspath(desktop_bp)
    elif found and not os.path.isdir(os.path.join(found, "models")) and desktop_bp:
        data_root = desktop_bp

    COMFY_DATA_ROOT = data_root
    COMFY_INSTALL_TYPE = "desktop" if is_desktop else "standard"
    COMFY_INPUT_DIR = os.path.join(COMFY_DATA_ROOT, "input")
    COMFY_OUTPUT_DIR = os.path.join(COMFY_DATA_ROOT, "output")
    COMFY_CONTROLNET_DIR = os.path.join(COMFY_DATA_ROOT, "models", "controlnet")
    if url_in:
        COMFY_URL = url_in
    elif probed_online:
        COMFY_URL = probed_url

    _refresh_runtime_model_globals()

    cfg_path = _studio_config_path()
    cfg = dict(STUDIO_CONFIG)
    cfg["comfy_root"] = COMFY_ROOT
    cfg["comfy_url"] = COMFY_URL
    cfg["comfy_install_type"] = COMFY_INSTALL_TYPE
    if os.path.abspath(COMFY_DATA_ROOT) != os.path.abspath(COMFY_ROOT):
        cfg["comfy_data_root"] = COMFY_DATA_ROOT
    else:
        cfg.pop("comfy_data_root", None)
    if CHECKPOINT_NAME and not cfg.get("checkpoint_name") or cfg.get("checkpoint_name") == "auto":
        cfg["checkpoint_name"] = "auto"
    _atomic_write_json(cfg_path, cfg)
    STUDIO_CONFIG.update(cfg)
    return {"ok": True, "comfy_root": COMFY_ROOT, "comfy_data_root": COMFY_DATA_ROOT, "comfy_url": COMFY_URL, "diagnostics": build_setup_diagnostics()}


def build_setup_diagnostics():
    """Zero-foundation environment diagnostics covering ComfyUI Desktop/portable, checkpoints, models, custom nodes, and AI/Cloud engines."""
    global COMFY_URL
    dmeta = _discover_comfy_desktop_meta()
    comfy_root_valid = _is_comfy_root_valid(COMFY_ROOT) or _is_comfy_root_valid(COMFY_DATA_ROOT)
    probed_url, comfy_online, comfy_port = _probe_comfy_url(COMFY_URL, desktop_port=dmeta.get("port") or 8000)
    if comfy_online and probed_url and probed_url != COMFY_URL:
        COMFY_URL = probed_url

    ck_dirs = _get_comfy_model_dirs("checkpoints")
    if not ck_dirs:
        ck_dirs = [os.path.join(COMFY_DATA_ROOT, "models", "checkpoints"), os.path.join(COMFY_DATA_ROOT, "models", "diffusion_models")]
    ck_list = _model_files(ck_dirs, (".safetensors", ".ckpt"))
    has_any_ckpt = len(ck_list) > 0

    models_out = []
    missing_recommended = 0
    for item in STUDIO_SETUP_MODEL_CATALOG:
        f_paths = [_resolve_setup_file_path(item, fs) for fs in item["files"]]
        all_exist = all(os.path.isfile(p) and os.path.getsize(p) > 0 for p in f_paths)
        # Also recognize any equivalent model or renamed variant if user already has a custom filename
        alt_installed = False
        if not all_exist and item["id"] == "ckpt_noobai_vpred":
            if any(("noobai" in f.lower() and ("vpred" in f.lower() or "v-pred" in f.lower())) for f in ck_list):
                alt_installed = True
        elif not all_exist and item["id"] == "ckpt_animagine_xl4":
            if any(("animagine" in f.lower() and ("4.0" in f.lower() or "xl4" in f.lower() or "xl-4" in f.lower() or "v4" in f.lower())) for f in ck_list):
                alt_installed = True
        elif not all_exist and item["id"] == "upscaler_anime_4x":
            up_dir = _setup_dest_dir("upscalers")
            if _model_files([up_dir], (".pth", ".safetensors", ".onnx")):
                alt_installed = True
        elif not all_exist and item["id"] == "controlnet_union_promax":
            cn_dir = _setup_dest_dir("controlnet")
            if any("union" in f.lower() for f in _model_files([cn_dir], (".safetensors",))):
                alt_installed = True
        part_bytes = sum(os.path.getsize(p + ".part") for p in f_paths if os.path.isfile(p + ".part"))
        installed = bool(all_exist or alt_installed)
        if item["tier"] == "recommended" and not installed:
            missing_recommended += 1
        models_out.append({
            "id": item["id"],
            "tier": item["tier"],
            "category": item["category"],
            "name": item["name"],
            "size_label": item["size_label"],
            "note": item["note"],
            "dest_kind": item["dest_kind"],
            "dest_dir": _setup_dest_dir(item["dest_kind"]),
            "installed": installed,
            "resumable_mb": round(part_bytes / (1024 * 1024), 1) if (part_bytes > 0 and not installed) else 0.0,
        })

    # Inspect ComfyUI custom nodes (both live /object_info when online AND custom_nodes/ folder)
    live_nodes = set()
    if comfy_online:
        for nspec in STUDIO_SETUP_NODE_CATALOG:
            for cname in nspec["check_nodes"]:
                try:
                    with _urlopen_local(f"{COMFY_URL}/object_info/{urllib.parse.quote(cname)}", timeout=1.5) as r:
                        if r.status == 200:
                            obj = json.loads(r.read().decode("utf-8"))
                            if cname in obj:
                                live_nodes.add(cname)
                except Exception:
                    pass

    custom_nodes_dir = os.path.join(COMFY_DATA_ROOT if os.path.isdir(os.path.join(COMFY_DATA_ROOT, "custom_nodes")) else COMFY_ROOT, "custom_nodes")
    git_available = bool(shutil.which("git"))
    comfy_py = _detect_comfy_python(COMFY_ROOT, COMFY_DATA_ROOT)
    nodes_out = []
    missing_nodes = 0
    for nspec in STUDIO_SETUP_NODE_CATALOG:
        folder_exists = os.path.isdir(os.path.join(custom_nodes_dir, nspec["folder"]))
        loaded_live = any(cn in live_nodes for cn in nspec["check_nodes"])
        installed = bool(loaded_live or folder_exists)
        if not installed:
            missing_nodes += 1
        nodes_out.append({
            "id": nspec["id"],
            "name": nspec["name"],
            "folder": nspec["folder"],
            "repo_url": nspec["repo_url"],
            "note": nspec["note"],
            "installed": installed,
            "loaded_live": loaded_live,
            "needs_comfy_restart": bool(folder_exists and comfy_online and not loaded_live),
        })

    ollama_models = get_available_models()
    ollama_online = bool(ollama_models) or _check_ollama_alive()
    ai_meta = _get_ai_status_summary(ollama_models)
    img_cfg = get_image_api_config_public()
    cap = _inspect_comfy_launch_capability()
    launch_state = _get_comfy_launch_status(comfy_online)
    missing_required = (0 if comfy_root_valid else 1) + (0 if has_any_ckpt else 1)
    return {
        "ok": True,
        "platform": sys.platform,
        "pillow_installed": Image is not None,
        "numpy_installed": np is not None,
        "is_mps": _comfy_uses_mps(),
        "comfy_root": COMFY_ROOT,
        "comfy_data_root": COMFY_DATA_ROOT,
        "comfy_install_type": COMFY_INSTALL_TYPE,
        "comfy_root_valid": comfy_root_valid,
        "comfy_url": COMFY_URL,
        "comfy_port": comfy_port,
        "comfy_online": comfy_online,
        "comfy_installed": cap["installed"],
        "comfy_can_launch": cap["can_launch"],
        "comfy_launch_state": launch_state,
        "comfy_launch_message": str(_COMFY_LAUNCH_STATE.get("message") or ""),
        "auto_start_comfy": AUTO_START_COMFY,
        "comfy_python": comfy_py,
        "desktop_detected": bool(dmeta.get("found")),
        "extra_model_dirs_count": sum(len(_get_comfy_model_dirs(k)) for k in ("checkpoints", "loras", "controlnet", "upscale_models")),
        "image_bridge_url": f"http://127.0.0.1:{RUNTIME_BIND_PORT}/v1",
        "image_engine": img_cfg["image_engine"],
        "image_active_profile_id": img_cfg["image_active_profile_id"],
        "image_active_profile_name": img_cfg["image_active_profile_name"],
        "image_api_profiles": img_cfg["image_api_profiles"],
        "image_api_presets": img_cfg["image_api_presets"],
        "git_available": git_available,
        "checkpoints": ck_list[:30],
        "checkpoints_count": len(ck_list),
        "has_checkpoint": has_any_ckpt,
        "active_checkpoint": CHECKPOINT_NAME,
        "models": models_out,
        "nodes": nodes_out,
        "ollama_online": ollama_online,
        "ollama_models": ollama_models,
        "ollama_catalog": OLLAMA_MODEL_CATALOG,
        "ai_presets": AI_API_PRESETS,
        **ai_meta,
        "download": _get_dl_state(),
        "summary": {
            "ready_to_generate": bool(comfy_online and has_any_ckpt),
            "missing_required_count": missing_required,
            "missing_recommended_count": missing_recommended,
            "missing_node_count": missing_nodes,
        },
    }


def _download_file_resumable(urls, dst_path, label, progress_cb=None):
    """Download a single file with HTTP Range resume, fallback URLs, cancellation, and atomic rename."""
    os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)
    tmp_p = dst_path + ".part"
    last_err = None

    for url in urls:
        if _DL_CANCEL_EVENT.is_set():
            raise RuntimeError("CANCELLED")
        offset = os.path.getsize(tmp_p) if os.path.isfile(tmp_p) else 0
        headers = {"User-Agent": f"AnimePromptStudio/{APP_VERSION}"}
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                status = getattr(resp, "status", 200)
                if status == 206 and offset > 0:
                    mode = "ab"
                    content_range = resp.headers.get("Content-Range", "")
                    m_tot = re.search(r"/(\d+)$", content_range)
                    total = int(m_tot.group(1)) if m_tot else (offset + int(resp.headers.get("Content-Length") or 0))
                    got = offset
                else:
                    mode = "wb"
                    total = int(resp.headers.get("Content-Length") or 0)
                    got = 0
                with open(tmp_p, mode) as f:
                    while True:
                        if _DL_CANCEL_EVENT.is_set():
                            raise RuntimeError("CANCELLED")
                        chunk = resp.read(262144)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        if progress_cb:
                            progress_cb(got, total, label)
            if os.path.getsize(tmp_p) <= 0:
                raise RuntimeError("下载文件为空")
            os.replace(tmp_p, dst_path)
            return True
        except urllib.error.HTTPError as he:
            if he.code == 416 and offset > 0:
                # Local .part may already be complete or mismatched; reset and retry same URL once
                try:
                    os.remove(tmp_p)
                except Exception:
                    pass
                try:
                    req2 = urllib.request.Request(url, headers={"User-Agent": f"AnimePromptStudio/{APP_VERSION}"})
                    with urllib.request.urlopen(req2, timeout=60) as resp2:
                        total = int(resp2.headers.get("Content-Length") or 0)
                        got = 0
                        with open(tmp_p, "wb") as f2:
                            while True:
                                if _DL_CANCEL_EVENT.is_set():
                                    raise RuntimeError("CANCELLED")
                                chunk = resp2.read(262144)
                                if not chunk:
                                    break
                                f2.write(chunk)
                                got += len(chunk)
                                if progress_cb:
                                    progress_cb(got, total, label)
                    os.replace(tmp_p, dst_path)
                    return True
                except Exception as e2:
                    last_err = e2
                    continue
            last_err = he
        except Exception as e:
            if str(e) == "CANCELLED":
                raise
            last_err = e
    raise RuntimeError(f"{label} 下载失败：{last_err}")


def _start_setup_download(item_ids, use_mirror=True):
    cat_map = {x["id"]: x for x in STUDIO_SETUP_MODEL_CATALOG}
    req_ids = [item_ids] if isinstance(item_ids, str) else list(item_ids or [])
    items = []
    seen = set()
    for iid in req_ids:
        k = str(iid or "").strip()
        if k in cat_map and k not in seen:
            seen.add(k)
            items.append(cat_map[k])
    if not items:
        raise ValueError("未指定有效的官方白名单模型 ID")
    if any(it["dest_kind"] in ("checkpoints", "upscalers", "ultralytics", "controlnet") for it in items):
        if not _is_comfy_root_valid(COMFY_ROOT):
            raise RuntimeError("尚未定位到有效的 ComfyUI 目录，请先点击「自动扫描 ComfyUI」或填入本机 ComfyUI 路径。")

    with _DL_LOCK:
        if _DL_STATE["running"]:
            raise RuntimeError(f"当前正在下载「{_DL_STATE['target']}」，请先等待完成或点击取消")
        _DL_CANCEL_EVENT.clear()
        target_lbl = items[0]["name"] if len(items) == 1 else f"队列下载 ({len(items)} 项模型)"
        _DL_STATE.update({
            "running": True, "kind": "setup_model", "target": target_lbl,
            "progress": 1, "detail": f"准备下载 {target_lbl}（支持断点续传）...", "error": "", "done": False, "cancelled": False,
        })

    hosts = ["https://hf-mirror.com", "https://huggingface.co"] if use_mirror else ["https://huggingface.co", "https://hf-mirror.com"]

    def _worker():
        try:
            total_tasks = sum(len(it["files"]) for it in items)
            done_tasks = 0
            for it in items:
                for fs in it["files"]:
                    dst_p = _resolve_setup_file_path(it, fs)
                    urls = [f"{h}/{hp}" for h in hosts for hp in fs["hf_paths"]]
                    task_idx = done_tasks + 1

                    def _on_prog(got, total, lbl, _idx=task_idx, _tot_t=total_tasks):
                        mb_g = got / (1024 * 1024)
                        base_pct = int(((_idx - 1) / max(1, _tot_t)) * 100)
                        span_pct = 100.0 / max(1, _tot_t)
                        if total > 0:
                            mb_t = total / (1024 * 1024)
                            sub = min(1.0, got / float(total))
                            pct = max(1, min(99, int(base_pct + sub * span_pct)))
                            _set_dl_state(progress=pct, detail=f"[{_idx}/{_tot_t}] {lbl}: {mb_g:.1f} / {mb_t:.1f} MB")
                        else:
                            _set_dl_state(progress=max(2, base_pct + 5), detail=f"[{_idx}/{_tot_t}] {lbl}: {mb_g:.1f} MB")

                    _download_file_resumable(urls, dst_p, fs["label"], progress_cb=_on_prog)
                    done_tasks += 1

            _refresh_runtime_model_globals()
            _set_dl_state(
                running=False, progress=100,
                detail=f"✅ 已完成下载：{target_lbl}（已自动归位并刷新可用列表）",
                done=True, cancelled=False,
            )
        except Exception as e:
            if str(e) == "CANCELLED":
                _set_dl_state(
                    running=False, error="", done=False, cancelled=True,
                    detail="⏹ 已暂停/取消下载（已保留 .part 断点文件，下次点击可续传）",
                )
            else:
                _set_dl_state(running=False, error=str(e), detail="", done=False, cancelled=False)

    threading.Thread(target=_worker, daemon=True).start()
    return _get_dl_state()


def _cancel_setup_download():
    _DL_CANCEL_EVENT.set()
    with _DL_LOCK:
        if _DL_STATE["running"]:
            _DL_STATE["detail"] = "正在中止当前任务并保留断点..."
    return _get_dl_state()


def _start_node_install(node_id):
    nmap = {x["id"]: x for x in STUDIO_SETUP_NODE_CATALOG}
    spec = nmap.get(str(node_id or "").strip())
    if not spec:
        raise ValueError("不支持的节点 ID（仅允许官方白名单节点）")
    if not _is_comfy_root_valid(COMFY_ROOT):
        raise RuntimeError("尚未定位到有效的 ComfyUI 目录，请先完成 ComfyUI 路径扫描。")
    git_bin = shutil.which("git")
    if not git_bin:
        raise RuntimeError("本机未检测到 git 命令，请先安装 Git 后再一键安装 ComfyUI 自定义节点。")

    with _DL_LOCK:
        if _DL_STATE["running"]:
            raise RuntimeError(f"当前正在执行「{_DL_STATE['target']}」，请稍候完成后再试")
        _DL_CANCEL_EVENT.clear()
        _DL_STATE.update({
            "running": True, "kind": "node", "target": spec["name"],
            "progress": 5, "detail": f"正在克隆 {spec['folder']} 至 ComfyUI/custom_nodes/...", "error": "", "done": False, "cancelled": False,
        })

    def _worker():
        try:
            cn_root = os.path.join(COMFY_ROOT, "custom_nodes")
            os.makedirs(cn_root, exist_ok=True)
            dst_dir = os.path.join(cn_root, spec["folder"])
            if not os.path.isdir(dst_dir):
                clone_urls = []
                if UPDATE_MIRROR:
                    clone_urls.append(UPDATE_MIRROR.rstrip("/") + "/" + spec["repo_url"])
                clone_urls.append(spec["repo_url"])
                cloned = False
                last_err = ""
                for cu in clone_urls:
                    proc = subprocess.run(
                        [git_bin, "clone", "--depth", "1", cu, dst_dir],
                        capture_output=True, text=True, timeout=300,
                    )
                    if proc.returncode == 0:
                        cloned = True
                        break
                    last_err = (proc.stderr or proc.stdout or "").strip()[-240:]
                    if os.path.isdir(dst_dir):
                        shutil.rmtree(dst_dir, ignore_errors=True)
                if not cloned:
                    raise RuntimeError(f"git clone 失败：{last_err}")

            _set_dl_state(progress=55, detail=f"已获取 {spec['folder']}，正在安装 Python 依赖...")
            req_file = os.path.join(dst_dir, "requirements.txt")
            py_exe = _detect_comfy_python(COMFY_ROOT) or sys.executable
            if os.path.isfile(req_file):
                proc2 = subprocess.run(
                    [py_exe, "-m", "pip", "install", "-r", req_file],
                    capture_output=True, text=True, timeout=600,
                )
                if proc2.returncode != 0:
                    err_tail = (proc2.stderr or proc2.stdout or "").strip()[-260:]
                    raise RuntimeError(f"依赖安装失败（可手动执行 pip install -r requirements.txt）：{err_tail}")

            _HEALTH_CACHE["ts"] = 0.0
            _COMFY_CAPS_CACHE["ts"] = 0.0
            _set_dl_state(
                running=False, progress=100, done=True, cancelled=False,
                detail=f"✅ {spec['name']} 已安装至 custom_nodes/{spec['folder']}！请重启 ComfyUI 使新节点生效。",
            )
        except Exception as e:
            _set_dl_state(running=False, error=str(e), detail="", done=False, cancelled=False)

    threading.Thread(target=_worker, daemon=True).start()
    return _get_dl_state()


def _set_dl_state(**kw):
    with _DL_LOCK:
        _DL_STATE.update(kw)


def _get_dl_state():
    with _DL_LOCK:
        return dict(_DL_STATE)


def _start_ollama_pull(model_id):
    mid = str(model_id or "").strip()
    if not mid or not re.match(r"^[A-Za-z0-9._:/-]{2,80}$", mid):
        raise ValueError("无效的 Ollama 模型名称（示例：gemma3:4b 或 qwen2.5vl:7b）")
    with _DL_LOCK:
        if _DL_STATE["running"]:
            raise RuntimeError(f"当前正在下载「{_DL_STATE['target']}」，请稍候完成后再试")
        _DL_STATE.update({
            "running": True, "kind": "ollama", "target": mid,
            "progress": 0, "detail": f"正在请求 Ollama 拉取 {mid}...", "error": "", "done": False,
        })

    def _worker():
        try:
            req = urllib.request.Request(
                f"{OLLAMA_URL}/api/pull",
                data=json.dumps({"name": mid, "stream": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with _urlopen_local(req, timeout=1800) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", "ignore").strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    if ev.get("error"):
                        raise RuntimeError(str(ev["error"]))
                    st_msg = str(ev.get("status") or "下载中...")
                    tot = int(ev.get("total") or 0)
                    comp = int(ev.get("completed") or 0)
                    if tot > 0:
                        pct = max(1, min(99, int(comp * 100 / tot)))
                        mb_c = comp / (1024 * 1024)
                        mb_t = tot / (1024 * 1024)
                        _set_dl_state(progress=pct, detail=f"{mid}: {st_msg} ({mb_c:.0f}/{mb_t:.0f} MB)")
                    else:
                        _set_dl_state(detail=f"{mid}: {st_msg}")
            _set_dl_state(running=False, progress=100, detail=f"✅ {mid} 下载完成！", done=True)
        except Exception as e:
            _set_dl_state(running=False, error=f"拉取 {mid} 失败：{e}", detail="", done=False)

    threading.Thread(target=_worker, daemon=True).start()
    return _get_dl_state()


def _delete_ollama_model(model_id):
    mid = str(model_id or "").strip()
    if not mid or not re.match(r"^[A-Za-z0-9._:/-]{2,120}$", mid):
        raise ValueError("无效的 Ollama 模型名称")
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/delete",
        data=json.dumps({"name": mid, "model": mid}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="DELETE",
    )
    try:
        with _urlopen_local(req, timeout=30) as resp:
            resp.read()
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", "ignore").strip()[:200]
        except Exception:
            pass
        raise RuntimeError(f"Ollama 卸载失败 (HTTP {e.code}): {err_body or e.reason}")
    except Exception as e:
        raise RuntimeError(f"无法连接 Ollama 卸载 {mid}：{e}")
    _HEALTH_CACHE["ts"] = 0.0
    return {"ok": True, "deleted": mid}


def _start_camie_download(use_mirror=True):
    with _DL_LOCK:
        if _DL_STATE["running"]:
            raise RuntimeError(f"当前正在下载「{_DL_STATE['target']}」，请稍候完成后再试")
        _DL_STATE.update({
            "running": True, "kind": "camie", "target": "Camie-Tagger v2",
            "progress": 1, "detail": "准备下载 Camie-Tagger v2 (~430 MB)...", "error": "", "done": False,
        })

    host = "https://hf-mirror.com" if use_mirror else "https://huggingface.co"
    files = [
        (f"{host}/Camais03/camie-tagger-v2/resolve/main/camie-tagger-v2-metadata.json", CAMIE_META_PATH, "词表元数据"),
        (f"{host}/Camais03/camie-tagger-v2/resolve/main/camie-tagger-v2.onnx", CAMIE_ONNX_PATH, "ONNX 模型"),
    ]

    def _worker():
        try:
            for idx, (url, dst_path, label) in enumerate(files):
                os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)
                tmp_p = dst_path + ".part"
                req = urllib.request.Request(url, headers={"User-Agent": f"AnimePromptStudio/{APP_VERSION}"})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    total = int(resp.headers.get("Content-Length") or 0)
                    got = 0
                    with open(tmp_p, "wb") as f:
                        while True:
                            chunk = resp.read(262144)
                            if not chunk:
                                break
                            f.write(chunk)
                            got += len(chunk)
                            if idx == 0:
                                _set_dl_state(progress=3, detail=f"下载 {label} ({got / (1024*1024):.1f} MB)...")
                            elif total > 0:
                                pct = max(4, min(99, 4 + int(got * 95 / total)))
                                _set_dl_state(progress=pct, detail=f"下载 {label}: {got / (1024*1024):.1f} / {total / (1024*1024):.1f} MB")
                            else:
                                _set_dl_state(detail=f"下载 {label}: {got / (1024*1024):.1f} MB")
                os.replace(tmp_p, dst_path)
            _set_dl_state(running=False, progress=100, detail="✅ Camie-Tagger v2 已就绪（0 显存 CPU 反推）", done=True)
        except Exception as e:
            _set_dl_state(running=False, error=f"Camie-Tagger v2 下载失败：{e}", detail="", done=False)

    threading.Thread(target=_worker, daemon=True).start()
    return _get_dl_state()


def _open_local_path(target_path, select_file=False):
    if sys.platform == "win32":
        import ctypes
        if select_file and os.path.isfile(target_path):
            ctypes.windll.shell32.ShellExecuteW(None, "open", "explorer.exe", f'/select,"{os.path.normpath(target_path)}"', None, 1)
        else:
            ctypes.windll.shell32.ShellExecuteW(None, "open", os.path.normpath(target_path), None, None, 1)
    elif sys.platform == "darwin":
        if select_file and os.path.isfile(target_path):
            subprocess.Popen(["open", "-R", target_path])
        else:
            subprocess.Popen(["open", target_path])
    else:
        open_dir = os.path.dirname(target_path) if (select_file and os.path.isfile(target_path)) else target_path
        subprocess.Popen(["xdg-open", open_dir])


def call_ollama_vl(images_b64_list, sys_prompt, user_prompt, cpu_only=False, model="gemma3:12b", max_tokens=520, json_mode=False):
    if AI_PROVIDER == "openai_compat":
        v_model = (AI_VISION_MODEL or AI_API_MODEL).strip()
        if not v_model:
            raise RuntimeError("请先在「✨ AI 助手」配置支持视觉的 OpenAI 兼容模型（如 gemini-2.5-flash / gpt-4o-mini / Qwen2.5-VL）。")
        user_content = [{"type": "text", "text": user_prompt}]
        for b64 in (images_b64_list or []):
            if not b64:
                continue
            url_val = b64 if str(b64).startswith("data:") else f"data:image/jpeg;base64,{b64}"
            user_content.append({"type": "image_url", "image_url": {"url": url_val}})
        return _call_openai_compat_chat(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_content},
            ],
            model=v_model,
            max_tokens=int(max_tokens or 520),
            temperature=0.25,
            json_mode=bool(json_mode),
            timeout=180,
        )
    if not cpu_only:
        free_comfy_vram()
    _OLLAMA_UNLOAD_CACHE["dirty"] = True
    avail = get_available_models()
    if not avail:
        raise RuntimeError("本地 Ollama (11434) 未启动，请先启动 Ollama 服务，或切换为云端视觉 API 后再进行视觉诊断")
    req_m = (model or "").strip()
    chosen = ""
    if req_m and _is_vision_model(req_m) and any(m == req_m or m.startswith(req_m) for m in avail):
        chosen = req_m
    if not chosen:
        vl_cands = [m for m in avail if _is_vision_model(m)]
        if vl_cands:
            chosen = vl_cands[0]
        else:
            raise RuntimeError("当前已安装的 Ollama 模型不含视觉能力，请在顶栏「扩展与模型」中拉取任意多模态模型（如 gemma3:4b / qwen2.5vl:7b / minicpm-v:8b / gemma3:12b）。")

    eff_predict = max(420, int(max_tokens or 420))
    payload = {
        "model": chosen,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt, "images": images_b64_list},
        ],
        "stream": False,
        "keep_alive": "10m",
        "options": {
            "temperature": 0.25,
            "num_predict": eff_predict,
            "num_ctx": 4096 if eff_predict > 800 else 3072,
            "num_gpu": 0 if cpu_only else -1,
        },
    }
    if json_mode:
        payload["format"] = "json"
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with _urlopen_local(req, timeout=240) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("message", {}).get("content", "").strip(), chosen


def vl_diagnose_images(result_bytes, ref_bytes, current_prompt, user_note="", cpu_only=True, model=""):
    imgs = []
    if ref_bytes:
        imgs.append(_resize_for_vl_b64(ref_bytes, 448))
        imgs.append(_resize_for_vl_b64(result_bytes, 448))
        sys_prompt = (
            "你是一位极其严谨的二次元原画审片导演兼 NoobAI-XL 提示词诊断专家。\n"
            "图1是【目标参考图】，图2是【需要被修改的当前成图】。\n"
            "严禁说任何万能空话（严禁写“加强手部细节”“增加光影效果”“简化服装细节”等无法落地的套话）！\n"
            "必须严格按以下 3 步思维链输出：\n"
            "【客观实看】\n"
            "- 图1(参考)：简述镜头景别、身体朝向、左手与右手具体动作、腿部姿势、表情。\n"
            "- 图2(成图)：如实描述镜头景别、身体朝向、左手与右手具体动作、腿部姿势、表情及明显穿帮。\n"
            "【病因诊断】\n"
            "1. 仅列出图2相对图1真正画反/画错/漏画的具体偏差，或图2明显的肢体/手部/穿模错误。\n"
            "【修改处方】\n"
            "一句可直接执行的改词指令：明确说明要删掉哪些错误词、加上哪些具体英文 Danbooru 动作/视角/光影词（例如 `删掉 holding phone, full body；加上 cowboy shot, hand on chin, looking back`）。严禁写 `tag:` 前缀或笼统空话！"
        )
        _vhints = _PACK_GUARDS.get("vision_char_hints") or {}
        _char_hint = _vhints.get(DEFAULT_CHAR_MODE, "注意：角色固有发色/瞳色与个人标志饰品属于既定设定，本身不是错误。")
        user_msg = (
            f"当前正向提示词：{current_prompt or '（未提供）'}\n"
            f"用户重点诊断引导：{user_note or '重点核对图2与图1在镜头景别、身体朝向、双手与腿部动作上的具体差异，以及手部/肢体结构穿帮。'}\n"
            f"{_char_hint}"
        )
    else:
        imgs.append(_resize_for_vl_b64(result_bytes, 512))
        sys_prompt = (
            "你是一位极其严谨的二次元原画审片导演兼 NoobAI-XL 提示词诊断专家。\n"
            "本次只有一张【当前成图】，没有参考图（严禁凭空臆测或提及“目标参考图”）！\n"
            "严禁说任何万能空话（严禁写“加强手部细节”“增加光影效果”“简化服装细节”等无法落地的套话）！\n"
            "必须严格按以下 3 步思维链输出：\n"
            "【客观实看】\n"
            "客观数出图中实际画成了什么：镜头景别切到哪、身体朝向、左手在哪做什么、右手在哪做什么、双腿姿势、人物视线与表情、背景道具。\n"
            "【病因诊断】\n"
            "1. 对照【当前正向提示词】与用户引导，逐项指出：哪些提示词里的动作/服设漏画了？哪些画面里凭空多出了多余道具/动作？手部/肢体/头饰有没有穿帮？\n"
            "【修改处方】\n"
            "一句可直接执行的改词指令：明确说明要删掉哪些多余/冲突词、加上或强调哪些具体英文 Danbooru 词（例如 `删掉 holding phone；加上 (hand on chin:1.15), cowboy shot, rim light`）。严禁写 `tag:` 前缀或笼统空话！"
        )
        _vhints = _PACK_GUARDS.get("vision_char_hints") or {}
        _char_hint = _vhints.get(DEFAULT_CHAR_MODE, "注意：角色固有发色/瞳色与个人标志饰品属于既定设定，本身不是错误。")
        user_msg = (
            f"当前正向提示词：{current_prompt or '（未提供）'}\n"
            f"用户重点诊断引导：{user_note or '请对照提示词，重点排查动作姿势是否跑偏、有无多余道具（如手机等）、手部/肢体结构穿帮以及多余头饰。'}\n"
            f"{_char_hint}"
        )

    raw, used = call_ollama_vl(imgs, sys_prompt, user_msg, cpu_only=cpu_only, model=model)
    diag = raw
    fix = ""
    if "【修改处方】" in raw:
        parts = raw.split("【修改处方】", 1)
        diag = parts[0].strip()
        fix = parts[1].strip()
    else:
        diag = raw.strip()
        fix = diag.splitlines()[-1].strip() if diag else ""
    return diag, fix, used, bool(ref_bytes)


def vl_describe_ref_image(ref_bytes, strip_appearance=True, cpu_only=True, camie_tags="", intent="compact", strip_clothing=True, model=""):
    b64 = _resize_for_vl_b64(ref_bytes, 640)
    intent_rules = {
        "pose_only": (
            "FOCUS ONLY ON: 1) Camera framing & angle, 2) Exact body pose, limb & hand placement, multi-character spatial interaction, 3) Gaze & facial expression. "
            "STRICTLY OMIT all clothing, outfits, hair color, eye color, and background/scenery tags."
        ),
        "scenery_only": (
            "FOCUS ONLY ON: Environment, architecture, props, time of day, weather, lighting direction, color atmosphere, and depth of field. "
            "STRICTLY OMIT all characters, body parts, poses, expressions, and clothing."
        ),
        "outfit_only": (
            "FOCUS ONLY ON: Detailed clothing design, fabric texture, neckline, sleeves, skirt/pants, legwear, footwear, and fashion accessories. "
            "STRICTLY OMIT hair color, eye color, pose, camera angle, and background."
        ),
        "keep_all": (
            "Preserve ALL distinctive visual details of the image including framing, pose, spatial interactions, expression, body markings/tattoos, accessories, scenery, and lighting. "
            + ("STRICTLY OMIT clothing/outfit tags. " if strip_clothing else "")
            + ("STRICTLY OMIT hair color, hair length, eye color. " if strip_appearance else "")
        ),
        "compact": (
            "Cover in order: 1) Camera framing & angle, 2) Exact body pose, hands & spatial interaction, 3) Gaze & expression, 4) Key scenery & lighting. "
            + ("STRICTLY OMIT clothing/outfit tags. " if strip_clothing else "")
            + ("STRICTLY OMIT hair color, hair length, eye color. " if strip_appearance else "")
        ),
    }
    sys_prompt = (
        "You are an expert NoobAI-XL Danbooru visual referee.\n"
        "Output 18 to 35 high-precision canonical English Danbooru tags on ONE single line (comma-separated). "
        "NO Chinese, NO numbering, NO explanations, NO conflicting duplicate tags.\n"
        "Pay close attention to fine details on skin/body such as tattoos, heart tattoo, body markings, facial marks, and accessories — ALWAYS include them if visible!\n"
        + intent_rules.get(intent, intent_rules["compact"])
    )
    if camie_tags.strip():
        user_msg = (
            f"Candidate Camie-Tagger v2 tags (may contain noise or miss spatial relationships):\n{camie_tags.strip()}\n\n"
            "Look carefully at the image: KEEP accurate canonical tags from the candidate list (ESPECIALLY any tattoo/body marking/writing tags if visible!), "
            "DROP wrong/conflicting noise, and ADD accurate spatial/pose/lighting/detail tags that Camie missed. Output ONE clean comma-separated line (max 35 tags)."
        )
    else:
        user_msg = "Analyze this image and output 18-32 accurate canonical Danbooru tags on ONE single line (include any visible tattoos or body markings)."

    raw, used = call_ollama_vl([b64], sys_prompt, user_msg, cpu_only=cpu_only, model=model)
    raw = raw.replace("\n", ", ").strip(" ,`\"'")
    cand = []
    for t in raw.split(","):
        s = t.strip(" `\"'.")
        if not s or re.search(r"[\u4e00-\u9fff]", s):
            continue
        if strip_appearance and intent != "outfit_only" and WD14_APPEARANCE_STRIP.search(s):
            continue
        if (intent == "pose_only" or (intent in ("compact", "keep_all") and strip_clothing)) and CLOTHING_STRIP_RE.search(s):
            continue
        cand.append(s)
    grounded, _, _ = ground_danbooru_tags(cand)
    out_tags = grounded[:35]
    if camie_tags.strip() and intent in ("compact", "keep_all"):
        tattoo_re = _PERSONAL_MARK_RE
        seen_low = {x.lower() for x in out_tags}
        for ct in camie_tags.split(","):
            ct = ct.strip()
            if ct and tattoo_re.search(ct) and ct.lower() not in seen_low:
                seen_low.add(ct.lower())
                out_tags.append(ct)
    return ", ".join(out_tags), used




_SFW_BASE_NSFW_RE = re.compile(
    r"\b(nsfw|explicit|rating:explicit|uncensored|nude|completely nude|naked|topless|bottomless|"
    r"nipples|areolae|pubic hair|genitals|sex|sexual|intercourse|erection|ejaculation|orgasm|bdsm|bondage)\b",
    re.IGNORECASE,
)
_PNG_NSFW_CACHE = {}


def _get_dynamic_nsfw_terms():
    terms = set()
    for k in ("entangled_keywords", "futa_detect_keywords", "futa_dual_keywords"):
        for w in (_PACK_GUARDS.get(k) or []):
            s = str(w or "").strip().lower()
            if len(s) >= 4:
                terms.add(s)
    return terms


def _is_nsfw_prompt_text(text):
    raw = str(text or "").strip()
    if not raw:
        return False
    if _SFW_BASE_NSFW_RE.search(raw):
        return True
    low = raw.lower()
    for term in _get_dynamic_nsfw_terms():
        if term in low:
            return True
    return False


def _is_png_file_nsfw(filepath, mtime):
    key = (filepath, float(mtime or 0))
    cached = _PNG_NSFW_CACHE.get(key)
    if cached is not None:
        return cached
    is_n = False
    try:
        with open(filepath, "rb") as f:
            raw = f.read(262144)
        meta = extract_comfy_png_meta(raw)
        pos = (meta or {}).get("positive") or ""
        if pos and _is_nsfw_prompt_text(pos):
            is_n = True
    except Exception:
        is_n = False
    if len(_PNG_NSFW_CACHE) > 2000:
        _PNG_NSFW_CACHE.clear()
    _PNG_NSFW_CACHE[key] = is_n
    return is_n


_HEALTH_CACHE = {"ts": 0.0, "data": None}
_HEALTH_LOCK = threading.Lock()
_TUN_FAKE_NET = ipaddress.ip_network("198.18.0.0/15")
_TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")

# ISO/IEC 18004 Error Correction Level M tables for Versions 1..10:
# ver -> (total_cw, ec_per_block, g1_blocks, g1_data_cw, g2_blocks, g2_data_cw, align_coords)
_QR_V_M_SPEC = {
    1:  (26,  10, 1, 16, 0,  0, []),
    2:  (44,  16, 1, 28, 0,  0, [6, 18]),
    3:  (70,  26, 1, 44, 0,  0, [6, 22]),
    4:  (100, 18, 2, 32, 0,  0, [6, 26]),
    5:  (134, 24, 2, 43, 0,  0, [6, 30]),
    6:  (172, 16, 4, 27, 0,  0, [6, 34]),
    7:  (196, 18, 4, 31, 0,  0, [6, 22, 38]),
    8:  (242, 22, 2, 38, 2, 39, [6, 24, 42]),
    9:  (292, 22, 3, 36, 2, 37, [6, 26, 46]),
    10: (346, 26, 4, 43, 1, 44, [6, 28, 50]),
}

_QR_GF_EXP = [0] * 512
_QR_GF_LOG = [0] * 256
_qr_v = 1
for _qr_i in range(255):
    _QR_GF_EXP[_qr_i] = _qr_v
    _QR_GF_LOG[_qr_v] = _qr_i
    _qr_v <<= 1
    if _qr_v & 0x100:
        _qr_v ^= 0x11D
for _qr_i in range(255, 512):
    _QR_GF_EXP[_qr_i] = _QR_GF_EXP[_qr_i - 255]


def _qr_gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _QR_GF_EXP[_QR_GF_LOG[a] + _QR_GF_LOG[b]]


def _qr_rs_gen_poly(degree: int) -> list:
    poly = [1]
    for i in range(degree):
        root = _QR_GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _qr_gf_mul(coef, root)
        poly = nxt
    return poly


def _qr_rs_remainder(data: list, degree: int) -> list:
    gen = _qr_rs_gen_poly(degree)
    res = list(data) + [0] * degree
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _qr_gf_mul(gen[j], coef)
    return res[len(data):]


def _qr_bch_format(mask_id: int) -> int:
    # ECC Level M indicator bits = 00
    data = (0b00 << 3) | (mask_id & 0x07)
    d = data << 10
    gen = 0x537
    for i in range(4, -1, -1):
        if d & (1 << (i + 10)):
            d ^= gen << i
    return ((data << 10) | d) ^ 0x5412


def _qr_bch_version(ver: int) -> int:
    d = ver << 12
    gen = 0x1F25
    for i in range(5, -1, -1):
        if d & (1 << (i + 12)):
            d ^= gen << i
    return (ver << 12) | d


def _qr_encode_matrix(text: str) -> list:
    """Pure-Python ISO/IEC 18004 QR matrix encoder (Byte mode, ECC M, Versions 1..10)."""
    payload = (text or "").encode("utf-8")
    ver = 0
    for cand_v, spec in _QR_V_M_SPEC.items():
        data_cw_total = spec[2] * spec[3] + spec[4] * spec[5]
        cnt_bits = 8 if cand_v <= 9 else 16
        # Mode (4) + count (cnt_bits) + 8*len(payload) + up to 4 terminator bits <= data_cw_total*8
        if 4 + cnt_bits + len(payload) * 8 <= data_cw_total * 8:
            ver = cand_v
            break
    if ver == 0:
        raise ValueError("QR text exceeds max supported length (213 UTF-8 bytes)")

    total_cw, ec_len, g1_b, g1_d, g2_b, g2_d, align_coords = _QR_V_M_SPEC[ver]
    data_cw_total = g1_b * g1_d + g2_b * g2_d
    cnt_bits = 8 if ver <= 9 else 16

    bits = []
    def _push_bits(val: int, width: int):
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    _push_bits(0b0100, 4)
    _push_bits(len(payload), cnt_bits)
    for b in payload:
        _push_bits(b, 8)
    cap_bits = data_cw_total * 8
    term_len = min(4, cap_bits - len(bits))
    if term_len > 0:
        _push_bits(0, term_len)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = []
    for i in range(0, len(bits), 8):
        byte_val = 0
        for b in bits[i:i + 8]:
            byte_val = (byte_val << 1) | b
        data_cw.append(byte_val)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(data_cw) < data_cw_total:
        data_cw.append(pad_bytes[pad_idx & 1])
        pad_idx += 1

    blocks_data = []
    blocks_ec = []
    pos = 0
    for count, dlen in ((g1_b, g1_d), (g2_b, g2_d)):
        for _ in range(count):
            blk = data_cw[pos:pos + dlen]
            pos += dlen
            blocks_data.append(blk)
            blocks_ec.append(_qr_rs_remainder(blk, ec_len))

    interleaved = []
    max_d = max(g1_d, g2_d)
    for i in range(max_d):
        for blk in blocks_data:
            if i < len(blk):
                interleaved.append(blk[i])
    for i in range(ec_len):
        for ec in blocks_ec:
            interleaved.append(ec[i])

    all_bits = []
    for cw in interleaved:
        for shift in range(7, -1, -1):
            all_bits.append((cw >> shift) & 1)

    n = 17 + 4 * ver
    grid = [[0] * n for _ in range(n)]
    func = [[False] * n for _ in range(n)]

    def _set_func(r: int, c: int, val: int):
        grid[r][c] = 1 if val else 0
        func[r][c] = True

    def _draw_finder(top_r: int, left_c: int):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc = top_r + dr, left_c + dc
                if not (0 <= rr < n and 0 <= cc < n):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    _set_func(rr, cc, 0)
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    _set_func(rr, cc, 1)
                else:
                    _set_func(rr, cc, 0)

    _draw_finder(0, 0)
    _draw_finder(0, n - 7)
    _draw_finder(n - 7, 0)

    for i in range(8, n - 8):
        bit = 1 if (i % 2 == 0) else 0
        if not func[6][i]:
            _set_func(6, i, bit)
        if not func[i][6]:
            _set_func(i, 6, bit)

    # Alignment patterns
    for ar in align_coords:
        for ac in align_coords:
            if (ar <= 8 and ac <= 8) or (ar <= 8 and ac >= n - 9) or (ar >= n - 9 and ac <= 8):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = 1 if (abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0)) else 0
                    _set_func(ar + dr, ac + dc, val)

    # Reserve format info cells & dark module
    for k in range(9):
        if k != 6:
            _set_func(8, k, 0)
            _set_func(k, 8, 0)
    for k in range(n - 7, n):
        _set_func(k, 8, 0)
    for k in range(n - 8, n):
        _set_func(8, k, 0)
    _set_func(4 * ver + 9, 8, 1)

    if ver >= 7:
        ver_bits = _qr_bch_version(ver)
        for i in range(18):
            bit = (ver_bits >> i) & 1
            r = i // 3
            c = n - 11 + (i % 3)
            _set_func(r, c, bit)
            _set_func(c, r, bit)

    # Zig-zag data placement
    bit_idx = 0
    col = n - 1
    going_up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if going_up else range(n)
        for row in rows:
            for dc in (0, -1):
                cc = col + dc
                if not func[row][cc]:
                    val = all_bits[bit_idx] if bit_idx < len(all_bits) else 0
                    grid[row][cc] = val
                    bit_idx += 1
        going_up = not going_up
        col -= 2

    def _mask_cond(mask_id: int, r: int, c: int) -> bool:
        if mask_id == 0:
            return (r + c) % 2 == 0
        if mask_id == 1:
            return r % 2 == 0
        if mask_id == 2:
            return c % 3 == 0
        if mask_id == 3:
            return (r + c) % 3 == 0
        if mask_id == 4:
            return ((r // 2) + (c // 3)) % 2 == 0
        if mask_id == 5:
            return ((r * c) % 2 + (r * c) % 3) == 0
        if mask_id == 6:
            return (((r * c) % 2 + (r * c) % 3) % 2) == 0
        return (((r + c) % 2 + (r * c) % 3) % 2) == 0

    def _apply_format(mat: list, mask_id: int):
        fmt = _qr_bch_format(mask_id)
        for i in range(6):
            mat[8][i] = (fmt >> (14 - i)) & 1
        mat[8][7] = (fmt >> 8) & 1
        mat[8][8] = (fmt >> 7) & 1
        mat[7][8] = (fmt >> 6) & 1
        for i in range(6):
            mat[5 - i][8] = (fmt >> (5 - i)) & 1
        for i in range(7):
            mat[n - 1 - i][8] = (fmt >> (14 - i)) & 1
        for i in range(8):
            mat[8][n - 8 + i] = (fmt >> (7 - i)) & 1
        mat[4 * ver + 9][8] = 1

    def _penalty(mat: list) -> int:
        score = 0
        # Rule 1: 5+ consecutive same color in row/col
        for line in mat:
            run = 1
            for j in range(1, n):
                if line[j] == line[j - 1]:
                    run += 1
                else:
                    if run >= 5:
                        score += 3 + (run - 5)
                    run = 1
            if run >= 5:
                score += 3 + (run - 5)
        for c in range(n):
            run = 1
            for r in range(1, n):
                if mat[r][c] == mat[r - 1][c]:
                    run += 1
                else:
                    if run >= 5:
                        score += 3 + (run - 5)
                    run = 1
            if run >= 5:
                score += 3 + (run - 5)
        # Rule 2: 2x2 blocks
        for r in range(n - 1):
            for c in range(n - 1):
                v0 = mat[r][c]
                if mat[r][c + 1] == v0 and mat[r + 1][c] == v0 and mat[r + 1][c + 1] == v0:
                    score += 3
        # Rule 3: finder-like patterns
        p1 = (1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0)
        p2 = (0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1)
        for r in range(n):
            row_vals = tuple(mat[r])
            for c in range(n - 10):
                seg = row_vals[c:c + 11]
                if seg == p1 or seg == p2:
                    score += 40
        for c in range(n):
            col_vals = tuple(mat[r][c] for r in range(n))
            for r in range(n - 10):
                seg = col_vals[r:r + 11]
                if seg == p1 or seg == p2:
                    score += 40
        # Rule 4: dark ratio balance
        dark = sum(sum(row) for row in mat)
        pct = (dark * 100) / (n * n)
        k_prev = int(pct // 5) * 5
        k_next = k_prev + 5
        score += min(abs(k_prev - 50) // 5, abs(k_next - 50) // 5) * 10
        return score

    best_mat = None
    best_score = None
    for mid in range(8):
        cand = [
            [grid[r][c] if func[r][c] else (grid[r][c] ^ (1 if _mask_cond(mid, r, c) else 0)) for c in range(n)]
            for r in range(n)
        ]
        _apply_format(cand, mid)
        sc = _penalty(cand)
        if best_score is None or sc < best_score:
            best_score = sc
            best_mat = cand
    return best_mat


def _qr_render_svg(text: str, quiet: int = 4) -> str:
    mat = _qr_encode_matrix(text)
    n = len(mat)
    size = n + quiet * 2
    parts = []
    for r, row in enumerate(mat):
        y = r + quiet
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                w = c - start
                parts.append(f"M{start + quiet},{y}h{w}v1h-{w}z")
            else:
                c += 1
    d_attr = "".join(parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="240" height="240" shape-rendering="crispEdges">'
        f'<rect width="{size}" height="{size}" fill="#ffffff"/>'
        f'<path fill="#0b0f17" d="{d_attr}"/>'
        f'</svg>'
    )


def _detect_lan_ips(port: int) -> dict:
    """Detect usable LAN/VPN IPv4 addresses while ignoring FakeIP/TUN benchmark IPs (198.18.0.0/15)."""
    candidates = []
    seen = set()
    preferred_lan_ip = ""

    def _add_candidate(ip_str: str):
        s = str(ip_str or "").strip()
        if not s or s in seen:
            return
        try:
            addr = ipaddress.IPv4Address(s)
        except Exception:
            return
        if addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
            return
        if addr in _TUN_FAKE_NET:
            return
        seen.add(s)
        candidates.append(addr)

    for probe_host, probe_port, is_lan_probe in (
        ("192.168.1.1", 80, True),
        ("10.255.255.255", 1, True),
        ("172.16.0.1", 80, True),
        ("8.8.8.8", 80, False),
    ):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.3)
            sock.connect((probe_host, probe_port))
            local_ip = sock.getsockname()[0]
            _add_candidate(local_ip)
            if is_lan_probe and not preferred_lan_ip:
                addr = ipaddress.IPv4Address(local_ip)
                if addr.is_private and not addr.is_loopback and not addr.is_link_local and addr not in _TUN_FAKE_NET:
                    preferred_lan_ip = local_ip
        except Exception:
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass

    try:
        hostname = socket.gethostname()
    except Exception:
        hostname = "localhost"

    try:
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            if info and info[4]:
                _add_candidate(info[4][0])
    except Exception:
        pass
    try:
        _, _, host_ips = socket.gethostbyname_ex(hostname)
        for hip in host_ips:
            _add_candidate(hip)
    except Exception:
        pass

    ranked = []
    for addr in candidates:
        ip_s = str(addr)
        if preferred_lan_ip and ip_s == preferred_lan_ip:
            prio, kind, label = 0, "lan", "局域网 Wi-Fi/以太网"
        elif ip_s.startswith("192.168."):
            prio, kind, label = 1, "lan", "局域网 Wi-Fi/以太网"
        elif addr.is_private and addr not in _TAILSCALE_NET:
            prio, kind, label = 2, "lan", "局域网"
        elif addr in _TAILSCALE_NET:
            prio, kind, label = 3, "vpn", "Tailscale / 虚拟内网"
        else:
            prio, kind, label = 4, "other", "其他网口"
        ranked.append((prio, ip_s, {
            "ip": ip_s,
            "kind": kind,
            "label": label,
            "url": f"http://{ip_s}:{port}/mobile.html",
        }))

    ranked.sort(key=lambda x: (x[0], x[1]))
    ips = [item[2] for item in ranked]
    primary = ips[0] if ips else None
    bind_host = RUNTIME_BIND_HOST or "127.0.0.1"
    lan_enabled = bind_host in ("0.0.0.0", "::", "") or (
        not bind_host.startswith("127.") and bind_host.lower() != "localhost"
    )
    return {
        "bind_host": bind_host,
        "port": int(port),
        "lan_enabled": bool(lan_enabled),
        "hostname": hostname,
        "ips": ips,
        "primary_ip": primary["ip"] if primary else "",
        "primary_url": primary["url"] if primary else f"http://127.0.0.1:{port}/mobile.html",
        "local_url": f"http://127.0.0.1:{port}/mobile.html",
    }


class StudioHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, status, obj, cors=False):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if cors:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def do_GET(self):
        try:
            self._do_GET_impl()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            try:
                self._send_json(500, {"ok": False, "error": str(e)})
            except Exception:
                pass

    def _do_GET_impl(self):
        if self.path == "/api/wardrobe":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(load_wardrobe(), ensure_ascii=False).encode("utf-8"))
            return
        if self.path == "/api/pose_atlas/index":
            raw = json.dumps(load_pose_atlas_index(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path.startswith("/api/pose_atlas/thumb/"):
            tp = get_pose_atlas_thumb_path(self.path[len("/api/pose_atlas/thumb/"):])
            if not tp:
                self.send_response(404)
                self.end_headers()
                return
            with open(tp, "rb") as tf:
                raw = tf.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == "/api/poses":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(load_pose_lib(), ensure_ascii=False).encode("utf-8"))
            return
        if self.path == "/api/scenes":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(load_scene_lib(), ensure_ascii=False).encode("utf-8"))
            return
        if self.path.startswith("/scene_preview/"):
            fname = os.path.basename(self.path.split("?", 1)[0])
            fpath = os.path.join(SCENE_PREVIEW_DIR, fname)
            if os.path.isfile(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/pose_preview/"):
            fname = os.path.basename(self.path.split("?", 1)[0])
            fpath = os.path.join(POSE_PREVIEW_DIR, fname)
            if os.path.isfile(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/pose_skeleton/"):
            fname = os.path.basename(self.path.split("?", 1)[0])
            fpath = os.path.join(POSE_SKELETON_DIR, fname)
            if not os.path.isfile(fpath) and studio_packs:
                fpath = studio_packs.find_pack_skeleton_path(fname) or fpath
            if os.path.isfile(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path == "/api/packs/bundle":
            out = studio_packs.get_packs_bundle() if studio_packs else {
                "packs": [], "all_packs": [], "dlc_pages": [], "enables_nsfw_filter": False,
                "has_insertion_studio": False, "has_male_fx_nsfw": False, "studios": {}, "guards": {},
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if self.path == "/api/packs/list":
            out = {"packs": studio_packs.list_all_packs() if studio_packs else []}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if self.path.startswith("/api/packs/community"):
            parsed = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(parsed.query)
            force_refresh = str((q.get("refresh") or ["0"])[0]).strip().lower() in ("1", "true", "yes")
            self._send_json(200, load_community_registry(force_refresh=force_refresh))
            return
        if self.path.startswith("/dlc/"):
            rest = urllib.parse.unquote(self.path[len("/dlc/"):].split("?", 1)[0])
            parts = rest.split("/", 1)
            fpath = studio_packs.resolve_pack_ui_file(parts[0], parts[1]) if (studio_packs and len(parts) == 2) else None
            if fpath and os.path.isfile(fpath):
                ext = os.path.splitext(fpath)[1].lower()
                ctype = {
                    ".html": "text/html; charset=utf-8",
                    ".js": "application/javascript; charset=utf-8",
                    ".css": "text/css; charset=utf-8",
                    ".json": "application/json; charset=utf-8",
                    ".png": "image/png",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".webp": "image/webp",
                    ".svg": "image/svg+xml",
                }.get(ext, "application/octet-stream")
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"DLC page not installed or disabled")
            return
        if self.path.startswith("/api/dlc/"):
            parsed = urllib.parse.urlparse(self.path)
            rest = urllib.parse.unquote(parsed.path[len("/api/dlc/"):])
            parts = rest.split("/", 1)
            pack_id = parts[0] if parts else ""
            subpath = parts[1] if len(parts) == 2 else ""
            query = urllib.parse.parse_qs(parsed.query)
            if not studio_packs or not pack_id:
                status, ctype, payload = 404, "application/json; charset=utf-8", {"error": "DLC 系统未就绪"}
            else:
                try:
                    status, ctype, payload = studio_packs.dispatch_dlc_api(
                        pack_id, "GET", subpath, query, None, _build_dlc_host_ctx()
                    )
                except Exception as e:
                    status, ctype, payload = 500, "application/json; charset=utf-8", {"error": str(e)}
            self.send_response(int(status))
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if isinstance(payload, (bytes, bytearray)):
                self.wfile.write(payload)
            else:
                self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
            return
        if self.path.startswith("/api/packs/asset/"):
            rest = urllib.parse.unquote(self.path[len("/api/packs/asset/"):].split("?", 1)[0])
            parts = rest.split("/", 1)
            fpath = studio_packs.resolve_pack_asset(parts[0], parts[1]) if (studio_packs and len(parts) == 2) else None
            if fpath and os.path.isfile(fpath):
                ext = os.path.splitext(fpath)[1].lower()
                ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".json": "application/json"}.get(ext, "application/octet-stream")
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/char_preview/"):
            fname = os.path.basename(self.path.split("?", 1)[0])
            fpath = os.path.join(CHAR_PREVIEW_DIR, fname)
            if os.path.isfile(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/wardrobe_preview/"):
            fname = os.path.basename(self.path.split("?", 1)[0])
            fpath = os.path.join(WARDROBE_PREVIEW_DIR, fname)
            if os.path.isfile(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/style_preview/"):
            fname = os.path.basename(self.path.split("?", 1)[0])
            fpath = os.path.join(STYLE_PREVIEW_DIR, fname)
            if os.path.isfile(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path == "/api/styles":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(load_styles(), ensure_ascii=False).encode("utf-8"))
            return
        if self.path == "/api/comfy/active":
            try:
                out = comfy_get_active_job()
            except Exception as e:
                out = {"active": False, "error": str(e)}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if self.path.startswith("/api/comfy/live_preview"):
            with _COMFY_JOB_LOCK:
                pbytes = _COMFY_LIVE_PROGRESS.get("preview_bytes") or b""
                pmime = _COMFY_LIVE_PROGRESS.get("preview_mime") or "image/jpeg"
            if pbytes:
                self.send_response(200)
                self.send_header("Content-Type", pmime)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(pbytes)
            else:
                self.send_response(204)
                self.end_headers()
            return
        if self.path.startswith("/api/comfy/status"):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            pid = (qs.get("prompt_id") or [""])[0]
            try:
                out = comfy_check_status(pid)
            except Exception as e:
                out = {"done": True, "error": str(e)}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if self.path.startswith("/api/comfy/image"):
            parsed = urllib.parse.urlparse(self.path)
            qs = parsed.query
            qdict = urllib.parse.parse_qs(qs)
            fname = os.path.basename((qdict.get("filename") or [""])[0])
            data, ctype = None, "image/png"
            try:
                with _urlopen_local(f"{COMFY_URL}/view?{qs}", timeout=15) as r:
                    data = r.read()
                    ctype = r.headers.get("Content-Type", "image/png")
            except Exception:
                eff_out = _get_effective_output_dir()
                if fname and os.path.isdir(eff_out):
                    for root_d, _, fnames in os.walk(eff_out):
                        if fname in fnames:
                            with open(os.path.join(root_d, fname), "rb") as f:
                                data = f.read()
                            break
            if data is not None:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(404)
                self.end_headers()
            return
        if self.path == "/api/state":
            st = {}
            if os.path.isfile(STUDIO_STATE_PATH):
                try:
                    with open(STUDIO_STATE_PATH, "r", encoding="utf-8") as f:
                        st = json.load(f)
                except Exception:
                    st = {}
            st["has_ref_image"] = os.path.isfile(STUDIO_LAST_REF_PATH)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(st, ensure_ascii=False).encode("utf-8"))
            return
        if self.path.startswith("/api/state/ref_image"):
            if os.path.isfile(STUDIO_LAST_REF_PATH):
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with open(STUDIO_LAST_REF_PATH, "rb") as f:
                    self.wfile.write(f.read())
                return
            self.send_response(404)
            self.end_headers()
            return
        if self.path == "/api/config":
            enriched_chars = []
            for c in CHARACTERS_LIST:
                item = dict(c)
                cid = item.get("id", "")
                if not item.get("preview") and cid and os.path.isfile(os.path.join(CHAR_PREVIEW_DIR, f"{cid}.jpg")):
                    item["preview"] = f"/char_preview/{cid}.jpg"
                enriched_chars.append(item)
            _pb = studio_packs.get_packs_bundle() if studio_packs else {}
            out = {
                "studio_title": STUDIO_TITLE,
                "mac_profile": _MAC_PROFILE if RUNTIME_BIND_HOST == "127.0.0.1" else "",
                "default_char_mode": DEFAULT_CHAR_MODE,
                "characters": enriched_chars,
                "preset_characters": list(_get_char_preset_map().values()),
                "comfy_url": COMFY_URL,
                "port": PORT,
                "app_version": APP_VERSION,
                "update_repo": UPDATE_REPO,
                "packs_count": len(_pb.get("packs") or []),
                "enables_nsfw_filter": bool(_pb.get("enables_nsfw_filter")),
                "has_insertion_studio": bool(_pb.get("has_insertion_studio")),
                "has_male_fx_nsfw": bool(_pb.get("has_male_fx_nsfw")),
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        req_path, _, req_query = self.path.partition("?")
        if req_path == "/api/update/check":
            out = check_github_update()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if req_path == "/api/announcements":
            qs = urllib.parse.parse_qs(req_query)
            force = str((qs.get("refresh") or ["0"])[0]).strip().lower() in ("1", "true", "yes")
            out = fetch_studio_announcements(force=force)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if self.path == "/api/char_presets":
            enriched_core = []
            for c in CHARACTERS_LIST:
                item = dict(c)
                cid = item.get("id", "")
                if not item.get("preview") and cid and os.path.isfile(os.path.join(CHAR_PREVIEW_DIR, f"{cid}.jpg")):
                    item["preview"] = f"/char_preview/{cid}.jpg"
                enriched_core.append(item)
            out = {
                "core_characters": enriched_core,
                "lib": load_char_lib(),
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if self.path == "/api/setup/diagnostics":
            self._send_json(200, build_setup_diagnostics())
            return
        if self.path == "/api/ai/config":
            self._send_json(200, get_ai_config_public())
            return
        if self.path == "/api/image_api/config":
            self._send_json(200, get_image_api_config_public())
            return
        if req_path == "/v1/models":
            m_data = [
                {"id": "xingying-draft", "object": "model", "owned_by": "xingying-local"},
                {"id": "xingying-high", "object": "model", "owned_by": "xingying-local"},
                {"id": "xingying-2k", "object": "model", "owned_by": "xingying-local"},
            ]
            seen_m = {x["id"] for x in m_data}
            for ck in _get_available_checkpoints()[:20]:
                if ck not in seen_m:
                    seen_m.add(ck)
                    m_data.append({"id": ck, "object": "model", "owned_by": "comfyui-local"})
            self._send_json(200, {"object": "list", "data": m_data}, cors=True)
            return
        if req_path == "/api/lan_info":
            self._send_json(200, _detect_lan_ips(RUNTIME_BIND_PORT))
            return
        if req_path == "/api/qr.svg":
            qs = urllib.parse.parse_qs(req_query)
            qr_text = (qs.get("text") or [""])[0]
            if not qr_text or len(qr_text.encode("utf-8")) > 512:
                self._send_json(400, {"error": "text 参数缺失或过长"})
                return
            try:
                svg_bytes = _qr_render_svg(qr_text).encode("utf-8")
            except Exception as e:
                self._send_json(400, {"error": f"生成二维码失败: {e}"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(svg_bytes)))
            self.end_headers()
            self.wfile.write(svg_bytes)
            return
        if self.path == "/api/models/catalog":
            ollama_models = get_available_models()
            out = {
                "download": _get_dl_state(),
                "camie_ready": os.path.isfile(CAMIE_ONNX_PATH) and os.path.isfile(CAMIE_META_PATH),
                "controlnet_ready": os.path.isfile(os.path.join(COMFY_CONTROLNET_DIR, CONTROLNET_UNION_NAME)),
                "controlnet_name": CONTROLNET_UNION_NAME,
                "controlnet_dir": COMFY_CONTROLNET_DIR,
                "ollama_online": bool(ollama_models) or _check_ollama_alive(),
                "ollama_models": ollama_models,
                "ollama_catalog": OLLAMA_MODEL_CATALOG,
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
            return
        if self.path == "/api/loras":
            lora_dirs = _get_comfy_model_dirs("loras")
            self._send_json(200, {"ok": True, "loras": list_local_loras(), "lora_dir": lora_dirs[0] if lora_dirs else os.path.join(COMFY_DATA_ROOT, "models", "loras")})
            return
        if self.path == "/api/schema":
            self._send_json(200, build_studio_api_schema())
            return
        if self.path == "/api/health" or self.path.startswith("/api/health?"):
            force_h = "force=1" in self.path
            now_h = time.time()
            if not force_h and _HEALTH_CACHE["data"] is not None and (now_h - _HEALTH_CACHE["ts"]) < 4.0:
                self._send_json(200, _HEALTH_CACHE["data"])
                return
            with _HEALTH_LOCK:
                now_h = time.time()
                if not force_h and _HEALTH_CACHE["data"] is not None and (now_h - _HEALTH_CACHE["ts"]) < 4.0:
                    self._send_json(200, _HEALTH_CACHE["data"])
                    return
                comfy_ok = False
                comfy_version = ""
                gpu_name = ""
                try:
                    with _urlopen_local(f"{COMFY_URL}/system_stats", timeout=1.2) as r:
                        comfy_ok = r.status == 200
                        stats = json.loads(r.read().decode("utf-8"))
                        comfy_version = (stats.get("system") or {}).get("comfyui_version", "")
                        devs = stats.get("devices") or []
                        if devs:
                            raw_dev = str(devs[0].get("name") or "")
                            global _COMFY_DEVICE_TYPE
                            _COMFY_DEVICE_TYPE = str(devs[0].get("type") or raw_dev or "").lower()
                            gpu_name = raw_dev.split(" : ")[0].replace("cuda:0 ", "").replace("NVIDIA GeForce ", "").strip()
                except Exception:
                    pass
                ollama_models = get_available_models()
                ai_meta = _get_ai_status_summary(ollama_models)
                cn_ok = bool(CONTROLNET_UNION_NAME) and os.path.isfile(os.path.join(COMFY_CONTROLNET_DIR, CONTROLNET_UNION_NAME))
                camie_ok = os.path.isfile(CAMIE_ONNX_PATH) and os.path.isfile(CAMIE_META_PATH)
                w_cnt = sum(len(c.get("items", [])) for c in load_wardrobe().get("categories", []))
                p_cnt = sum(len(c.get("items", [])) for c in load_pose_lib().get("categories", []))
                sc_cnt = sum(len(c.get("items", [])) for c in load_scene_lib().get("categories", []))
                s_cnt = len(load_styles().get("styles", []))
                c_cnt = sum(len(c.get("items", [])) for c in load_char_lib().get("categories", [])) + len(CHARACTERS_LIST)
                pa_cnt = len(load_pose_atlas_index().get("poses", []))
                if force_h:
                    _reset_model_files()
                snapshot = _refresh_comfy_caps(force=force_h) if comfy_ok else {}
                caps = snapshot.get("nodes") or {}
                ckpts = _get_available_checkpoints(comfy_online=comfy_ok)
                launch_cap = _inspect_comfy_launch_capability()
                launch_state = _get_comfy_launch_status(comfy_ok)
                out = {
                    "comfy": comfy_ok,
                    "comfy_url": COMFY_URL,
                    "comfy_version": comfy_version,
                    "comfy_install_type": COMFY_INSTALL_TYPE,
                    "comfy_installed": launch_cap["installed"],
                    "comfy_can_launch": launch_cap["can_launch"],
                    "comfy_launch_state": launch_state,
                    "comfy_launch_message": str(_COMFY_LAUNCH_STATE.get("message") or ""),
                    "auto_start_comfy": AUTO_START_COMFY,
                    "gpu_name": gpu_name,
                    "platform": sys.platform,
                    "is_mps": _comfy_uses_mps(),
                    "ollama": bool(ollama_models),
                    "ollama_models": ollama_models,
                    "ai_presets": AI_API_PRESETS,
                    **ai_meta,
                    "image_engine": IMAGE_ENGINE,
                    "image_active_profile_id": IMAGE_ACTIVE_PROFILE_ID,
                    "image_active_profile_name": (_find_image_profile(IMAGE_ACTIVE_PROFILE_ID) or {}).get("name") or "云端生图",
                    "image_api_profiles": _get_public_image_profiles(),
                    "image_api_presets": IMAGE_API_PRESETS,
                    "image_bridge_url": f"http://127.0.0.1:{RUNTIME_BIND_PORT}/v1",
                    "checkpoints": ckpts,
                    "anima_checkpoints": [c for c in ckpts if _is_anima_checkpoint(c, snapshot)],
                    "default_checkpoint": CHECKPOINT_NAME,
                    "controlnet": cn_ok,
                    "camie": camie_ok,
                    "has_face_detailer": bool(caps.get("FaceDetailer") and caps.get("UltralyticsDetectorProvider")),
                    "prediction_mode": "v_prediction" if _is_vpred_checkpoint(CHECKPOINT_NAME) else "eps",
                    "counts": {"wardrobe": w_cnt, "poses": p_cnt, "scenes": sc_cnt, "styles": s_cnt, "characters": c_cnt, "pose_atlas": pa_cnt},
                }
                _HEALTH_CACHE["data"] = out
                _HEALTH_CACHE["ts"] = time.time()
            self._send_json(200, out)
            return
        if self.path.startswith("/api/gallery/showcase"):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            force_refresh = str((qs.get("refresh") or ["0"])[0]).strip().lower() in ("1", "true", "yes")
            self._send_json(200, load_community_showcase(force_refresh=force_refresh))
            return
        if self.path.startswith("/api/gallery/meta"):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            fname = os.path.basename((qs.get("filename") or [""])[0])
            sub = (qs.get("subfolder") or [""])[0].strip("/\\")
            out_dir = _get_effective_output_dir()
            target = _safe_subpath(out_dir, sub, fname) if fname else ""
            if fname and (not target or not os.path.isfile(target)) and os.path.isdir(out_dir):
                for root_d, _, fnames in os.walk(out_dir):
                    if fname in fnames:
                        cand = _safe_subpath(out_dir, os.path.relpath(os.path.join(root_d, fname), out_dir))
                        if cand and os.path.isfile(cand):
                            target = cand
                            break
            if target and os.path.isfile(target):
                with open(target, "rb") as f:
                    raw = f.read()
                try:
                    meta = extract_comfy_png_meta(raw)
                except (TypeError, AttributeError, ValueError, IndexError, KeyError):
                    meta = {"found": False, "error": "无法解析图片工作流"}
                with Image.open(io.BytesIO(raw)) as im:
                    source = im.info.get("studio_upscale_source")
                    if source:
                        try:
                            source = json.loads(source)
                            if isinstance(source, str):
                                meta["upscale_source"] = source
                        except (ValueError, TypeError):
                            pass
                    if im.format == "PNG" and not im.is_animated and _gallery_upscale_model(_refresh_comfy_caps()):
                        meta["can_upscale"] = True
                        meta["upscale_size"] = [im.width * 2, im.height * 2]
            else:
                meta = {"found": False, "error": "文件不存在"}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(meta, ensure_ascii=False).encode("utf-8"))
            return
        if self.path.startswith("/api/gallery"):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            limit = min(300, max(1, int((qs.get("limit") or ["120"])[0])))
            sfw_only = str((qs.get("sfw") or ["0"])[0]).strip().lower() in ("1", "true", "yes")
            out_dir = _get_effective_output_dir()
            found = []
            all_folders = set()
            if os.path.isdir(out_dir):
                for root_d, dirnames, fnames in os.walk(out_dir):
                    rel = os.path.relpath(root_d, out_dir)
                    sub = "" if rel == "." else rel.replace("\\", "/")
                    if _is_gallery_excluded_sub(sub):
                        dirnames[:] = []
                        continue
                    dirnames[:] = [
                        d for d in dirnames
                        if not _is_gallery_excluded_sub(f"{sub}/{d}" if sub else d)
                    ]
                    if sub:
                        all_folders.add(sub)
                    for fn in fnames:
                        if not fn.lower().endswith(".png"):
                            continue
                        if fn.startswith(("web8199_dwpose_tmp", "_char_prev_", "_pub_style_", "_style_prev_", "_tmp_", "_test_", "_sanity_")):
                            continue
                        fp = os.path.join(root_d, fn)
                        try:
                            mt = os.path.getmtime(fp)
                        except Exception:
                            mt = 0
                        found.append((mt, fn, sub, fp))
            found.sort(key=lambda x: x[0], reverse=True)
            items = []
            for mt, fn, sub, fp in found:
                if len(items) >= limit:
                    break
                if sfw_only and _is_png_file_nsfw(fp, mt):
                    continue
                q = urllib.parse.urlencode({"filename": fn, "subfolder": sub, "type": "output"})
                items.append({
                    "filename": fn,
                    "subfolder": sub,
                    "mtime": mt,
                    "mtime_str": time.strftime("%m-%d %H:%M", time.localtime(mt)),
                    "url": f"/api/comfy/image?{q}",
                })
            self._send_json(200, {
                "items": items,
                "folders": sorted(all_folders),
                "total": len(found),
                "sfw": sfw_only,
                "trash_label": _get_os_trash_label(),
            })
            return
        if self.path == "/favicon.ico":
            ico_path = os.path.join(BASE_DIR, "studio_web", "static", "brand", "xingying_logo_v2_favicon.ico")
            if os.path.isfile(ico_path):
                with open(ico_path, "rb") as f:
                    ico_bytes = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/x-icon")
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(ico_bytes)))
                self.end_headers()
                self.wfile.write(ico_bytes)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Content-Length", str(len(_FAVICON_SVG)))
            self.end_headers()
            self.wfile.write(_FAVICON_SVG)
            return
        if self.path == "/legacy" or self.path.startswith("/legacy?"):
            self.send_response(302)
            self.send_header("Location", "/workbench.html")
            self.end_headers()
            return
        # Serve modular multi-level Studio Web pages from studio_web/
        clean_path = urllib.parse.urlparse(self.path).path
        if clean_path in ("", "/"):
            rel_file = "workbench.html"
        else:
            rel_file = clean_path.lstrip("/")
        safe_path = _safe_subpath(STUDIO_WEB_DIR, rel_file)
        if safe_path and os.path.isfile(safe_path):
            ext = os.path.splitext(safe_path)[1].lower()
            ctype = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8",
                ".webmanifest": "application/manifest+json; charset=utf-8",
                ".ico": "image/x-icon",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
                ".svg": "image/svg+xml",
            }.get(ext, "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            with open(safe_path, "rb") as f:
                self.wfile.write(f.read())
            return
        self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"404 Not Found")

    def do_POST(self):
        if self.path == "/api/mac/switch" and _MAC_PROFILE:
            if not studio_mac.allowed_switch(self):
                self._send_json(403, {"error": "仅可从本机星映工作台切换。"})
                return
            try:
                url = studio_mac.run("original" if _MAC_PROFILE == "local" else "local")
            except Exception as exc:
                self._send_json(503, {"error": str(exc)})
                return
            self._send_json(200, {"url": url})
            return
        length = int(self.headers.get("Content-Length", "0"))
        if self.path.startswith("/api/creator/"):
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            if origin and origin not in ("http://" + host, "https://" + host):
                self._send_json(403, {"error":"请从当前星映工作台打开创作库"})
                return
            try:
                if not 0 < length <= 2 * 1024 * 1024:
                    raise ValueError("请求为空或超过 2 MiB")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("需要 JSON 对象")
                result = _creator_action(self.path[len("/api/creator/"):], data)
                self._send_json(200, result)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
                self._send_json(400, {"error": str(exc)[:300]})
            except (OSError, creator.sqlite3.Error) as exc:
                self._send_json(500, {"error": "无法读取图片或本机创作库，请检查目录与权限"})
            return
        if self.path.startswith("/api/packs/import"):
            try:
                if not studio_packs:
                    raise RuntimeError("studio_packs 未加载")
                if length <= 0:
                    raise ValueError("未收到有效的 .zip 文件内容")
                if length > studio_packs.MAX_PACK_ZIP_BYTES:
                    self._send_json(413, {"ok": False, "error": "扩展包体积超过限制（最大 64 MB）"})
                    return
                parsed = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(parsed.query)
                ctype = str(self.headers.get("Content-Type", "")).lower()
                raw = self.rfile.read(length)
                age_confirmed = str((q.get("age_confirmed") or ["0"])[0]).strip().lower() in ("1", "true", "yes")
                if "application/json" in ctype:
                    jbody = json.loads(raw.decode("utf-8"))
                    zip_bytes = base64.b64decode(jbody.get("zip_b64", ""))
                    if "age_confirmed" in jbody:
                        age_confirmed = bool(jbody.get("age_confirmed"))
                else:
                    zip_bytes = raw
                out = studio_packs.import_pack_zip(
                    zip_bytes,
                    overwrite=True,
                    initial_disabled_if_nsfw=(not age_confirmed),
                )
                try:
                    _fresh_guards = studio_packs.get_pack_guards()
                    _PACK_GUARDS.clear()
                    _PACK_GUARDS.update(_fresh_guards)
                    _HEALTH_CACHE["ts"] = 0.0
                except Exception:
                    pass
                self._send_json(200, out)
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
        t0 = time.time()
        try:
            if self.path == "/api/rewrite":
                res, used, is_multi = rewrite_prompt(
                    body.get("base_tags", ""),
                    body.get("chinese_instruction", ""),
                    body.get("wardrobe_tags", ""),
                    body.get("mode", DEFAULT_CHAR_MODE),
                    body.get("model", "qwen2.5:7b"),
                    body.get("style_preset", "twitter_cel_crisp"),
                    bool(body.get("cpu_only", True)),
                    person_mode=body.get("person_mode", "solo"),
                    second_char_mode=body.get("second_char_mode", ""),
                    second_wardrobe_tags=body.get("second_wardrobe_tags", ""),
                    second_char_extra=body.get("second_char_extra", ""),
                    second_char_side=body.get("second_char_side", ""),
                    duo_gender=body.get("duo_gender", "auto"),
                )
                out = {"result": res, "model_used": used, "is_multi": is_multi, "elapsed": round(time.time() - t0, 2)}
            elif self.path == "/api/refine":
                res, used, added, removed, is_multi, reason, calibrated, dropped_junk = refine_prompt(
                    body.get("current_prompt", ""),
                    body.get("feedback", ""),
                    body.get("prev_feedbacks", []),
                    body.get("mode", DEFAULT_CHAR_MODE),
                    body.get("model", "gemma3:12b"),
                    body.get("style_preset", "twitter_cel_crisp"),
                    bool(body.get("cpu_only", False)),
                    body.get("protected_tags", []),
                    body.get("wardrobe_tags", ""),
                    person_mode=body.get("person_mode", "solo"),
                    second_char_mode=body.get("second_char_mode", ""),
                    second_wardrobe_tags=body.get("second_wardrobe_tags", ""),
                    second_char_extra=body.get("second_char_extra", ""),
                    second_char_side=body.get("second_char_side", ""),
                    duo_gender=body.get("duo_gender", "auto"),
                )
                out = {
                    "result": res, "model_used": used, "added": added, "removed": removed,
                    "is_multi": is_multi, "reason": reason, "calibrated": calibrated,
                    "dropped_junk": dropped_junk, "elapsed": round(time.time() - t0, 2),
                }
            elif self.path == "/api/update/apply":
                out = apply_incremental_patch(
                    body.get("patch_url", ""),
                    body.get("patch_sha256", ""),
                )
            elif self.path == "/api/state":
                _patch_studio_state(body)
                out = {"ok": True}
            elif self.path == "/api/state/ref_image":
                b64 = body.get("image_b64", "")
                if not b64:
                    if os.path.isfile(STUDIO_LAST_REF_PATH):
                        os.remove(STUDIO_LAST_REF_PATH)
                    out = {"ok": True, "has_ref_image": False}
                else:
                    raw = _decode_b64_img(b64)
                    if raw:
                        os.makedirs(os.path.dirname(os.path.abspath(STUDIO_LAST_REF_PATH)), exist_ok=True)
                        im = Image.open(io.BytesIO(raw)).convert("RGB")
                        im.save(STUDIO_LAST_REF_PATH, "JPEG", quality=92)
                    out = {"ok": True, "has_ref_image": True}
            elif self.path == "/api/save_rule":
                ok = append_manual_rule(body.get("rule", ""))
                out = {"ok": ok}
            elif self.path == "/api/wardrobe/scan":
                if wardrobe_extractor is None:
                    out = {"scanned": 0, "added": 0, "wardrobe": load_wardrobe(), "note": "未安装可选批量扫描脚本"}
                else:
                    stats = wardrobe_extractor.scan_and_merge_wardrobe()
                    out = {"scanned": stats["scanned"], "added": stats["added"], "wardrobe": load_wardrobe()}
            elif self.path == "/api/wardrobe/add":
                out = add_wardrobe_item(
                    body.get("cat_id", "01_泳装"),
                    body.get("name", ""),
                    body.get("tags", ""),
                    body.get("preview_b64", ""),
                )
            elif self.path == "/api/wardrobe/update":
                out = update_wardrobe_item(
                    body.get("id", ""),
                    name=body.get("name"),
                    tags=body.get("tags"),
                    cat_id=body.get("cat_id"),
                    preview_b64=body.get("preview_b64", ""),
                )
            elif self.path == "/api/wardrobe/delete":
                out = delete_wardrobe_item(body.get("id", ""))
            elif self.path == "/api/wardrobe/extract_tags":
                out = extract_wardrobe_from_image(body.get("image_b64", ""), body.get("threshold", 0.42))
            elif self.path == "/api/char_presets/extract_appearance":
                out = extract_char_appearance_only(body.get("image_b64", ""), body.get("threshold", 0.42))
            elif self.path == "/api/char_presets/add":
                out = add_char_preset(
                    body.get("cat_id", "07_自定义收藏角色"),
                    body.get("name", ""),
                    body.get("tags", ""),
                    body.get("lora_name", ""),
                    body.get("extra_neg", ""),
                    body.get("gender", ""),
                    body.get("preview_b64", ""),
                    anima_lora_name=body.get("anima_lora_name", ""),
                    trigger_token=body.get("trigger_token", ""),
                )
            elif self.path == "/api/char_presets/update":
                out = update_char_preset(
                    body.get("id", ""),
                    name=body.get("name"),
                    tags=body.get("tags"),
                    lora_name=body.get("lora_name"),
                    anima_lora_name=body.get("anima_lora_name"),
                    trigger_token=body.get("trigger_token"),
                    extra_neg=body.get("extra_neg"),
                    gender=body.get("gender"),
                    cat_id=body.get("cat_id"),
                    preview_b64=body.get("preview_b64", ""),
                )
            elif self.path == "/api/char_presets/delete":
                out = delete_char_preset(body.get("id", ""))
            elif self.path == "/api/poses/add":
                out = add_pose_item(
                    body.get("cat_id", "06_我的收藏姿势"),
                    body.get("name", ""),
                    body.get("tags", ""),
                    body.get("preview_b64", ""),
                    bool(body.get("extract_skeleton", True)),
                )
            elif self.path == "/api/poses/update":
                out = update_pose_item(
                    body.get("id", ""),
                    name=body.get("name"),
                    tags=body.get("tags"),
                    cat_id=body.get("cat_id"),
                    preview_b64=body.get("preview_b64", ""),
                )
            elif self.path == "/api/poses/delete":
                out = delete_pose_item(body.get("id", ""))
            elif self.path == "/api/poses/extract_tags":
                out = {"pose_tags": extract_pose_tags_only(body.get("raw_tags", ""))}
            elif self.path == "/api/scenes/add":
                out = add_scene_item(
                    body.get("cat_id", "06_my_scenes"),
                    body.get("name", ""),
                    body.get("tags", ""),
                    body.get("preview_b64", ""),
                    bool(body.get("nsfw", False)),
                )
            elif self.path == "/api/scenes/update":
                out = update_scene_item(
                    body.get("id", ""),
                    name=body.get("name"),
                    tags=body.get("tags"),
                    cat_id=body.get("cat_id"),
                    preview_b64=body.get("preview_b64", ""),
                    nsfw=body.get("nsfw"),
                )
            elif self.path == "/api/scenes/delete":
                out = delete_scene_item(body.get("id", ""))
            elif self.path == "/api/scenes/extract_tags":
                out = {"scene_tags": extract_scene_tags_only(body.get("raw_tags", ""))}
            elif self.path == "/api/styles/add":
                out = add_style_item(
                    body.get("name", ""),
                    body.get("tags", ""),
                    body.get("use_case", ""),
                    body.get("tip", ""),
                    body.get("preview_b64", ""),
                    bool(body.get("nsfw", False)),
                )
            elif self.path == "/api/styles/update":
                out = update_style_item(
                    body.get("id", ""),
                    name=body.get("name"),
                    tags=body.get("tags"),
                    use_case=body.get("use_case"),
                    tip=body.get("tip"),
                    preview_b64=body.get("preview_b64", ""),
                    nsfw=body.get("nsfw"),
                )
            elif self.path == "/api/styles/delete":
                out = delete_style_item(body.get("id", ""))
            elif self.path == "/api/packs/export":
                if not studio_packs:
                    raise RuntimeError("studio_packs 未加载")
                preview_only = bool(body.get("preview_only", False))
                sfw_only = bool(body.get("sfw_only", False))
                strip_local_paths = bool(body.get("strip_local_paths", sfw_only))
                zip_bytes, summary = studio_packs.export_custom_pack_zip(
                    pack_id=body.get("pack_id", "my_custom_pack"),
                    name=body.get("name", ""),
                    version=body.get("version", "1.0.0"),
                    description=body.get("description", ""),
                    author=body.get("author", ""),
                    core_data={
                        "char_presets": _load_core_char_lib(),
                        "wardrobe": _load_core_wardrobe(),
                        "poses": _load_core_pose_lib(),
                        "scenes": _load_core_scene_lib(),
                        "styles": _load_core_styles(),
                    },
                    preview_dirs={
                        "char_presets": [CHAR_PREVIEW_DIR],
                        "wardrobe": [WARDROBE_PREVIEW_DIR],
                        "poses": [POSE_PREVIEW_DIR],
                        "scenes": [SCENE_PREVIEW_DIR],
                        "styles": [STYLE_PREVIEW_DIR, _resolve_repo_path("assets/public_style_previews", "public_style_previews")],
                    },
                    skeleton_dir=POSE_SKELETON_DIR,
                    selected_ids=body.get("selected_ids"),
                    preview_only=preview_only,
                    sfw_only=sfw_only,
                    strip_local_paths=strip_local_paths,
                    nsfw_text_checker=_is_nsfw_prompt_text,
                )
                if preview_only:
                    out = summary
                else:
                    fn = f"{summary['pack_id']}_v{summary['version']}.zip"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", f'attachment; filename="{fn}"')
                    self.send_header("X-Pack-Summary", urllib.parse.quote(json.dumps(summary, ensure_ascii=False)))
                    self.send_header("Content-Length", str(len(zip_bytes)))
                    self.end_headers()
                    self.wfile.write(zip_bytes)
                    return
            elif self.path == "/api/packs/prepare_submit":
                if not studio_packs:
                    raise RuntimeError("studio_packs 未加载")
                _, summary = studio_packs.export_custom_pack_zip(
                    pack_id=body.get("pack_id", "my_custom_pack"),
                    name=body.get("name", ""),
                    version=body.get("version", "1.0.0"),
                    description=body.get("description", ""),
                    author=body.get("author", ""),
                    core_data={
                        "char_presets": _load_core_char_lib(),
                        "wardrobe": _load_core_wardrobe(),
                        "poses": _load_core_pose_lib(),
                        "scenes": _load_core_scene_lib(),
                        "styles": _load_core_styles(),
                    },
                    preview_dirs={
                        "char_presets": [CHAR_PREVIEW_DIR],
                        "wardrobe": [WARDROBE_PREVIEW_DIR],
                        "poses": [POSE_PREVIEW_DIR],
                        "scenes": [SCENE_PREVIEW_DIR],
                        "styles": [STYLE_PREVIEW_DIR, _resolve_repo_path("assets/public_style_previews", "public_style_previews")],
                    },
                    skeleton_dir=POSE_SKELETON_DIR,
                    selected_ids=body.get("selected_ids"),
                    preview_only=True,
                    sfw_only=True,
                    strip_local_paths=True,
                    nsfw_text_checker=_is_nsfw_prompt_text,
                )
                repo = str(body.get("repo") or UPDATE_REPO or "").strip().strip("/")
                issue_url, feature_url = _build_github_submit_urls(
                    repo,
                    summary["pack_id"],
                    summary["name"],
                    summary["version"],
                    summary.get("submission_markdown", ""),
                )
                out = {
                    **summary,
                    "repo": repo,
                    "issue_url": issue_url,
                    "feature_issue_url": feature_url,
                }
            elif self.path == "/api/packs/install_remote":
                out = install_remote_community_pack(
                    download_url=body.get("download_url", ""),
                    expected_sha256=body.get("sha256", ""),
                    age_confirmed=bool(body.get("age_confirmed", False)),
                )
            elif self.path == "/api/sync_prompt":
                cur_p = (body.get("current_prompt") or "").strip()
                mode = body.get("mode", DEFAULT_CHAR_MODE)
                style_preset = body.get("style_preset", "twitter_cel_crisp")
                w_tags = (body.get("wardrobe_tags") or "").strip()
                swap_clothes = bool(body.get("swap_clothes", False))
                swap_scene = bool(body.get("swap_scene", False))
                scene_tags = (body.get("scene_tags") or "").strip()
                prev_scene_tags = (body.get("prev_scene_tags") or "").strip()
                person_mode = str(body.get("person_mode", "solo") or "solo").strip().lower()
                duo_gender = str(body.get("duo_gender", "auto") or "auto").strip().lower()
                second_char_mode = str(body.get("second_char_mode", "") or "").strip()
                second_wardrobe_tags = str(body.get("second_wardrobe_tags", "") or "").strip()
                second_char_extra = str(body.get("second_char_extra", "") or "").strip()
                second_char_side = str(body.get("second_char_side", "") or "").strip()
                prev_mode = str(body.get("prev_mode", "") or "").strip()
                prev_second_char_mode = str(body.get("prev_second_char_mode", "") or "").strip()
                eff_pm = _resolve_effective_person_mode(person_mode, mode, second_char_mode, duo_gender=duo_gender)
                has_explicit_inputs = bool(
                    cur_p or w_tags or scene_tags or second_char_mode or second_wardrobe_tags
                    or second_char_extra or eff_pm != "solo" or (mode and mode not in ("general", "scenery"))
                )
                if not has_explicit_inputs:
                    out = {"result": "", "is_multi": False, "effective_person_mode": eff_pm}
                else:
                    multi = (eff_pm != "solo")
                    old_body = strip_fixed_parts(
                        cur_p, style_preset, strip_counts=True,
                        prev_modes=[prev_mode, prev_second_char_mode, mode, second_char_mode],
                    ) if cur_p else ""
                    if swap_scene:
                        prev_sc_low = set()
                        for tok in str(prev_scene_tags or "").split(","):
                            tl = tok.strip(" `\"'.").lower()
                            if tl:
                                prev_sc_low.add(tl)
                                prev_sc_low.add(re.sub(r"^\(\s*|\s*(?::[\d.]+)?\s*\)$", "", tl).strip())
                        kept_body = []
                        for raw_t in old_body.split(","):
                            t = raw_t.strip()
                            if not t:
                                continue
                            tl = t.lower()
                            bare = re.sub(r"^\(\s*|\s*(?::[\d.]+)?\s*\)$", "", tl).strip()
                            if prev_sc_low and (tl in prev_sc_low or bare in prev_sc_low):
                                continue
                            kept_body.append(t)
                        if scene_tags:
                            kept_body.extend([x.strip() for x in scene_tags.split(",") if x.strip()])
                        old_body = ", ".join(kept_body)
                    if swap_clothes:
                        # Strip old clothes even when user cleared wardrobe to empty
                        cleaned_body = ", ".join(
                            t.strip() for t in old_body.split(",")
                            if t.strip() and not CLOTHING_STRIP_RE.search(t.strip())
                        )
                        final_str, _ = clean_and_assemble(
                            cleaned_body, mode, style_preset, wardrobe_tags=w_tags,
                            is_multi=multi, person_mode=eff_pm, second_char_mode=second_char_mode,
                            second_wardrobe_tags=second_wardrobe_tags, second_char_extra=second_char_extra,
                            second_char_side=second_char_side, duo_gender=duo_gender,
                        )
                    elif multi and (w_tags or second_wardrobe_tags or second_char_extra or second_char_side):
                        # Preserve per-character left/right wardrobe binding when switching characters or styles in dual mode
                        known_w_low = {"alternate costume"} | set(_SPATIAL_ANCHOR_LOW)
                        for seg in (w_tags, second_wardrobe_tags, second_char_extra):
                            for tok in str(seg or "").split(","):
                                tl = tok.strip(" `\"'.").lower()
                                if tl:
                                    known_w_low.add(tl)
                        preserved_body = ", ".join(
                            t.strip() for t in old_body.split(",")
                            if t.strip() and t.strip().lower() not in known_w_low
                        )
                        final_str, _ = clean_and_assemble(
                            preserved_body, mode, style_preset, wardrobe_tags=w_tags,
                            is_multi=multi, person_mode=eff_pm, second_char_mode=second_char_mode,
                            second_wardrobe_tags=second_wardrobe_tags, second_char_extra=second_char_extra,
                            second_char_side=second_char_side, strip_raw_clothing=False, duo_gender=duo_gender,
                        )
                    else:
                        # Style, character, or person-mode swap only: keep body/clothing/pose 100% untouched
                        final_str, _ = clean_and_assemble(
                            old_body, mode, style_preset, wardrobe_tags="",
                            is_multi=multi, person_mode=eff_pm, second_char_mode=second_char_mode,
                            second_char_side=second_char_side, duo_gender=duo_gender,
                        )
                    out = {"result": final_str, "is_multi": multi, "effective_person_mode": eff_pm}
            elif self.path == "/api/wd14_tag":
                cleaned, raw_t, cnt, bg_cnt = run_camie_from_b64(
                    body.get("image_b64", ""),
                    float(body.get("threshold", 0.48)),
                    0.28,
                    bool(body.get("strip_appearance", True)),
                    bool(body.get("strip_clothing", True)),
                    body.get("intent", "compact"),
                    int(body.get("max_tags", 38)),
                )
                out = {
                    "tags": cleaned, "raw_tags": raw_t, "count": cnt,
                    "bg_boosted": bg_cnt, "engine_used": "Camie-Tagger v2",
                    "intent": body.get("intent", "compact"),
                    "elapsed": round(time.time() - t0, 2),
                }
            elif self.path == "/api/gallery/upscale":
                out = _submit_gallery_upscale(body)
            elif self.path == "/api/comfy/generate":
                try:
                    out = _submit_comfy_generate_dict(body)
                except _CharacterBindingError as exc:
                    out = {"error": str(exc), "repair": exc.repair}
            elif self.path == "/api/comfy/interrupt":
                out = comfy_interrupt(clear_queue=bool(body.get("clear_queue", False)))
            elif self.path == "/api/system/free_models":
                out = free_loaded_models(target=body.get("target", "all"))
            elif self.path == "/api/vl/diagnose":
                res_bytes = _decode_b64_img(body.get("result_image_b64", ""))
                if res_bytes is None and body.get("comfy_image"):
                    ci = body["comfy_image"]
                    fname = os.path.basename(ci.get("filename", ""))
                    qs = urllib.parse.urlencode({
                        "filename": fname,
                        "subfolder": ci.get("subfolder", ""),
                        "type": ci.get("type", "output"),
                    })
                    try:
                        with _urlopen_local(f"{COMFY_URL}/view?{qs}", timeout=15) as r:
                            res_bytes = r.read()
                    except Exception:
                        # Fallback: search output subfolders in case the file was organized/moved
                        if os.path.isdir(COMFY_OUTPUT_DIR):
                            for root_d, _, fnames in os.walk(COMFY_OUTPUT_DIR):
                                if fname in fnames:
                                    with open(os.path.join(root_d, fname), "rb") as f:
                                        res_bytes = f.read()
                                    break
                if not res_bytes:
                    raise RuntimeError("未找到待诊断的成图")
                ref_bytes = _decode_b64_img(body.get("ref_image_b64", ""))
                diag, fix, used, cmp_ref = vl_diagnose_images(
                    res_bytes,
                    ref_bytes,
                    body.get("current_prompt", ""),
                    body.get("user_note", ""),
                    bool(body.get("cpu_only", True)),
                    body.get("model", ""),
                )
                out = {
                    "diagnosis": diag,
                    "fix_instruction": fix,
                    "model_used": used,
                    "compared_ref": cmp_ref,
                    "elapsed": round(time.time() - t0, 2),
                }
            elif self.path == "/api/vl/describe_ref":
                ref_bytes = _decode_b64_img(body.get("ref_image_b64", ""))
                if not ref_bytes:
                    raise RuntimeError("未找到参考图")
                tags_str, used = vl_describe_ref_image(
                    ref_bytes,
                    bool(body.get("strip_appearance", True)),
                    bool(body.get("cpu_only", False)),
                    body.get("camie_tags", ""),
                    body.get("intent", "compact"),
                    bool(body.get("strip_clothing", True)),
                    body.get("model", ""),
                )
                out = {"tags": tags_str, "model_used": used, "elapsed": round(time.time() - t0, 2)}
            elif self.path == "/api/models/pull_ollama":
                out = _start_ollama_pull(body.get("model", ""))
            elif self.path == "/api/models/delete_ollama":
                out = _delete_ollama_model(body.get("model", ""))
            elif self.path == "/api/models/download_camie":
                out = _start_setup_download(["camie_v2"], use_mirror=bool(body.get("mirror", True)))
            elif self.path == "/api/setup/scan_comfy":
                out = scan_and_configure_comfy(body.get("custom_root", ""), body.get("custom_url", ""))
            elif self.path == "/api/comfy/launch":
                out = launch_local_comfyui(reason="manual", force=bool(body.get("force")))
            elif self.path == "/api/comfy/autostart_config":
                out = update_comfy_autostart_config(body)
            elif self.path == "/api/setup/download":
                ids = body.get("item_ids") if body.get("item_ids") is not None else body.get("item_id")
                out = _start_setup_download(ids, use_mirror=bool(body.get("mirror", True)))
            elif self.path == "/api/setup/cancel":
                out = _cancel_setup_download()
            elif self.path == "/api/setup/install_node":
                out = _start_node_install(body.get("node_id", ""))
            elif self.path == "/api/ai/config":
                out = update_ai_config(body)
            elif self.path == "/api/ai/models":
                out = fetch_ai_api_models(body)
            elif self.path == "/api/ai/test":
                out = test_ai_api_connection(body)
            elif self.path == "/api/image_api/config":
                out = update_image_api_config(body)
            elif self.path == "/api/cloud_image/generate":
                out = _call_cloud_image_generate(body)
            elif self.path.partition("?")[0] == "/v1/images/generations":
                try:
                    v1_out = _handle_openai_images_generation(body, req_host=str(self.headers.get("Host") or ""))
                    self._send_json(200, v1_out, cors=True)
                except ValueError as ve:
                    self._send_json(400, {"error": {"message": str(ve), "type": "invalid_request_error"}}, cors=True)
                except Exception as ee:
                    self._send_json(502, {"error": {"message": str(ee), "type": "api_error"}}, cors=True)
                return
            elif self.path == "/api/models/open_dir":
                kind = str(body.get("kind") or "controlnet").strip().lower()
                data_base = COMFY_DATA_ROOT if os.path.isdir(COMFY_DATA_ROOT) else COMFY_ROOT
                dir_map = {
                    "controlnet": COMFY_CONTROLNET_DIR,
                    "checkpoints": os.path.join(data_base, "models", "checkpoints"),
                    "upscalers": os.path.join(data_base, "models", "upscale_models"),
                    "ultralytics": os.path.join(data_base, "models", "ultralytics", "bbox"),
                    "custom_nodes": os.path.join(data_base, "custom_nodes"),
                    "comfy_root": data_base,
                    "loras": os.path.join(data_base, "models", "loras"),
                    "camie": os.path.dirname(os.path.abspath(CAMIE_ONNX_PATH)),
                }
                tdir = os.path.abspath(dir_map.get(kind, COMFY_CONTROLNET_DIR))
                os.makedirs(tdir, exist_ok=True)
                _open_local_path(tdir, select_file=False)
                out = {"ok": True, "path": tdir}
            elif self.path == "/api/preview/bind":
                kind = str(body.get("kind") or "wardrobe").strip().lower()
                item_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(body.get("item_id") or "").strip())
                if not item_id:
                    raise ValueError("缺少目标条目 item_id")
                img_bytes = _decode_b64_img(body.get("image_b64", ""))
                if img_bytes is None and body.get("comfy_image"):
                    ci = body["comfy_image"]
                    fname = os.path.basename(ci.get("filename", ""))
                    sub = str(ci.get("subfolder", "") or "").strip("/\\")
                    target = _safe_subpath(COMFY_OUTPUT_DIR, sub, fname) if fname else ""
                    if fname and (not target or not os.path.isfile(target)) and os.path.isdir(COMFY_OUTPUT_DIR):
                        for root_d, _, fnames in os.walk(COMFY_OUTPUT_DIR):
                            if fname in fnames:
                                cand = _safe_subpath(COMFY_OUTPUT_DIR, os.path.relpath(os.path.join(root_d, fname), COMFY_OUTPUT_DIR))
                                if cand and os.path.isfile(cand):
                                    target = cand
                                    break
                    if target and os.path.isfile(target):
                        with open(target, "rb") as f:
                            img_bytes = f.read()
                if not img_bytes:
                    raise RuntimeError("未找到当前画布成图")
                im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                im.thumbnail((480, 672), Image.LANCZOS)
                if kind == "char":
                    os.makedirs(CHAR_PREVIEW_DIR, exist_ok=True)
                    dst = os.path.join(CHAR_PREVIEW_DIR, f"{item_id}.jpg")
                    url_path = f"/char_preview/{item_id}.jpg"
                    im.save(dst + ".tmp", "JPEG", quality=88, optimize=True)
                    os.replace(dst + ".tmp", dst)
                    cdata = _load_core_char_lib()
                    changed = False
                    for cat in cdata.get("categories", []):
                        for it in cat.get("items", []):
                            if it.get("id") == item_id:
                                it["preview"] = url_path
                                changed = True
                    if changed:
                        _atomic_write_json(CHAR_LIB_PATH, cdata)
                elif kind == "scene":
                    os.makedirs(SCENE_PREVIEW_DIR, exist_ok=True)
                    dst = os.path.join(SCENE_PREVIEW_DIR, f"{item_id}.jpg")
                    url_path = f"/scene_preview/{item_id}.jpg"
                    im.save(dst + ".tmp", "JPEG", quality=88, optimize=True)
                    os.replace(dst + ".tmp", dst)
                    scdata = _load_core_scene_lib()
                    sc_changed = False
                    for cat in scdata.get("categories", []):
                        for it in cat.get("items", []):
                            if it.get("id") == item_id:
                                it["preview"] = url_path
                                sc_changed = True
                    if sc_changed:
                        _atomic_write_json(SCENE_LIB_PATH, scdata)
                elif kind == "style":
                    os.makedirs(STYLE_PREVIEW_DIR, exist_ok=True)
                    dst = os.path.join(STYLE_PREVIEW_DIR, f"{item_id}.jpg")
                    url_path = f"/style_preview/{item_id}.jpg"
                    im.save(dst + ".tmp", "JPEG", quality=88, optimize=True)
                    os.replace(dst + ".tmp", dst)
                    sdata = _load_core_styles()
                    s_changed = False
                    for s in sdata.get("styles", []):
                        if s.get("id") == item_id:
                            s["preview"] = url_path
                            s_changed = True
                    if s_changed:
                        _atomic_write_json(STYLES_PATH, sdata)
                else:
                    os.makedirs(WARDROBE_PREVIEW_DIR, exist_ok=True)
                    dst_name = f"mod_{item_id}.jpg" if kind == "modifier" else f"{item_id}.jpg"
                    dst = os.path.join(WARDROBE_PREVIEW_DIR, dst_name)
                    url_path = f"/wardrobe_preview/{dst_name}"
                    im.save(dst + ".tmp", "JPEG", quality=88, optimize=True)
                    os.replace(dst + ".tmp", dst)
                    if kind != "modifier":
                        wdata = _load_core_wardrobe()
                        w_changed = False
                        for cat in wdata.get("categories", []):
                            for it in cat.get("items", []):
                                if it.get("id") == item_id:
                                    it["preview"] = url_path
                                    w_changed = True
                        if w_changed:
                            _atomic_write_json(WARDROBE_PATH, wdata)
                out = {"ok": True, "preview": url_path, "item_id": item_id, "kind": kind}
            elif self.path == "/api/sfw/check_prompt":
                out = {"ok": True, "nsfw": _is_nsfw_prompt_text(body.get("text", ""))}
            elif self.path == "/api/png_meta":
                img_bytes = _decode_b64_img(body.get("image_b64", ""))
                if not img_bytes:
                    out = {"found": False, "error": "未提供图片"}
                else:
                    out = extract_comfy_png_meta(img_bytes)
            elif self.path == "/api/packs/toggle":
                if not studio_packs:
                    raise RuntimeError("studio_packs 未加载")
                out = studio_packs.set_pack_enabled(
                    body.get("pack_id", ""),
                    bool(body.get("enabled", True)),
                )
                try:
                    _fresh_guards = studio_packs.get_pack_guards()
                    _PACK_GUARDS.clear()
                    _PACK_GUARDS.update(_fresh_guards)
                    _HEALTH_CACHE["ts"] = 0.0
                except Exception:
                    pass
            elif self.path.startswith("/api/dlc/"):
                parsed = urllib.parse.urlparse(self.path)
                rest = urllib.parse.unquote(parsed.path[len("/api/dlc/"):])
                parts = rest.split("/", 1)
                pack_id = parts[0] if parts else ""
                subpath = parts[1] if len(parts) == 2 else ""
                query = urllib.parse.parse_qs(parsed.query)
                if not studio_packs or not pack_id:
                    status, ctype, payload = 404, "application/json; charset=utf-8", {"error": "DLC 系统未就绪"}
                else:
                    status, ctype, payload = studio_packs.dispatch_dlc_api(
                        pack_id, "POST", subpath, query, body, _build_dlc_host_ctx()
                    )
                self.send_response(int(status))
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                if isinstance(payload, (bytes, bytearray)):
                    self.wfile.write(payload)
                else:
                    self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
                return
            elif self.path == "/api/gallery/delete":
                out = _gallery_delete_items(body.get("items") or [])
            elif self.path == "/api/gallery/move":
                out = _gallery_move_items(
                    body.get("items") or [],
                    body.get("target_subfolder", ""),
                )
            elif self.path == "/api/gallery/prepare_share":
                out = _gallery_prepare_share(body)
            elif self.path == "/api/open_output":
                out_dir = _get_effective_output_dir()
                os.makedirs(out_dir, exist_ok=True)
                ci = body.get("comfy_image") or {}
                fname = os.path.basename(ci.get("filename", ""))
                sub = str(ci.get("subfolder", "") or "").strip("/\\")
                target = _safe_subpath(out_dir, sub, fname) if fname else ""
                if fname and (not target or not os.path.isfile(target)) and os.path.isdir(out_dir):
                    for root_d, _, fnames in os.walk(out_dir):
                        if fname in fnames:
                            cand = _safe_subpath(out_dir, os.path.relpath(os.path.join(root_d, fname), out_dir))
                            if cand and os.path.isfile(cand):
                                target = cand
                                break
                open_path = target if (target and os.path.isfile(target)) else out_dir
                if sys.platform == "win32":
                    import ctypes
                    if target and os.path.isfile(target):
                        ctypes.windll.shell32.ShellExecuteW(None, "open", "explorer.exe", f'/select,"{os.path.normpath(target)}"', None, 1)
                    else:
                        ctypes.windll.shell32.ShellExecuteW(None, "open", os.path.normpath(out_dir), None, None, 1)
                elif sys.platform == "darwin":
                    if target and os.path.isfile(target):
                        subprocess.Popen(["open", "-R", target])
                    else:
                        subprocess.Popen(["open", out_dir])
                else:
                    subprocess.Popen(["xdg-open", os.path.dirname(target) if (target and os.path.isfile(target)) else out_dir])
                out = {"ok": True, "path": open_path}
            else:
                self.send_response(404)
                self.end_headers()
                return
        except Exception as e:
            out = {"error": str(e)}
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))


def _resolve_comfy_output_file(filename, subfolder=""):
    fname = os.path.basename(str(filename or ""))
    if not fname:
        return ""
    sub = str(subfolder or "").strip("/\\")
    out_dir = _get_effective_output_dir()
    cand = _safe_subpath(out_dir, sub, fname)
    if cand and os.path.isfile(cand):
        return cand
    if os.path.isdir(out_dir):
        for root_d, _, fnames in os.walk(out_dir):
            if fname in fnames:
                hit = _safe_subpath(out_dir, os.path.relpath(os.path.join(root_d, fname), out_dir))
                if hit and os.path.isfile(hit):
                    return hit
    return ""


_GALLERY_EXCLUDED_TOP_DIRS = (
    "_系统内部缓存", "_share_exports", "pose_lib", "pose_fix", "wardrobe_classic", "_preview_tmp", "__pycache__",
)

_SHOWCASE_CACHE = {"ts": 0.0, "data": None}
_SHOWCASE_CACHE_LOCK = threading.Lock()
_DEFAULT_COMMUNITY_REPO = "lingning0806/Anime_Prompt_Studio"


def _resolve_showcase_repo() -> str:
    repo = str(UPDATE_REPO or "").strip().strip("/")
    if repo and "/" in repo:
        return repo
    return _DEFAULT_COMMUNITY_REPO


def _sanitize_showcase_item(item: dict):
    if not isinstance(item, dict):
        return None
    if item.get("nsfw") is True:
        return None
    img = str(item.get("image_url") or "").strip()
    if not img:
        return None
    allowed_local = ("/style_preview/", "/char_preview/", "/pose_preview/", "/static/")
    if not (img.startswith("https://") or img.startswith("http://") or img.startswith(allowed_local)):
        return None
    pos = str(item.get("positive") or "").strip()
    if _is_nsfw_prompt_text(pos) or _is_nsfw_prompt_text(item.get("title")):
        return None
    raw_tags = item.get("tags") or []
    tags = [str(t).strip() for t in raw_tags if str(t).strip()][:8] if isinstance(raw_tags, list) else []
    return {
        "id": str(item.get("id") or f"sc_{abs(hash(img)) % 100000}"),
        "title": str(item.get("title") or "社区精选作品").strip()[:80],
        "author": str(item.get("author") or "Community").strip()[:48],
        "category": str(item.get("category") or "general").strip().lower()[:32],
        "style_id": str(item.get("style_id") or "").strip()[:64],
        "style_name": str(item.get("style_name") or "").strip()[:80],
        "model_hint": str(item.get("model_hint") or "").strip()[:80],
        "image_url": img,
        "positive": pos,
        "negative": str(item.get("negative") or "").strip(),
        "seed": str(item.get("seed") or "").strip()[:32],
        "resolution": str(item.get("resolution") or "").strip()[:32],
        "note": str(item.get("note") or "").strip()[:300],
        "tags": tags,
        "featured": bool(item.get("featured")),
        "created_at": str(item.get("created_at") or "").strip()[:32],
    }


def load_community_showcase(force_refresh: bool = False) -> dict:
    """Fetch curated SFW community showcase artworks (remote GitHub raw JSON with local fallback)."""
    now = time.time()
    if not force_refresh:
        with _SHOWCASE_CACHE_LOCK:
            cached = _SHOWCASE_CACHE.get("data")
            if cached is not None and (now - _SHOWCASE_CACHE.get("ts", 0.0)) < 300.0:
                return cached

    repo = _resolve_showcase_repo()
    remote_urls = [
        f"https://raw.githubusercontent.com/{repo}/main/data/community_showcase.json",
    ]
    raw_doc = None
    source = "local"
    warning = ""

    for u in remote_urls:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": f"Konstellation-Atelier/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                if resp.status == 200:
                    parsed = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
                        raw_doc = parsed
                        source = "github"
                        break
        except Exception:
            continue

    if raw_doc is None:
        local_path = _resolve_repo_path("data/community_showcase.json", "community_showcase.json")
        if os.path.isfile(local_path):
            try:
                with open(local_path, "r", encoding="utf-8") as f:
                    raw_doc = json.load(f)
                source = "local"
            except Exception as e:
                warning = f"本地 community_showcase.json 读取失败：{e}"
                raw_doc = {"items": []}
        else:
            raw_doc = {"items": []}

    items = []
    for entry in (raw_doc.get("items") or []):
        clean = _sanitize_showcase_item(entry)
        if clean:
            items.append(clean)

    payload = {
        "ok": True,
        "source": source,
        "repo": repo,
        "updated_at": str((raw_doc or {}).get("updated_at") or ""),
        "submit_url": f"https://github.com/{repo}/issues/new?template=submit-showcase.yml",
        "items": items,
        "count": len(items),
        "warning": warning,
    }
    with _SHOWCASE_CACHE_LOCK:
        _SHOWCASE_CACHE["ts"] = now
        _SHOWCASE_CACHE["data"] = payload
    return payload


def _gallery_prepare_share(body: dict) -> dict:
    """Prepare an SFW-verified lightweight preview image + prefilled GitHub Showcase submission URL."""
    out_dir = _get_effective_output_dir()
    fp, fname, sub, err = _resolve_gallery_managed_png(body, out_dir)
    if err:
        return {"ok": False, "error": err}

    title = str(body.get("title") or "").strip()[:80]
    author = str(body.get("author") or "").strip()[:48]
    category = str(body.get("category") or "lightnovel (轻小说 / 逆光通透)").strip()[:64]
    style_model = str(body.get("style_model") or "").strip()[:120]
    note = str(body.get("note") or "").strip()[:300]

    # Extract original PNG metadata for verification and fallback
    meta = {}
    try:
        with open(fp, "rb") as f:
            meta = extract_comfy_png_meta(f.read()) or {}
    except Exception:
        meta = {}

    orig_pos = str(meta.get("positive") or "").strip()
    positive = str(body.get("positive") if body.get("positive") is not None else orig_pos).strip()
    negative = str(body.get("negative") if body.get("negative") is not None else (meta.get("negative") or "")).strip()
    seed = str(body.get("seed") if body.get("seed") is not None else (meta.get("seed") or "")).strip()[:32]
    res_str = str(body.get("resolution") or "").strip()
    if not res_str and meta.get("width") and meta.get("height"):
        res_str = f"{meta.get('width')}×{meta.get('height')}"

    # Strict public SFW guard (check both original PNG tags and user-edited text)
    if (
        _is_nsfw_prompt_text(orig_pos)
        or _is_nsfw_prompt_text(positive)
        or _is_nsfw_prompt_text(title)
        or _is_nsfw_prompt_text(note)
    ):
        return {
            "ok": False,
            "nsfw_blocked": True,
            "error": "检测到该图或提示词包含成人/敏感标签。公开社区灵感秀仅接收 100% 全年龄 (SFW) 作品，请更换全年龄成图。",
        }

    # Export clean, metadata-stripped lightweight JPEG preview into output/_share_exports/
    share_dir = _safe_subpath(out_dir, "_share_exports")
    if not share_dir:
        return {"ok": False, "error": "无法创建分享导出目录"}
    os.makedirs(share_dir, exist_ok=True)
    stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", os.path.splitext(fname)[0]).strip("_")[:48] or "artwork"
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    share_fname = f"{stem}_{stamp}_share.jpg"
    share_path = _safe_subpath(share_dir, share_fname)
    if not share_path:
        return {"ok": False, "error": "导出路径无效"}

    try:
        from PIL import Image
        with Image.open(fp) as im:
            w, h = im.size
            if not res_str:
                res_str = f"{w}×{h}"
            rgb = im.convert("RGB")
            max_side = 1280
            if max(w, h) > max_side:
                ratio = max_side / float(max(w, h))
                rgb = rgb.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.Resampling.LANCZOS)
            # Save clean JPEG without private local filesystem metadata
            rgb.save(share_path, "JPEG", quality=88, optimize=True)
    except Exception:
        # Fallback if PIL is unavailable
        share_fname = f"{stem}_{stamp}_share.png"
        share_path = _safe_subpath(share_dir, share_fname)
        shutil.copy2(fp, share_path)

    size_kb = max(1, int(round(os.path.getsize(share_path) / 1024.0)))
    display_title = title or os.path.splitext(fname)[0]
    params_lines = []
    if seed:
        params_lines.append(f"Seed: {seed}")
    if res_str:
        params_lines.append(f"Resolution: {res_str}")
    if note:
        params_lines.append(f"Notes: {note}")
    params_text = "\n".join(params_lines) if params_lines else "Shared from Konstellation Atelier Gallery"

    repo = _resolve_showcase_repo()
    query_params = {
        "template": "submit-showcase.yml",
        "title": f"[Showcase] {display_title}",
        "author": author,
        "category": category,
        "style_model": style_model,
        "positive": positive[:1600],
        "negative": negative[:600],
        "params": params_text[:600],
        "artwork": f"⬇️ 请将刚导出的轻量预览图 `{share_fname}`（{size_kb} KB）直接拖入此处：",
    }
    issue_url = f"https://github.com/{repo}/issues/new?" + urllib.parse.urlencode(query_params)

    md_card = (
        f"### 🌟 {display_title}\n"
        f"- **作者 / Author**: {author or 'Anonymous'}\n"
        f"- **分类 / Category**: {category}\n"
        + (f"- **画风与底模 / Style & Model**: {style_model}\n" if style_model else "")
        + (f"- **参数 / Params**: {params_text.replace(chr(10), ' · ')}\n" if params_text else "")
        + f"\n**正向提示词 / Positive Prompt:**\n```text\n{positive}\n```\n"
        + (f"\n**负向提示词 / Negative Prompt:**\n```text\n{negative}\n```\n" if negative else "")
    )

    return {
        "ok": True,
        "issue_url": issue_url,
        "repo": repo,
        "share_subfolder": "_share_exports",
        "share_filename": share_fname,
        "share_path": share_path,
        "size_kb": size_kb,
        "resolution": res_str,
        "markdown_card": md_card,
    }


def _is_gallery_excluded_sub(sub: str) -> bool:
    norm = str(sub or "").replace("\\", "/").strip("/")
    if not norm:
        return False
    first = norm.split("/", 1)[0]
    return first in _GALLERY_EXCLUDED_TOP_DIRS or first.startswith(".")


def _sanitize_gallery_subfolder(raw_sub: str) -> str:
    s = str(raw_sub or "").replace("\\", "/").strip().strip("/")
    if not s or s in ("根目录", "__ROOT__"):
        return ""
    parts = [p.strip() for p in s.split("/") if p.strip()]
    clean = []
    for p in parts:
        if p in (".", ".."):
            raise ValueError("目录名不允许包含相对路径 .. 或 .")
        if re.search(r'[<>:"|?*\x00-\x1f]', p):
            raise ValueError(f"目录名包含非法字符：{p}")
        clean.append(p)
    joined = "/".join(clean)
    if _is_gallery_excluded_sub(joined):
        raise ValueError(f"不能移动到系统内部目录：{clean[0]}")
    return joined


def _get_os_trash_label() -> str:
    if sys.platform == "win32":
        return "Windows 回收站"
    if sys.platform == "darwin":
        return "macOS 废纸篓"
    return "系统回收站"


def _send_file_to_os_trash(file_path: str):
    """Move a single local file to the OS Recycle Bin / Trash without third-party dependencies."""
    norm_p = os.path.normpath(os.path.abspath(file_path))
    if not os.path.isfile(norm_p):
        raise FileNotFoundError("文件不存在")

    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class _SHFILEOPSTRUCTW(ctypes.Structure):
            if ctypes.sizeof(ctypes.c_void_p) == 4:
                _pack_ = 1
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", ctypes.c_void_p),
                ("pTo", ctypes.c_void_p),
                ("fFlags", ctypes.c_ushort),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", wintypes.LPVOID),
                ("lpszProgressTitle", ctypes.c_void_p),
            ]

        FO_DELETE = 3
        FOF_SILENT = 0x0004
        FOF_NOCONFIRMATION = 0x0010
        FOF_ALLOWUNDO = 0x0040
        FOF_NOERRORUI = 0x0400

        buf = ctypes.create_unicode_buffer(norm_p + "\0")
        op = _SHFILEOPSTRUCTW()
        op.hwnd = None
        op.wFunc = FO_DELETE
        op.pFrom = ctypes.cast(buf, ctypes.c_void_p)
        op.pTo = None
        op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI
        op.fAnyOperationsAborted = False
        op.hNameMappings = None
        op.lpszProgressTitle = None

        shell32 = ctypes.windll.shell32
        shell32.SHFileOperationW.argtypes = [ctypes.POINTER(_SHFILEOPSTRUCTW)]
        shell32.SHFileOperationW.restype = ctypes.c_int
        rc = shell32.SHFileOperationW(ctypes.byref(op))
        if rc == 0 and not op.fAnyOperationsAborted and not os.path.exists(norm_p):
            return

        # Fallback: .NET Microsoft.VisualBasic RecycleOption
        ps_cmd = (
            "Add-Type -AssemblyName Microsoft.VisualBasic; "
            "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile("
            "$env:STUDIO_TRASH_TARGET, 'OnlyErrorDialogs', 'SendToRecycleBin')"
        )
        env = dict(os.environ)
        env["STUDIO_TRASH_TARGET"] = norm_p
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=15, env=env,
        )
        if proc.returncode != 0 or os.path.exists(norm_p):
            err_msg = (proc.stderr or proc.stdout or f"SHFileOperationW rc={rc}").strip()
            raise RuntimeError(f"移入回收站失败：{err_msg}")
        return

    if sys.platform == "darwin":
        proc = subprocess.run(
            [
                "osascript",
                "-e", "on run argv",
                "-e", 'tell application "Finder" to delete (POSIX file (item 1 of argv) as alias)',
                "-e", "end run",
                "--", norm_p,
            ],
            capture_output=True, text=True, timeout=15,
        )
        if proc.returncode == 0 and not os.path.exists(norm_p):
            return
        # Fallback if Finder automation permission is not granted
        mac_trash = os.path.expanduser("~/.Trash")
        os.makedirs(mac_trash, exist_ok=True)
        base_name = os.path.basename(norm_p)
        stem, ext = os.path.splitext(base_name)
        dst = os.path.join(mac_trash, base_name)
        idx = 1
        while os.path.exists(dst):
            dst = os.path.join(mac_trash, f"{stem}_{idx}{ext}")
            idx += 1
        shutil.move(norm_p, dst)
        return

    # Linux / FreeDesktop Trash spec
    xdg_data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    trash_files = os.path.join(xdg_data, "Trash", "files")
    trash_info = os.path.join(xdg_data, "Trash", "info")
    os.makedirs(trash_files, exist_ok=True)
    os.makedirs(trash_info, exist_ok=True)
    base_name = os.path.basename(norm_p)
    stem, ext = os.path.splitext(base_name)
    cand_name = base_name
    dst = os.path.join(trash_files, cand_name)
    idx = 1
    while os.path.exists(dst):
        cand_name = f"{stem}_{idx}{ext}"
        dst = os.path.join(trash_files, cand_name)
        idx += 1
    info_path = os.path.join(trash_info, cand_name + ".trashinfo")
    with open(info_path, "w", encoding="utf-8") as tf:
        tf.write("[Trash Info]\n")
        tf.write("Path=" + urllib.parse.quote(norm_p, safe="/") + "\n")
        tf.write("DeletionDate=" + time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()) + "\n")
    shutil.move(norm_p, dst)


def _resolve_gallery_managed_png(item: dict, out_dir: str):
    if not isinstance(item, dict):
        return "", "", "", "无效条目"
    fname = os.path.basename(str(item.get("filename") or "").strip())
    if not fname or not fname.lower().endswith(".png"):
        return "", "", "", "仅支持管理 PNG 图片"
    sub = str(item.get("subfolder") or "").replace("\\", "/").strip("/")
    if sub in ("根目录", "__ROOT__"):
        sub = ""
    if _is_gallery_excluded_sub(sub):
        return "", "", "", "系统内部目录受保护，禁止操作"
    target = _safe_subpath(out_dir, sub, fname) if sub else _safe_subpath(out_dir, fname)
    if not target or not os.path.isfile(target):
        return "", fname, sub, "文件不存在或已被移除"
    return target, fname, sub, ""


def _creator_root():
    return os.path.join(os.path.dirname(STUDIO_STATE_PATH), "creator")


def _creator_image(item):
    root = _get_effective_output_dir()
    path, _, _, error = _resolve_gallery_managed_png(item, root)
    if error:
        raise ValueError(error)
    real = os.path.realpath(path)
    base = os.path.realpath(root)
    if os.path.commonpath([base, real]) != base or getattr(os.stat(real), "st_flags", 0) & 0x40000000:
        raise ValueError("图片需位于当前本机输出目录")
    return real


def _creator_action(action, data):
    root = _creator_root()
    if action.startswith("comic/"):
        def cards():
            return {**_get_char_preset_map(), **CHARACTERS_MAP}
        return studio_comics.dispatch(root, action[6:], data, cards, _submit_comfy_generate_dict, comfy_check_status,
                                     _is_nsfw_prompt_text if data.get("sfw") else None)
    if action == "inspect":
        return studio_workflow.inspect(data.get("graph"), _refresh_comfy_caps(force=data.get("refresh") is True))
    if action == "list":
        rows = creator.items(root)
        if data.get("sfw"):
            rows = [r for r in rows if not _is_nsfw_prompt_text(r["request"].get("positive"))]
        return {"items": rows}
    if action == "add":
        entry = creator.from_image(root, _creator_image(data), extract_comfy_png_meta)
        return creator.change(root, "add", data, entry)
    if action in ("order", "edit", "delete"):
        return creator.change(root, action, data)
    if action == "export":
        return creator.public_template(creator.get(root, data.get("id"))["request"])
    if action == "import":
        return creator.change(root, "add", {"title": "导入的构图模板", "group": "待绑定"}, creator.import_template(data))
    raise ValueError("不支持的创作操作")


def _gallery_upscale_model(snapshot):
    """Use the configured local upscaler only when its native factor is known."""
    if not Image or not _is_localhost_url(COMFY_URL) or not ANIMA_UPSCALE_NAME:
        return None
    if os.path.realpath(_get_effective_output_dir()) != os.path.realpath(COMFY_OUTPUT_DIR):
        return None
    choices = snapshot["models"].get("UpscaleModelLoader")
    if not choices:
        return None
    name = _resolve_model_name(ANIMA_UPSCALE_NAME, choices)
    leaf = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if not leaf.endswith((".pth", ".pt", ".safetensors", ".ckpt")):
        return None
    scales = {a or b for a, b in re.findall(r"(?<!\d)(\d+)x|x(\d+)(?!\d)", leaf)}
    if scales not in ({"2"}, {"4"}):
        return None
    required = {"LoadImage", "UpscaleModelLoader", "ImageUpscaleWithModel", "SaveImage"}
    if scales == {"4"}:
        required.add("ImageScaleBy")
    if not all(snapshot["nodes"].get(cls) for cls in required):
        return None
    return name, int(next(iter(scales)))


def _submit_gallery_upscale(body):
    out_dir = _get_effective_output_dir()
    path, filename, sub, error = _resolve_gallery_managed_png(body, out_dir)
    if error:
        raise ValueError(error)
    if (filename != body.get("filename") or "\\" in filename or sub != (body.get("subfolder") or "") or
            os.path.commonpath([os.path.realpath(path), os.path.realpath(out_dir)]) != os.path.realpath(out_dir)):
        raise ValueError("请选择画廊内的原始 PNG 文件")
    _require_imaging(need_numpy=False)
    with Image.open(path) as im:
        if im.format != "PNG" or im.is_animated:
            raise ValueError("仅支持单帧 PNG 图片")
        size = [im.width * 2, im.height * 2]
        im.verify()
    snapshot = _refresh_comfy_caps()
    selected = _gallery_upscale_model(snapshot)
    if not selected:
        raise ValueError("请确认本机 ComfyUI 已连接，配置可用的 2x 或 4x 放大模型，刷新后重试")
    model, factor = selected
    source = f"{sub}/{filename}" if sub else filename
    # ComfyUI's annotated output path avoids copying or resizing the original.
    graph = {
        "1": {"class_type": "LoadImage", "inputs": {"image": source + " [output]"}},
        "20": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model}},
        "21": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["20", 0], "image": ["1", 0]}},
    }
    result = ["21", 0]
    if factor == 4:
        graph["22"] = {"class_type": "ImageScaleBy", "inputs": {
            "image": result, "upscale_method": "lanczos", "scale_by": 0.5}}
        result = ["22", 0]
    prefix = "Studio_2x_" + uuid.uuid4().hex[:12]
    graph["26"] = {"class_type": "SaveImage", "inputs": {"images": result, "filename_prefix": prefix}}
    _preflight_prompt(graph, snapshot)
    response = comfy_submit_prompt(graph, extra_pnginfo={"studio_upscale_source": source})
    if not response.get("prompt_id"):
        raise RuntimeError("ComfyUI 未返回任务编号，请检查队列后重试")
    return {"prompt_id": response["prompt_id"], "source": source, "size": size, "model": model}


def _gallery_delete_items(items) -> dict:
    if not isinstance(items, list) or not items:
        return {"ok": False, "error": "请先选择至少 1 张图片"}
    out_dir = _get_effective_output_dir()
    deleted = []
    failed = []
    seen = set()
    for it in items:
        fp, fname, sub, err = _resolve_gallery_managed_png(it, out_dir)
        if err:
            failed.append({"filename": fname, "subfolder": sub, "error": err})
            continue
        norm_key = os.path.normcase(os.path.abspath(fp))
        if norm_key in seen:
            continue
        seen.add(norm_key)
        try:
            _send_file_to_os_trash(fp)
            deleted.append({"filename": fname, "subfolder": sub})
        except Exception as e:
            failed.append({"filename": fname, "subfolder": sub, "error": str(e)})
    return {
        "ok": len(deleted) > 0,
        "deleted": deleted,
        "failed": failed,
        "count": len(deleted),
        "trash_label": _get_os_trash_label(),
        "error": (failed[0]["error"] if (not deleted and failed) else ""),
    }


def _gallery_move_items(items, target_subfolder: str) -> dict:
    if not isinstance(items, list) or not items:
        return {"ok": False, "error": "请先选择至少 1 张图片"}
    out_dir = _get_effective_output_dir()
    os.makedirs(out_dir, exist_ok=True)
    target_sub = _sanitize_gallery_subfolder(target_subfolder)
    target_dir = _safe_subpath(out_dir, target_sub) if target_sub else out_dir
    if not target_dir:
        return {"ok": False, "error": "目标目录越界，已拒绝"}
    os.makedirs(target_dir, exist_ok=True)

    moved = []
    skipped = []
    failed = []
    seen = set()
    for it in items:
        fp, fname, sub, err = _resolve_gallery_managed_png(it, out_dir)
        if err:
            failed.append({"filename": fname, "subfolder": sub, "error": err})
            continue
        norm_key = os.path.normcase(os.path.abspath(fp))
        if norm_key in seen:
            continue
        seen.add(norm_key)
        if sub == target_sub:
            skipped.append({"filename": fname, "subfolder": sub})
            continue
        stem, ext = os.path.splitext(fname)
        dst_name = fname
        dst_path = _safe_subpath(target_dir, dst_name)
        idx = 1
        while dst_path and os.path.exists(dst_path):
            dst_name = f"{stem}_{idx}{ext}"
            dst_path = _safe_subpath(target_dir, dst_name)
            idx += 1
        if not dst_path:
            failed.append({"filename": fname, "subfolder": sub, "error": "目标路径无效"})
            continue
        try:
            shutil.move(fp, dst_path)
            q = urllib.parse.urlencode({"filename": dst_name, "subfolder": target_sub, "type": "output"})
            moved.append({
                "from_filename": fname,
                "from_subfolder": sub,
                "filename": dst_name,
                "subfolder": target_sub,
                "url": f"/api/comfy/image?{q}",
            })
        except Exception as e:
            failed.append({"filename": fname, "subfolder": sub, "error": str(e)})

    return {
        "ok": (len(moved) > 0 or (len(skipped) > 0 and not failed)),
        "moved": moved,
        "skipped": skipped,
        "failed": failed,
        "count": len(moved),
        "target_subfolder": target_sub,
        "error": (failed[0]["error"] if (not moved and not skipped and failed) else ""),
    }


def call_ollama_text(
    sys_prompt,
    user_prompt,
    cpu_only=False,
    model="",
    max_tokens=2200,
    json_mode=True,
    vram_guard="auto",
    auto_release_vram=True,
    on_progress=None,
    cancel_event=None,
):
    """Long-form structured text LLM helper with VRAM anti-OOM/anti-lag guard, streaming progress, and auto VRAM release."""
    def _emit(stage, pct, detail="", **extra):
        if callable(on_progress):
            try:
                on_progress(stage=stage, pct=pct, detail=detail, **extra)
            except Exception:
                pass

    eff_tokens = max(400, int(max_tokens or 2200))
    guard = "cpu" if cpu_only else str(vram_guard or "auto").strip().lower()
    if guard not in ("auto", "fast_3b", "cpu", "gpu_full"):
        guard = "auto"

    if AI_PROVIDER == "openai_compat":
        t_model = (AI_API_MODEL or AI_VISION_MODEL).strip()
        if not t_model:
            raise RuntimeError("请先在「✨ AI 助手」配置 OpenAI 兼容模型（如 gemini-2.5-flash / gpt-4o-mini / deepseek-chat）。")
        _emit("streaming", 35, f"☁️ 正在调用云端 API ({t_model} · 0 显存占用)...", model_used=t_model, vram_mode_note="云端 API · 0 显存")
        txt, used = _call_openai_compat_chat(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            model=t_model,
            max_tokens=eff_tokens,
            temperature=0.45,
            json_mode=bool(json_mode),
            timeout=180,
        )
        _emit("finalizing", 94, "✅ 云端脚本返回完成，正在组装分镜...", model_used=used, chars=len(txt))
        return txt, used

    _OLLAMA_UNLOAD_CACHE["dirty"] = True
    avail = get_available_models()
    if not avail:
        raise RuntimeError("本地 Ollama (11434) 未启动，请先启动 Ollama 服务，或切换为云端 API")

    # Query exact model sizes (in GB) from Ollama /api/tags so VRAM budgeting never guesses wrong
    model_sizes_gb = {}
    try:
        with _urlopen_local(f"{OLLAMA_URL}/api/tags", timeout=4) as r:
            tags_data = json.loads(r.read().decode("utf-8"))
        for m in tags_data.get("models", []):
            mn = m.get("name") or m.get("model") or ""
            sz = m.get("size") or 0
            if mn and sz > 0:
                model_sizes_gb[mn] = round(float(sz) / (1024 ** 3), 2)
    except Exception:
        pass

    def _find_pref(prefs):
        for pref in prefs:
            hit = next((m for m in avail if m == pref or m.startswith(pref)), "")
            if hit:
                return hit
        return ""

    if model:
        chosen = _pick_ollama_model(model, avail)
    elif guard in ("fast_3b", "cpu"):
        chosen = _find_pref(("qwen2.5:3b", "qwen3:4b", "qwen2.5:7b", "qwen2.5vl:7b", "qwen3:8b", "llama3.1:8b"))
        if not chosen:
            chosen = min(avail, key=lambda m: model_sizes_gb.get(m, 99.0))
    else:
        # Prefer fast 7B/8B models (including qwen2.5vl:7b) before 12B+ giants like gemma3:12b
        chosen = _find_pref(("qwen2.5:7b", "qwen3:8b", "qwen2.5vl:7b", "qwen2.5:3b", "llama3.1:8b"))
        if not chosen:
            chosen = min(avail, key=lambda m: model_sizes_gb.get(m, 99.0))

    # 1. Pre-flight VRAM cleanup & desktop headroom check (prevents Windows mouse stutter & OOM)
    vram_free_gb = None
    vram_total_gb = None
    if guard != "cpu":
        _emit("vram_check", 8, "🧹 正在释放闲置 ComfyUI / 旧 Ollama 显存并检测可用 VRAM...")
        free_comfy_vram()
        # Unload any OTHER resident Ollama model so two models never fight for 8GB VRAM
        try:
            with _urlopen_local(f"{OLLAMA_URL}/api/ps", timeout=3) as r:
                ps = json.loads(r.read().decode("utf-8"))
            for m in ps.get("models", []):
                mname = m.get("name") or m.get("model") or ""
                if mname and mname != chosen:
                    ureq = urllib.request.Request(
                        f"{OLLAMA_URL}/api/generate",
                        data=json.dumps({"model": mname, "keep_alive": 0}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    with _urlopen_local(ureq, timeout=4) as ur:
                        ur.read()
        except Exception:
            pass
        time.sleep(0.28)
        mem = _read_comfy_mem_stats()
        vram_free_gb = mem.get("vram_free_gb")
        vram_total_gb = mem.get("vram_total_gb")
    else:
        mem = _read_comfy_mem_stats()
        vram_free_gb = mem.get("vram_free_gb")
        vram_total_gb = mem.get("vram_total_gb")

    # 2. Compute safe num_gpu using REAL disk size from /api/tags, reserving >= 1.8 GB for Windows DWM/mouse
    low_name = chosen.lower()
    m_size_gb = model_sizes_gb.get(chosen)
    if not m_size_gb:
        b_match = re.search(r"[:\-_](\d+(?:\.\d+)?)b\b", low_name)
        b_num = float(b_match.group(1)) if b_match else 7.0
        m_size_gb = round(b_num * 0.68, 2)
    est_layers = 48 if m_size_gb >= 7.0 else (28 if m_size_gb >= 4.0 else 24)
    needed_vram_gb = m_size_gb + 0.85
    num_gpu = -1
    vram_mode_note = ""

    if guard == "cpu":
        num_gpu = 0
        vram_mode_note = f"纯 CPU 零显存（{m_size_gb:.1f}GB 模型 · 鼠标不卡）"
    elif guard == "gpu_full":
        num_gpu = -1
        vram_mode_note = f"全速 GPU（{m_size_gb:.1f}GB · 用完即释放显存）"
    else:
        # Strictly reserve >= 1.8 GB VRAM for Windows desktop + browser so mouse never stutters
        safe_budget = (float(vram_free_gb) - 1.8) if vram_free_gb is not None else 3.8
        if safe_budget >= needed_vram_gb:
            num_gpu = -1
            vram_mode_note = f"显存充裕 ({vram_free_gb:.1f}GB) · 全 GPU 流畅运行" if vram_free_gb is not None else "全 GPU 流畅运行"
        elif safe_budget >= 2.2:
            ratio = max(0.25, min(0.78, (safe_budget - 0.70) / max(1.0, m_size_gb)))
            num_gpu = max(8, min(est_layers - 4, int(round(est_layers * ratio))))
            vram_mode_note = f"防卡顿分层 GPU ({num_gpu}/{est_layers}层 · 预留 ~1.8GB 桌面显存)"
        else:
            num_gpu = 0
            vram_mode_note = f"可用显存偏紧 ({vram_free_gb:.1f}GB) → 自动转纯 CPU 防爆显存" if vram_free_gb is not None else "安全 CPU 模式"

    _emit(
        "loading_model",
        16,
        f"📦 正在加载 {chosen}（{vram_mode_note}）...",
        model_used=chosen,
        vram_mode_note=vram_mode_note,
        vram_free_gb=vram_free_gb,
        vram_total_gb=vram_total_gb,
    )

    payload = {
        "model": chosen,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": True,
        "keep_alive": 0 if auto_release_vram else "3m",
        "options": {
            "temperature": 0.45,
            "num_predict": eff_tokens,
            "num_ctx": 3072,
            "num_gpu": num_gpu,
        },
    }
    if json_mode:
        payload["format"] = "json"

    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    chunks = []
    token_count = 0
    last_emit_ts = 0.0
    expected_chars = max(900, min(2400, int(eff_tokens * 0.95)))
    cancelled = False

    try:
        with _urlopen_local(req, timeout=240) as resp:
            for raw_line in resp:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    break
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if ev.get("error"):
                    raise RuntimeError(str(ev["error"]))
                piece = str((ev.get("message") or {}).get("content") or ev.get("response") or "")
                if piece:
                    chunks.append(piece)
                    token_count += 1
                now = time.time()
                if now - last_emit_ts >= 0.25 or ev.get("done"):
                    last_emit_ts = now
                    cur_txt = "".join(chunks)
                    cur_chars = len(cur_txt)
                    panels_detected = len(re.findall(r'"label"\s*:', cur_txt))
                    pct = min(92, 20 + int((cur_chars / float(expected_chars)) * 72))
                    _emit(
                        "streaming",
                        pct,
                        f"✍️ 正在流式生成分镜脚本（已拆出 {panels_detected} 格 · {token_count} tokens）...",
                        model_used=chosen,
                        vram_mode_note=vram_mode_note,
                        vram_free_gb=vram_free_gb,
                        vram_total_gb=vram_total_gb,
                        chars=cur_chars,
                        tokens=token_count,
                        panels_detected=panels_detected,
                    )
                if ev.get("done"):
                    break
    finally:
        if cancelled or (auto_release_vram and num_gpu != 0):
            try:
                unload_ollama_vram()
            except Exception:
                pass

    if cancelled:
        raise RuntimeError("AI_WRITER_CANCELLED")

    full_text = "".join(chunks)
    _emit(
        "finalizing",
        95,
        "🧹 脚本生成完毕，正在校验分镜 JSON 并回收显存...",
        model_used=chosen,
        vram_mode_note=vram_mode_note,
        chars=len(full_text),
        tokens=token_count,
    )
    return full_text, chosen


def _prepare_duo_layout(body, snapshot):
    if not body.get("duo_layout"):
        return None
    cfg = regions.layout(body["duo_layout"])
    if not (cfg.get("repair") or cfg.get("references")):
        return cfg
    if not _is_localhost_url(COMFY_URL) or os.path.realpath(_get_effective_output_dir()) != os.path.realpath(COMFY_OUTPUT_DIR):
        raise ValueError("参考与修复需要共用本机输出目录")
    def source(item, exact=False):
        path = _creator_image(item)
        with Image.open(path) as im:
            if im.format != "PNG" or im.is_animated or im.width * im.height > 40000000:
                raise ValueError("请选择不超过 4000 万像素的单帧 PNG")
            if exact:
                dims = int(body.get("width",832)), int(body.get("height",1216))
                if _is_anima_checkpoint(body.get("checkpoint_name") or CHECKPOINT_NAME, snapshot):
                    dims = tuple(max(256, v//16*16) for v in dims)
                if im.size != dims:
                    raise ValueError(f"请将画幅改为原图尺寸 {im.width} × {im.height}")
        return os.path.relpath(path, COMFY_OUTPUT_DIR).replace(os.sep,"/") + " [output]"
    if cfg.get("repair"):
        cfg["repair"] = source(cfg["repair"], True)
    if cfg.get("references"):
        cfg["references"] = [source(x) if x else None for x in cfg["references"]]
    return cfg


def _submit_comfy_generate_dict(body: dict) -> dict:
    quality_mode = body.get("quality_mode", body.get("quality", "draft"))
    client_id = body.get("client_id", "")
    init_img = str(body.get("init_image_path") or "").strip()
    if not init_img and body.get("init_image_ref"):
        ref = str(body.get("init_image_ref") or "").strip()
        if ref.startswith("gallery://"):
            rel = ref[len("gallery://"):].lstrip("/\\")
            if "/" in rel:
                sf, fn = rel.rsplit("/", 1)
            else:
                sf, fn = "", rel
            init_img = _resolve_comfy_output_file(fn, sf) or ""
        elif os.path.isfile(ref):
            init_img = ref
    denoise_val = float(body.get("denoise", 1.0)) if body.get("denoise") is not None else 1.0
    snapshot = _refresh_comfy_caps()
    warnings = []
    prompt_dict, used_seed, loras = build_05b_api_prompt(
        body.get("positive", ""),
        body.get("negative", ""),
        body.get("style_id", "twitter_cel_crisp"),
        body.get("width", 832),
        body.get("height", 1216),
        body.get("seed", 0),
        quality_mode,
        body.get("char_mode", body.get("mode", DEFAULT_CHAR_MODE)),
        bool(body.get("use_pose_cn", False)),
        body.get("pose_skeleton_file", ""),
        body.get("pose_ref_b64", ""),
        float(body.get("pose_cn_strength", 0.65)),
        float(body.get("pose_cn_end", 0.80)),
        body.get("pose_cn_type", "openpose"),
        body.get("pose_atlas_thumb", ""),
        body.get("checkpoint_name", ""),
        body.get("second_char_mode", ""),
        body.get("person_mode", "solo"),
        wardrobe_tags=body.get("wardrobe_tags", ""),
        second_wardrobe_tags=body.get("second_wardrobe_tags", ""),
        second_char_extra=body.get("second_char_extra", ""),
        second_char_side=body.get("second_char_side", ""),
        regional_split=bool(body.get("regional_split", True)),
        regional_axis=body.get("regional_axis", "lr"), regional_pct=body.get("regional_pct", 50),
        duo_gender=body.get("duo_gender", "auto"),
        init_image_path=init_img,
        denoise=denoise_val, snapshot=snapshot, warnings=warnings,
        duo_layout=_prepare_duo_layout(body, snapshot),
    )
    _preflight_prompt(prompt_dict, snapshot)
    if "expected_base_models" in body:
        main_graph={k:v for k,v in prompt_dict.items() if not k.startswith("fix")}
        if body["expected_base_models"] != creator.dependencies(main_graph):
            raise ValueError("当前模型或权重与项目不符，已暂停局部修复。")
    if "expected_models" in body and body["expected_models"] != creator.dependencies(prompt_dict):
        raise ValueError("底模、LoRA、权重或辅助模型已变化，暂停分镜生成。请检查原配方。")
    expected = body.get("expected_graph")
    if expected and creator.fingerprint(prompt_dict) != expected:
        raise ValueError("角色、模型或参数已有变化，已暂停复现。请核对配方并使用「另生成」。")
    extra = {}
    if body.get("capture_recipe"):
        try:
            key = uuid.uuid4().hex
            entry = creator.capture(dict({"char_mode": body.get("mode") or DEFAULT_CHAR_MODE}, **body), prompt_dict, used_seed)
            creator.remember(_creator_root(), key, entry)
            extra["studio_recipe_id"] = key
            for node in prompt_dict.values():
                if node["class_type"] == "SaveImage":
                    node["inputs"]["filename_prefix"] += "_" + key[:10]
        except (OSError, ValueError, creator.sqlite3.Error):
            warnings.append("本地配方记录未写入，仍可生成")
    resp = comfy_submit_prompt(prompt_dict, client_id=client_id, extra_pnginfo=extra)
    pid = resp.get("prompt_id")
    is_anima = loras.get("arch") == "anima"
    cn_mode = loras.get("pose_cn")
    cn_label = (
        "Anima-Lineart" if cn_mode == "lineart"
        else (("Anima-Depth" if is_anima else "Depth") if cn_mode == "depth" else "OpenPose")
    )
    cn_soft = loras.get("pose_cn_softened") or ""
    cn_badge = (
        (
            f" · 3D双人柔化({cn_label} {cn_soft})" if (loras.get("pose_cn_source") == "atlas" and cn_soft)
            else (f" · 3D锁姿({cn_label})" if loras.get("pose_cn_source") == "atlas"
                  else (f" · 双人柔化({cn_label} {cn_soft})" if cn_soft else f" · {cn_label}"))
        )
        if cn_mode else ""
    )
    arch_badge = " · Anima" if is_anima else ""
    lora_badge = f" · LoRA:{loras.get('char_lora')}" if loras.get("char_lora") else ""
    reg_badge = f" · 分区防串衣({loras.get('regional_split')})" if loras.get("regional_split") else ""
    ab_list = loras.get("anti_bleed") or []
    ab_badge = f" · 副角避让({'/'.join(ab_list)})" if ab_list else ""
    i2i_badge = f" · 差分重绘({denoise_val:.2f})" if (init_img and denoise_val < 0.99) else ""
    fd_note = (
        " · 2x超分" if (is_anima and quality_mode == "2k")
        else (" · HiresFix" if (quality_mode == "2k" and not loras.get("face_detailer")) else "")
    )
    meta_badge = f"Seed {used_seed}{arch_badge}{lora_badge}{reg_badge}{ab_badge}{cn_badge}{i2i_badge}{fd_note}"
    if warnings:
        meta_badge += " · " + " · ".join(warnings)
    _record_comfy_job(
        pid,
        client_id=client_id,
        seed=used_seed,
        quality_mode=quality_mode,
        face_detailer=bool(loras.get("face_detailer")),
        meta_badge=meta_badge,
        is_anima=is_anima,
    )
    return {"prompt_id": pid, "seed": used_seed, "loras": loras, "meta_badge": meta_badge, "warnings": warnings}


def _handle_openai_images_generation(body: dict, req_host: str = "") -> dict:
    """OpenAI /v1/images/generations compatible bridge driving local ComfyUI or Studio workflows."""
    payload = body if isinstance(body, dict) else {}
    prompt_txt = str(payload.get("prompt") or "").strip()
    if not prompt_txt:
        raise ValueError("prompt 不能为空")
    neg_txt = str(payload.get("negative_prompt") or "").strip()
    model_raw = str(payload.get("model") or "xingying-draft").strip()
    model_low = model_raw.lower()

    quality_mode = "draft"
    ckpt_name = ""
    if model_low in ("xingying-2k", "studio-2k", "2k"):
        quality_mode = "2k"
    elif model_low in ("xingying-high", "studio-high", "high"):
        quality_mode = "high"
    elif model_low.endswith((".safetensors", ".ckpt")):
        ckpt_name = model_raw

    raw_size = str(payload.get("size") or "832x1216").lower().strip()
    w, h = 832, 1216
    if "x" in raw_size:
        parts = raw_size.split("x", 1)
        try:
            w = max(512, min(2048, (int(parts[0]) // 8) * 8))
            h = max(512, min(2048, (int(parts[1]) // 8) * 8))
        except Exception:
            w, h = 832, 1216

    n = max(1, min(4, int(payload.get("n") or 1)))
    seed_in = int(payload.get("seed") or 0)
    resp_fmt = str(payload.get("response_format") or "b64_json").strip().lower()
    style_id = str(payload.get("style_id") or "none").strip() or "none"
    char_mode = str(payload.get("char_mode") or "general").strip() or "general"

    data_items = []
    for idx in range(n):
        use_seed = (seed_in + idx) if seed_in else 0
        sub = _submit_comfy_generate_dict({
            "positive": prompt_txt,
            "negative": neg_txt,
            "style_id": style_id,
            "width": w,
            "height": h,
            "seed": use_seed,
            "quality_mode": quality_mode,
            "char_mode": char_mode,
            "checkpoint_name": ckpt_name,
        })
        pid = sub.get("prompt_id")
        if not pid:
            raise RuntimeError("ComfyUI 未返回任务 ID")

        deadline = time.time() + 180.0
        final_st = None
        while time.time() < deadline:
            st = comfy_check_status(pid)
            if st.get("done"):
                final_st = st
                break
            time.sleep(0.35)
        if not final_st:
            raise RuntimeError("ComfyUI 渲染超时 (180s)")
        if final_st.get("interrupted"):
            raise RuntimeError("ComfyUI 渲染被中断")
        if final_st.get("error"):
            raise RuntimeError(str(final_st.get("error")))

        imgs = final_st.get("images") or []
        if not imgs:
            raise RuntimeError("ComfyUI 未返回生成图片")
        im = imgs[-1]
        fname = im.get("filename", "")
        subf = im.get("subfolder", "")
        itype = im.get("type", "output")
        if resp_fmt == "url":
            host = req_host or f"127.0.0.1:{RUNTIME_BIND_PORT}"
            q = urllib.parse.urlencode({"filename": fname, "subfolder": subf, "type": itype})
            data_items.append({"url": f"http://{host}/api/comfy/image?{q}", "revised_prompt": prompt_txt})
        else:
            img_bytes = None
            try:
                q = urllib.parse.urlencode({"filename": fname, "subfolder": subf, "type": itype})
                with _urlopen_local(f"{COMFY_URL}/view?{q}", timeout=20) as r:
                    img_bytes = r.read()
            except Exception:
                fp = _resolve_comfy_output_file(fname, subf)
                if fp and os.path.isfile(fp):
                    with open(fp, "rb") as f:
                        img_bytes = f.read()
            if not img_bytes:
                raise RuntimeError("读取 ComfyUI 输出图片失败")
            data_items.append({
                "b64_json": base64.b64encode(img_bytes).decode("ascii"),
                "revised_prompt": prompt_txt,
            })

    return {
        "created": int(time.time()),
        "model": model_raw,
        "data": data_items,
    }


def _build_dlc_host_ctx():
    return {
        "base_dir": BASE_DIR,
        "comfy_output_dir": COMFY_OUTPUT_DIR,
        "comfy_url": COMFY_URL,
        "default_char_mode": DEFAULT_CHAR_MODE,
        "characters": CHARACTERS_LIST,
        "load_char_lib": load_char_lib,
        "load_styles": load_styles,
        "clean_and_assemble": clean_and_assemble,
        "resolve_comfy_output_file": _resolve_comfy_output_file,
        "open_local_path": _open_local_path,
        "call_vision_llm": call_ollama_vl,
        "call_text_llm": call_ollama_text,
        "resize_for_vl_b64": _resize_for_vl_b64,
        "get_ai_status": _get_ai_status_summary,
        "read_mem_stats": _read_comfy_mem_stats,
        "free_loaded_models": free_loaded_models,
        "run_camie_from_b64": run_camie_from_b64,
        "extract_dwpose_skeleton_bytes": extract_dwpose_skeleton_bytes,
        "pose_skeleton_dir": POSE_SKELETON_DIR,
        "submit_comfy_generate": _submit_comfy_generate_dict,
        "check_comfy_status": comfy_check_status,
        "interrupt_comfy": comfy_interrupt,
    }


def run_doctor(write_config=False):
    """Self-diagnostic & auto-discovery CLI for clean installations and AI setup agents."""
    candidates = [
        COMFY_ROOT,
        os.path.join(BASE_DIR, "ComfyUI"),
        os.path.normpath(os.path.join(BASE_DIR, "..", "ComfyUI")),
        os.path.normpath(os.path.join(BASE_DIR, "..")),
        os.path.expanduser("~/ComfyUI"),
        os.path.expanduser("~/Documents/ComfyUI"),
    ]
    if sys.platform == "darwin":
        candidates.extend([
            os.path.expanduser("~/Library/Application Support/ComfyUI"),
            "/Applications/ComfyUI.app/Contents/Resources/ComfyUI",
            os.path.expanduser("~/Applications/ComfyUI.app/Contents/Resources/ComfyUI"),
        ])
    detected_root = ""
    for cand in candidates:
        if cand and os.path.isfile(os.path.join(cand, "main.py")) and os.path.isdir(os.path.join(cand, "models")):
            detected_root = os.path.abspath(cand)
            break
    root_use = detected_root or os.path.abspath(COMFY_ROOT)
    ckpt_dir = os.path.join(root_use, "models", "checkpoints")
    checkpoints = sorted(
        f for f in (os.listdir(ckpt_dir) if os.path.isdir(ckpt_dir) else [])
        if f.lower().endswith((".safetensors", ".ckpt"))
    )
    lora_dir = os.path.join(root_use, "models", "loras")
    loras = sorted(
        f for f in (os.listdir(lora_dir) if os.path.isdir(lora_dir) else [])
        if f.lower().endswith(".safetensors")
    )
    cn_dir = os.path.join(root_use, "models", "controlnet")
    cn_ok = os.path.isfile(os.path.join(cn_dir, CONTROLNET_UNION_NAME))
    camie_ok = os.path.isfile(CAMIE_ONNX_PATH) and os.path.isfile(CAMIE_META_PATH)
    comfy_online = False
    try:
        with _urlopen_local(f"{COMFY_URL}/system_stats", timeout=2) as r:
            comfy_online = r.status == 200
    except Exception:
        pass
    ollama_models = get_available_models()
    port_free = True
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            port_free = (s.connect_ex(("127.0.0.1", PORT)) != 0)
    except Exception:
        pass

    chosen_ckpt = CHECKPOINT_NAME
    if checkpoints and CHECKPOINT_NAME not in checkpoints:
        chosen_ckpt = checkpoints[0]

    report = {
        "app_version": APP_VERSION,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "pillow_installed": Image is not None,
        "numpy_installed": np is not None,
        "base_dir": BASE_DIR,
        "port": PORT,
        "port_free": port_free,
        "comfy_root_valid": bool(detected_root),
        "comfy_root": root_use,
        "comfy_url": COMFY_URL,
        "comfy_online": comfy_online,
        "checkpoint_configured": CHECKPOINT_NAME,
        "checkpoint_recommended": chosen_ckpt,
        "checkpoints_found": checkpoints[:20],
        "loras_count": len(loras),
        "prediction_mode": "v_prediction" if _is_vpred_checkpoint(chosen_ckpt) else "eps",
        "camie_ready": camie_ok,
        "controlnet_union_ready": cn_ok,
        "ollama_online": bool(ollama_models),
        "ollama_models": ollama_models,
        "pose_atlas_count": len(load_pose_atlas_index().get("poses", [])),
        "config_written": False,
    }

    if write_config:
        cfg_path = _studio_config_path()
        cfg = dict(STUDIO_CONFIG)
        cfg.setdefault("studio_title", STUDIO_TITLE)
        cfg.setdefault("port", PORT)
        cfg.setdefault("comfy_url", COMFY_URL)
        cfg.setdefault("ollama_url", OLLAMA_URL)
        if detected_root:
            cfg["comfy_root"] = detected_root
        if chosen_ckpt:
            cfg["checkpoint_name"] = chosen_ckpt
        cfg.setdefault("prediction_type", "auto")
        cfg.setdefault("camie_onnx_path", "models/camie_tagger/camie-tagger-v2.onnx")
        cfg.setdefault("camie_meta_path", "models/camie_tagger/camie-tagger-v2-metadata.json")
        cfg.setdefault("controlnet_union_name", CONTROLNET_UNION_NAME)
        _atomic_write_json(cfg_path, cfg)
        report["config_written"] = True
        report["config_path"] = cfg_path

    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Anime Prompt Studio (8199) Backend Server")
    parser.add_argument("--doctor", action="store_true", help="Inspect ComfyUI/models/dependencies and print JSON diagnostics")
    parser.add_argument("--write-config", action="store_true", help="With --doctor, auto-write detected paths/models to studio_config.json")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=PORT, help="Bind port (default from studio_config.json or 8199)")
    args = parser.parse_args()
    if args.doctor:
        sys.exit(run_doctor(write_config=args.write_config))
    _ensure_comfy_ws_bridge()
    if AUTO_START_COMFY and IMAGE_ENGINE == "comfyui" and _is_localhost_url(COMFY_URL):
        threading.Thread(target=launch_local_comfyui, kwargs={"reason": "startup"}, daemon=True).start()
    RUNTIME_BIND_HOST = str(args.host or "127.0.0.1").strip()
    RUNTIME_BIND_PORT = int(args.port or PORT)
    print(f"Anime Prompt Studio v{APP_VERSION} running at http://{args.host}:{args.port}", flush=True)
    StudioHTTPServer((args.host, args.port), Handler).serve_forever()
