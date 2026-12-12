# 本地生成预检

角色预设馆分别保存 SDXL 的 `lora_name` 和 Anima 的 `anima_lora_name`。请从列表选择含目录与扩展名的路径，留空即可解除绑定。内置角色请检查 `config/characters.json` 或对应扩展包的角色定义，修改后重启。旧卡只在构图时解析，不自动回写。

工作台和 MCP 共用 `/api/comfy/generate`。MCP 单图工具保留 `mode` 与 `quality`，可传 `checkpoint_name`、`style_id`、`person_mode` 和 `second_char_mode`。单人忽略副角。仅通用模式根据触发词推断角色。SDXL 使用风格的角色权重，Anima 仍使用独立的单人和双人权重。

每个 ComfyUI 地址使用 30 秒能力缓存。原名优先，然后匹配统一分隔符、NFC 和大小写后的完整路径，最后匹配含扩展名的唯一文件名。旧目录变化会在返回的 `warnings` 和工作台任务信息中提示。自定义角色重名或缺失时，点击提示中的「修改此角色的 LoRA 绑定」，在对应的 SDXL 或 Anima 输入框选择正确路径后保存。返回工作台时保留主副角身份，确认后重新提交。安装模型或节点后刷新或重启 ComfyUI，等待缓存过期再试。无法读取清单时保留角色原名，由服务端验证。预检检查当前主图的节点、已知加载器的可选模型及下述本地 Anima 层数。显存占用、独立姿势预处理和实际采样结果仍需通过运行验证。

## 触发词与图片读回

在角色预设编辑器或 MCP 的角色字段中设置 `trigger_token`。只对明确绑定 Anima LoRA 的预设补入触发词。手写场景可以省略触发词，已有普通词或带权词会保留。两位角色分区时，各自的触发词跟随各自的区域。

导入原始 PNG 时，工作台沿采样器连接的模型链查找实际使用的 LoRA 路径，并按相对路径匹配角色。不同版本可以共用触发词。图片缺少工作流信息时，仅凭共用词无法确定版本，请手动选卡。

## Anima 角色模型的兼容性

- 选择底模时，星映优先识别 ComfyUI 报告的完整 checkpoint。SDXL 文件即使放在名为 `Animagine` 的目录，仍然走 SDXL 分支。
- 同名系列可能具有不同层数。实测 [CircleStone 的标准预览模型](https://huggingface.co/circlestone-labs/Anima/tree/main/split_files) 有 28 层，[Anima 2.9B preview v1](https://huggingface.co/Gazingstars123/Anima-2.9B) 有 40 层。若角色 LoRA 需要后 12 层，请选择匹配的 40 层底模。仅见到出图成功不能证明所有权重已加载。
- 对本地服务报告且位于配置的模型根目录中的 safetensors，星映按需读取所选文件的 JSON 头（不超过 4 MiB），按文件标识、大小和修改时间缓存。确认 LoRA 引用的层不存在时拦截。远程服务、无法定位的额外模型路径、云端占位文件和未知键名不会按缺层处理。
- [原版 ComfyUI 0.28.0 的架构检测](https://github.com/Comfy-Org/ComfyUI/blob/v0.28.0/comfy/model_detection.py) 对这一规格使用 28 层。[0.33.1 的检测代码](https://github.com/Comfy-Org/ComfyUI/blob/v0.33.1/comfy/model_detection.py) 会按权重统计层数。已打兼容补丁的环境应以实际日志为准。若看到 `lora key not loaded`，请检查对应层号及编码器。
- 标准 `LoraLoader` 会把文本编码器输出接入正负提示和所有双人分区。若服务只提供 `LoraLoaderModelOnly`，星映会提示文本编码器部分无法加载。MCP 的 `studio_add_character`、`studio_update_asset`、`studio_list_assets` 均支持两套绑定。更新时省略字段保留原值，传空字符串清空。

在项目目录运行 `python3 scripts/test_generation_preflight.py`。测试在临时目录调用网页处理器与 MCP 工具函数，模拟 ComfyUI 网络边界。

设计参考 [Neko Workbench e70407a](https://github.com/Tears357/neko-workbench/tree/e70407a5ad77adb77f28ef04099ddc315d646c84) 的模型路径规范化与依赖检查思路。使用 Python 独立实现，直接检查 ComfyUI API 图。

## 双人可调分界

工作台双人模式开启「分区防串衣」后，可选左右或上下，拖动滑块调整左侧或上侧占比（10% 到 90%）。「均分」恢复 50%。切换主副站位只交换区域归属。前后景深预设默认仍沿左右分区。比例指柔边过渡中心，实际人物轮廓由模型生成。原有的重叠姿势保护仍可跳过分区。

完整方案保存方向、占比与启用状态。旧方案默认开启左右均分。网页后端与 MCP 单图工具共用 `regional_axis`（`lr` 或 `tb`）、`regional_pct`、`regional_split` 和 `second_char_side`。

## 画廊独立放大

打开本机画廊的单帧 PNG，点击「放大 2×」。模型取自现有放大模型配置。仅在本机 ComfyUI 报告相应节点及模型、文件名可识别 2x 或 4x 时显示按钮。2x 直接保存，4x 经 Lanczos 缩至一半。倍率由文件名推断，不能校验权重内容。放大不经过扩散采样，不需要旧图有提示词。

任务用 ComfyUI 的 `[output]` 引用读取原图，要求本机输出目录一致。请在任务完成前保留原图位置。完成后可直接查看新图，关闭详情后刷新画廊。结果使用独立的 `Studio_2x_` 前缀，PNG 元数据中的 `studio_upscale_source` 记录原图相对路径。关闭 ComfyUI 元数据写入会丢失来源。任务状态仅保存在当前页面，等待超时或连接中断时先检查队列再重试，避免重复生成。

在安装 Pillow 的 Python 环境运行 `python3 scripts/test_generation_preflight.py`，再运行 `node scripts/test_p1_ui.cjs`。前者模拟 ComfyUI 提交，后者以模拟控件执行页面处理函数。
