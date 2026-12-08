# Konstellation Atelier · Roadmap & Community Contribution Plan

> 本文件记录公开版的社区共创能力与后续迭代规划。

## ✅ 已完成（v2.1.1）

- **软件内公告与 Markdown 更新日志**：
  - 新增 `announcements.json` 清单与 `/api/announcements` 接口（支持镜像加速、5 分钟缓存、本地离线回退及按 `expires_at` / 版本区间自动过滤）。
  - 侧栏版本号支持点击查看当前版本 What's New、官方公告并手动触发更新检查；内置零依赖防 XSS Markdown 渲染器，自动按当前界面语言切片双语 Release Notes。
  - 在线一键增量更新保留 macOS / Linux 脚本可执行权限，同步补全零基础环境体检中心、云端 OpenAI 兼容 API、双男模式与 Apple Silicon Mac 完整适配。

## ✅ 已完成（v2.1.0）

- **Plan A · 零 Git 门槛一键投稿（One-Click Community Submission）**
  - 应用内「扩展与 DLC」导出面板支持 **「✨ 脱敏打包并投稿社区」**：自动剥离本机绝对路径、完成脱敏与社区合规校验、打包便携 `.zip`、复制 Markdown 摘要，并一键跳转预填好的 GitHub Issue 投稿表单（`.github/ISSUE_TEMPLATE/submit-asset-pack.yml`）。
  - 仓库内置功能建议模板（`.github/ISSUE_TEMPLATE/feature-request.yml`）与自动化校验 Workflow（`.github/workflows/validate-community-pack.yml` + `scripts/validate_community_registry.py`）。
- **Plan B · 社区扩展市场（Community Registry & 1-Click Online Install）**
  - 仓库根目录维护轻量索引 `community_registry.json`（收录经校验的社区画风 / 服设 / 姿势 / 角色 / 场景扩展包）。
  - 应用内「扩展与 DLC → 🌐 社区扩展市场」支持分类筛选、关键词搜索、SHA-256 校验、严格 HTTPS 防 SSRF 远程下载与一键热插拔安装（离线或未配置 `update_repo` 时自动优雅回退至本地缓存）。

---

## 🧭 后续规划（Planned / Backlog）

- **Plan C · 无 GitHub 账号用户的极简投稿中转（后续考虑）**
  - **目标**：方便无 GitHub 账号或访问 GitHub 较慢的国内创作者提交自定义画风 / 姿势 / 服设配方与功能建议。
  - **设计原则（强约束）**：
    1. **严格显式触发（Strict Opt-in）**：绝不后台静默采集或上报任何用户数据，仅在用户主动点击「提交到审核箱」并二次确认后发送。
    2. **仅传输纯文本配方**：只包含用户选中的自定义标签 JSON 与可选署名昵称，自动剥离本地路径、LoRA 文件路径与一切私图。
    3. **零自建服务器方案**：优先采用 **Cloudflare Worker（免费额度）** 或 **飞书多维表格收集表** 作为中转，经自动脱敏校验后汇总至作者待审池 / 自动转为 GitHub Issue 草稿。
- **社区演示与生态**
  - 补充 60 秒功能演示 GIF（`docs/demo_60s.gif`）与多语言界面截图。
  - 扩展首批官方/社区精选画风包与摄影构图姿势包进入 `community_registry.json`。
