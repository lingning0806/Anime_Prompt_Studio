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
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        smoke(unpack(Path(tmp)), args.launcher, args.browser)
