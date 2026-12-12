"""Build fresh archives and exercise the local HTTP API without external models.

Use --launcher on disposable runners only. The native scripts may open a browser.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def unpack(tmp):
    out = tmp / "build"
    subprocess.run([sys.executable, "-B", "scripts/build_release_packages.py", "--out", str(out)],
                   cwd=ROOT, check=True)
    manifest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    target = "windows" if os.name == "nt" else "macos"
    for mode in ("windows", "macos", "patch"):
        path = out / manifest[mode + "_file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest[mode + "_sha256"]
        with zipfile.ZipFile(path) as archive:
            assert archive.testzip() is None
            assert len(archive.namelist()) == len(set(archive.namelist()))
            if mode == target:
                archive.extractall(tmp / "Studio 测试")
    return tmp / "Studio 测试" / "Anime_Prompt_Studio"


PREVIOUS_HASHES = {
    "Windows": "e9811ab87c50c80b86b57eb5d2674f4022bfe46976031bf87a3ff0886b5f05f2",
    "macOS_Linux": "593afc3f20cf306cfd3c55411899556e47264fa61441bfa4ec682e6426a242fc",
}


def upgrade(tmp, previous):
    """Exercise the actual old and new updaters. Only the HTTP response is substituted."""
    platform = "Windows" if os.name == "nt" else "macOS_Linux"
    assert hashlib.sha256(previous.read_bytes()).hexdigest() == PREVIOUS_HASHES[platform]
    old = tmp / "Previous 测试"
    with zipfile.ZipFile(previous) as archive:
        assert archive.testzip() is None
        archive.extractall(old)
    site = old / "Anime_Prompt_Studio"
    build = tmp / "build"
    manifest = json.loads((build / "latest.json").read_text(encoding="utf-8"))
    patch = build / manifest["patch_file"]
    protect = {}
    for rel in ("config/studio_config.json", "config/characters.json", "config/models.json",
                "config/studio_state.json", "packs/test_local/manifest.json", "config/creator/creator.db"):
        f = site / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b'{"custom":true, "auto_start_comfy":false, "update_repo":""}')
        protect[f] = f.read_bytes()
    for f in site.iterdir():
        if f.suffix in (".bat", ".sh", ".command"):
            protect[f] = f.read_bytes()
    preset = site / "data/角色预设库.json"
    saved = json.loads(preset.read_text(encoding="utf-8"))
    first = saved["categories"][0]["items"]
    first[0]["tags"] = "edited locally"
    first.append({"id": "local_only", "name": "Local", "tags": "kept"})
    preset.write_text(json.dumps(saved), encoding="utf-8")
    script = """
import io, os, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, os.getcwd())
import Qwen_Prompt_Helper as studio
assert studio.APP_VERSION == sys.argv[3], studio.APP_VERSION
with patch.object(studio.urllib.request, 'urlopen', return_value=io.BytesIO(Path(sys.argv[1]).read_bytes())):
    assert studio.apply_incremental_patch('https://example.invalid/patch.zip', sys.argv[2])['ok']
"""
    for before in ("2.4.0", manifest["version"]):
        subprocess.run([sys.executable, "-IB", "-c", script, str(patch), manifest["patch_sha256"], before],
                       cwd=site, timeout=60, check=True,
                       env=dict(os.environ, HOME=str(tmp), USERPROFILE=str(tmp)))
        for f, expected in protect.items():
            assert f.read_bytes() == expected, f
        assert json.loads(preset.read_text(encoding="utf-8")) == saved
        with zipfile.ZipFile(patch) as z:
            for member in z.namelist():
                rel = member.split("/", 1)[1]
                if not rel.startswith("data/") or rel == "data/announcements.json":
                    assert (site / rel).read_bytes() == z.read(member), rel
    print(f"PASS {platform}: v2.4.0 -> v{manifest['version']} twice, presets, settings, library, packs and launchers kept")


def smoke(site, launcher, browser=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    # Check the current config layout, including paths with spaces and non-ASCII characters.
    config = {"port": port, "auto_start_comfy": False, "update_repo": "",
              "comfy_url": "http://127.0.0.1:1", "ollama_url": "http://127.0.0.1:1"}
    (site / "config" / "studio_config.json").write_text(json.dumps(config), encoding="utf-8")
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PY_EXE=sys.executable, PYTHONDONTWRITEBYTECODE="1")
    cmd = [sys.executable, "-B", "Qwen_Prompt_Helper.py"]
    if launcher:
        if os.name == "nt":
            cmd = ["cmd.exe", "/d", "/c", "一键启动_浏览器版.bat"]
        else:
            cmd = ["bash", "./start_studio.sh"]
    proc = subprocess.Popen(cmd, cwd=site, env=env, stdin=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while True:
            if proc.poll() is not None:
                raise RuntimeError(f"Studio exited early with status {proc.returncode}")
            try:
                with HTTP.open(base + "/api/config", timeout=3) as response:
                    info = json.load(response)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.25)
        assert info["port"] == port and info["comfy_url"] == config["comfy_url"]
        assert info["mac_profile"] == ""
        with HTTP.open(base + "/api/announcements", timeout=5) as response:
            notices = json.load(response)
        assert notices["current_version"] == info["app_version"]
        assert notices["announcements"][0]["id"] == f"v{info['app_version']}-release"
        assert notices["source"] == "local"
        with HTTP.open(base + "/workbench.html", timeout=5) as response:
            assert b'id="renderBtn"' in response.read()
        for page in ("creator.html", "static/creator.js", "static/comic.js", "static/duo_editor.js"):
            with HTTP.open(base + "/" + page, timeout=5) as response:
                assert response.status == 200 and response.read()
        request = urllib.request.Request(base + "/api/creator/list", data=b"{}",
                                         headers={"Content-Type": "application/json"})
        with HTTP.open(request, timeout=5) as response:
            assert json.load(response)["items"] == []
        payload = {"currentPrompt": "portable smoke", "regionalPct": 30}
        request = urllib.request.Request(base + "/api/state", data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
        with HTTP.open(request, timeout=5) as response:
            assert json.load(response)["ok"]
        with HTTP.open(base + "/api/state", timeout=5) as response:
            state = json.load(response)
        assert all(state[k] == v for k, v in payload.items())
        if launcher and os.name == "nt":
            # The desktop entry should reuse this running backend on the configured port.
            subprocess.run(["cmd.exe", "/d", "/c", "一键启动_桌面独立窗口.bat"], cwd=site, env=env,
                           stdin=subprocess.DEVNULL, timeout=45, check=True)
            with HTTP.open(base + "/api/state", timeout=5) as response:
                assert json.load(response)["currentPrompt"] == payload["currentPrompt"]
            # Count only this job's isolated backend, including any detached duplicate.
            check_processes = (
                "$ErrorActionPreference='Stop'; "
                "$matchesHere = @(Get-CimInstance Win32_Process | Where-Object { "
                "$_.Name -like 'python*.exe' -and $_.CommandLine -and "
                "$_.CommandLine.Contains($env:STUDIO_TEST_APP) }); "
                "Write-Output ('Matching Studio backend count: ' + $matchesHere.Count); "
                "if ($matchesHere.Count -ne 1) {exit 1}"
            )
            subprocess.run(["powershell.exe", "-NoProfile", "-Command", check_processes],
                           env=dict(env, STUDIO_TEST_APP=str(site / "Qwen_Prompt_Helper.py")),
                           check=True, timeout=30)
            print("PASS Windows desktop launcher re-entry on running backend")
        if browser:
            subprocess.run(["node", "scripts/test_creator_browser.cjs"], cwd=ROOT, check=True,
                           env=dict(os.environ, STUDIO_TEMP_TEST_URL=base), timeout=100)
        print(f"PASS {sys.platform}: {cmd[-1]}, workbench, config and state round trip")
    finally:
        if proc.poll() is None:
            if os.name == "nt" and launcher:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], check=True)
            else:
                proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--launcher", action="store_true", help="Exercise the native launcher on a CI runner")
    parser.add_argument("--browser", action="store_true", help="Run optional offline UI checks with Node Playwright and Chromium")
    parser.add_argument("--previous", type=Path, help="Test the official v2.4.0 full archive for this platform")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        site = unpack(Path(tmp))
        if args.previous:
            upgrade(Path(tmp), args.previous)
        smoke(site, args.launcher, args.browser)
