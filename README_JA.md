# 星映 · Konstellation Atelier (Anime Prompt Studio · 8199)

<p align="center">
  <img src="https://img.shields.io/badge/version-v3.0.0-5b8def?style=flat-square" alt="v3.0.0" />
  <img src="https://img.shields.io/badge/ComfyUI-SDXL%20%7C%20NoobAI%20%7C%20Illustrious%20%7C%20Anima-e5c687?style=flat-square" alt="ComfyUI Models" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20MPS%20%7C%20Linux-2ea44f?style=flat-square" alt="Platform" />
  <img src="https://img.shields.io/badge/UI-中文%20%7C%20EN%20%7C%20日本語-8957e5?style=flat-square" alt="Trilingual UI" />
  <img src="https://img.shields.io/badge/MCP-15%20Built--in%20Tools-f0883e?style=flat-square" alt="MCP Server" />
  <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="MIT License" />
</p>

<p align="center">
  <a href="README.md">简体中文</a> · <a href="README_EN.md">English</a> · <strong>日本語</strong>
</p>

**ComfyUI（SDXL / Illustrious / NoobAI-XL V-Pred / Anima DiT）** 向けの、完全ローカル・**VRAM 常駐ゼロ**のアニメ調暗室創作ワークベンチです（独立デスクトップウィンドウ起動対応）。ローカルのチェックポイントと LoRA を自動検出し、**LLM / Ollama なしでも 0 秒でプロンプトを組み立てて即座に画像生成**できます。

<p align="center">
  <img src="docs/demo_overview.gif" alt="星映 · Konstellation Atelier ワークベンチ画面デモ" width="920" />
</p>

<details>
<summary>📸 4 枚の 1440×900 高解像度スクリーンショットを表示（ワークベンチ / ブロック編成 / ダッシュボード / 画風館）</summary>

| 暗室スタイル 3 ペインワークベンチ (`workbench.html`) | Scratch 風ブロックプロンプト編成 (`composer.html`) |
| :---: | :---: |
| ![ワークベンチ](docs/preview_workbench.png) | ![ブロック編成](docs/preview_composer.png) |
| **スタジオ概要・GPU 状態チェック (`index.html`)** | **画風・レシピギャラリー (`assets/styles.html`)** |
| ![ダッシュボード](docs/preview_overview.png) | ![画風館](docs/preview_styles.png) |

</details>

---

**v3.0.0 · 創作ライブラリ**　ギャラリーでレシピを保存し、画像の再現や人物別の部分修正ができます。創作ライブラリでワークフローを診断し、絵コンテを連続生成して漫画 PNG を出力できます。[中国語ガイド](docs/creator_guide.md)

## 主な機能・特徴（v3.0.0）

### 1. 暗室スタイル 3 ペインワークベンチ · 0 秒編成 & 着せ替え適用
- **上部カスケードバー ＋ 0 秒直結生成**：キャラ・衣装・ポーズ・背景・画風を選ぶだけで Danbooru タグを自動編成。`Ctrl/Cmd+Enter` で ComfyUI 生成を開始し、リアルタイム潜像プレビュー、1:1 拡大、`Space` 長押しでの参考画像比較、`←/→` 履歴フィルムストリップに対応。
- **⭐ フルプリセット保存 ＆ 「着せ替え適用」**：お気に入りの組み合わせを丸ごと保存可能。再利用時は全適用に加え、**現在のキャラ固定のまま衣装・ポーズ・背景・画風だけを差し替えられる**「**着せ替え適用**」にも対応。
- **快適な制作支援**：プロンプト履歴スタック（`v1/v2/...` アンドゥ）、ワンクリックネガティブ補正（手崩れ防止・獣耳除去など）、`Ctrl+K` 全文検索、`Alt+U` VRAM 一括解放、`Alt+B` ボスキー遮蔽を搭載。

### 2. 追加 VRAM ゼロの二人 4 方向配置 ＋ 3 層色移り防止マスク
- **ソロ / 二人（女性×2・男女・男性×2 `2boys` をキャラ性別から自動判定・手動指定も可）/ 複数人**に対応。
- `左/右`・`右/左`・`前/後`・`後/前` の 4 配置を提供し、ComfyUI 側でソフトフェザー付き `ConditioningSetMask` 領域分離を自動適用して髪色・瞳色・衣装の色移りを抑えます。

### 3. Scratch 風ブロックプロンプト編成 (`composer.html`)
- 英語タグ列を色分けブロックとしてドラッグ＆ドロップ編成。ブロックごとの重みスライダー、A/B ミュート比較、ミニプリセット保存、メインワークベンチとの双方向同期に対応。
- **CLIP 75-token 重み区間**をリアルタイム算出し、主題の重み配分を視覚的に調整できます。

### 4. 4 大ビジュアル資産館 ＋ 画像からの自動カード化 ＋ PNG メタデータ画廊
- **キャラ / 衣装 / ポーズ / 画風の 4 ギャラリー**：全館で新規追加・編集・削除・サムネ紐付けに対応。キャラ館はローカル LoRA を自動読込、衣装館はアウター・靴下・タトゥー・ダメージ・種族要素の重ね掛けに対応。
- **生成画像から資産を育てる循環**：`🔄 履歴スキャン` で過去生成から衣装カードを抽出可能。ポーズ館は **153 種以上の 3D ポーズ図鑑**・`📐 骨格表示に切替`・画像アップロードからの DWPose 骨格自動抽出を搭載。
- **履歴ギャラリー (`gallery.html`)**：`ComfyUI/output` をフォルダ別に閲覧し、PNG 埋め込みワークフローの正負プロンプト・Seed・解像度を読み取ってワンクリックでワークベンチへ送り返せます。

### 5. 🩺 環境診断 ＆ ワンクリックモデル・ノード導入センター
- ComfyUI、チェックポイント、2K アップスケール／FaceDetailer、Camie v2、ControlNet Union、カスタムノードの不足を自動診断。
- `NoobAI-XL V-Pred 1.0`・`Animagine XL 4.0` などのログイン不要オープンモデルを、**HTTP Range レジューム対応**（`hf-mirror` 切替可）でワンクリック導入できます。

### 6. ✨ クラウド API / オフライン Ollama 切替 AI アシスタント ＋ ゼロ依存 MCP サーバー
- **右ペイン AI アシスタント（完全任意）**：VRAM 消費ゼロの **OpenAI 互換クラウド API**（Gemini / DeepSeek / SiliconFlow / OpenRouter / OpenAI / LM Studio）とローカル Ollama をワンクリック切替。自然言語リライト、VLM 視覚診断、Camie＋VLM デュアル逆推論に対応。
- **公式 REST Schema (`/api/schema`) ＋ 標準ライブラリ製 MCP サーバー (`studio_mcp.py`)**：**15 種の MCP ツール**を内蔵し、Claude Desktop / Cursor / Antigravity / Codex / Cherry Studio から自然言語で資産追加・試作生成・`.zip` パック出力まで完結できます。

### 7. 🌐 クロスプラットフォーム · 日中英 3 言語 UI · コミュニティ拡張エコシステム
- **Windows / macOS（Apple Silicon M1–M4 MPS ネイティブ対応）/ Linux** 動作（macOS では Anima DiT の FP8 エラーを自動回避、`Option` ショートカットも物理キー `e.code` で正常動作）。
- 左上の **`中 / EN / 日`** で UI 言語を即座に切替（初回はブラウザ言語を自動判定）。
- **ポータブル `.zip` 拡張パック**：ワンクリック書き出し／ホットプラグ導入、アプリ内 **🌐 コミュニティ拡張市場**（SHA-256 検証＋SSRF 対策）、**Git 不要のワンクリック脱敏投稿**、設定を保持したままのオンライン差分パッチ更新に対応。

### 8. 🎨 公式オプション DLC：`dlc_pro_retouch` v1.0.0（SFW · 0 VRAM 調色＆意味認識組版）
[GitHub Release (`dlc-pro-retouch-v1.0.0`)](https://github.com/lingning0806/Anime_Prompt_Studio/releases/tag/dlc-pro-retouch-v1.0.0) から **`DLC_Pro_Retouch_v1.0.0.zip`** をダウンロードし、「拡張と DLC」へ取り込むだけで **「調色と精排」** が有効になります（CPU 動作・0 VRAM、`ultralytics` 未導入時もエラーなくフォールバック）：
- **シーン別チーク保護 LUT ＆ 顔マスク分離**：`warm_indoor_blush` / `warm_indoor_soft` / `neon_rosy_keep` など 5 種を搭載。`--face-aware` で同色の衣服への色移りを抑制。
- **33³ 標準 `.cube` 3D LUT 出力**：DaVinci Resolve / Premiere / FFmpeg `lut3d` 対応（往復精度 `MAE = 0.0992 / 255`、`PSNR = 58.03 dB`）。
- **商業コマ割り組版（自動目線トリミング＆吹き出し顔回避）**：全面ヒーロー＋白フチ黒枠インセット＋下部細長アイカットに対応（`65,000 px² → 0 px²`）。

<details>
<summary>🖼️ `dlc_pro_retouch` 実測比較を見る（自動顔回避 / チーク保護分離 / .cube 精度検証）</summary>

| 意味認識アンカー＆自動顔回避（赤→青） | `--face-aware` 同色衣服の誤強調抑制 | 33³ `.cube` 往復検証（5× 差分） |
| :---: | :---: | :---: |
| ![Semantic Debug](docs/dlc_retouch_semantic_debug.png) | ![Face-Aware Compare](docs/dlc_retouch_face_aware.png) | ![Cube Round-Trip](docs/dlc_retouch_cube_verify.png) |

</details>

---

## 3 ステップ導入（約 1 分で起動）

> **最小要件**：動作中のローカル ComfyUI ＋ SDXL / Illustrious / NoobAI / Anima 系チェックポイント 1 つ。**Ollama・クラウド API・ControlNet・Camie-Tagger v2・FaceDetailer はすべて任意（未導入でもエラーなく動作）です。**

1. **軽量な Python 依存パッケージ 3 つのみ導入**（PyTorch 追加不要・約 5 秒）：
   ```bash
   python -m pip install -r requirements.txt
   ```
2. **ComfyUI フォルダとチェックポイントを自動検出して設定生成**：
   ```bash
   python Qwen_Prompt_Helper.py --doctor --write-config
   ```
   *(モデル名はすべて `"auto"` 自動スキャンに対応。個別指定したい場合のみ `models.example.json` を `models.json` にコピーしてください。)*
3. **ComfyUI とワークベンチを起動**：
   - ComfyUI を起動（リアルタイムプレビュー用に `--preview-method auto` 推奨）
   - **Windows 独立ウィンドウ**：`一键启动_桌面独立窗口.bat` をダブルクリック
   - **Windows ブラウザ版**：`一键启动_浏览器版.bat` をダブルクリック
   - **macOS（Apple Silicon M1–M4 MPS）**：`一键启动_Mac.command` をダブルクリック、または `bash start_studio.sh`
   - **Linux**：`bash start_studio.sh`

*(Claude Code / Cursor / Antigravity / Codex にリポジトリを渡し、`docs/AI_SETUP_GUIDE.md` を読ませて自動セットアップさせることも可能です。)*

### 最小構成の `studio_config.json`

```json
{
  "comfy_root": "../ComfyUI",
  "comfy_url": "http://127.0.0.1:8188",
  "checkpoint_name": "auto",
  "prediction_type": "auto"
}
```

---

## 依存コンポーネントと任意拡張一覧

| コンポーネント | 必須？ | 役割 | 未導入時の挙動 |
| --- | --- | --- | --- |
| **ComfyUI ＋ 任意の SDXL / NoobAI / IL / Anima モデル** | **必須** | 画像生成バックエンド | UI のプロンプト編成・資産管理自体は利用可能 |
| **Camie-Tagger v2 (ONNX CPU)** | 任意（推奨） | VRAM 消費ゼロの参考画像タグ抽出・ドラッグで自動カード作成 | 手動タグ入力・プリセット選択は通常通り動作 |
| **ControlNet Union SDXL ＋ `comfyui_controlnet_aux` (DWPose)** | 任意 | 「構図ロック」時の OpenPose / Depth 制御および骨格自動抽出 | ControlNet を自動スキップして通常生成 |
| **ComfyUI-Impact-Pack (`FaceDetailer`)** | 任意 | 2K 精細モード時の自動顔ディテール補正 | 通常の 2K アップスケールへ安全にフォールバック |
| **OpenAI 互換クラウド API またはローカル Ollama** | **完全任意** | 右ペイン AI アシスタント（自然言語リライト・VLM 視覚診断） | 左側の 0 秒編成・ComfyUI 生成には一切影響なし |

---

## 詳細リファレンス（クリックで展開）

<details>
<summary>⌨️ ショートカットキー一覧（Windows / macOS）</summary>

| キー | 機能 |
| --- | --- |
| `Ctrl + Enter` / `Cmd + Enter` | ComfyUI で画像生成を実行 |
| `Space` 長押し（ワークベンチ） | 生成画像と参考画像をリアルタイム比較 |
| `←` / `→`（ワークベンチ） | 下部の履歴フィルムストリップを切替 |
| `Ctrl + K` / `Cmd + K` | グローバル Spotlight 検索を開く |
| `Ctrl + \` / `Cmd + \` | 左ナビゲーションサイドバーを開閉 |
| `Alt + ←` / `Alt + →` | ページ履歴の戻る／進む |
| `Alt + U` / `Option + U` | ComfyUI・Ollama の VRAM 常駐モデルを一括解放 |
| `Alt + B` / `Option + B` | プライバシー遮蔽幕（ボスキー）のオン／オフ |

</details>

<details>
<summary>🔌 内蔵ゼロ依存 MCP サーバー (`studio_mcp.py` · 15 ツール)</summary>

Claude Desktop / Cursor / Antigravity / Codex / Cherry Studio の MCP 設定に以下を追加してください（Python 標準ライブラリのみで動作）：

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

内蔵 15 ツール（詳細は [docs/AI_DIY_GUIDE.md](docs/AI_DIY_GUIDE.md)）：
- **状態・参照**：`studio_health` · `studio_get_schema` · `studio_list_loras` · `studio_list_assets`
- **資産操作**：`studio_add_character` · `studio_add_wardrobe` · `studio_add_pose` · `studio_add_scene` · `studio_add_style` · `studio_update_asset` · `studio_delete_asset`
- **生成・出力**：`studio_assemble_prompt` · `studio_generate_image` · `studio_bind_preview` · `studio_export_pack`

</details>

<details>
<summary>🧩 コミュニティ拡張市場・Git 不要の投稿・オンライン差分更新</summary>

- **コミュニティ拡張市場（Plan B）**：「拡張と DLC → 🌐 コミュニティ市場」から `community_registry.json` を閲覧し、SHA-256 検証＋SSRF 対策付きでワンクリック導入可能。
- **Git 不要のワンクリック投稿（Plan A）**：エクスポート画面の脱敏投稿ボタンからローカルパスを自動除去して `.zip` を作成し、GitHub Actions 自動検証付きの Issue 投稿フォームへ直接遷移。
- **アプリ内お知らせ ＆ 差分パッチ更新**：サイドバーのバージョン表示からリリースノート確認・`announcements.json` お知らせ受信・ローカル設定を保持したままの 1 クリック差分更新が可能。

</details>

---

## ディレクトリ構成

| ファイル / フォルダ | 説明 |
| --- | --- |
| `Qwen_Prompt_Helper.py` + `studio_packs.py` | 8199 バックエンド本体と `packs/` 拡張ローダー（`--doctor` / `/api/schema`） |
| `studio_mcp.py` | 標準ライブラリ製 MCP サーバー（15 ツール） |
| `studio_web/` | Studio v2 マルチページ UI（概要 / ワークベンチ / ブロック / 画廊 / 4 資産館） |
| `assets/` | キャラ / 衣装 / ポーズ / DWPose 骨格 / 3D 図鑑 / 画風プレビュー画像群 |
| `data/` | コアプリセット JSON ライブラリ群と Danbooru タグ辞書 `selected_tags.csv` |
| `docs/` | 画面デモ素材・[AI DIY ガイド](docs/AI_DIY_GUIDE.md)・[AI 自動導入ガイド](docs/AI_SETUP_GUIDE.md)・[プロンプト手引き](docs/NoobAI_Danbooru_提示词手册.md)・[Roadmap](docs/ROADMAP.md) |
| `packs/` | ホットプラグ拡張ディレクトリ（公開版には `README.md` と `_example_pack/` のみ同梱） |
| `scripts/` + `.github/` | Windows / macOS 分割リリース生成スクリプト・自動リリース Workflow・検証 CI |
| `*.example.json` + `announcements.json` + `community_registry.json` | 設定・モデル・サンプルキャラ雛形、アプリ内お知らせ・コミュニティ市場インデックス |

---

## クレジット・ライセンス

- **企画・アーキテクチャ**：[lingning0806](https://github.com/lingning0806)
- **AI 協同開発**：**Google Antigravity (Gemini)**、**[OpenAI (GPT/Codex)](https://github.com/apps/chatgpt-codex-connector)**
- **ライセンス**：[MIT License](LICENSE)
