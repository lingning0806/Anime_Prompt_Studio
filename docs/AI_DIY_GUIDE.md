# AI DIY & MCP Guide — Anime Prompt Studio (8199)

> 本指南面向想用 **Antigravity / Claude Code / Cursor / Codex / Claude Desktop / Cherry Studio** 自由定制工作台的创作者与 AI 助手。
> 所有定制均通过**官方 REST API (`127.0.0.1:8199`)**、**零依赖 MCP Server (`studio_mcp.py`)** 或 **标准扩展包 (`packs/<pack_id>/`)** 完成，**无需修改核心 Python 源码**。

---

## 一、零依赖接入 MCP Server（推荐：聊天框直接操控工作台）

`studio_mcp.py` 仅使用 Python 标准库（无需额外 `pip install`），通过 stdio MCP 协议桥接到本地 `http://127.0.0.1:8199`。

### 1. 先启动 Anime Prompt Studio (8199)
确保本地 `http://127.0.0.1:8199/api/health` 正常响应。

### 2. 在你的 AI 客户端里添加 MCP 配置
将 `<STUDIO_DIR>` 替换为你的工作台解压目录，`<PYTHON_EXE>` 替换为你的 Python 路径（例如 `python` 或 ComfyUI 的 `venv/Scripts/python.exe`）：

```json
{
  "mcpServers": {
    "anime-prompt-studio": {
      "command": "<PYTHON_EXE>",
      "args": ["<STUDIO_DIR>/studio_mcp.py"],
      "env": {
        "STUDIO_API_URL": "http://127.0.0.1:8199"
      }
    }
  }
}
```

### 3. 连上后你可以直接这样指挥 AI
- **批量建角色 + 自动出预览图**：
  > “查一下我本机的 LoRA 列表，帮我新建 3 个原创角色，每个角色各用工作台出 1 张 1K 竖屏立绘并自动绑定成角色预览图。”
- **调画风配方 + 对比试跑**：
  > “帮我新增一个『水彩日系插画』画风配方，用当前选中的角色和服装跑一张 1K 测试图，如果效果好就帮我绑定为该画风样图。”
- **批量整理服设 / 姿势 / 场景**：
  > “把我这个文件夹里的 5 张参考图逐个提取服装词，新建到服设馆并绑定预览图。”
- **一键打包分享 / 换机迁移**：
  > “把我自定义的这些角色、服装和画风导出成一个标准便携扩展包 `.zip`。”

---

## 二、官方 REST API 速查（给脚本或无 MCP 的 AI 编程助手）

访问 `GET http://127.0.0.1:8199/api/schema` 可实时获取全部接口与字段说明。核心 DIY 端点如下：

| 用途 | 方法与路径 | 说明 |
| --- | --- | --- |
| 自描述接口清单 | `GET /api/schema` | 返回完整端点、请求体模板与 `manifest.json` 规范 |
| 本机 LoRA 列表 | `GET /api/loras` | 自动扫描 `ComfyUI/models/loras/` |
| 角色 CRUD + 提外貌 | `GET /api/char_presets`<br>`POST /api/char_presets/extract_appearance`<br>`POST /api/char_presets/add \| update \| delete` | 支持传 `preview_b64` 自动保存预览图 |
| 服设 CRUD + 提服装 | `GET /api/wardrobe`<br>`POST /api/wardrobe/extract_tags`<br>`POST /api/wardrobe/add \| update \| delete` | 自动清洗姿势与背景杂词 |
| 姿势 CRUD + 提骨架 | `GET /api/poses`<br>`POST /api/poses/add \| update \| delete` | 传 `preview_b64` 且 `extract_skeleton: true` 时自动提 DWPose 骨架 |
| 场景 CRUD | `GET /api/scenes`<br>`POST /api/scenes/add \| update \| delete` | 支持自定义场景与光影词 |
| 画风 CRUD | `GET /api/styles`<br>`POST /api/styles/add \| update \| delete` | 自定义画师/画风配方与样图 |
| 0 秒拼词 / 出图 / 绑图 | `POST /api/sync_prompt`<br>`POST /api/comfy/generate`<br>`POST /api/preview/bind` | AI 可自动完成「建卡 → 出图 → 绑定预览图」闭环 |
| 扩展包导入 / 导出 / 开关 | `POST /api/packs/import`<br>`POST /api/packs/export`<br>`POST /api/packs/toggle` | 标准 `.zip` 热插拔安装与打包导出 |

---

## 三、标准扩展包 (`packs/<pack_id>/`) 制作规范

除了网页端「扩展与 DLC → 导出我的 DIY 自定义资产为 `.zip`」自动打包外，你或 AI 也可以直接构造标准目录并压缩为 `.zip`（拖入网页即可热安装）：

```text
my_pack/
├── manifest.json          # 必填：包元数据与词库映射
├── char_presets_ext.json  # 可选：扩展角色预设
├── wardrobe_ext.json      # 可选：扩展服设与配饰
├── poses_ext.json         # 可选：扩展姿势与镜头
├── scenes_ext.json        # 可选：扩展场景
├── styles_ext.json        # 可选：扩展画风配方
├── assets/                # 可选：预览图，引用路径为 /api/packs/asset/<pack_id>/<文件名>
└── pose_skeletons/        # 可选：DWPose 骨架 PNG
```

最小 `manifest.json` 示例：

```json
{
  "id": "my_anime_pack",
  "name": "我的二次元自定义包",
  "version": "1.0.0",
  "author": "YourName",
  "description": "包含自制角色预设、礼服与画风配方",
  "official_dlc": false,
  "enabled": true,
  "priority": 120,
  "libraries": {
    "char_presets": "char_presets_ext.json",
    "wardrobe": "wardrobe_ext.json",
    "styles": "styles_ext.json"
  }
}
```
