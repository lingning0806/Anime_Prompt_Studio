# NoobAI-XL V-Pred 1.0 × Danbooru 提示词操作手册（Qwen 实时外挂知识库）
> 本文件会被 `Qwen_Prompt_Helper.py` 每次生成时实时热加载。你可以随时增删词条或规则，保存即生效（无需重启）。

## 1. 核心输出铁律 (Strict Output Rules)
- Output ONLY canonical English Danbooru tags separated by commas on ONE single line.
- NEVER output Chinese characters, markdown, explanations, or section headers.
- NEVER write English prose sentences; always decompose ideas into crisp atomic Danbooru tags.
- Use `(tag:1.1)` or `(tag:1.15)` ONLY for 1–2 crucial focal actions/props that are easy to lose (e.g., `(shushing:1.15)`, `(pulling strap:1.1)`). Never overuse weights above `1.25`.

## 2. NoobAI-XL 黄金语序 (Golden Token Order — Front = Highest Weight)
Always arrange tags strictly in this 6-slot order:
1. **Framing & Camera**: `close-up`, `portrait`, `upper body`, `cowboy shot`, `full body`, `wide shot`, `from below`, `low angle`, `from above`, `high angle`, `dutch angle`, `from behind`, `profile`, `foreshortening`, `pov`
2. **Pose, Body & Hands**: `standing`, `sitting`, `kneeling`, `lying`, `on stomach`, `on back`, `leaning forward`, `leaning back`, `peeking`, `peeking out`, `arms behind back`, `crossed legs`, `wariza`, `chin rest`, `shushing`, `index finger raised to lips`, `pulling strap`, `strap slip`, `skirt lift`, `holding skirt`, `hair tucking`, `stretching`, `reaching towards viewer`, `hand on hip`
3. **Gaze & Expression**: `looking at viewer`, `looking back`, `looking away`, `looking down`, `looking up`, `looking to the side`, `eye contact`, `gentle smile`, `playful smile`, `smug`, `seductive smile`, `parted lips`, `light blush`, `one eye closed`, `half-closed eyes`, `expressionless`, `pout`
4. **Outfit, Fabric & Details**: `maid outfit`, `frills`, `apron`, `white one-piece swimsuit`, `off-shoulder`, `bare shoulders`, `collarbone`, `knit cardigan`, `oversized shirt`, `pleated skirt`, `pantyhose`, `thighhighs`, `zettai ryouiki`, `barefoot`, `garter straps`, `ribbon`, `choker`, `lace trim`, `translucent fabric`, `wet clothes`
5. **Scenery & Props**: `classroom`, `vintage cafe`, `ornate european bedroom`, `gothic mansion`, `library`, `bookshelves`, `seaside rocks`, `beach`, `sparkling ocean`, `rooftop`, `balcony`, `railing`, `rainy night`, `city lights`, `snowing`, `wooden floor`, `window`, `sheer curtains`, `chandelier`, `warm lamp`
6. **Lighting, Color Contrast & Optics**: `golden hour`, `warm sunset light`, `cool blue shadows`, `god rays`, `volumetric lighting`, `sunbeams`, `backlighting`, `rim light`, `tyndall effect`, `moonlight`, `neon lights`, `wet reflections`, `dust motes`, `floating particles`, `lens flare`, `depth of field`, `bokeh`, `cinematic lighting`, `chiaroscuro`

## 3. 高阶防崩与出片技巧 (Pro Techniques)
- **Dual-Hand Precision**: When two hands do different actions, name each action atomically (`shushing, index finger raised to lips, pulling strap`) instead of writing long sentences.
- **Avoid Pose-Camera Contradiction**:
  - Low-angle seated shots: pair `from below, low angle` with `sitting, leaning forward` or `crossed legs` for clear leg anatomy.
  - Back-view shots: pair `from behind` with `looking back, over shoulder` so the face remains visible.
- **Theatrical Lighting Separation**: Always pair a warm key light with cool ambient shadows (`warm sunset light, cool blue shadows, backlighting, rim light`) or moonlight with warm indoor lamp (`cool moonlight, warm indoor glow`).
- **Spatial Depth (No Flat Sticker Feel)**: Add foreground/background layers (`depth of field, bokeh, foreground blur, sheer curtains, dust motes`) so the subject sits naturally inside 3D space.
- **Texture & Skin Realism**: For sunlit/water/indoor glamour, include subtle physical cues (`collarbone`, `bare shoulders`, `water droplets`, `wet skin`, `wind`, `floating hair`, `flowing hair`) instead of vague words like "beautiful".

## 4. 常见中→英精准映射纠偏 (Anti-Prose Mapping)
- 仰拍 / 低机位 -> `from below, low angle` (NOT "low camera perspective")
- 俯拍 / 高机位 -> `from above, high angle`
- 膝上镜头 / 七分身 -> `cowboy shot`
- 探出半身 / 躲在石头后 -> `upper body, peeking, behind rock`
- 比嘘 / 食指放嘴前 -> `(shushing:1.15), index finger raised to lips`
- 拉低肩带 / 滑肩 -> `(pulling strap:1.1), strap slip, bare shoulders`
- 撩裙子 -> `skirt lift, holding skirt`
- 绝美逆光 / 丁达尔光 -> `backlighting, rim light, god rays, volumetric lighting`
- 眼神迷离 / 半眯眼 -> `half-closed eyes, bedroom eyes, parted lips`
- 飘逸长发被风吹 -> `wind, floating hair, hair blowing`
- 窗边光斑 / 浮尘 -> `dappled sunlight, window shadows, dust motes`
