#!/usr/bin/env python3
"""Validate community_registry.json (and optional .zip packs) for SFW & schema safety.

Zero external dependencies — safe to run locally or inside GitHub Actions.
Usage:
    python scripts/validate_community_registry.py
    python scripts/validate_community_registry.py --zip path/to/pack.zip
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import zipfile

SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,47}$")
ALLOWED_CATEGORIES = {"style", "wardrobe", "pose", "character", "scene", "bundle"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

NSFW_PATTERNS = [
    re.compile(
        r"\b(nsfw|r18|r-18|explicit|rating:explicit|uncensored|hentai|nude|completely nude|"
        r"naked|topless|bottomless|nipples?|areolae|pubic hair|genitals|sex|sexual|"
        r"intercourse|erection|ejaculation|orgasm|bdsm|bondage|ecchi|erotic)\b",
        re.IGNORECASE,
    ),
]

ABS_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s\"'`,;]+|/(?:Users|home|Volumes)/[^\s\"'`,;]+)")


def has_nsfw(text: str) -> bool:
    s = str(text or "")
    return any(p.search(s) for p in NSFW_PATTERNS)


def scan_json_obj_for_safety(obj, path_label: str, errors: list):
    """Recursively scan parsed JSON values for NSFW flags/text and local absolute paths."""
    if isinstance(obj, dict):
        if obj.get("nsfw") is True:
            errors.append(f"{path_label}: contains item/category with nsfw=true")
        if obj.get("enables_nsfw_filter") is True:
            errors.append(f"{path_label}: enables_nsfw_filter=true is forbidden in public community packs")
        for k, v in obj.items():
            if k in ("nsfw", "enables_nsfw_filter", "sfw"):
                continue
            scan_json_obj_for_safety(v, f"{path_label}.{k}", errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            scan_json_obj_for_safety(v, f"{path_label}[{i}]", errors)
    elif isinstance(obj, str):
        if has_nsfw(obj):
            errors.append(f"{path_label}: contains banned NSFW keyword")
        if ABS_PATH_RE.search(obj):
            errors.append(f"{path_label}: contains local absolute path")


def validate_https_url(url: str, field: str, errors: list):
    raw = str(url or "").strip()
    if not raw:
        return
    p = urllib.parse.urlparse(raw)
    host = (p.hostname or "").lower()
    if p.scheme.lower() != "https" or not host:
        errors.append(f"{field}: must be a valid https:// URL (got {raw!r})")
    elif host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        errors.append(f"{field}: local/private host is forbidden ({host})")


def validate_registry(path: str) -> list:
    errors = []
    if not os.path.isfile(path):
        return [f"Missing registry file: {path}"]
    try:
        with open(path, "r", encoding="utf-8") as f:
            doc = json.load(f)
    except Exception as e:
        return [f"Invalid JSON in {path}: {e}"]

    if not isinstance(doc, dict):
        return ["Root must be a JSON object"]
    if doc.get("schema_version") != 1:
        errors.append(f"schema_version must be 1 (got {doc.get('schema_version')!r})")
    packs = doc.get("packs")
    if not isinstance(packs, list):
        return errors + ["'packs' must be a JSON array"]

    seen_ids = set()
    for idx, p in enumerate(packs):
        prefix = f"packs[{idx}]"
        if not isinstance(p, dict):
            errors.append(f"{prefix}: entry must be an object")
            continue
        pid = str(p.get("id") or "").strip()
        if not SAFE_ID_RE.match(pid):
            errors.append(f"{prefix}.id: invalid pack id {pid!r}")
        elif pid in seen_ids:
            errors.append(f"{prefix}.id: duplicate pack id {pid!r}")
        seen_ids.add(pid)

        for req_key in ("name", "version", "author", "description", "download_url"):
            if not str(p.get(req_key) or "").strip():
                errors.append(f"{prefix}.{req_key}: required non-empty string")

        cat = str(p.get("category") or "bundle").lower()
        if cat not in ALLOWED_CATEGORIES:
            errors.append(f"{prefix}.category: must be one of {sorted(ALLOWED_CATEGORIES)}")

        if p.get("sfw") is not True:
            errors.append(f"{prefix}.sfw: must be explicitly true for the public community registry")
        if p.get("enables_nsfw_filter") is True:
            errors.append(f"{prefix}.enables_nsfw_filter: must not be true in the public registry")

        validate_https_url(p.get("download_url"), f"{prefix}.download_url", errors)
        validate_https_url(p.get("homepage_url"), f"{prefix}.homepage_url", errors)
        validate_https_url(p.get("preview_url"), f"{prefix}.preview_url", errors)
        validate_https_url(p.get("author_url"), f"{prefix}.author_url", errors)

        sha = str(p.get("sha256") or "").strip().lower()
        if sha and not SHA256_RE.match(sha):
            errors.append(f"{prefix}.sha256: must be 64 lowercase hex chars when provided")

        scan_json_obj_for_safety(p, prefix, errors)

    return errors


def validate_zip_pack(zip_path: str) -> list:
    errors = []
    if not os.path.isfile(zip_path):
        return [f"ZIP not found: {zip_path}"]
    if os.path.getsize(zip_path) > 64 * 1024 * 1024:
        return ["ZIP exceeds 64 MB limit"]

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > 2000:
                errors.append("ZIP contains more than 2000 entries")
            manifest_info = None
            total_uncompressed = 0
            for info in infos:
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    errors.append(f"Unsafe path traversal entry: {name}")
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    errors.append(f"Symlink entry forbidden: {name}")
                total_uncompressed += info.file_size
                if name.endswith("manifest.json") and not info.is_dir():
                    manifest_info = info
                if name.endswith(".json") and not info.is_dir():
                    raw = zf.read(info).decode("utf-8", errors="replace")
                    try:
                        parsed_j = json.loads(raw)
                        scan_json_obj_for_safety(parsed_j, name, errors)
                    except Exception as je:
                        errors.append(f"{name}: invalid JSON ({je})")
            if total_uncompressed > 200 * 1024 * 1024:
                errors.append("Uncompressed ZIP size exceeds 200 MB limit")
            if manifest_info is None:
                errors.append("Missing manifest.json inside ZIP")
            else:
                m = json.loads(zf.read(manifest_info).decode("utf-8"))
                pid = str(m.get("id") or "")
                if not SAFE_ID_RE.match(pid):
                    errors.append(f"manifest.json: invalid id {pid!r}")
                if m.get("enables_nsfw_filter") is True:
                    errors.append("manifest.json: enables_nsfw_filter must be false for community packs")
    except Exception as e:
        errors.append(f"Failed to read ZIP: {e}")
    return errors


def main():
    parser = argparse.ArgumentParser(description="Validate Konstellation Atelier community registry & packs")
    parser.add_argument("--registry", default="community_registry.json", help="Path to community_registry.json")
    parser.add_argument("--zip", dest="zip_path", default="", help="Optional .zip pack to validate")
    args = parser.parse_args()

    errs = validate_registry(args.registry)
    if args.zip_path:
        errs.extend(validate_zip_pack(args.zip_path))

    if errs:
        print("VALIDATION FAILED:", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    print(f"OK: {args.registry} passed all schema, HTTPS, and SFW checks.")
    if args.zip_path:
        print(f"OK: {args.zip_path} passed all security and SFW checks.")


if __name__ == "__main__":
    main()
