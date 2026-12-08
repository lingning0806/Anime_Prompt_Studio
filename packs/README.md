# Anime Prompt Studio · Extension Packs (`packs/`)

This directory holds **hot-pluggable extension packs** loaded automatically by `studio_packs.py` at runtime.

- The public GitHub repository ships with starter assets plus this `README.md` and `_example_pack/`.
- Any custom pack folder placed under `packs/<your_pack_id>/` (ignored by `.gitignore`) can extend:
  - **Characters / OCs** (`characters.json`, including NoobAI-XL & Anima LoRA names, trigger headers, and `extra_neg`)
  - **Libraries** (`wardrobe_ext.json`, `poses_ext.json`, `scenes_ext.json`, `styles_ext.json`, `char_presets_ext.json`)
  - **Dynamic Studios & Presets** (`studios.json`: extra tattoo/cutout/species presets, modifier sub-schemas, expression options, male partner FX, custom interaction/cross-section studios, curated full loadout presets, and Scratch composer snippets)
  - **Prompt Guards** (`guards.json`: extra duo-entanglement keywords, personal-mark anti-bleed keywords, trigger aliases)
  - **Local Assets** (`pose_skeletons/*.png` and `assets/*`, automatically served via `/pose_skeleton/` and `/api/packs/asset/<pack_id>/`)

## Installing a Custom Extension Pack

1. Unzip or clone the pack folder into `packs/<pack_id>/` so `packs/<pack_id>/manifest.json` exists.
2. Restart the 8199 workbench server (`一键启动_桌面独立窗口.bat` / `一键启动_浏览器版.bat` / `start_studio.sh`).
3. Refresh the browser (`Ctrl + F5`). Any pack-provided presets, libraries, and studio tabs appear automatically.
