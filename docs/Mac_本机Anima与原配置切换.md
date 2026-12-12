# macOS 双工作台启动与切换

## 首次使用

只使用一套工作台时，双击「一键启动_Mac.command」。此模式无需登记。两套环境的切换适用于已准备独立运行目录的用户。完整包不含模型、Python 环境、私人角色或个人配置。

独立目录可以放在任意本地位置。推荐布局如下，目录名中的空格和中文均可使用。

```text
独立目录/
  .venv/bin/python
  Studio/                   星映 macOS 完整包解压后的程序目录
    studio_mac.py
    config/studio_config.json
  渲染引擎/                  ComfyUI 源码目录，名称可自定
    main.py
    models/
```

两套工作台都需要包含支持切换的程序。请用适配设备的 Python 创建虚拟环境，安装星映和 ComfyUI 的依赖。移动已有虚拟环境后，如解释器链接失效，应在新位置重建。请通过本机目录下的模型文件或模型配置指定底模及所需编码器。原工作台配置不会被登记命令修改。

在独立工作台自己的 `config/studio_config.json` 中设置以下字段。端口仅作示例，两个工作台端口和渲染端口必须互不冲突。`comfy_root`、`comfy_data_root` 按此工作台的程序目录解析，推荐使用相对路径。

```json
{
  "port": 18319,
  "comfy_url": "http://127.0.0.1:18318",
  "comfy_root": "../渲染引擎",
  "auto_start_comfy": false,
  "checkpoint_name": "auto",
  "unload_ollama_before_render": false
}
```

在原工作台的程序目录运行一次下列命令，将示例路径改成自己的目录。登记时会复用独立目录中已有的 `original.path`，没有时写入原工程位置。换了原工程时可显式传入 `--original "新的原工程目录"`。

```bash
python3 studio_mac.py register "/独立目录的位置"
```

用户级登记只保存在 `~/Library/Application Support/AnimePromptStudio/runtime.path`。环境变量 `XINGYING_RUNTIME_ROOT` 可以临时覆盖。独立工作台也可以通过自身上级目录的 `original.path` 定位，文件中的相对路径以文件所在目录为准。移动整个独立目录后重新登记，并重启已运行的工作台。

## 日常使用

- 双击「一键启动_本机Anima.command」启动独立环境，等待工作台就绪后自动打开页面。已运行且通过身份检查的服务会直接复用。
- 点击顶部「本机 Anima ⇄」或「原配置 ⇄」切换工作台，也可以双击「切换到原配置_Mac.command」。按钮标示当前环境。切换保留后台任务，不同步角色、配置或画廊。
- 双击「停止星映独立环境_Mac.command」结束启动器管理的进程。正在排队或执行的本机任务会阻止退出。单独启动的进程不受影响。
- 如需把三个快捷入口放在独立目录顶层，可复制这些 .command 文件到该目录，保留 Studio 内的程序。Finder 缺少可用的 Python 时，可以在终端通过 PY_EXE 指定解释器。
- 服务日志在独立目录的 `logs/` 下。没有登记、路径失效或端口冲突时检查终端提示。MCP 优先采用 `STUDIO_API_URL`，独立副本默认读取其配置中的工作台端口。
- Windows 使用 .bat 入口，Linux 使用 start_studio.sh。跨平台增量包不更新平台启动器。首次启用或升级双环境功能请使用 macOS 完整包。
