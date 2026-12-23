# 星映 · Konstellation Atelier (Anime Prompt Studio)

<p align="center">
  <img src="https://img.shields.io/badge/version-v3.0.0-5b8def?style=flat-square" alt="v3.0.0" />
  <img src="https://img.shields.io/badge/ComfyUI-SDXL%20%7C%20NoobAI%20%7C%20Illustrious%20%7C%20Anima-e5c687?style=flat-square" alt="ComfyUI Models" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20MPS%20%7C%20Linux-2ea44f?style=flat-square" alt="Platform" />
  <img src="https://img.shields.io/badge/UI-中文%20%7C%20EN%20%7C%20日本語-8957e5?style=flat-square" alt="Trilingual UI" />
  <img src="https://img.shields.io/badge/MCP-15%20Built--in%20Tools-f0883e?style=flat-square" alt="MCP Server" />
  <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="MIT License" />
</p>

<p align="center">
  <strong>简体中文</strong> · <a href="README_EN.md">English</a> · <a href="README_JA.md">日本語</a>
</p>

<p align="center">
  <a href="https://www.bilibili.com/video/BV1Wpywz3EfD/">🎬 B 站实机演示视频 (BV1Wpywz3EfD)</a> · <a href="https://github.com/lingning0806/Anime_Prompt_Studio/releases/tag/v3.0.0">📦 下载 v3.0.0 完整开箱包</a>
</p>

一套面向 **ComfyUI（SDXL / Illustrious / NoobAI-XL V-Pred / Anima DiT）** 的全本地、**0 显存常驻**二次元创作暗房工作台（支持独立桌面窗口模式）。开箱自动识别本机 ComfyUI 底模与 LoRA，**不装大模型也能 0 秒直拼出图**，把繁琐的 Danbooru 词条拼装、角色一致性、双人防串衣与资产管理变成可视化创作流。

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

**v3.0.0 · 创作库**　从工作台或画廊保存成图配方，按封面检索并复现。双人自由框和局部精修可分别调整两位角色。打开左侧「创作库」可以体检工作流、连续生成分镜、导出漫画 PNG。[查看使用说明](docs/creator_guide.md)

## 为什么用星映 · 核心能力全景

### 1. Studio v2 暗房出图工作台 · 0 秒直拼 & 换装套用
- **顶栏多级联装配 + 0 秒直拼**：点选角色、服装、姿势、场景、画风即刻生成完整 Danbooru 正负词，按 `Ctrl/Cmd+Enter` 直连 ComfyUI 出图，中央大图支持实时潜空间预览、1:1 缩放、按住 `Space` 对照参考图、底部胶片带 `←/→` 回看。
- **⭐ 整套方案保存与「换装套用」**：可把满意的完整配方保存为方案；复用时既支持**一键全套套用**，也支持「**换装套用**」（锁定当前角色锚点不变，仅把服设/姿势/场景/画风套给另一个 OC）。
- **创作细节打磨**：内置提示词版本栈（`v1/v2/...` 随时撤销回退）、负面词一键纠错药丸（防崩手 / 去兽耳 / 去眼镜等）、`Ctrl+K` 全局快搜、`Alt+U` 一键释放显存、`Alt+B` 隐私遮罩老板键。

### 2. 双人 4 向站位 ＋ 三层分区防串衣（0 额外显存）
- 原生支持 **单人 / 双人（双女 · 男女 · 双男 `2boys` 按角色性别自动适配或手动指定）/ 多人** 模式。
- 提供 `主左/副右`、`副左/主右`、`主前/副后`、`副前/主后` 4 种站位，ComfyUI 端自动采用软羽化 `ConditioningSetMask` 三层分区遮罩，显著减少双人发色、瞳色与服饰互串，且**不增加额外显存占用**。

### 3. Scratch 积木式提示词调配台 (`composer.html`)
- 把枯燥的英文 Tag 串可视化为彩色分类积木，支持拖拽排序、单块权重滑块、A/B 屏蔽对照、一键拆解/同步主工作台提示词，以及将常用组合打包为自制小预设。
- 右侧实时计算 **CLIP 75-token 黄金权重区间**，直观把控核心主体是否落在高权重区。

### 4. 四大可视化资产馆 ＋ 拖图自动建卡 ＋ PNG 元数据画廊
- **角色 / 服设 / 姿势 / 画风四大资产馆**：全量支持新增、编辑、删除与预览图绑定；角色馆自动下拉读取本机 LoRA；服设馆支持外搭、袜饰、纹身、战损与幻想特征叠加。
- **以图养库闭环**：支持 **`🔄 扫描历史图`** 把出图直接提炼成可复用的服设卡；姿势馆内置 **153+ 3D 姿势参考图鉴**，支持 **`📐 切换看骨架图`** 与上传参考图自动提取 DWPose 骨架并入库。
- **历史出图画廊 (`gallery.html`)**：自动扫描 `ComfyUI/output` 按目录筛选，点击任意成图即可读取 PNG 原生工作流正负提示词、Seed 与分辨率，一键发回工作台继续精修。

### 5. 🩺 零基础环境体检 & 国内镜像一键下载
- 首页/侧栏一键打开 **环境体检与下载中心**，自动诊断 ComfyUI、底模、2K 放大/修脸权重、Camie 反推、ControlNet Union 与自定义节点缺失项。
- 内置 `NoobAI-XL V-Pred 1.0`、`Animagine XL 4.0` 等免登录开源模型，支持 **`hf-mirror` 国内镜像 + HTTP Range 断点续传** 与一键安装 ComfyUI 自定义节点。

### 6. ✨ 双模 AI 助手（云端 0 显存 / 离线 Ollama）＋ 零依赖 MCP Server
- **右侧 AI 助手（完全可选）**：支持 0 显存占用的 **OpenAI 兼容云端 API**（Gemini / DeepSeek / 硅基流动 / OpenRouter / OpenAI / LM Studio）与本地离线 Ollama 一键切换；支持中文自然语言改词、多轮精修与沉淀手册、**VLM 看图视觉诊断**、Camie+VLM 双引擎去噪反推及本地显存自动接力。
- **官方 REST Schema (`/api/schema`) ＋ 纯标准库 MCP Server (`studio_mcp.py`)**：内置 **15 个 MCP 工具**，让 Claude Desktop / Cursor / Antigravity / Codex / Cherry Studio 直接用自然语言为你建角色、配服设、试跑出图、绑预览图并打包 `.zip`。

### 7. 🌐 跨平台原生支持 · 三语 UI · 社区扩展生态
- **Windows / macOS (Apple Silicon M1–M4 MPS) / Linux** 全平台可用（macOS 下 Anima DiT 自动回退精度避免 FP8 报错，快捷键自动适配物理键位）。
- 顶栏左上角 **`中 / EN / 日`** 三语实时切换（首次打开自动匹配浏览器语言）。
- **便携 `.zip` 扩展包闭环**：支持一键导出/拖入热插拔安装、应用内 **🌐 社区扩展市场**（SHA-256 校验 + 防 SSRF）、**零 Git 门槛一键脱敏投稿**，以及应用内公告与**不覆盖本地配置的在线增量补丁更新**。

### 8. 🎨 官方可选 DLC：`dlc_pro_retouch` v1.0.0（纯 SFW · 0 显存后期与语义排版）
前往 [GitHub Release (`dlc-pro-retouch-v1.0.0`)](https://github.com/lingning0806/Anime_Prompt_Studio/releases/tag/dlc-pro-retouch-v1.0.0) 下载 **`DLC_Pro_Retouch_v1.0.0.zip`**，在星映「扩展与 DLC」热插拔导入即可解锁侧栏 **「调色与精排」**（纯 CPU 运行、0 VRAM 占用；未安装 `ultralytics`/权重时平滑降级零报错）：
- **场景化护腮红 LUT & 人脸语义防撞色**：内置 `warm_indoor_blush` / `warm_indoor_soft` / `neon_rosy_keep` 等 5 套曲线；开启 `--face-aware` 自动用人脸/眼瞳软掩码隔离同色衣物误推红。
- **一键导出标准 33³ `.cube` 3D LUT**：纯 `float32` 管线输出 DaVinci Resolve / Premiere / FFmpeg `lut3d` 通用文件（往返实测 `MAE = 0.0992 / 255`、`PSNR = 58.03 dB`）。
- **商业单页语义排版器**：全出血主镜 + 悬浮白边黑框副镜 + 底边窄眼条，支持可选 CPU YOLO **`auto_crop: "eyes" | "face"`** 自动裁切与 **`avoid_faces: true`** 气泡自动避脸（实测 `65,000 px² → 0 px²`）。

<details>
<summary>🖼️ 展开查看 `dlc_pro_retouch` 实测效果对比（自动避脸诊断 / 护腮红防撞色 / .cube 精度验证）</summary>

| 语义锚点检测与气泡自动避脸（红框→蓝框） | `--face-aware` 同色桃粉衣块撞色隔离 | 33³ `.cube` 往返精度（5× 差异全黑） |
| :---: | :---: | :---: |
| ![语义避脸诊断](docs/dlc_retouch_semantic_debug.png) | ![人脸语义护腮红对比](docs/dlc_retouch_face_aware.png) | ![cube 往返精度验证](docs/dlc_retouch_cube_verify.png) |

</details>

---

## 3 步极简上手（约 1 分钟跑通）

> **最低运行条件**：已有可运行的本地 ComfyUI + 任意 1 个 SDXL / Illustrious / NoobAI / Anima 底模。**Ollama、云端 API、ControlNet、Camie v2、FaceDetailer 均为可选增强，不装也不报错。**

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
   - **Windows 桌面独立窗**：双击 `一键启动_桌面独立窗口.bat`
   - **Windows 浏览器版**：双击 `一键启动_浏览器版.bat`
   - **macOS（Apple Silicon M1–M4 MPS）**：双击 `一键启动_Mac.command`（或终端执行 `bash start_studio.sh`）
   - **Linux**：`bash start_studio.sh`

*(或者直接把仓库目录交给 Claude Code / Cursor / Antigravity / Codex，让它阅读 `docs/AI_SETUP_GUIDE.md` 一键帮你对接环境。)*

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

| 组件 | 是否必需 | 作用 | 未安装时的优雅降级 |
| --- | --- | --- | --- |
| **ComfyUI + 任意 SDXL / NoobAI / IL / Anima 底模** | **必需** | 核心渲染与出图引擎 | 仍可正常打开工作台拼词与管理资产 |
| **Camie-Tagger v2 (ONNX CPU)** | 可选（推荐） | 0 显存反推参考图，拖图自动建角色/服设/姿势卡 | 隐藏自动反推，手动填词/选预设完全正常 |
| **ControlNet Union SDXL + `comfyui_controlnet_aux` (DWPose)** | 可选 | 勾选「锁构图」时启用 OpenPose / Depth 骨架控制与提取 | 自动跳过 ControlNet，纯提示词正常出图 |
| **ComfyUI-Impact-Pack (`FaceDetailer`)** | 可选 | 2K 精修模式下的自动脸部二次细化 | 自动降级为纯高清放大，绝不报错 |
| **云端 OpenAI 兼容 API 或本地 Ollama** | **完全可选** | 右侧「✨ AI 助手」（中文改图、多轮精修、VLM 视觉诊断） | 不影响左侧「0秒直拼」与全部出图功能 |

---

## 更多详情（按需展开）

<details>
<summary>⌨️ 快捷键速查表（Windows / macOS）</summary>

| 快捷键 | 功能 |
| --- | --- |
| `Ctrl + Enter` / `Cmd + Enter` | 立即触发 ComfyUI 生成出图 |
| 按住 `Space`（工作台画布） | 按住实时对比当前成图与参考图 |
| `←` / `→`（工作台画布） | 切换底部最近出图胶片带 |
| `Ctrl + K` / `Cmd + K` | 打开全局 Spotlight 快搜（页面 / 角色 / 服设 / 姿势 / 画风） |
| `Ctrl + \` / `Cmd + \` | 展开 / 收起左侧导航侧栏 |
| `Alt + ←` / `Alt + →` | 页面历史后退 / 前进 |
| `Alt + U` / `Option + U` | 一键释放 ComfyUI & Ollama 显存并回报前后占用 |
| `Alt + B` / `Option + B` | 一键开启/关闭毛玻璃隐私遮罩（老板键防社死） |

</details>

<details>
<summary>🔌 接入内置 MCP Server (`studio_mcp.py` · 15 个零依赖工具)</summary>

在 Claude Desktop / Cursor / Antigravity / Codex / Cherry Studio 的 MCP 配置中加入（无需安装额外 SDK，纯 Python 标准库）：

```json
{
  "mcpServers": {
    "anime-prompt-studio": {
      "command": "python",
      "args": ["<STUDIO_DIR>/studio_mcp.py"],
      "env": { "STUDIO_API_URL": "http://127.0.0.1:8199" }
    }
  }
}
```

内置 15 个工具（详见 [docs/AI_DIY_GUIDE.md](docs/AI_DIY_GUIDE.md)）：
- **环境与查询**：`studio_health` · `studio_get_schema` · `studio_list_loras` · `studio_list_assets`
- **资产增改删**：`studio_add_character` · `studio_add_wardrobe` · `studio_add_pose` · `studio_add_scene` · `studio_add_style` · `studio_update_asset` · `studio_delete_asset`
- **出图与打包**：`studio_assemble_prompt` · `studio_generate_image` · `studio_bind_preview` · `studio_export_pack`

</details>

<details>
<summary>🧩 社区扩展市场、零 Git 一键投稿与在线增量更新</summary>

- **社区扩展市场（Plan B）**：应用内打开「扩展与 DLC → 🌐 社区扩展市场」，基于 `community_registry.json` 支持分类筛选、SHA-256 校验与防 SSRF 安全下载，一键热插拔安装第三方画风/服设/姿势/角色包。
- **零 Git 一键投稿（Plan A）**：在「扩展与 DLC」导出面板点击「**✨ 脱敏打包并投稿社区**」，自动剥离本机绝对路径、完成合规检查、打包便携 `.zip` 并跳转预填好的 GitHub Issue 投稿模板（配合 Actions 自动校验）。
- **软件内公告与增量更新**：侧栏底部自动拉取 `announcements.json` 公告与 Release 更新提示，支持不覆盖本地 `studio_config.json` / `characters.json` / 私有 `packs/` 的一键增量补丁升级（自动保留 macOS/Linux 脚本可执行权限）。

</details>

---

## 目录说明

| 文件 / 目录 | 说明 |
| --- | --- |
| `Qwen_Prompt_Helper.py` + `studio_packs.py` | 8199 后端主程序与 `packs/` 扩展包热插拔加载器（含 `--doctor` 与 `/api/schema`） |
| `studio_mcp.py` | 零依赖官方 MCP Server（15 个内置工具） |
| `studio_web/` | Studio v2 多页面前端（总览 / 工作台 / 积木台 / 画廊 / 四大资产馆） |
| `assets/` | 角色 / 服设 / 姿势 / 骨架 / 3D 图鉴 / 画风预览资产目录 |
| `data/` | 核心预设库 JSON（角色 / 服设 / 姿势 / 场景 / 画风）与 Danbooru 词表 `selected_tags.csv` |
| `docs/` | 界面演示素材、[AI 协同 DIY 指南](docs/AI_DIY_GUIDE.md)、[AI 自动化安装指南](docs/AI_SETUP_GUIDE.md)、[提示词手册](docs/NoobAI_Danbooru_提示词手册.md) 与 [Roadmap](docs/ROADMAP.md) |
| `packs/` | 热插拔扩展包目录（开源仓仅含协议文档 `README.md` 与 `_example_pack/` 模板） |
| `scripts/` + `.github/` | 分平台自动发版打包脚本、社区扩展校验 CI 与投稿 Issue 模板 |
| `*.example.json` + `announcements.json` + `community_registry.json` | 配置/模型/示例角色模板、应用内公告清单与社区扩展市场索引 |

---

## 致谢与共创 · License

- **发起与架构**：[lingning0806](https://github.com/lingning0806)
- **AI 协同开发**：**Google Antigravity (Gemini)**、**[OpenAI (GPT/Codex)](https://github.com/apps/chatgpt-codex-connector)**
- **开源协议**：本项目采用 [MIT License](LICENSE) 开源。
