# Konstellation Atelier (Anime Prompt Studio · 8199)

<p align="center">
  <img src="https://img.shields.io/badge/version-v3.0.0-5b8def?style=flat-square" alt="v3.0.0" />
  <img src="https://img.shields.io/badge/ComfyUI-SDXL%20%7C%20NoobAI%20%7C%20Illustrious%20%7C%20Anima-e5c687?style=flat-square" alt="ComfyUI Models" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20MPS%20%7C%20Linux-2ea44f?style=flat-square" alt="Platform" />
  <img src="https://img.shields.io/badge/UI-ZH%20%7C%20EN%20%7C%20JA-8957e5?style=flat-square" alt="Trilingual UI" />
  <img src="https://img.shields.io/badge/MCP-15%20Built--in%20Tools-f0883e?style=flat-square" alt="MCP Server" />
  <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="MIT License" />
</p>

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong> · <a href="README_JA.md">日本語</a>
</p>

<p align="center">
  <a href="https://www.bilibili.com/video/BV1Wpywz3EfD/">🎬 Video Walkthrough (Bilibili)</a> · <a href="https://github.com/lingning0806/Anime_Prompt_Studio/releases/tag/v3.0.0">📦 Download v3.0.0 Release</a>
</p>

A **100% local, zero-VRAM-resident anime darkroom workbench for ComfyUI** (supporting **SDXL, Illustrious, NoobAI-XL V-Pred, and Anima DiT**) with an optional standalone desktop window mode. It auto-detects your local ComfyUI checkpoints and LoRAs and requires **zero LLM / Ollama setup** to assemble prompts and render immediately—turning Danbooru tagging, OC consistency, multi-character anti-bleed, and visual asset libraries into a cohesive studio workflow.

<p align="center">
  <img src="docs/demo_overview.gif" alt="Konstellation Atelier Studio Tour" width="920" />
</p>

<details>
<summary>📸 View all 4 HD (1440×900) Screenshots (Workbench / Block Composer / Dashboard / Styles)</summary>

| Studio v2 Darkroom Workbench (`workbench.html`) | Scratch-Style Block Prompt Composer (`composer.html`) |
| :---: | :---: |
| ![Workbench](docs/preview_workbench.png) | ![Block Composer](docs/preview_composer.png) |
| **Studio Dashboard & Live Telemetry (`index.html`)** | **Visual Style & Recipe Gallery (`assets/styles.html`)** |
| ![Dashboard](docs/preview_overview.png) | ![Styles Gallery](docs/preview_styles.png) |

</details>

---

**v3.0.0 · Library**　Save a recipe from the gallery, recreate an image or retouch one character. Open Library to inspect ComfyUI workflows, render storyboards and export a comic page. [Guide in Chinese](docs/creator_guide.md)

## Why Konstellation Atelier · Feature Overview

### 1. Studio v2 Darkroom Workbench · 0s Assembly & Outfit-Swap Presets
- **Cascading Loadout Bar + Instant Assembly**: Pick character, outfit, pose, scene, and style to compile Danbooru prompts in 0s. Hit `Ctrl/Cmd+Enter` to render with live ComfyUI step progress & latent previews, `1:1` zoom, hold `Space` to compare reference images, and browse history with `←/→`.
- **⭐ Full Loadout Presets & "Outfit-Swap Apply"**: Save entire creative recipes and apply them either **in full** or via **Outfit-Swap Apply** (keeps your active character identity locked while swapping outfit, pose, scene, and style in one click).
- **Creator Ergonomics**: Built-in prompt version stack (`v1/v2/...` undo), one-click negative-prompt corrective pills (fix hands / remove animal ears / remove glasses, etc.), `Ctrl+K` Spotlight search, `Alt+U` VRAM unload, and `Alt+B` privacy curtain.

### 2. Zero-VRAM Dual-Character 4-Way Positioning & Anti-Bleed Zoning
- Supports **Solo / Duo (FF · FM · MM `2boys` auto-adapted from character genders or manually overridden) / Multi** modes.
- Offers 4 layouts (`Left/Right`, `Right/Left`, `Front/Back`, `Back/Front`) powered by soft-feathered ComfyUI `ConditioningSetMask` 3-layer regional isolation to prevent hair/eye/outfit color bleed with **zero extra VRAM**.

### 3. Scratch-Style Visual Block Prompt Composer (`composer.html`)
- Visualizes raw tag strings as color-coded drag-and-drop blocks with per-block weight sliders, A/B mute toggles, reusable mini-preset bundles, and two-way sync with the main workbench.
- Live **CLIP 75-token bucket estimation** keeps your core subject inside the highest-attention window.

### 4. Four Visual Asset Galleries · Image-to-Card Extraction · PNG Metadata Gallery
- **Characters / Wardrobe / Poses / Styles**: Full visual CRUD and preview binding. Characters auto-discover local LoRAs; Wardrobe supports stackable outerwear, legwear, tattoos, battle-damage, and fantasy modifiers.
- **Turn Images into Reusable Assets**: Use **`🔄 Scan History`** to extract outfits from past renders into wardrobe cards; Poses include **153+ 3D pose atlas references**, **`📐 Show Skeletons`** toggle, and drag-and-drop automatic DWPose skeleton extraction.
- **Output Gallery (`gallery.html`)**: Scans `ComfyUI/output` by folder, reads embedded PNG workflow prompts/seed/resolution, and sends any render back to the workbench in one click.

### 5. 🩺 Zero-Setup Diagnostics & 1-Click Model/Node Installer
- Open **Setup & Downloads** from any page to check ComfyUI, checkpoints, 2K upscaler/FaceDetailer, Camie v2, ControlNet Union, and custom nodes.
- Built-in login-free starter downloads (`NoobAI-XL V-Pred 1.0`, `Animagine XL 4.0`, etc.) with **HTTP Range resume**, optional **`hf-mirror` acceleration**, and 1-click ComfyUI node installation.

### 6. ✨ Dual-Mode AI Assistant (0-VRAM Cloud API / Offline Ollama) & Built-in MCP Server
- **Optional AI Assistant**: Switch seamlessly between **OpenAI-compatible 0-VRAM Cloud APIs** (Gemini / DeepSeek / SiliconFlow / OpenRouter / OpenAI / LM Studio) and local offline Ollama for natural-language prompt editing, multi-turn refinement + rulebooks, **VLM visual diagnosis**, and Camie+VLM dual-engine denoising with smart VRAM handoff.
- **Official REST Schema (`/api/schema`) + Pure-Stdlib MCP Server (`studio_mcp.py`)**: Ships with **15 built-in MCP tools** so Claude Desktop, Cursor, Antigravity, Codex, or Cherry Studio can manage assets, render test images, bind previews, and export `.zip` packs via natural language.

### 7. 🌐 Cross-Platform · Trilingual UI · Community Pack Ecosystem
- **Windows / macOS (Apple Silicon M1–M4 MPS) / Linux** native support (Anima DiT automatically avoids MPS FP8 errors on Apple Silicon; macOS shortcuts match physical `e.code` keys).
- Instant **`中 / EN / 日`** UI switching in the top-left bar (auto-detects browser locale on first visit).
- **Portable `.zip` Extension Packs**: One-click export/hot-plug import, in-app **🌐 Community Marketplace** (SHA-256 + anti-SSRF), **Zero-Git Sanitize & Submit**, in-app announcements, and 1-click incremental patch updates that preserve your local configs.

### 8. 🎨 Official Optional DLC: `dlc_pro_retouch` v1.0.0 (SFW · 0-VRAM Color & Semantic Composer)
Download **`DLC_Pro_Retouch_v1.0.0.zip`** from [GitHub Release (`dlc-pro-retouch-v1.0.0`)](https://github.com/lingning0806/Anime_Prompt_Studio/releases/tag/dlc-pro-retouch-v1.0.0) and hot-import it in **Extensions & DLC** to unlock **Pro Retouch** (CPU-only, 0 VRAM; gracefully falls back when `ultralytics`/weights are absent):
- **Scene-Aware Blush-Keep LUTs & Face-Aware Isolation**: 5 presets (`warm_indoor_blush`, `warm_indoor_soft`, `neon_rosy_keep`, plus darkroom baselines) with optional CPU face/eye masking to avoid boosting same-hue peach garments.
- **33³ Standard `.cube` 3D LUT Export**: Pure `float32` pipeline compatible with DaVinci Resolve, Premiere, and FFmpeg `lut3d` (verified round-trip `MAE = 0.0992 / 255`, `PSNR = 58.03 dB`).
- **Commercial Inset Composer with Semantic Avoidance**: Full-bleed hero + floating white-matted insets + narrow bottom eye strip with optional YOLO `auto_crop: "eyes" | "face"` and automatic bubble face-avoidance (`65,000 px² → 0 px²`).

<details>
<summary>🖼️ Preview `dlc_pro_retouch` benchmarks (Face-Avoidance / Face-Aware Blush / .cube Round-Trip)</summary>

| Semantic Anchors & Auto Face-Avoidance | `--face-aware` Same-Hue Garment Isolation | 33³ `.cube` Round-Trip (5× Diff) |
| :---: | :---: | :---: |
| ![Semantic Debug](docs/dlc_retouch_semantic_debug.png) | ![Face-Aware Compare](docs/dlc_retouch_face_aware.png) | ![Cube Round-Trip](docs/dlc_retouch_cube_verify.png) |

</details>

---

## 3-Step Quick Start (~1 Minute)

> **Minimum Requirement**: A working local ComfyUI installation + any 1 SDXL / Illustrious / NoobAI / Anima checkpoint. **Ollama, Cloud API, ControlNet, Camie-Tagger v2, and FaceDetailer are all optional.**

1. **Install 3 lightweight Python dependencies** (no PyTorch required, ~5s):
   ```bash
   python -m pip install -r requirements.txt
   ```
2. **Auto-detect your ComfyUI folder & checkpoints**:
   ```bash
   python Qwen_Prompt_Helper.py --doctor --write-config
   ```
   *(All model slots default to `"auto"` scanning. Copy `models.example.json` to `models.json` only if you want explicit overrides.)*
3. **Start ComfyUI and launch the studio**:
   - Start ComfyUI (add `--preview-method auto` for live blurry-to-sharp preview frames)
   - **Windows Desktop Window**: double-click `一键启动_桌面独立窗口.bat`
   - **Windows Browser**: double-click `一键启动_浏览器版.bat`
   - **macOS (Apple Silicon M1–M4 MPS)**: double-click `一键启动_Mac.command` or run `bash start_studio.sh`
   - **Linux**: run `bash start_studio.sh`

*(Or point Claude Code / Cursor / Antigravity / Codex at this repo and ask it to follow `docs/AI_SETUP_GUIDE.md`.)*

### Minimal `studio_config.json`

```json
{
  "comfy_root": "../ComfyUI",
  "comfy_url": "http://127.0.0.1:8188",
  "checkpoint_name": "auto",
  "prediction_type": "auto"
}
```

---

## Dependency & Optional Nodes Checklist

| Component | Required? | Purpose | Fallback if Not Installed |
| --- | --- | --- | --- |
| **ComfyUI + any SDXL / IL / NoobAI / Anima checkpoint** | **Required** | Image rendering backend | UI still runs for prompt building & asset management |
| **Camie-Tagger v2 (ONNX CPU)** | Optional (Recommended) | 0-VRAM reference tagging & drag-image-to-create character/outfit/pose cards | Manual tagging & presets work normally |
| **ControlNet Union SDXL + `comfyui_controlnet_aux` (DWPose)** | Optional | OpenPose / Depth lock & automatic skeleton extraction | Automatically skipped; renders cleanly without errors |
| **ComfyUI-Impact-Pack (`FaceDetailer`)** | Optional | Automatic face refinement during 2K upscale mode | Gracefully falls back to standard 2K upscale |
| **OpenAI-Compatible Cloud API or Local Ollama** | **Strictly Optional** | Right-side AI Assistant tab (natural-language rewrite, multi-turn refine, VLM visual diagnosis) | Zero impact on 0-second prompt assembly & ComfyUI rendering |

---

## Reference Details (Expandable)

<details>
<summary>⌨️ Keyboard Shortcuts (Windows / macOS)</summary>

| Shortcut | Action |
| --- | --- |
| `Ctrl + Enter` / `Cmd + Enter` | Generate image via ComfyUI |
| Hold `Space` (Workbench canvas) | Compare generated image with reference image |
| `←` / `→` (Workbench canvas) | Step through recent output filmstrip |
| `Ctrl + K` / `Cmd + K` | Open global Spotlight search (pages & all assets) |
| `Ctrl + \` / `Cmd + \` | Toggle left navigation sidebar |
| `Alt + ←` / `Alt + →` | Navigate back / forward |
| `Alt + U` / `Option + U` | One-click unload ComfyUI & Ollama models from VRAM |
| `Alt + B` / `Option + B` | Toggle frosted-glass privacy curtain (Boss Key) |

</details>

<details>
<summary>🔌 Built-in Zero-Dependency MCP Server (`studio_mcp.py` · 15 Tools)</summary>

Add to Claude Desktop / Cursor / Antigravity / Codex / Cherry Studio (pure Python stdlib, no extra packages):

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

15 built-in tools (see [docs/AI_DIY_GUIDE.md](docs/AI_DIY_GUIDE.md)):
- **Inspect**: `studio_health` · `studio_get_schema` · `studio_list_loras` · `studio_list_assets`
- **Manage Assets**: `studio_add_character` · `studio_add_wardrobe` · `studio_add_pose` · `studio_add_scene` · `studio_add_style` · `studio_update_asset` · `studio_delete_asset`
- **Generate & Pack**: `studio_assemble_prompt` · `studio_generate_image` · `studio_bind_preview` · `studio_export_pack`

</details>

<details>
<summary>🧩 Community Marketplace, Zero-Git Submission & Incremental Patch Updates</summary>

- **Community Marketplace (Plan B)**: Open **Extensions & DLC → Community Marketplace** to browse `community_registry.json` with category filters, SHA-256 verification, strict HTTPS anti-SSRF downloads, and 1-click hot-plug install.
- **Zero-Git Submission (Plan A)**: Click **"Sanitize, Pack & Submit to Community"** in the export modal to strip local paths, validate compliance, generate a portable `.zip`, and open a pre-filled GitHub Issue validated by GitHub Actions.
- **In-App Announcements & Incremental Updates**: Click the sidebar version pill for bilingual Markdown release notes, repo-backed `announcements.json` notices, and 1-click incremental patch updates that preserve `studio_config.json`, `characters.json`, and private `packs/` (plus Unix `+x` permissions).

</details>

---

## Project Structure

| File / Folder | Description |
| --- | --- |
| `Qwen_Prompt_Helper.py` + `studio_packs.py` | 8199 backend server & hot-pluggable `packs/` loader (`--doctor`, `/api/schema`) |
| `studio_mcp.py` | Pure-stdlib MCP server (15 built-in tools) |
| `studio_web/` | Studio v2 multi-page frontend (Dashboard / Workbench / Composer / Gallery / 4 Asset Galleries) |
| `assets/` | Preview thumbnails, DWPose skeletons & 3D pose atlas assets |
| `data/` | Core preset JSON libraries (characters / wardrobe / poses / scenes / styles) & `selected_tags.csv` |
| `docs/` | UI tour media, [AI DIY Guide](docs/AI_DIY_GUIDE.md), [AI Setup Guide](docs/AI_SETUP_GUIDE.md), [Prompt Manual](docs/NoobAI_Danbooru_提示词手册.md) & [Roadmap](docs/ROADMAP.md) |
| `packs/` | Hot-pluggable extension packs (public repo ships `README.md` + `_example_pack/` only) |
| `scripts/` + `.github/` | Split Windows/macOS-Linux release packager, auto-release workflow & validation CI |
| `*.example.json` + `announcements.json` + `community_registry.json` | Config/model/starter character templates, in-app notices & community marketplace index |

---

## Credits & License

- **Creator & Architecture**: [lingning0806](https://github.com/lingning0806)
- **AI Co-Development**: **Google Antigravity (Gemini)** and **[OpenAI (GPT/Codex)](https://github.com/apps/chatgpt-codex-connector)**
- **License**: Released under the [MIT License](LICENSE).
