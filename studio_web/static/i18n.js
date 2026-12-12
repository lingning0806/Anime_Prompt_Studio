/* Konstellation Atelier (Anime Prompt Studio) — Lightweight Trilingual UI i18n (ZH / EN / JA) */
(function (global) {
  const LANG_KEY = "studio_lang";
  const SUPPORTED = ["zh", "en", "ja"];

  const EXACT = {
    // Creator library
    "创作库": ["Library", "創作ライブラリ"],
    "成图配方": ["Recipes", "画像レシピ"],
    "工作流体检": ["Workflow check", "ワークフロー診断"],
    "连续分镜": ["Storyboard", "絵コンテ"],
    "画廊": ["Gallery", "ギャラリー"],
    "回工作台 ↗": ["Workbench ↗", "作業台へ ↗"],
    "存配方": ["Save recipe", "レシピを保存"],
    "查看配方 ↗": ["View recipe ↗", "レシピを開く ↗"],
    "导入模板": ["Import template", "テンプレートを読込"],
    "搜索名称、角色或模型": ["Search titles, characters or models", "名前、キャラクター、モデルを検索"],
    "所有分组": ["All groups", "全グループ"],
    "☆ 收藏": ["☆ Favorites", "☆ お気に入り"],
    "添加或新建分组": ["Choose or create a group", "グループを選択・追加"],
    "按原配方复现": ["Recreate", "再現"],
    "另生成": ["New take", "別案を生成"],
    "用此配方建立连续分镜 →": ["Create storyboard →", "絵コンテを作成 →"],
    "调整参数或绑定模板": ["Edit settings for a new take", "別案の設定"],
    "实际模型与权重": ["Models and weights", "モデルと強度"],
    "导出脱敏模板": ["Export anonymous template", "匿名テンプレートを出力"],
    "刷新本机清单": ["Refresh local inventory", "ローカル一覧を更新"],
    "模型与加载器": ["Models and loaders", "モデルとローダー"],
    "节点类型": ["Node types", "ノードの種類"],
    "需要人工核对": ["Check manually", "要確認"],
    "双人构图与精修": ["Duo layout and retouch", "二人の構図と修正"],
    "自由框选": ["Free placement", "自由配置"],
    "主角权重": ["Lead strength", "主役の強度"],
    "副角权重": ["Partner strength", "相手役の強度"],
    "分角色精修 · 实验": ["Role retouch · Experimental", "人物別修正 · 試験版"],
    "关闭 · 仅构图": ["Off · Layout only", "オフ・構図のみ"],
    "仅主角": ["Lead only", "主役のみ"],
    "仅副角": ["Partner only", "相手役のみ"],
    "先主角再副角": ["Lead then partner", "主役から順に"],
    "修复已有画面": ["Retouch an existing image", "既存画像を修正"],
    "主角参考图": ["Lead reference", "主役の参考画像"],
    "副角参考图": ["Partner reference", "相手役の参考画像"],
    "从头生成": ["Start from scratch", "新規生成"],
    "不用参考图": ["No reference", "参考画像なし"],
    "恢复原分界": ["Reset split", "分割をリセット"],
    "应用设置": ["Apply", "適用"],
    "从配方新建 ↗": ["From recipe ↗", "レシピから作成 ↗"],
    "逐格递增种子": ["Increment per panel", "コマごとに加算"],
    "使用同一种子": ["Fixed seed", "同じシード"],
    "单列条漫": ["One column", "縦一列"],
    "双列漫画": ["Two columns", "二列"],
    "三列分镜": ["Three columns", "三列"],
    "＋ 分格": ["＋ Panel", "＋ コマ"],
    "保存修改": ["Save changes", "変更を保存"],
    "续画未完成格": ["Render unfinished panels", "未完成のコマを生成"],
    "导出漫画 PNG": ["Export PNG", "漫画 PNG を出力"],
    "导出分镜 JSON": ["Export storyboard JSON", "絵コンテ JSON を出力"],
    "移除项目": ["Delete project", "プロジェクトを削除"],
    "本格后暂停": ["Pause after panel", "このコマで一時停止"],
    "接回任务": ["Reconnect", "タスクに再接続"],
    "解除跟踪": ["Stop tracking", "追跡を解除"],
    "局部修复": ["Retouch region", "部分修正"],
    "提交本格修复": ["Retouch panel", "修正を開始"],
    "换回上一张": ["Swap with previous", "前の画像と交換"],
    "重画本格": ["Redraw panel", "コマを再生成"],
    "生成本格": ["Render panel", "コマを生成"],
    "字幕或对白（印入成页）": ["Printed caption or dialogue", "キャプション・台詞"],
    "在工作台或画廊点击「存配方」。本机保留封面、提示词与实际模型参数，拖动卡片即可排序。": ["Save a recipe from the workbench or gallery. Covers, prompts and model settings stay local. Drag cards to reorder.", "作業台やギャラリーから保存します。表紙やプロンプト、モデル設定はローカルに保存され、ドラッグで並べ替えられます。"],
    "导出仅含画幅、种子、质量与分区参数。封面、人物、模型、路径和提示词留在本机。": ["Only dimensions, seed, quality and layout settings are exported. Covers, characters, models, paths and prompts stay local.", "書き出すのはサイズ、シード、品質、領域設定のみです。画像やキャラクター、モデル、パス、プロンプトは端末に残ります。"],
    "支持 ComfyUI API 图、画布 JSON 与子图定义。仅核对依赖，不执行工作流，不下载或安装任何文件。": ["Inspect ComfyUI API and canvas JSON, including subgraphs. No execution, downloads or installs.", "ComfyUI の API、キャンバス JSON、サブグラフの依存関係を確認します。実行、ダウンロード、インストールは行いません。"],
    "拖入 JSON，或点击选择文件 · 上限 1.9 MiB": ["Drop JSON here or select a file · 1.9 MiB limit", "JSON をドロップまたは選択 · 上限 1.9 MiB"],
    "按原配方锁定角色、服装、场景与模型。每格填写变化的动作或景别。关闭页面后可接回已提交的一格。": ["Keep the original cast, outfits, scene and models. Enter an action or shot for each panel. Reconnect to submitted work after reopening the page.", "元のレシピのキャラクター、衣装、場面、モデルを保持します。各コマに動作や構図を入力し、ページを開き直して送信済みのタスクに再接続できます。"],
    // ── Navigation & Sidebar ──
    "主工作区": ["Workspace", "ワークスペース"],
    "工作室总览": ["Overview", "スタジオ概要"],
    "出图工作台": ["Workbench", "生成ワークベンチ"],
    "创作工作台": ["Workbench", "生成ワークベンチ"],
    "核心": ["Core", "コア"],
    "积木调配台": ["Block Composer", "ブロック調合台"],
    "历史出图画廊": ["Output Gallery", "生成ギャラリー"],
    "资产库": ["Asset Libraries", "アセット庫"],
    "角色预设馆": ["Characters", "キャラクター館"],
    "服设衣柜馆": ["Wardrobe", "衣装ワードローブ"],
    "姿势与骨架库": ["Poses & Skeletons", "ポーズ・骨格庫"],
    "画风与配方馆": ["Art Styles", "画風・レシピ館"],
    "画风与 LoRA 配方馆": ["Art Styles & Recipes", "画風・レシピ館"],
    "可选 DLC": ["Optional DLC", "拡張 DLC"],
    "可选 DLC 与扩展": ["Extensions & DLC", "拡張・DLC"],
    "漫画工坊": ["Manga Studio", "漫画工房"],
    "扩展与 DLC": ["Extensions & DLC", "拡張・DLC"],
    "管理扩展与 DLC": ["Manage Extensions & DLC", "拡張・DLC管理"],
    "老板键防社死": ["Privacy Blur", "ぼかしモード"],
    "更新日志": ["Release Notes", "更新履歴"],
    "🔄 检查更新": ["🔄 Check Updates", "🔄 更新確認"],
    "📦 GitHub 页面": ["📦 GitHub Releases", "📦 GitHub ページ"],
    "⚡ 一键增量更新": ["⚡ 1-Click Patch Update", "⚡ ワンクリック更新"],

    // ── Home / Overview ──
    "一站式暗房创作工作台 · 角色锚点、服设衣柜、姿势骨架、画风配方与可扩展创作工坊": ["All-in-One Anime Darkroom Studio · Character Anchors, Wardrobe, Poses, Art Styles & Modular DLCs", "オールインワン・アニメ制作暗室スタジオ · キャラ・衣装・ポーズ・画風・拡張DLC"],
    "欢迎回到创作工作台": ["Welcome to Konstellation Atelier", "スタジオへようこそ"],
    "快速开始": ["Quick Actions", "クイック開始"],
    "最近出图速览": ["Recent Outputs", "最近の生成画像"],
    "查看全部 →": ["View All →", "すべて見る →"],
    "当前角色快速切换": ["Quick Character Switch", "キャラクター切替"],
    "在线 · GPU 就绪": ["Online · GPU Ready", "オンライン · GPU待機"],
    "离线": ["Offline", "オフライン"],
    "离线（可选）": ["Offline (Optional)", "オフライン（任意）"],
    "未检测到模型（可选）": ["Not Detected (Optional)", "未検出（任意）"],
    "已就绪 · OpenPose / Depth 可用": ["Ready · OpenPose / Depth", "準備完了 · OpenPose / Depth"],
    "暂无历史出图，去工作台生成第一张吧！": ["No outputs yet — head to Workbench to generate your first image!", "まだ生成画像がありません。ワークベンチで最初の1枚を作成しましょう！"],
    "✨ 去工作台出图": ["✨ Open Workbench", "✨ ワークベンチへ"],
    "✨ 去工作台生成": ["✨ Open Workbench", "✨ ワークベンチへ"],
    "✨ 去工作台": ["✨ Workbench", "✨ ワークベンチ"],
    "去出图工作台 →": ["Open Workbench →", "ワークベンチへ →"],
    "去工作台": ["Workbench", "ワークベンチ"],

    // ── Workbench Topbar & 3-Pane Controls ──
    "参数栏": ["Controls", "設定欄"],
    "安全": ["SFW", "安全"],
    "全显": ["All", "すべて"],
    "⭐ 方案": ["⭐ Presets", "⭐ プリセット"],
    "🧩 积木": ["🧩 Blocks", "🧩 ブロック"],
    "⋯ 更多": ["⋯ More", "⋯ その他"],
    "提示词/AI": ["Prompt / AI", "プロンプト/AI"],
    "🧹 释放显存与模型": ["🧹 Unload VRAM / Models", "🧹 VRAM・モデル解放"],
    "📦 模型与扩展下载": ["📦 Models & Downloads", "📦 モデル・拡張DL"],
    "🧹 一键清空全部装配槽": ["🧹 Clear All Loadout Slots", "🧹 装備スロット全クリア"],
    "参考图反推": ["Reference Tagger", "参考画像タグ抽出"],
    "存姿": ["Save Pose", "ポーズ保存"],
    "存服": ["Save Outfit", "衣装保存"],
    "存景": ["Save Scene", "背景保存"],
    "点击、拖拽或 Ctrl+V 粘贴参考图": ["Click, drop, or Ctrl+V reference image", "クリック・ドロップまたは Ctrl+V で参考画像を読込"],
    "Camie v2 自动反推 · 按住 Space 对比": ["Camie v2 auto-tag · Hold Space to compare", "Camie v2 自動抽出 · Space長押しで比較"],
    "全量精炼(≤38词)": ["Compact (≤38 tags)", "精選（≤38タグ）"],
    "全量保留": ["Keep All", "すべて保持"],
    "仅姿势与镜头": ["Pose & Camera Only", "ポーズ・構図のみ"],
    "仅场景与光影": ["Scene & Lighting Only", "背景・照明のみ"],
    "仅服装设计": ["Outfit Only", "衣装のみ"],
    "去外貌": ["Strip Appearance", "外見除外"],
    "去服装": ["Strip Outfit", "衣装除外"],
    "清空": ["Clear", "クリア"],

    // ── Prompt Assemble & Person Mode ──
    "提示词装配": ["Prompt Assembly", "プロンプト組立"],
    "单人": ["Solo", "ソロ"],
    "双女": ["2 Girls", "2人(女)"],
    "男女": ["1G + 1B", "男女"],
    "多人": ["Multi", "複数人"],
    "副角": ["2nd Char", "副キャラ"],
    "自由发挥（不指定副角）": ["Freeform (No 2nd Char)", "自由生成（副キャラ未指定）"],
    "副角页": ["2nd Panel", "副設定"],
    "🛡️ 分区防串衣": ["🛡️ Regional Anti-Bleed", "🛡️ 領域分割・色移り防止"],
    "主左 / 副右": ["Main L / 2nd R", "主左 / 副右"],
    "副左 / 主右": ["2nd L / Main R", "副左 / 主右"],
    "主前 / 副后": ["Main Front / 2nd Back", "主前 / 副後"],
    "副前 / 主后": ["2nd Front / Main Back", "副前 / 主後"],
    "⚡ 0秒直拼装配": ["⚡ Instant Assemble", "⚡ 0秒即時組立"],
    "✨ 本地 AI 助手": ["✨ Local AI", "✨ ローカルAI"],

    // ── Render Parameters & ControlNet ──
    "画幅与渲染": ["Canvas & Render", "画角・レンダリング"],
    "随机种子": ["Random Seed", "ランダムシード"],
    "渲染底模": ["Checkpoint", "ベースモデル"],
    "🧹 释放": ["🧹 Free", "🧹 解放"],
    "竖屏 832×1216": ["Portrait 832×1216", "縦 832×1216"],
    "横屏 1344×768": ["Landscape 1344×768", "横 1344×768"],
    "方形 1024": ["Square 1024", "正方形 1024"],
    "极速 1K (~5s)": ["Fast 1K (~5s)", "高速 1K (~5秒)"],
    "2K 脸部精修 (~20s)": ["2K + FaceDetailer (~20s)", "2K 顔補正 (~20秒)"],
    "ControlNet 锁构图": ["ControlNet Lock", "ControlNet 構図固定"],
    "OpenPose 骨架": ["OpenPose Skeleton", "OpenPose 骨格"],
    "Depth 深度": ["Depth Map", "Depth 深度"],
    "强度": ["Weight", "強度"],
    "结束": ["End", "終了"],
    "🌿 自然柔化": ["🌿 Soft", "🌿 自然"],
    "⚖️ 均衡": ["⚖️ Balanced", "⚖️ 標準"],
    "🎯 精准锁姿": ["🎯 Strict", "🎯 厳密固定"],
    "生成出图": ["Generate", "画像生成"],
    "就绪 · ComfyUI 8188": ["Ready · ComfyUI 8188", "待機中 · ComfyUI 8188"],

    // ── Center Canvas & Filmstrip ──
    "对比参考图": ["Compare Ref", "参考比較"],
    "打开本地图": ["Open Image", "画像を開く"],
    "读入提示词": ["Read Prompt", "プロンプト読込"],
    "设为预览图": ["Set Preview", "サムネ設定"],
    "原图 PNG": ["Raw PNG", "原画 PNG"],
    "目录": ["Folder", "フォルダ"],
    "准备就绪": ["Ready to Create", "準備完了"],
    "最近成图": ["Recent", "最近の生成"],
    "← / → 切换": ["← / → Switch", "← / → 切替"],
    "参考原图对比（松开 Space 返回成图）": ["Reference Compare (Release Space to return)", "参考画像比較（Spaceを離すと戻る）"],
    "⏹ 停止": ["⏹ Stop", "⏹ 停止"],

    // ── Right Panel (Prompt / AI) ──
    "📝 提示词编辑": ["📝 Prompt Editor", "📝 プロンプト編集"],
    "正向提示词": ["Positive Prompt", "ポジティブプロンプト"],
    "负向提示词": ["Negative Prompt", "ネガティブプロンプト"],
    "参考图原始反推词": ["Raw Reference Tags", "参考画像抽出タグ"],
    "复制": ["Copy", "コピー"],
    "撤回": ["Undo", "元に戻す"],
    "读PNG": ["Read PNG", "PNG読込"],
    "+ 追加已选姿势词": ["+ Append Pose Tags", "+ ポーズタグ追加"],
    "填入默认": ["Reset Default", "既定値に戻す"],
    "防崩手": ["Fix Hands", "手崩れ防止"],
    "去兽耳": ["No Animal Ears", "獣耳除外"],
    "去眼镜": ["No Glasses", "眼鏡除外"],
    "去暖金": ["No Gold", "金色除外"],
    "单人锁": ["Solo Lock", "ソロ固定"],
    "✨ 本地 AI 引擎 (Ollama)": ["✨ Local AI Engine (Ollama)", "✨ ローカルAI (Ollama)"],
    "+ 模型": ["+ Models", "+ モデル"],
    "✨ AI 助手": ["✨ AI Assistant", "✨ AIアシスタント"],
    "✨ AI 助手引擎": ["✨ AI Assistant Engine", "✨ AIアシスタントエンジン"],
    "☁️ 云端 / 兼容 API": ["☁️ Cloud / OpenAI API", "☁️ クラウド / 互換API"],
    "🖥️ 本地 Ollama": ["🖥️ Local Ollama", "🖥️ ローカルOllama"],
    "⚙ 配置 API": ["⚙ API Setup", "⚙ API設定"],
    "💾 保存并启用": ["💾 Save & Enable", "💾 保存して有効化"],
    "💾 保存并启用 API": ["💾 Save & Enable API", "💾 APIを保存して有効化"],
    "⚡ 测试连通": ["⚡ Test Connection", "⚡ 接続テスト"],
    "☁️ 改用云端 API": ["☁️ Switch to Cloud API", "☁️ クラウドAPIに切替"],
    "强制纯 CPU 模式（不勾则出图前自动清显存）": ["Force CPU-only (unchecked auto-frees VRAM before render)", "CPU強制（未選択時は生成前にVRAM自動解放）"],
    "① 中文指令生词": ["① Natural Language → Tags", "① 自然言語からタグ生成"],
    "✨ AI 生成提示词": ["✨ AI Generate Tags", "✨ AIプロンプト生成"],
    "② 多轮反馈局部精修": ["② Iterative Refinement", "② 対話フィードバック修正"],
    "🔄 基于当前词精修": ["🔄 Refine Current Prompt", "🔄 現在のタグを修正"],
    "沉淀手册": ["Save Rule", "ルール保存"],
    "③ 成图视觉诊断": ["③ Visual Diagnosis (VLM)", "③ 生成画像の視覚診断"],
    "🔍 开始看图诊断": ["🔍 Diagnose Image", "🔍 画像診断を開始"],
    "④ 参考图双引擎提纯": ["④ Dual-Engine Ref Purification", "④ 参考タグ高精度精製"],
    "⚡ 提纯反推词": ["⚡ Purify Tags", "⚡ タグ精製"],

    // ── Mega Menu & Loadout ──
    "角色": ["Character", "キャラ"],
    "👥 副角色": ["👥 2nd Char", "👥 副キャラ"],
    "服装": ["Outfit", "衣装"],
    "配饰与纹身": ["Accessories & Marks", "装飾・マーク"],
    "姿势与镜头": ["Poses & Camera", "ポーズ・構図"],
    "场景": ["Scenes", "背景・シーン"],
    "画风配方": ["Art Styles", "画風レシピ"],
    "清空本栏": ["Clear Tab", "この欄をクリア"],
    "管理资产馆 →": ["Manage Assets →", "アセット館へ →"],
    "管理角色预设馆 →": ["Manage Characters →", "キャラクター館へ →"],
    "管理完整服设馆 →": ["Manage Wardrobe →", "衣装館へ →"],
    "管理姿势骨架库 →": ["Manage Poses →", "ポーズ庫へ →"],
    "管理画风配方馆 →": ["Manage Styles →", "画風館へ →"],
    "当前装配积木树": ["Active Loadout Tree", "現在の装備ツリー"],
    "精调 →": ["Compose →", "調合台 →"],
    "全清": ["Clear", "全消去"],
    "我的 OC": ["My OC", "マイOC"],
    "姿势": ["Pose", "ポーズ"],
    "选择姿势": ["Pick Pose", "ポーズ選択"],
    "选择服装": ["Pick Outfit", "衣装選択"],
    "✦ 更多": ["✦ More", "✦ その他"],
    "配饰 / 场景 / 画风": ["Acc / Scene / Style", "装飾・背景・画風"],

    // ── Asset Pages & DIY Forms ──
    "＋ 添加新角色": ["+ Add Character", "+ キャラ追加"],
    "+ 手动新增": ["+ Add Outfit", "+ 衣装追加"],
    "🔄 扫描历史图": ["🔄 Scan History", "🔄 履歴スキャン"],
    "清空已选": ["Clear Selection", "選択クリア"],
    "⭐ 上传图收藏新姿势": ["⭐ Add Pose from Image", "⭐ 画像からポーズ追加"],
    "📐 切换看骨架图": ["📐 Show Skeletons", "📐 骨格表示に切替"],
    "👥 双人自然互动": ["👥 Natural Duo Poses", "👥 自然な二人ポーズ"],
    "🧍 站姿与回眸": ["🧍 Standing & Lookback", "🧍 立ち姿・振り返り"],
    "🪑 坐姿与腿部构图": ["🪑 Sitting & Leg Framing", "🪑 座り姿・脚構図"],
    "🛋️ 卧姿与俯仰视角": ["🛋️ Reclining & Angles", "🛋️ 寝姿・俯瞰＆煽り"],
    "⭐ 我的收藏姿势": ["⭐ My Saved Poses", "⭐ マイ保存ポーズ"],
    "主体姿势与双人互动（单选）": ["Primary Poses & Duo (Single)", "基本ポーズ・二人構図（単一）"],
    "手部动作与镜头构图（可叠加）": ["Hand Gestures & Camera (Stackable)", "手元・カメラ構図（重ね掛け可）"],
    "🖼️ 切换看实拍图": ["🖼️ Show Previews", "🖼️ プレビュー表示に切替"],
    "＋ 新增画风配方": ["+ Add Art Style", "+ 画風レシピ追加"],
    "💾 保存并立即生效": ["💾 Save & Apply", "💾 保存して適用"],
    "💾 保存入库": ["💾 Save to Library", "💾 ライブラリに保存"],
    "💾 保存画风配方": ["💾 Save Style", "💾 画風を保存"],
    "💾 保存修改": ["💾 Save Changes", "💾 変更を保存"],
    "取消": ["Cancel", "キャンセル"],
    "📋 复制": ["📋 Copy", "📋 コピー"],
    "📋 复制词": ["📋 Copy", "📋 コピー"],
    "✏️ 编辑": ["✏️ Edit", "✏️ 編集"],
    "刷新": ["Refresh", "更新"],
    "🔄 刷新": ["🔄 Refresh", "🔄 更新"],
    "📁 打开输出目录": ["📁 Open Output Folder", "📁 出力フォルダを開く"],
    "☑️ 批量管理": ["☑️ Batch Manage", "☑️ 一括管理"],
    "✓ 退出批量": ["✓ Done Selecting", "✓ 選択終了"],
    "全选当前": ["Select All", "すべて選択"],
    "反选": ["Invert", "選択反転"],
    "清空选择": ["Clear", "選択解除"],
    "📁 移动到目录…": ["📁 Move to Folder…", "📁 フォルダへ移動…"],
    "📁 挪动": ["📁 Move", "📁 移動"],
    "🗑️ 移入回收站": ["🗑️ Move to Trash", "🗑️ ゴミ箱へ移動"],
    "确认移动": ["Move Here", "ここへ移動"],
    "根目录": ["Root Folder", "ルートフォルダ"],
    "🖼️ 我的画廊": ["🖼️ My Gallery", "🖼️ マイギャラリー"],
    "🌟 社区灵感秀": ["🌟 Community Showcase", "🌟 コミュニティ作品集"],
    "🌟 分享到社区": ["🌟 Share to Community", "🌟 コミュニティへ共有"],
    "⚡ 抄作业": ["⚡ Use Prompt", "⚡ プロンプト適用"],
    "⚡ 一键抄作业到工作台": ["⚡ Load Prompt to Workbench", "⚡ ワークベンチへ適用"],
    "✨ 投稿我的作品": ["✨ Submit Artwork", "✨ 作品を投稿"],
    "🔄 同步社区": ["🔄 Sync Showcase", "🔄 作品集を更新"],
    "⚡ 发回工作台继续精修": ["⚡ Send to Workbench", "⚡ ワークベンチへ送る"],
    "📋 复制正向词": ["📋 Copy Positive", "📋 ポジティブをコピー"],
    "🖼️ 打开原图": ["🖼️ Open Original", "🖼️ 原画を開く"],
    "✕ 关闭": ["✕ Close", "✕ 閉じる"],
    "展开配饰与修饰 ▾": ["Expand Accessories & Modifiers ▾", "装飾・カスタムを展開 ▾"],
    "收起配饰与修饰 ▴": ["Collapse Accessories & Modifiers ▴", "装飾・カスタムを閉じる ▴"],
    "🧹 清空修饰项": ["🧹 Clear Modifiers", "🧹 装飾をクリア"],
    "🧣 外搭与袜饰配饰": ["🧣 Outerwear & Accessories", "🧣 アウター・靴下・小物"],
    "✨ 纹身 / 印记 × 部位": ["✨ Tattoos & Marks", "✨ タトゥー・紋様"],
    "✂️ 破洞 / 战损 / 剪裁修饰": ["✂️ Cutouts & Damage", "✂️ ダメージ・カッティング"],
    "🦊 种族与幻想特征": ["🦊 Fantasy & Species", "🦊 種族・ファンタジー特徴"],
    "⭐ 核心模式与专属 OC": ["⭐ Core Modes & Custom OCs", "⭐ 基本モード・マイOC"],
    "点击 0 秒切换": ["Click to switch", "クリックで即切替"],
    "点击设为当前角色": ["Click to equip", "クリックで装備"],
    "✅ 当前已装配": ["✅ Equipped", "✅ 装備中"],
    "换装自动防串原皮": ["Auto anti-bleed outfit swap", "着替え時の色移り自動防止"],
    "🎨 原生免 LoRA": ["🎨 Native (No LoRA)", "🎨 LoRA不要"],
    "🌐 免 LoRA": ["🌐 Native", "🌐 LoRA不要"],
    "✨ 专属 LoRA": ["✨ Bound LoRA", "✨ 専用LoRA"],
    "♂ 男角": ["♂ Male", "♂ 男性"],

    // ── DLC Manager & Export/Import & 18+ Gate ──
    "🧩 官方可选 DLC 与扩展包管理": ["🧩 Extensions & Optional DLC Manager", "🧩 拡張パック・DLC管理"],
    "📦 导入本地扩展包 (.zip)": ["📦 Import Local Extension Pack (.zip)", "📦 ローカル拡張パックをインポート (.zip)"],
    "选择 .zip": ["Choose .zip", ".zip を選択"],
    "📤 导出我的 DIY 自定义资产为 .zip": ["📤 Export My DIY Assets (.zip)", "📤 カスタム資産を .zip で書き出し"],
    "🔌 查看官方 API / AI 协同 Schema →": ["🔌 View REST API / AI Schema →", "🔌 公式 API / AI Schema →"],
    "打包并下载 .zip": ["Build & Download .zip", ".zip を作成・保存"],
    "已启用 · 点击停用": ["Enabled · Disable", "有効 · 無効にする"],
    "已停用 · 点击启用": ["Disabled · Enable", "無効 · 有効にする"],
    "官方可选 DLC": ["Official DLC", "公式拡張 DLC"],
    "私有扩展包": ["Local Pack", "ローカル拡張"],
    "NSFW 可选 DLC": ["18+ Optional DLC", "18+ 拡張 DLC"],
    "成人内容（18+）扩展启用确认": ["Adult Content (18+) Confirmation", "成人向け（18+）拡張パックの確認"],
    "取消（保持停用）": ["Cancel (Keep Disabled)", "キャンセル（無効のまま）"],
    "我已满 18 周岁，确认启用": ["I am 18+, Enable Pack", "18歳以上です・有効にする"],

    // ── Global Search (Ctrl+K) ──
    "搜索页面、角色、服装、姿势、画风...": ["Search pages, characters, outfits, poses, styles...", "ページ・キャラ・衣装・ポーズ・画風を検索..."],
    "全部": ["All", "すべて"],
    "页面": ["Pages", "ページ"],
    "画风": ["Styles", "画風"],

    // ── Manga Studio DLC ──
    "⚡ 刷新高清预览": ["⚡ Refresh Preview", "⚡ 高画質プレビュー更新"],
    "🎯 拖拽气泡/尖尾层：开": ["🎯 Drag Bubbles: ON", "🎯 フキダシ移動：ON"],
    "🎯 拖拽气泡/尖尾层：关": ["🎯 Drag Bubbles: OFF", "🎯 フキダシ移動：OFF"],
    "适应窗口": ["Fit View", "画面に合わせる"],
    "🎞️ 分格列表（点击选中）": ["🎞️ Panels (Click to Select)", "🎞️ コマ一覧（クリックで選択）"],

    // ── Common SFW Categories ──
    "泳装": ["Swimwear", "水着"],
    "礼服裙装": ["Dresses & Gowns", "ドレス・ワンピース"],
    "制服职业": ["Uniforms & Careers", "制服・職業服"],
    "日常便服": ["Casual Wear", "普段着・カジュアル"],
    "外搭与外套": ["Outerwear", "アウター"],
    "袜饰与鞋履": ["Legwear & Shoes", "靴下・シューズ"],
    "配饰与装饰": ["Accessories", "アクセサリー"],
    "手部动作": ["Hand Gestures", "手のポーズ"],
    "站姿": ["Standing", "立ちポーズ"],
    "坐姿": ["Sitting", "座りポーズ"],
    "卧姿": ["Lying", "寝そべり"],
    "动态与特殊视角": ["Dynamic & Angles", "ダイナミック・視点"],
    "镜头与构图": ["Camera & Framing", "カメラ・構図"],
    "我的收藏姿势": ["My Saved Poses", "マイ保存ポーズ"],
    "自定义收藏角色": ["My Custom Characters", "マイカスタムキャラ"],
    "⭐ 我的自定义角色": ["⭐ My Custom Characters", "⭐ マイカスタムキャラ"],
    "我的收藏场景": ["My Saved Scenes", "マイ保存シーン"],
    "纯净无画师词": ["Pure Native (No Artist Tags)", "ネイティブ（絵師タグなし）"],
    "全部目录": ["All Folders", "すべてのフォルダ"],
    "🌐 通用 Danbooru 模式（开箱即用）": ["🌐 Universal Danbooru Mode (Ready)", "🌐 汎用 Danbooru モード"],
    "🌄 纯背景与光影模式": ["🌄 Pure Scenery & Lighting", "🌄 背景・ライティング専用"],
    "📦 已安装与本地 DIY": ["📦 Installed & Local DIY", "📦 導入済み・ローカルDIY"],
    "🌐 社区扩展市场": ["🌐 Community Marketplace", "🌐 コミュニティ市場"],
    "📤 导出 / 投稿我的 DIY 自定义资产 (.zip)": ["📤 Export / Submit My DIY Pack (.zip)", "📤 DIYパックを書き出し・投稿 (.zip)"],
    "支持本地备份或一键脱敏投稿至 GitHub 社区库": ["Backup locally or 1-click SFW-sanitized submit to GitHub", "ローカル保存またはGitHubコミュニティへ一括投稿"],
    "✨ 脱敏打包并投稿社区": ["✨ Sanitize & Submit Pack", "✨ 脱敏パックして投稿"],
    "打开 GitHub 投稿页 →": ["Open GitHub Submission →", "GitHub投稿ページを開く →"],
    "📋 复制摘要": ["📋 Copy Summary", "📋 概要をコピー"],
    "🔄 刷新列表": ["🔄 Refresh", "🔄 更新"],
    "✨ 投稿我的包": ["✨ Submit My Pack", "✨ パックを投稿"],
    "💡 提功能建议": ["💡 Feature Request", "💡 機能リクエスト"],
    "⬇️ 一键安装": ["⬇️ 1-Click Install", "⬇️ ワンクリック導入"],
    "✅ 已安装 · 重装": ["✅ Installed · Reinstall", "✅ 導入済み・再導入"],
    "🌱 社区精选扩展包正在征集中": ["🌱 Community Packs Open for Submissions", "🌱 コミュニティ拡張パック募集中"],
    "✨ 成为首位投稿者（导出并投稿我的 DIY 资产）": ["✨ Be the First Contributor (Export & Submit DIY Pack)", "✨ 最初の投稿者になる（DIYパックを書き出し・投稿）"],
    "综合": ["Bundle", "総合"],
    "精选": ["Featured", "注目"],
    "双人": ["Duo", "二人"],
    "组合": ["Pair", "構成"],
    "自动": ["Auto", "自動"],
    "自动（按角色性别）": ["Auto (By Gender)", "自動（性別から判定）"],
    "双女 (2girls)": ["2 Girls (2girls)", "女×2 (2girls)"],
    "男女 (1girl, 1boy)": ["Girl + Boy", "男女 (1girl, 1boy)"],
    "双男 (2boys)": ["2 Boys (2boys)", "男×2 (2boys)"],
    "双男": ["2 Boys", "男×2"],
    "双男双人": ["2 Boys Duo", "男×2"],
    "双女互动": ["2 Girls Duo", "女×2"],
    "男女双人": ["Girl + Boy Duo", "男女ペア"],
    "自动 · 双女": ["Auto · 2 Girls", "自動 · 女×2"],
    "自动 · 男女": ["Auto · Girl+Boy", "自動 · 男女"],
    "自动 · 双男": ["Auto · 2 Boys", "自動 · 男×2"],
    "双人 · 双女": ["Duo · 2 Girls", "二人 · 女×2"],
    "双人 · 男女": ["Duo · Girl+Boy", "二人 · 男女"],
    "双人 · 双男": ["Duo · 2 Boys", "二人 · 男×2"],
    "自由发挥（支持男女角色）": ["Freeform (Any Gender)", "おまかせ（男女可）"],
    "自由发挥（不指定女副角）": ["Freeform (Any Female)", "おまかせ（女性指定なし）"],
    "自由发挥（不指定男副角）": ["Freeform (Any Male)", "おまかせ（男性指定なし）"],
    "自由发挥（多人支持男女角色）": ["Freeform (Multi · Any Gender)", "おまかせ（複数・男女可）"],
    "环境与扩展": ["Setup & Extensions", "環境・拡張"],
    "环境体检与下载": ["Setup & Downloads", "環境診断・導入"],
    "🩺 环境体检与一键下载": ["🩺 Setup & 1-Click Downloads", "🩺 環境診断＆ワンクリック導入"],
    "🩺 零基础环境体检与一键安装中心": ["🩺 Zero-Setup Diagnostics & 1-Click Installer", "🩺 環境診断＆ワンクリック導入センター"],
    "🔍 检查缺失项": ["🔍 Check Missing", "🔍 不足項目を診断"],
    "⚡ 国内镜像 (hf-mirror)": ["⚡ Mirror (hf-mirror)", "⚡ ミラー (hf-mirror)"],
    "⏹ 暂停取消": ["⏹ Pause / Cancel", "⏹ 一時停止"],
    "🔍 自动扫描": ["🔍 Auto-Scan", "🔍 自動検出"],
    "保存路径": ["Save Path", "パスを保存"],
    "⚡ 一键下载": ["⚡ 1-Click Download", "⚡ ワンクリック導入"],
    "⬇️ 一键安装节点": ["⬇️ Install Node", "⬇️ ノード導入"],
    "🚀 一键下载缺失推荐项": ["🚀 Download All Missing", "🚀 不足モデルを一括導入"],
    "↓ 一键拉取": ["↓ Pull", "↓ 取得"],
    "🗑️ 卸载": ["🗑️ Uninstall", "🗑️ 削除"],
    "支持一键拉取或卸载清理硬盘": ["1-click pull or uninstall to free disk space", "ワンクリック取得・削除で容量解放"],
    "0. ComfyUI 本体与目录定位": ["0. ComfyUI Installation & Path", "0. ComfyUI 本体とフォルダ検出"],
    "1. 核心二次元底模（必装至少 1 个即可出图）": ["1. Core Anime Checkpoints (Pick at least 1)", "1. コア二次元ベースモデル（最低1つ必須）"],
    "2. 推荐增强模型（解锁 2K 修脸 / 拖图反推 / 3D 锁姿）": ["2. Recommended Models (2K Face Fix / Tagger / 3D Pose)", "2. 推奨拡張モデル（2K顔補正 / タガー / 3Dポーズ）"],
    "3. ComfyUI 可选扩展节点（一键安装至 custom_nodes）": ["3. Optional ComfyUI Custom Nodes (1-Click Install)", "3. ComfyUI 任意カスタムノード（一括導入）"],
    "4. 本地 AI 改词与视觉诊断（Ollama · 完全可选）": ["4. Local AI Rewrite & Vision (Ollama · Optional)", "4. ローカル AI 補助（Ollama・任意）"],
    "一键": ["Setup", "導入"],
  };

  // Pattern rules for dynamic strings containing numbers / names
  const PATTERNS = [
    [/^全部 \((\d+)\)$/, (m, l) => l === "en" ? `All (${m[1]})` : `すべて (${m[1]})`],
    [/^全部主体服饰 \((\d+)\)$/, (m, l) => l === "en" ? `All Outfits (${m[1]})` : `すべての衣装 (${m[1]})`],
    [/^全部目录 \((\d+)\)$/, (m, l) => l === "en" ? `All Folders (${m[1]})` : `すべてのフォルダ (${m[1]})`],
    [/^⭐ 核心模式 \/ 我的 OC \((\d+)\)$/, (m, l) => l === "en" ? `⭐ Core Modes / My OCs (${m[1]})` : `⭐ 基本モード / マイOC (${m[1]})`],
    [/^当前画风：$/, (_, l) => l === "en" ? "Active Style: " : "現在の画風："],
    [/^已装配服设：$/, (_, l) => l === "en" ? "Equipped Outfits: " : "装備中の衣装："],
    [/^已装配姿势：$/, (_, l) => l === "en" ? "Equipped Poses: " : "装備中のポーズ："],
    [/^当前分格：(.+)$/, (m, l) => l === "en" ? `Selected Panel: ${m[1]}` : `選択中のコマ：${m[1]}`],
    [/^在线 · (\d+) 个本地模型$/, (m, l) => l === "en" ? `Online · ${m[1]} Local Models` : `オンライン · ${m[1]} モデル`],
    [/^在线 · (.+) 就绪$/, (m, l) => l === "en" ? `Online · ${m[1]} Ready` : `オンライン · ${m[1]} 準備完了`],
    [/^(\d+) 项$/, (m, l) => l === "en" ? `${m[1]} items` : `${m[1]} 件`],
    [/^(.+) \((\d+)\)( · 可叠加)?$/, (m, l) => {
      const base = _lookupExact(m[1], l);
      if (!base) return null;
      const suf = m[3] ? (l === "en" ? " · Stackable" : " · 重ね掛け可") : "";
      return `${base} (${m[2]})${suf}`;
    }],
  ];

  // Key phrases inside longer placeholders/descriptions
  const PLACEHOLDERS = {
    "搜索角色名 / 英文名 / 作品 / 发色...": ["Search character name, franchise, hair color...", "キャラ名・作品・髪色などで検索..."],
    "🔍 搜索服设名或英文词...": ["🔍 Search outfit name or Danbooru tags...", "🔍 衣装名・英語タグで検索..."],
    "🔍 搜索文件名或目录...": ["🔍 Search filename or folder...", "🔍 ファイル名・フォルダ検索..."],
    "搜索全部主角色（中/英文名）...": ["Search all characters...", "キャラクターを検索..."],
    "搜索全部主服装（礼服/制服/泳装/常服）...": ["Search all outfits...", "衣装を検索..."],
    "搜索画风名称或画师配方...": ["Search art styles or artist tags...", "画風名・絵師タグで検索..."],
    "搜索 3D 人偶姿势、经典整体骨架或镜头构图...": ["Search 3D poses, skeletons, or camera angles...", "3Dポーズ・骨格・構図を検索..."],
    "搜索当前分类下的全部项（中/英文）...": ["Search items in current tab...", "現在のタブ内を検索..."],
    "随机种子": ["Random seed", "ランダムシード"],
    "搜索社区扩展包名称、作者或标签...": ["Search community packs, authors, or tags...", "コミュニティパック名・作者・タグで検索..."],
    "输入 GitHub 仓库（如 owner/repo）": ["Enter GitHub repo (e.g. owner/repo)", "GitHubリポジトリを入力 (例: owner/repo)"],
  };

  const _origText = new WeakMap();
  const _lastText = new WeakMap();
  const _origAttr = new WeakMap();
  const _lastAttr = new WeakMap();
  let _curLang = "zh";
  let _applying = false;
  let _observer = null;
  let _pendingTimer = null;

  function _detectInitialLang() {
    try {
      const saved = localStorage.getItem(LANG_KEY);
      if (saved && SUPPORTED.includes(saved)) return saved;
    } catch {}
    try {
      const nav = String(navigator.language || "zh").toLowerCase();
      if (nav.startsWith("ja")) return "ja";
      if (nav.startsWith("zh")) return "zh";
      return "en";
    } catch {
      return "zh";
    }
  }

  function _lookupExact(s, lang) {
    if (lang === "zh") return s;
    const idx = lang === "ja" ? 1 : 0;
    if (EXACT[s]) return EXACT[s][idx];
    if (PLACEHOLDERS[s]) return PLACEHOLDERS[s][idx];
    // Strip leading numeric category prefix like "02_礼服裙装" -> "Dresses & Gowns"
    const mNum = s.match(/^\d+[A-Za-z]?[_\-\s]+(.+)$/);
    if (mNum && EXACT[mNum[1]]) return EXACT[mNum[1]][idx];
    return null;
  }

  function translateText(raw, lang) {
    const l = lang || _curLang;
    if (!raw || l === "zh") return raw;
    const lead = raw.match(/^\s*/)[0];
    const trail = raw.match(/\s*$/)[0];
    const core = raw.trim();
    if (!core) return raw;
    const hit = _lookupExact(core, l);
    if (hit) return lead + hit + trail;
    for (const [re, fn] of PATTERNS) {
      const m = core.match(re);
      if (m) {
        const res = fn(m, l);
        if (res) return lead + res + trail;
      }
    }
    return raw;
  }

  function _skipTag(tag) {
    return tag === "SCRIPT" || tag === "STYLE" || tag === "CODE" || tag === "PRE" || tag === "TEXTAREA";
  }

  function _applySubtree(root) {
    if (!root) return;
    _applying = true;
    try {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
      let node;
      while ((node = walker.nextNode())) {
        const parent = node.parentElement;
        if (!parent || _skipTag(parent.tagName)) continue;
        if (parent.closest && parent.closest("[data-i18n-ignore]")) continue;
        let orig = _origText.get(node);
        const last = _lastText.get(node);
        const cur = node.nodeValue;
        if (orig === undefined) {
          orig = cur;
          _origText.set(node, orig);
        } else if (cur !== orig && cur !== last) {
          // App dynamically updated this text node to brand-new content
          orig = cur;
          _origText.set(node, orig);
        }
        const next = (_curLang === "zh") ? orig : translateText(orig, _curLang);
        _lastText.set(node, next);
        if (next !== cur) node.nodeValue = next;
      }

      const els = root.querySelectorAll ? root.querySelectorAll("[placeholder], [title], [aria-label]") : [];
      els.forEach(el => {
        if (el.closest && el.closest("[data-i18n-ignore]")) return;
        let store = _origAttr.get(el);
        if (!store) { store = {}; _origAttr.set(el, store); }
        let lstore = _lastAttr.get(el);
        if (!lstore) { lstore = {}; _lastAttr.set(el, lstore); }
        ["placeholder", "title", "aria-label"].forEach(attr => {
          const val = el.getAttribute(attr);
          if (val == null || !val.trim()) return;
          if (store[attr] === undefined) {
            store[attr] = val;
          } else if (val !== store[attr] && val !== lstore[attr]) {
            store[attr] = val;
          }
          const next = (_curLang === "zh") ? store[attr] : translateText(store[attr], _curLang);
          lstore[attr] = next;
          if (next !== val) el.setAttribute(attr, next);
        });
      });
    } finally {
      _applying = false;
    }
  }

  function _updateLangButtons() {
    if (typeof document === "undefined") return;
    const badgeMap = { zh: "中", en: "EN", ja: "日" };
    const fullMap = { zh: "简体中文", en: "English", ja: "日本語" };
    const btn = document.getElementById("agyLangToggle");
    if (btn) {
      btn.textContent = badgeMap[_curLang] || "中";
      btn.setAttribute("data-lang", _curLang);
      btn.title = `Language: ${fullMap[_curLang]} (Click to switch 中 / EN / 日本語)`;
    }
    document.querySelectorAll("[data-lang-opt]").forEach(b => {
      b.classList.toggle("active", b.getAttribute("data-lang-opt") === _curLang);
    });
    if (document.documentElement) {
      document.documentElement.lang = _curLang === "ja" ? "ja" : (_curLang === "en" ? "en" : "zh-CN");
    }
  }

  function setLang(lang) {
    const next = SUPPORTED.includes(lang) ? lang : "zh";
    _curLang = next;
    try { localStorage.setItem(LANG_KEY, next); } catch {}
    _updateLangButtons();
    if (typeof document !== "undefined" && document.body) _applySubtree(document.body);
    try { if (typeof CustomEvent !== "undefined" && global.dispatchEvent) global.dispatchEvent(new CustomEvent("studio-lang-change", { detail: { lang: next } })); } catch {}
  }

  function cycleLang() {
    const idx = SUPPORTED.indexOf(_curLang);
    const next = SUPPORTED[(idx + 1) % SUPPORTED.length];
    setLang(next);
    if (typeof global.showToast === "function") {
      const msg = { zh: "🌐 界面语言：简体中文", en: "🌐 UI Language: English", ja: "🌐 表示言語：日本語" };
      global.showToast(msg[next]);
    }
  }

  function _startObserver() {
    if (_observer || !document.body || typeof MutationObserver === "undefined") return;
    _observer = new MutationObserver(() => {
      if (_applying || _curLang === "zh") return;
      if (_pendingTimer) clearTimeout(_pendingTimer);
      _pendingTimer = setTimeout(() => {
        _pendingTimer = null;
        if (!_applying && document.body) {
          _updateLangButtons();
          if (_curLang !== "zh") _applySubtree(document.body);
        }
      }, 40);
    });
    _observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  }

  _curLang = _detectInitialLang();

  global.StudioI18n = {
    getLang: () => _curLang,
    setLang,
    cycleLang,
    t: (zhStr) => translateText(zhStr, _curLang),
    apply: () => { _updateLangButtons(); if (document.body) _applySubtree(document.body); },
  };

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", () => {
      _updateLangButtons();
      if (_curLang !== "zh" && document.body) _applySubtree(document.body);
      _startObserver();
    });
    window.addEventListener("load", () => {
      _updateLangButtons();
      if (_curLang !== "zh" && document.body) _applySubtree(document.body);
    });
  }
})(window);
