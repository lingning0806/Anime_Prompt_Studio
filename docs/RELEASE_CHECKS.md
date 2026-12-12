# 发行前检查

在干净的上游检出中仅应用审核过的代码改动。不要在装有个人数据的应用目录运行全量 Git 暂存。忽略规则无法阻止 Git 提交已跟踪文件的后续变化。检查 `git diff --cached --name-status` 和 `git diff --cached --check`，特别留意角色库、图片、权重、路径与凭据。

## 公开内容

打包脚本按明确的运行文件清单取材，不递归收集整个工程。`scripts/public_files.sha256` 锁定公开素材、五个预设库、标签表和配置示例，以公开提交 `c09a098` 为初始基线。JSON 和 CSV 先将 CRLF 统一成 LF 再校验，其余文件按原始字节校验。

- 干净检出直接使用仓库中的公开文件。兼容位于根目录或子目录的配置示例、公告和社区注册表。
- 本地数据已改动时，可将干净版本按相对路径保存在忽略目录 `.release-base/`。例如 `.release-base/data/角色预设库.json`。画风预览也支持 `assets/public_style_previews/`。所有替代来源仍需满足同一个哈希。不得将本地库直接导出作为基线。
- 正式增补资源时，在独立检出中核对来源、授权、图片元数据和内容，审核后再更新清单。不要用工作台运行目录自动重算清单。未列入的文件不会被发布；已改动的受保护文件会使构建失败。
- Windows 完整包带 .bat 入口。macOS/Linux 完整包带 shell 与 .command 入口、Mac 管理模块和使用说明。通用增量包保留运行代码和可合并的公开预设，不覆盖平台启动器、用户配置和大型媒体。首次安装双环境管理器需使用完整包。

## 本地验证

在安装 Pillow 的 Python 环境和 Node.js 下运行以下检查。打包按默认设置写入 `share_releases/v版本号/`。CI 可指定单独的空目录。测试用目录不要与先前发布包共用。

```bash
python3 -B scripts/test_generation_preflight.py
python3 -B scripts/test_mac_runtime.py
python3 -B scripts/test_release_packages.py
node scripts/test_p1_ui.cjs
python3 -B scripts/validate_community_registry.py
python3 -B scripts/build_release_packages.py
```

确认三个 ZIP 的 CRC、latest.json 中的 SHA-256、平台文件、执行权限以及换行符。再检查没有历史 ZIP、个人资产或扩展包。发布工作流由版本标签或手动操作触发。代码审查时不要触发发布。
