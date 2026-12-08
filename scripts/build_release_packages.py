#!/usr/bin/env python3
"""Build split Windows / macOS-Linux full packages + unified incremental patch ZIP.

Usage:
    python scripts/build_release_packages.py [--version 2.1.2] [--out dist]

Outputs in <out>/:
    - Konstellation_Atelier_v<ver>_Windows.zip
    - Konstellation_Atelier_v<ver>_macOS_Linux.zip
    - patch_v<ver>.zip
    - latest.json
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
import zipfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOP_PREFIX = "Anime_Prompt_Studio"

WIN_LAUNCHERS = {
    "一键启动_桌面独立窗口.bat",
    "一键启动_浏览器版.bat",
}
UNIX_LAUNCHERS = {
    "一键启动_Mac.command",
    "start_studio.sh",
}

# Strictly never bundle local/private/dev files into any release archive
FORBIDDEN_TOP_DIRS = {
    ".git",
    ".github",
    "dist",
    "_backup",
    "__pycache__",
    ".venv",
    "venv",
}
FORBIDDEN_BASENAMES = {
    ".DS_Store",
    "Thumbs.db",
    "studio_config.json",
    "studio_state.json",
    "characters.json",
    "models.json",
    ".gitignore",
}

# Heavy media dirs included in full packages but omitted from lightweight incremental patch
FULL_ONLY_DIRS = {
    "assets",
    "char_previews",
    "wardrobe_previews",
    "pose_atlas",
    "pose_previews",
    "pose_skeletons",
    "style_previews",
    "models",
}

TEXT_UNIX_EXTS = {".sh", ".command"}
TEXT_WIN_EXTS = {".bat"}


def detect_app_version() -> str:
    helper = os.path.join(REPO_ROOT, "Qwen_Prompt_Helper.py")
    with open(helper, "r", encoding="utf-8") as f:
        text = f.read()
    m = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', text)
    if not m:
        raise RuntimeError("Could not detect APP_VERSION in Qwen_Prompt_Helper.py")
    return m.group(1).strip().lstrip("vV")


def iter_repo_files(mode: str):
    """Yield relative POSIX paths for mode in ('windows', 'macos', 'patch')."""
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        rel_dir = os.path.relpath(dirpath, REPO_ROOT).replace("\\", "/")
        if rel_dir == ".":
            rel_dir = ""

        # Prune forbidden / irrelevant directories in-place
        kept_dirs = []
        for d in sorted(dirnames):
            if d == "__pycache__" or d.startswith("_backup"):
                continue
            if not rel_dir:
                if d in FORBIDDEN_TOP_DIRS:
                    continue
                if mode == "patch" and d in FULL_ONLY_DIRS:
                    continue
            if rel_dir == "packs" and d != "_example_pack":
                # Never ship private packs (private_oc, dlc_*, etc.)
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fn in sorted(filenames):
            if fn in FORBIDDEN_BASENAMES or fn.endswith((".pyc", ".pyo", ".log")):
                continue
            rel = f"{rel_dir}/{fn}" if rel_dir else fn
            if rel_dir == "docs" and fn.lower().endswith((".png", ".gif", ".jpg", ".jpeg", ".webp")):
                # Skip README showcase images/GIFs in release zips to keep archives lean
                continue
            if not rel_dir:
                if mode == "windows" and fn in UNIX_LAUNCHERS:
                    continue
                if mode == "macos" and fn in WIN_LAUNCHERS:
                    continue
            if mode == "patch" and fn == "selected_tags.csv":
                continue
            yield rel


def write_zip(out_path: str, mode: str) -> tuple[int, str]:
    now_tuple = time.gmtime()[:6]
    file_count = 0
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel in iter_repo_files(mode):
            abs_p = os.path.join(REPO_ROOT, rel)
            with open(abs_p, "rb") as f:
                data = f.read()

            ext = os.path.splitext(rel)[1].lower()
            is_exec = ext in TEXT_UNIX_EXTS
            if is_exec:
                # Enforce LF for macOS / Linux shell & .command launchers
                data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            elif ext in TEXT_WIN_EXTS:
                # Enforce CRLF for Windows batch scripts
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")

            zi = zipfile.ZipInfo(f"{TOP_PREFIX}/{rel}", date_time=now_tuple)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3  # Unix permissions respected by macOS/Linux unzip
            unix_mode = 0o100755 if is_exec else 0o100644
            zi.external_attr = (unix_mode & 0xFFFF) << 16
            zf.writestr(zi, data)
            file_count += 1

    h = hashlib.sha256()
    with open(out_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return file_count, h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description="Build split Windows/macOS release packages + unified patch.")
    parser.add_argument("--version", default="", help="Release version without leading v (defaults to APP_VERSION)")
    parser.add_argument("--out", default="dist", help="Output directory (default: dist)")
    args = parser.parse_args()

    ver = (args.version or detect_app_version()).strip().lstrip("vV")
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    win_name = f"Konstellation_Atelier_v{ver}_Windows.zip"
    mac_name = f"Konstellation_Atelier_v{ver}_macOS_Linux.zip"
    patch_name = f"patch_v{ver}.zip"

    win_path = os.path.join(out_dir, win_name)
    mac_path = os.path.join(out_dir, mac_name)
    patch_path = os.path.join(out_dir, patch_name)

    win_cnt, win_sha = write_zip(win_path, "windows")
    mac_cnt, mac_sha = write_zip(mac_path, "macos")
    patch_cnt, patch_sha = write_zip(patch_path, "patch")

    latest = {
        "version": ver,
        "full_file": win_name,
        "full_sha256": win_sha,
        "windows_file": win_name,
        "windows_sha256": win_sha,
        "macos_file": mac_name,
        "macos_sha256": mac_sha,
        "patch_file": patch_name,
        "patch_sha256": patch_sha,
    }
    latest_path = os.path.join(out_dir, "latest.json")
    with open(latest_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(latest, f, ensure_ascii=False, indent=2)
        f.write("\n")

    notes_path = os.path.join(out_dir, "release_notes.md")
    notes_md = (
        f"# 星映 · Konstellation Atelier v{ver}\n\n"
        "### Release Packages & SHA-256 Checksums\n\n"
        "| Package | Target | SHA-256 |\n"
        "| --- | --- | --- |\n"
        f"| `{win_name}` | Windows (Full Out-of-the-Box) | `{win_sha}` |\n"
        f"| `{mac_name}` | macOS Apple Silicon (MPS) & Linux (Full) | `{mac_sha}` |\n"
        f"| `{patch_name}` | All Platforms (1-Click Incremental Patch) | `{patch_sha}` |\n"
        "| `latest.json` | In-App Updater Checksum Manifest | — |\n"
    )
    with open(notes_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(notes_md)

    print(f"VERSION={ver}")
    print(f"WINDOWS: {win_name} ({win_cnt} files, {os.path.getsize(win_path):,} bytes) sha256={win_sha}")
    print(f"MACOS  : {mac_name} ({mac_cnt} files, {os.path.getsize(mac_path):,} bytes) sha256={mac_sha}")
    print(f"PATCH  : {patch_name} ({patch_cnt} files, {os.path.getsize(patch_path):,} bytes) sha256={patch_sha}")
    print(f"LATEST : {latest_path}")


if __name__ == "__main__":
    main()
