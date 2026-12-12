"""Mac launcher for two independent Studio origins. Never edits the original settings."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
REGISTRY = Path.home() / "Library/Application Support/AnimePromptStudio/runtime.path"
HOST = "127.0.0.1"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def read_local(path):
    if getattr(path.stat(), "st_flags", 0) & 0x40000000:
        raise OSError(f"请先将文件下载到本机：{path.name}")
    return path.read_text(encoding="utf-8")


def resolve_path(value, base):
    path = Path(value).expanduser()
    return (base / path).resolve()


def pointer(path):
    value = read_local(path).strip()
    if not value:
        raise ValueError(f"{path.name} 不能为空")
    return resolve_path(value, path.parent)


def discover(here):
    override = os.environ.get("XINGYING_RUNTIME_ROOT")
    if override:
        return resolve_path(override, here)
    if here.name == "Studio" and (here.parent / "original.path").is_file():
        return here.parent
    if (here / "Studio/studio_mac.py").is_file() and (here / "original.path").is_file():
        return here
    try:
        return pointer(REGISTRY)
    except (OSError, ValueError):
        return None


ROOT = discover(HERE)


def local():
    return ROOT / "Studio"


def original():
    return pointer(ROOT / "original.path")


def profile(directory):
    if not ROOT:
        return ""
    here = Path(directory).resolve()
    try:
        if not (local() / "studio_mac.py").is_file():
            return ""
        if here == local().resolve():
            return "local"
        if here == original():
            return "original"
    except (OSError, ValueError):
        pass
    return ""


def register(directory, source=None):
    """Register two existing installations without rewriting either studio_config.json."""
    root = Path(directory).expanduser().resolve(strict=True)
    link = root / "original.path"
    if not (root / "Studio/studio_mac.py").is_file() or not (root / "Studio/config/studio_config.json").is_file():
        raise ValueError("需要包含 Studio 程序和独立配置的运行目录")
    site = (Path(source).expanduser().resolve() if source else
            pointer(link) if link.exists() else HERE)
    if site == root / "Studio" or not (site / "Qwen_Prompt_Helper.py").is_file():
        raise ValueError("请用 --original 指定另一份星映主工程目录")
    for path, target in ((link, site), (REGISTRY, root)):
        if path.exists() and pointer(path) == target:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        with tmp.open("x", encoding="utf-8") as stream:
            stream.write(str(target) + "\n")
        tmp.replace(path)
    print("已登记独立运行环境", root)


def settings(site):
    for path in (site / "config/studio_config.json", site / "studio_config.json"):
        if path.is_file():
            return json.loads(read_local(path))
    return {}


def local_port():
    return int(settings(local()).get("port", 8199))


def comfy_port():
    url = urlsplit(settings(local()).get("comfy_url", ""))
    if url.scheme != "http" or url.hostname not in (HOST, "localhost") or not url.port:
        raise ValueError("独立配置的 comfy_url 必须是带端口的本机 HTTP 地址")
    return url.port


def engine_paths(config):
    """Resolve against Studio just like the backend. Relocate in-bundle paths as a unit."""
    configured = config.get("comfy_root") or "../ComfyUI"
    engine = resolve_path(configured, local())
    sibling = ROOT / engine.name
    if not (engine / "main.py").is_file() and (sibling / "main.py").is_file():
        engine = sibling
    data = config.get("comfy_data_root")
    data_root = engine if not data or data == configured else resolve_path(data, local())
    return engine, data_root


def python_for(site):
    for parent in (site, site.parent, site.parent / "ComfyUI"):
        for name in (".venv", "venv"):
            python = parent / name / "bin/python"
            if python.is_file() and os.access(python, os.X_OK):
                return python
    if site != local():
        for parent in (Path.home() / "Documents/ComfyUI", Path.home() / "ComfyUI"):
            for name in (".venv", "venv"):
                python = parent / name / "bin/python"
                if python.is_file() and os.access(python, os.X_OK):
                    return python
    return ROOT / ".venv/bin/python"


def allowed_switch(handler):
    host = handler.headers.get("Host", "")
    port = handler.server.server_port
    return (handler.client_address[0] == HOST and
            handler.server.server_address[0] == HOST and
            host in (f"{HOST}:{port}", f"localhost:{port}") and
            handler.headers.get("Origin") == f"http://{host}" and
            handler.headers.get("X-Studio-Switch") == "1")


def get(port, path, timeout=3):
    with OPENER.open(f"http://{HOST}:{port}{path}", timeout=timeout) as response:
        return json.load(response)


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.6)
        return sock.connect_ex((HOST, port)) == 0


def process_identity(pid):
    # Refuse stale PID files, including a PID recycled for a different start of the same command.
    return subprocess.run(["/bin/ps", "-ww", "-p", str(pid), "-o", "lstart=,command="],
                          stdout=subprocess.PIPE, text=True, env=dict(os.environ, LC_ALL="en_US.UTF-8")).stdout.strip()


def service_args(name, port):
    if name == "comfy":
        engine, data = engine_paths(settings(local()))
        args = [str(engine / "main.py"), "--listen", HOST, "--port", str(port),
                "--disable-auto-launch", "--disable-all-custom-nodes", "--disable-api-nodes",
                "--preview-method", "none"]
        if data != engine:
            # ComfyUI's default SQLite URL is relative to its code, even with --base-directory.
            args.extend(["--base-directory", str(data),
                         "--database-url", f"sqlite:///{data / 'user' / 'comfyui.db'}"])
        return args
    site = local() if name == "local" else original()
    return [str(site / "Qwen_Prompt_Helper.py"), "--host", HOST, "--port", str(port)]


def owner(name):
    try:
        data = json.loads((ROOT / "run" / (name + ".json")).read_text())
        pid = int(data["pid"])
        if pid <= 1:
            return None
        # macOS re-execs venv Python as Python.app. Its display name changes during startup.
        # Match the start time and exact script/arguments, not that executable's display name.
        identity = process_identity(pid)
        recorded = data["identity"]
        if not identity or len(recorded) < 24 or identity[:24] != recorded[:24]:
            return None
        args = service_args(name, data["port"])
        if identity.endswith(" -u " + " ".join(args)):
            return pid
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def start(name, port, interpreter, cwd, check, timeout=90):
    if listening(port):
        try:
            if check():
                return
        except (OSError, ValueError):
            pass
        raise RuntimeError(f"端口 {port} 已被其他服务占用或版本不符。未改动已有进程。")
    log = ROOT / "logs" / (name + ".log")
    if not owner(name):
        env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
                   XINGYING_RUNTIME_ROOT=str(ROOT))
        for k in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
            env.pop(k, None)
        if name == "comfy":
            env.update(HF_HUB_OFFLINE="1", XDG_CACHE_HOME=str(ROOT / "cache"),
                       PYTORCH_ENABLE_MPS_FALLBACK="1")
        command = [interpreter, "-u", *service_args(name, port)]
        with log.open("ab") as out:
            proc = subprocess.Popen(command, cwd=cwd, start_new_session=True, env=env,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
        record = {"pid": proc.pid, "identity": process_identity(proc.pid), "port": port}
        (ROOT / "run" / (name + ".json")).write_text(json.dumps(record))
    else:
        proc = None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc and proc.poll() is not None:
            break
        if listening(port):
            try:
                if check():
                    return
            except (OSError, ValueError):
                pass
        time.sleep(.35)
    raise RuntimeError(f"{name} 启动未完成，请查看 {log}")


def comfy_ready():
    system = get(comfy_port(), "/system_stats").get("system", {})
    engine, data = engine_paths(settings(local()))
    args = system.get("argv") or []
    if not system.get("comfyui_version") or str(engine / "main.py") not in args:
        return False
    if "--base-directory" in args:
        idx = args.index("--base-directory") + 1
        return idx < len(args) and Path(args[idx]).resolve() == data
    return engine == data


def launch(which):
    if which not in ("local", "original"):
        raise ValueError("未知星映环境")
    site = local() if which == "local" else original()
    entry = site / "Qwen_Prompt_Helper.py"
    if not entry.is_file() or getattr(entry.stat(), "st_flags", 0) & 0x40000000:
        raise RuntimeError(f"请确认文件已在本机可用：{entry}")
    config = settings(site)
    port = int(config.get("port", 8199))
    if not 1 <= port <= 65535:
        raise ValueError("星映端口超出范围")
    interpreter = python_for(site)
    if not interpreter.is_file():
        raise RuntimeError("未找到星映 Python 虚拟环境")
    if which == "local":
        if not config or port == comfy_port():
            raise RuntimeError("需要独立配置，星映和 ComfyUI 端口不能相同")
        engine, data = engine_paths(config)
        if not (engine / "main.py").is_file():
            raise RuntimeError("请检查独立配置的 comfy_root")
        for category, field in (("diffusion_models", "checkpoint_name"),
                                ("text_encoders", "anima_qwen3_te_name"), ("vae", "anima_vae_name")):
            name = config.get(field)
            if not name or name == "auto":
                continue
            file = data / "models" / category / name
            if not file.is_file() or file.stat().st_size == 0 or getattr(file.stat(), "st_flags", 0) & 0x40000000:
                raise RuntimeError(f"本机模型缺失或尚未下载：{file.name}")
        if data != engine:
            (data / "user").mkdir(parents=True, exist_ok=True)
        start("comfy", comfy_port(), python_for(engine), engine, comfy_ready)
    elif port in (local_port(), comfy_port()):
        raise RuntimeError("原配置端口与本机环境冲突，已取消切换。")

    def ready():
        info = get(port, "/api/config")
        target = config.get("comfy_url", "http://127.0.0.1:8188").rstrip("/")
        return info.get("mac_profile") == which and info.get("comfy_url") == target

    start(which, port, interpreter, site, ready, timeout=40)
    return f"http://{HOST}:{port}/workbench.html"


def stop():
    if owner("comfy") and listening(comfy_port()):
        if not comfy_ready():
            raise RuntimeError("无法确认本机 ComfyUI 归属，未停止。")
        queue = get(comfy_port(), "/queue")
        if queue.get("queue_running") or queue.get("queue_pending"):
            raise RuntimeError("还有本机任务正在运行或排队，请等任务结束再停止。")
    for name in ("local", "comfy", "original"):
        pid = owner(name)
        if not pid:
            continue
        os.kill(pid, signal.SIGTERM)
        for _ in range(80):
            if owner(name) != pid:
                break
            time.sleep(.1)
        else:
            raise RuntimeError(f"{name} 仍在退出中，未强制结束。")
        print(f"已停止本启动器拉起的 {name}（{pid}）")


def run(action):
    if not ROOT or not (local() / "studio_mac.py").is_file():
        raise RuntimeError("请先通过 studio_mac.py register 登记独立环境，或设置 XINGYING_RUNTIME_ROOT")
    for folder in ("logs", "run"):
        (ROOT / folder).mkdir(exist_ok=True)
    with (ROOT / "run" / "launcher.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == "stop":
            return stop()
        return launch(action)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("local", "original", "stop", "register"))
    parser.add_argument("directory", nargs="?")
    parser.add_argument("--original")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "register":
            if not args.directory:
                parser.error("请指定独立运行目录")
            register(args.directory, args.original)
            sys.exit(0)
        url = run(args.action)
        if url:
            print("星映已就绪", url)
            if not args.no_open:
                subprocess.run(["/usr/bin/open", url], check=True)
    except Exception as exc:
        print("星映启动器：", exc, file=sys.stderr)
        sys.exit(1)
