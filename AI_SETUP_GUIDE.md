# AI Agent Setup Guide — Anime Prompt Studio (8199) v2

> **Audience**: AI Coding Agents (Antigravity, Claude Code, Cursor, Codex, Windsurf, etc.) setting up this studio on Windows / macOS / Linux.

## Step 1: Install 3 Lightweight Dependencies

Prefer the user's existing ComfyUI Python environment (`venv/Scripts/python.exe`, `python_embeded/python.exe`, or `venv/bin/python`):

```bash
python -m pip install -r requirements.txt
```

## Step 2: Run Built-in Doctor & Auto-Configure

```bash
python Qwen_Prompt_Helper.py --doctor --write-config
```

Inspect the JSON output:
- `comfy_root_valid`: Should be `true`. If `false`, locate the user's ComfyUI directory (`main.py` + `models/`) and set `"comfy_root"` in `studio_config.json`.
- `checkpoint_recommended` & `prediction_mode`: Auto-detects `v_prediction` (for NoobAI-XL V-Pred) vs `eps` (for standard SDXL / Illustrious). Users never need to edit Python code.
- Missing LoRAs and missing `FaceDetailer` (ComfyUI-Impact-Pack) are automatically handled with graceful fallbacks.

## Step 3: Optional Models

1. **Camie-Tagger v2 (0-VRAM CPU Reverse Tagging)**:
   Place `camie-tagger-v2.onnx` and `camie-tagger-v2-metadata.json` from HuggingFace `Camais03/camie-tagger-v2` into `models/camie_tagger/`.
2. **ControlNet Union ProMax (Optional OpenPose / Depth Lock)**:
   Place `controlnet-union-sdxl-1.0-promax.safetensors` into `<COMFY_ROOT>/models/controlnet/` and install `comfyui_controlnet_aux`.
3. **Ollama Local LLM / VLM (Optional Chinese Rewrite & Visual Diagnosis)**:
   Install Ollama on `http://127.0.0.1:11434` and pull e.g. `gemma3:12b` or `qwen2.5vl:7b`.

## Step 4: Start ComfyUI & Studio

1. Recommend starting ComfyUI with `--preview-method auto` so live blurry-to-sharp WebSocket previews stream directly to the workbench canvas.
2. Start the studio backend:
   ```bash
   python Qwen_Prompt_Helper.py
   ```
3. Verify `/api/health`:
   ```bash
   curl --noproxy "*" http://127.0.0.1:8199/api/health
   ```
   Confirm `"comfy": true` and open `http://127.0.0.1:8199/workbench.html` (or run `一键启动_桌面独立窗口.bat` / `start_studio.sh`).
