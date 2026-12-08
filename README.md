# 星映 · Konstellation Atelier (Anime Prompt Studio)

**简体中文** | [English](README_EN.md) | [日本語](README_JA.md)

一套面向 **ComfyUI（SDXL / Illustrious / NoobAI-XL V-Pred / Anima DiT）** 的全本地、0 显存常驻二次元创作工作台（支持独立桌面窗口模式）。开箱自动识别你本机的 ComfyUI 底模与 LoRA，**不依赖大模型即可 0 秒直拼出图**。

<p align="center">
  <img src="docs/demo_overview.gif" alt="星映 · Konstellation Atelier 实机界面演示" width="920" />
</p>

<details>
<summary>📸 展开查看全部 4 张 1440×900 高清实机截图（工作台 / 积木台 / 总览 / 画风馆）</summary>

| 核心暗房出图工作台 (`workbench.html`) | Scratch 积木式提示词调配台 (`composer.html`) |
| :---: | :---: |
| ![出图工作台](docs/preview_workbench.png) | ![积木调配台](docs/preview_composer.png) |
| **工作室总览与实时硬件检测 (`index.html`)** | **画风与配方馆 (`assets/styles.html`)** |
| ![工作室总览](docs/preview_overview.png) | ![画风配方馆](docs/preview_styles.png) |

</details>

---

## 3 步极简上手（约 1 分钟跑通）

> **最低运行条件**：已有可运行的本地 ComfyUI + 任意 1 个 SDXL / Illustrious / NoobAI / Anima 底模。**Ollama、ControlNet、Camie v2、FaceDetailer 均为可选增强，不装也不报错。**

1. **安装 3 个轻量 Python 依赖**（无需额外装 PyTorch，约 5 秒）：
   ```bash
   python -m pip install -r requirements.txt
   ```
2. **自动检测本机 ComfyUI 与底模并生成配置**：
   ```bash
   python Qwen_Prompt_Helper.py --doctor --write-config
   ```
   *(所有底模/LoRA/ControlNet 均支持 `"auto"` 自动扫描，也可复制 `models.example.json` 为 `models.json` 精细映射。)*
3. **启动 ComfyUI 与工作台**：
   - 先启动 ComfyUI（推荐加 `--preview-method auto` 开启实时模糊到清晰预览）
   - Windows 桌面独立窗：双击 `一键启动_桌面独立窗口.bat`
   - Windows 浏览器版：双击 `一键启动_浏览器版.bat`
   - macOS（Apple Silicon M1–M4 MPS 原生支持）：双击 `一键启动_Mac.command`（或在终端执行 `bash start_studio.sh`；Anima 模型自动适配 MPS，不会触发 FP8 报错）
   - Linux：`bash start_studio.sh`

*(或者直接把仓库目录交给 Claude Code / Cursor / Antigravity / Codex，让它阅读 `AI_SETUP_GUIDE.md` 一键帮你对接环境。)*

### 最小可运行 `studio_config.json` 示例

```json
{
  "comfy_root": "../ComfyUI",
  "comfy_url": "http://127.0.0.1:8188",
  "checkpoint_name": "auto",
  "prediction_type": "auto"
}
```

---

## 依赖节点与可选增强清单

| 组件 | 是否必需 | 作用 | 未安装时的表现 |
| --- | --- | --- | --- |
| **ComfyUI + 任意 SDXL/NoobAI/IL/Anima 底模** | **必需** | 核心渲染与出图 | 仍可打开工作台拼词与管理资产 |
| **Camie-Tagger v2 (ONNX CPU)** | 可选（推荐） | 0 显存反推参考图，拖图自动建角色/服设/姿势卡 | 隐藏自动反推，手动填词/选预设完全正常 |
| **ControlNet Union SDXL + `comfyui_controlnet_aux` (DWPose)** | 可选 | 勾选「锁构图」时启用 OpenPose / Depth 骨架控制与提取 | 自动跳过 ControlNet，纯提示词正常出图 |
| **ComfyUI-Impact-Pack (`FaceDetailer`)** | 可选 | 2K 精修模式下的自动脸部二次细化 | 自动降级为纯高清放大，绝不报错 |
| **云端 OpenAI 兼容 API 或本地 Ollama** | **完全可选** | 右侧「✨ AI 助手」（中文改图、多轮精修、视觉诊断）；支持 Gemini / DeepSeek / 硅基流动 / OpenRouter / OpenAI / LM Studio（0 显存占用）与本地离线 Ollama 一键切换 | 不影响左侧「0秒直拼」与全部出图功能 |

---

## 核心特性（v2.1.1）

- **📢 软件内公告与 Markdown 更新日志**：侧栏底部自动接收仓库公告（`announcements.json`）与新版本增量补丁提醒，点击版本号可随时查看双语自适应排版的更新日志与一键检查更新。

- **Studio v2 三栏暗房工作台**：顶栏多级联装配条 + 左侧按需展开参数栏 + 底部粘性出图键（`Ctrl/Cmd+Enter`）、中央大图实时预览（1:1 缩放、按住 `Space` 对照参考图、底部历史胶片带 `←`/`→` 切换）、右侧提示词/AI 助手面板；统一左上角 `◧` 侧栏折叠与 `Ctrl+K` 全局快搜。
- **🩺 零基础环境体检与一键安装中心**：侧栏/首页一键打开体检面板，自动检测 ComfyUI、底模、2K 放大/修脸权重、Camie 反推、ControlNet Union 与自定义节点缺失项；内置 `NoobAI-XL V-Pred 1.0`、`Animagine XL 4.0` 等免登录开源模型，支持 `hf-mirror` 国内镜像 + HTTP Range 断点续传 + 一键安装 ComfyUI 节点。
- **双人 4 向站位 ＋ 三层分区防串衣（0 额外显存）**：支持单人 / 双人（双女 · 男女 · 双男按主/副角性别自动适配，也可手动指定） / 多人模式，提供 `主左/副右`、`副左/主右`、`主前/副后`、`副前/主后` 站位，ComfyUI 端自动采用软羽化分区遮罩防串发色/瞳色/服设。
- **低门槛可视化 DIY ＋ 便携 `.zip` 扩展包闭环**：
  - 角色馆自动下拉读取本机 LoRA，角色/服设/姿势馆均支持**拖图自动反推建卡 + 存预览图**；
  - 四大资产馆（角色 / 服设 / 姿势 / 画风）全部支持自定义项新增、编辑与删除；
  - 在「扩展与 DLC」弹窗可**一键导出自定义资产为 `.zip`** 或**拖入第三方/社区 `.zip` 热插拔安装**。
- **官方 REST Schema (`/api/schema`) ＋ 零依赖 MCP Server (`studio_mcp.py`)**：内置纯标准库 MCP 服务端与 `AI_DIY_GUIDE.md`，支持 Claude Desktop / Cursor / Antigravity / Codex / Cherry Studio 直接自然语言增改资产、试跑出图、绑定预览图与打包导出。
- **Scratch 积木式提示词调配台 (`composer.html`)**：拖拽拼接分类积木、单块权重滑块、A/B 屏蔽测试与 CLIP 75-token 权重估算。
- **中 / 英 / 日三语 UI 一键切换**：顶栏左上角 `中 / EN / 日` 一键切换界面语言（首次打开自动按浏览器语言匹配，支持跨页持久记忆）。
- **一键释放显存 (`Alt+U`) ＋ 隐私遮罩老板键 (`Alt+B`)**：随时一键卸载 ComfyUI / Ollama 驻留模型并回报释放前后显存。

---

## 目录说明

| 文件 / 目录 | 说明 |
| --- | --- |
| `Qwen_Prompt_Helper.py` + `studio_packs.py` | 8199 后端主程序与 `packs/` 扩展包热插拔加载器（含 `--doctor` 与 `/api/schema`） |
| `studio_mcp.py` + `AI_DIY_GUIDE.md` | 零依赖官方 MCP Server 与 AI 助手 DIY 协同指南 |
| `studio_web/` | Studio v2 多页面前端（总览 / 工作台 / 积木台 / 画廊 / 四大资产馆） |
| `packs/` | 热插拔扩展包目录（开源仓仅含协议文档 `README.md` 与 `_example_pack/` 模板） |
| `studio_config.example.json` + `models.example.json` | 路径、端口与模型自动映射配置模板 |
| `characters.example.json` | 默认通用模式 + 2 个干净示例角色模板 |
| `community_registry.json` + `.github/` | 社区扩展市场索引、一键投稿 Issue 表单与自动校验 CI |
| `announcements.json` | 软件内公告清单（支持多语、自动过期与离线优雅回退） |
| `ROADMAP.md` | 社区共创规划（含 Plan A/B 已落地与 Plan C 后续记录） |
| `AI_SETUP_GUIDE.md` | 给 AI 编程助手的自动化对接指南 |

---

## 致谢与共创 · License

- **发起与架构**：[lingning0806](https://github.com/lingning0806)
- **AI 协同开发**：**Google Antigravity (Gemini)**
- **开源协议**：本项目采用 [MIT License](LICENSE) 开源。
