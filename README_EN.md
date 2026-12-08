# Konstellation Atelier (Anime Prompt Studio · 8199)

[简体中文](README.md) | **English** | [日本語](README_JA.md)

A **100% local, zero-VRAM-resident anime creation workbench for ComfyUI** (supporting SDXL, Illustrious, NoobAI-XL V-Pred, and Anima DiT). It auto-detects your local ComfyUI checkpoints and LoRAs, and requires **zero LLM / Ollama setup** to assemble prompts and render immediately.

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

> **60-Second Workflow Highlights**
> 1. `00–15s` — Pick character, outfit, pose & style in the cascading top bar (`0s` instant prompt assembly)
> 2. `15–35s` — Hit `Ctrl+Enter` with live ComfyUI step progress & latent preview stream
> 3. `35–50s` — Drag a reference image to auto-extract appearance/outfit/DWPose skeleton cards
> 4. `50–60s` — Install community packs in 1 click or control the studio from Claude / Cursor / Antigravity via `studio_mcp.py`

---

## 3-Step Quick Start (~1 Minute)

> **Minimum Requirement**: A working local ComfyUI installation + any 1 SDXL / Illustrious / NoobAI / Anima checkpoint. **Ollama, ControlNet, Camie-Tagger v2, and FaceDetailer are all optional.**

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
   - **macOS (Apple Silicon M1–M4 MPS supported)**: double-click `一键启动_Mac.command` or run `bash start_studio.sh` (Anima automatically avoids MPS FP8 incompatibility)
   - **Linux**: run `bash start_studio.sh`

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
| **ComfyUI + any SDXL/IL/NoobAI/Anima checkpoint** | **Required** | Image rendering backend | UI still runs for prompt building & asset management |
| **Camie-Tagger v2 (ONNX CPU)** | Optional (Recommended) | 0-VRAM reference tagging & drag-image-to-create character/outfit/pose cards | Manual tagging & presets work normally |
| **ControlNet Union SDXL + `comfyui_controlnet_aux` (DWPose)** | Optional | OpenPose / Depth lock & automatic skeleton extraction | Automatically skipped; renders cleanly without errors |
| **ComfyUI-Impact-Pack (`FaceDetailer`)** | Optional | Automatic face refinement during 2K upscale mode | Gracefully falls back to standard 2K upscale |
| **OpenAI-Compatible Cloud API or Local Ollama** | **Strictly Optional** | Right-side AI Assistant tab (natural-language rewrite, multi-turn refine, visual diagnosis); switch between 0-VRAM Cloud API (Gemini / DeepSeek / OpenRouter / OpenAI / LM Studio) and offline Ollama | Zero impact on 0-second prompt assembly & ComfyUI rendering |

---

## Key Features (v2.1.1)

- **📢 In-App Announcements & Markdown Release Notes**: The sidebar bottom card fetches repository announcements (`announcements.json`) and patch updates automatically; click the version pill anytime for language-aware Markdown changelogs and manual update checks.

- **Studio v2 3-Pane Darkroom Workbench**: Cascading loadout topbar, collapsible left control dock, sticky `Ctrl+Enter` generate CTA, center hero canvas (`1:1` zoom, hold `Space` to compare reference, filmstrip `←`/`→`), `Ctrl+K` global Spotlight search, and `Alt+U` one-click VRAM/RAM model unload.
- **🩺 Zero-Setup Diagnostics & 1-Click Model/Node Installer**: Click **Setup & Downloads** from any page to check missing prerequisites and 1-click download starter checkpoints (`NoobAI-XL V-Pred 1.0`, `Animagine XL 4.0`), 2K upscaler/face detector, Camie v2, ControlNet Union ProMax (with HTTP Range resume & `hf-mirror` toggle), or install optional ComfyUI custom nodes.
- **Zero-VRAM Dual-Character 4-Way Regional Masking**: Solo / Duo (auto-adapting FF / FM / MM `2boys` from character genders or manual override) / Multi modes with `Left/Right` & `Front/Back` soft-feathered ComfyUI `ConditioningSetMask` anti-bleed isolation.
- **Scratch-Style Block Prompt Composer (`composer.html`)**: Drag-and-drop color-coded blocks, per-block weight sliders, A/B mute toggles, and live CLIP 75-token bucket estimation.
- **Low-Friction Visual DIY + Portable `.zip` Extension Packs**:
  - Auto-lists your local `ComfyUI/models/loras/`; drag an image to auto-extract character appearance, pure outfits, or DWPose skeletons;
  - Full Add / Edit / Delete support across Characters, Wardrobe, Poses, and Styles;
  - **One-click Export/Import `.zip`** extension packs inside the Extensions & DLC manager (`packs/<pack_id>/manifest.json`).
- **Trilingual UI (`ZH / EN / JA`)**: One-click language switcher in the top-left bar (auto-detects browser locale on first visit and persists across all pages).
- **Official REST Schema (`/api/schema`) + Zero-Dependency MCP Server (`studio_mcp.py`)**:
  - Pure Python stdlib MCP server (`15` built-in tools) — connect Claude Desktop, Cursor, Antigravity, Codex, or Cherry Studio to add assets, assemble prompts, render test images, bind previews, and export `.zip` packs via natural language (see `AI_DIY_GUIDE.md`).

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

## Credits & License

- **Creator & Architecture**: [lingning0806](https://github.com/lingning0806)
- **AI Co-Author**: **Google Antigravity (Gemini)**
- **License**: Released under the [MIT License](LICENSE).
