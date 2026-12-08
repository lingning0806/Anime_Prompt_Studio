# 星映 · Konstellation Atelier (Anime Prompt Studio · 8199)

[简体中文](README.md) | [English](README_EN.md) | **日本語**

**ComfyUI（SDXL / Illustrious / NoobAI-XL V-Pred / Anima DiT）** 向けの、完全ローカル・VRAM 常駐ゼロのアニメ調創作ワークベンチです（独立デスクトップウィンドウ起動対応）。ローカルのチェックポイントと LoRA を自動検出し、**LLM / Ollama なしでも 0 秒でプロンプトを組み立てて即座に画像生成**できます。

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

## 3 ステップ導入（約 1 分で起動）

> **最小要件**：動作中のローカル ComfyUI ＋ SDXL / Illustrious / NoobAI / Anima 系チェックポイント 1 つ。**Ollama・ControlNet・Camie-Tagger v2・FaceDetailer はすべて任意（未導入でもエラーなく動作）です。**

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
   - **macOS（Apple Silicon M1–M4 MPS 対応）**：`一键启动_Mac.command` をダブルクリック、または `bash start_studio.sh`（Anima は MPS で自動的に FP8 を回避）
   - **Linux**：`bash start_studio.sh`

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

## 依存ノード・任意拡張チェックリスト

| コンポーネント | 必須？ | 役割 | 未導入時の挙動 |
| --- | --- | --- | --- |
| **ComfyUI ＋ 任意の SDXL/IL/NoobAI/Anima モデル** | **必須** | 画像生成バックエンド | 未起動でもプロンプト編集・資産管理 UI は利用可能 |
| **Camie-Tagger v2 (ONNX CPU)** | 任意（推奨） | VRAM 消費 0 のタグ逆引き、画像ドロップでキャラ/衣装/ポーズ自動登録 | 手動入力・プリセット選択は通常通り動作 |
| **ControlNet Union SDXL ＋ `comfyui_controlnet_aux` (DWPose)** | 任意 | OpenPose / Depth 構図固定と骨格自動抽出 | ControlNet を自動スキップして通常生成 |
| **ComfyUI-Impact-Pack (`FaceDetailer`)** | 任意 | 2K モード時の顔ディテール自動補正 | 標準 2K アップスケールに自動フォールバック |
| **OpenAI 互換クラウド API またはローカル Ollama** | **完全任意** | 右パネルの AI アシスタント（自然言語生成・対話修正・画像診断）；VRAM 消費 0 のクラウド API（Gemini / DeepSeek / OpenRouter / OpenAI / LM Studio）とオフライン Ollama をワンクリック切替 | 0 秒即時組立と ComfyUI 生成には一切影響なし |

---

## 主な機能（v2.1.1）

- **📢 アプリ内お知らせ＆Markdown 更新履歴**：サイドバー下部からリポジトリお知らせ（`announcements.json`）と更新通知を自動取得。バージョン表示をクリックしていつでも多言語対応の更新履歴・手動更新チェックを開けます。

- **日中英 3 言語 UI ワンクリック切替**：左上の `中 / EN / 日` ボタンで即時切替（初回はブラウザ言語を自動判定）。
- **🩺 ゼロ知識環境診断＆ワンクリック導入センター**：サイドバーやトップから不足モデル・ノードを一括診断し、`NoobAI-XL V-Pred 1.0` / `Animagine XL 4.0`・2K 拡大/顔補正・Camie v2・ControlNet Union（レジューム対応）や ComfyUI ノードをワンクリック導入。
- **Studio v2 3 ペイン暗室ワークベンチ**：トップバーのマルチ階層装備ピッカー、折りたたみサイドバー、`Ctrl+Enter` 即時生成、`Space` 長押し参考画像比較、`Ctrl+K` グローバル検索、`Alt+U` ワンクリック VRAM 解放。
- **VRAM 追加消費ゼロの 2 人領域分割マスク**：ソロ / 二人（女×2・男女・男×2 をキャラ性別から自動判定・手動指定可）/ 複数人対応、`主左/副右`・`主前/副後` の 4 配置を ComfyUI `ConditioningSetMask` で色移り防止。
- **Scratch 風ブロックプロンプト調合台 (`composer.html`)**：ドラッグ＆ドロップ、個別ウェイト調整、A/B ミュート比較、CLIP 75-token 見積り。
- **低コスト DIY ＋ ポータブル `.zip` 拡張パック**：
  - ローカル `ComfyUI/models/loras/` の自動リスト化、参考画像ドロップによる外見・衣装・DWPose 骨格の自動登録；
  - キャラクター / 衣装 / ポーズ / 画風の追加・編集・削除に完全対応；
  - カスタム資産のワンクリック `.zip` 書き出し＆ドラッグ＆ドロップ熱読込（`packs/<pack_id>/manifest.json`）。
- **公式 REST Schema (`/api/schema`) ＋ ゼロ依存 MCP サーバー (`studio_mcp.py`)**：
  - Python 標準ライブラリのみで動作する 15 ツール搭載 MCP サーバー。Claude Desktop / Cursor / Antigravity / Codex / Cherry Studio から自然言語でアセット追加・試作生成・サムネイル登録・`.zip` 書き出しが可能（詳細は `AI_DIY_GUIDE.md`）。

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

---

## クレジット・ライセンス

- **発起人・アーキテクチャ**：[lingning0806](https://github.com/lingning0806)
- **AI 共同開発**：**Google Antigravity (Gemini)**
- **ライセンス**：[MIT License](LICENSE) のもとで公開されています。
