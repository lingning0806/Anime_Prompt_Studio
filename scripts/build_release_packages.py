#!/usr/bin/env python3
"""Build split Windows / macOS-Linux full packages + unified incremental patch ZIP.

Usage:
    python scripts/build_release_packages.py [--version VERSION] [--out DIRECTORY]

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
from pathlib import Path
import tempfile
import zipfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOP_PREFIX = "Anime_Prompt_Studio"

# Only runtime files are eligible. Unknown launchers, user files and build outputs
# are excluded by construction, including when --out points back inside the tree.
COMMON = {
    "LICENSE", "Qwen_Prompt_Helper.py", "studio_packs.py", "studio_mcp.py", "studio_creator.py", "studio_regions.py", "studio_workflow.py", "studio_comics.py",
    "requirements.txt", "docs/AI_DIY_GUIDE.md", "docs/AI_SETUP_GUIDE.md",
    "docs/NoobAI_Danbooru_提示词手册.md", "docs/generation_preflight.md", "docs/creator_guide.md",
    "packs/README.md", "packs/_example_pack/manifest.json",
    "data/announcements.json", "data/community_registry.json",
}
FULL = {
    "README.md", "README_EN.md", "README_JA.md",
    "models/camie_tagger/PUT_CAMIE_V2_HERE.txt",
}
WINDOWS = {"一键启动_桌面独立窗口.bat", "一键启动_浏览器版.bat"}
MACOS = {
    "一键启动_Mac.command", "start_studio.sh", "studio_mac.py",
    "一键启动_本机Anima.command", "切换到原配置_Mac.command", "停止星映独立环境_Mac.command",
    "docs/Mac_本机Anima与原配置切换.md",
}
WEB = {
    "static/duo_editor.css", "static/duo_editor.js",
    "creator.html", "static/creator.css", "static/creator.js", "static/comic.js", "static/recipe_capture.js",
    "index.html", "workbench.html", "composer.html", "gallery.html", "mobile.html",
    "manifest.webmanifest", "assets/characters.html", "assets/poses.html",
    "assets/styles.html", "assets/wardrobe.html", "static/store.js", "static/i18n.js",
    "static/mobile.css", "static/studio.css", "static/workbench_v2.css",
    "static/brand/xingying_logo_v2_badge.svg", "static/brand/xingying_logo_v2_favicon.ico",
    "static/brand/xingying_logo_v2_favicon.svg", "static/brand/xingying_lockup_v2_gold.svg",
}
TEXT_UNIX_EXTS = {".sh", ".command"}
TEXT_WIN_EXTS = {".bat"}
CATALOG = "scripts/public_files.sha256"


def _source(rel):
    """Reject symlinks (including parents) and unhydrated cloud files before reading."""
    path = Path(REPO_ROOT)
    for part in rel.split("/"):
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Symlink not allowed in release input: {rel}")
    if not path.is_file():
        return None
    if getattr(path.stat(), "st_flags", 0) & 0x40000000:
        raise ValueError(f"Cloud placeholder not available: {rel}")
    return path


def _catalog():
    path = _source(CATALOG)
    if not path:
        raise ValueError(f"Missing public content manifest: {CATALOG}")
    entries = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, sep, rel = line.partition("  ")
        # Only reviewed static assets, shipped libraries and sample configs may be pinned.
        valid = (re.fullmatch(r"assets/(?:[a-z_]+/)+[A-Za-z0-9_.-]+\.(?:jpg|png|json)", rel)
                 or rel in {"config/characters.example.json", "config/models.example.json",
                            "config/studio_config.example.json", "data/角色预设库.json", "data/场景库.json", "data/画风配方库.json",
                            "data/姿势与镜头库.json", "data/服装部件库.json", "data/selected_tags.csv"})
        if not sep or not re.fullmatch("[0-9a-f]{64}", digest) or not valid or rel in entries:
            raise ValueError("Invalid or duplicate entry in public content manifest")
        entries[rel] = digest
    if not entries:
        raise ValueError("Empty public content manifest")
    return entries


def _inputs(mode):
    if mode not in ("windows", "macos", "patch"):
        raise ValueError(f"Unknown package mode: {mode}")
    names = COMMON | {"studio_web/" + name for name in WEB}
    if mode != "patch":
        names |= FULL | (WINDOWS if mode == "windows" else MACOS)
    for rel in sorted(names):
        path = _source(rel)
        if not path and rel.startswith("data/"):
            path = _source(rel.split("/", 1)[1])  # older public repository layout
        if not path:
            raise ValueError(f"Required release input missing: {rel}")
        yield rel, path, None

    for rel, digest in _catalog().items():
        if mode == "patch" and (rel.startswith(("assets/", "config/")) or rel.endswith(".csv")):
            continue
        # Prefer a local pristine public snapshot when runtime libraries have been edited.
        path = _source(".release-base/" + rel)
        if not path and rel.startswith("assets/style_previews/"):
            path = _source(rel.replace("style_previews/", "public_style_previews/"))
        path = path or _source(rel)
        if not path and rel.startswith("config/"):
            path = _source(rel.split("/", 1)[1])
        if not path:
            raise ValueError(f"Public file missing: {rel}")
        yield rel, path, digest


def iter_repo_files(mode: str):
    """Logical archive paths. The selected source can differ from the runtime file."""
    for rel, _, _ in _inputs(mode):
        yield rel


def detect_app_version() -> str:
    text = _source("Qwen_Prompt_Helper.py").read_text(encoding="utf-8")
    match = re.search(r"""APP_VERSION\s*=\s*["']([^"']+)["']""", text)
    if not match:
        raise RuntimeError("Could not detect APP_VERSION in Qwen_Prompt_Helper.py")
    return match[1].strip().lstrip("vV")


def write_zip(out_path: str, mode: str) -> tuple[int, str]:
    # Write next to the destination so a failed content check cannot publish a partial ZIP.
    out = Path(out_path)
    fd, tmp = tempfile.mkstemp(dir=out.parent, suffix=".tmp")
    os.close(fd)
    try:
        count = 0
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel, path, digest in _inputs(mode):
                data = path.read_bytes()
                if path.suffix in (".json", ".csv"):
                    data = data.replace(b"\r\n", b"\n")
                if digest and hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(f"Unreviewed content for {rel}; restore the published file in .release-base/")
                ext = path.suffix.lower()
                if ext in TEXT_UNIX_EXTS:
                    data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
                elif ext in TEXT_WIN_EXTS:
                    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                info = zipfile.ZipInfo(f"{TOP_PREFIX}/{rel}")
                info.create_system = 3
                info.external_attr = (0o100755 if ext in TEXT_UNIX_EXTS else 0o100644) << 16
                zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
                count += 1
        h = hashlib.sha256()
        with open(tmp, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        os.chmod(tmp, 0o644)
        os.replace(tmp, out)
        return count, h.hexdigest()
    finally:
        Path(tmp).unlink(missing_ok=True)


def release_notes(ver):
    """Publish the same localized highlights as the app, followed by one checksum table."""
    path = _source("data/announcements.json") or _source("announcements.json")
    doc = json.loads(path.read_text(encoding="utf-8"))
    tag = f"v{ver}"
    matches = [n for n in doc["announcements"] if n["id"] in (tag + "-release", tag + "-welcome")]
    if len(matches) != 1:
        raise ValueError(f"Expected one release announcement for {tag}")
    item = matches[0]
    sections = []
    for lang, suffix in (("简体中文", ""), ("English", "_en"), ("日本語", "_ja")):
        body = item["body" + suffix].strip()
        if not body or any(ord(c) < 32 and c != "\n" for c in body):
            raise ValueError(f"Missing or invalid {lang} notes for {tag}")
        sections.append(f"## {lang}\n\n{body}\n\n")
    return "".join(sections)


def main():
    parser = argparse.ArgumentParser(description="Build split Windows/macOS release packages + unified patch.")
    parser.add_argument("--version", default="", help="Release version without leading v (defaults to APP_VERSION)")
    parser.add_argument("--out", default="", help="Output directory (default: share_releases/vVERSION)")
    args = parser.parse_args()

    ver = (args.version or detect_app_version()).strip().lstrip("vV")
    if not re.fullmatch(r"[0-9][A-Za-z0-9._+-]*", ver):
        parser.error("Invalid version")
    highlights = release_notes(ver)
    out_dir = os.path.abspath(args.out or os.path.join(REPO_ROOT, "share_releases", f"v{ver}"))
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
        f"{highlights}"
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
