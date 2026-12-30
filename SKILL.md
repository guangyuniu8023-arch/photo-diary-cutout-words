---
name: photo-diary-cutout-words
description: 将用户上传的 1～N 张生活、旅行、人像或静物照片离线渲染为 3:4 竖版「照片日记 · 画面里的词」杂志分屏短视频（720×960、30fps、21.47 秒 H.264 MP4，支持自定义每页时长）。上半幅循环青/暖黄/天蓝/暖黄纯色卡面（#78cfdc / #f0cf4f / #6fa8dc / #f0cf4f），以复古等宽黑字（#10101b）配 0.2 秒闪烁光标逐词打出三行日记；下半幅原照柔淡入场，同步按序挖空 6 块矩形色块并将对应照片碎片嵌入上方句中。适用于多图或单图日记体短视频创作，不用于静图修图或无文字相册。
license: "MIT"
---

# 照片日记 · 画面里的词 / Photo Diary · Words in the Picture

**看图写日记短句 → 投放照片与完整 Skill 包 → 执行包内唯一固定脚本 → 私下验收 6 帧质检图 → 仅发布唯一最终 `.mp4`。**

本 Skill 完全离线运行（仅依赖 Python 标准库、`Pillow`、`NumPy` 与本地 `ffmpeg`，零联网、零额外装包），将 1～N 张用户照片渲染为 720×960、30fps、默认 21.47 秒的高清 H.264 `yuv420p` MP4 短视频（默认 `audio_mode: "reference"`：若提供 `bgm_path` 或随包存在参考音轨则混音，否则输出干净无声 MP4，严禁程序合成 BGM）。

---

## 执行流程

1. **看图定焦与原创日记文案（必做）**：
   - 兼容用户上传 **1～N 张**照片（JPG/PNG/WebP）。若缺少照片，请用户上传后再执行；若照片少于 4 张，脚本会自动循环并错开裁切焦点与微缩放，**绝不以张数不足拒收**。
   - 逐张细看照片真实内容（主体、光线、动作、场景物件与情绪），确定每页焦点 `focuses`（如人像偏上 `[0.5, 0.42]`、手持物偏下 `[0.5, 0.56]`）。
   - **严禁照搬模板套话、编造画面未出现的天气或写幼稚贴标签文案**：
     - 必须依据每张照片里真实可见的细节，撰写 4 句自然、克制、有画面感的日记短句（每句约 8～14 个英文词或 16～28 个中文字，便于排成疏朗三行）；
     - 若用户明确提供句子则原样保留；如希望某块图块落在句中指定位置，可用 `[]` 或 `[1]`–`[6]` 标记，否则脚本自动均匀穿插 6 块照片碎片。
   - 完整字段定义见[参数与字段说明](references/params.md)。

2. **投放素材与完整 Skill 包**：
   - 通过宿主文件投放能力，将全部用户照片与本 Skill 完整目录（含 `scripts/render.py` 与 `assets/fonts/`）投放到沙箱工作区，取得真实相对路径。
   - 严禁传入素材代号、远端 URL、外部绝对路径或 `..` 跨目录路径。

3. **执行唯一固定渲染命令**：
   - 在工作区根目录（`.`）执行唯一固定命令，仅替换相对路径与单行 JSON 参数：

```text
python3 '<包相对路径>/scripts/render.py' --out '<工作区内本次输出目录>' --config-json '<本次任务的 JSON 对象>'
```

   - **单引号转义规则**：外层使用单引号包裹路径与 JSON，JSON 内部统一使用双引号；若文案含英文撇号 `'`（如 `didn't`），在 Shell 层必须写作 `'\''`（严禁写作 `\'`）。
   - **硬性执行边界**：
     - 严禁在沙箱工作区现场编写或修改 Python/Shell/HTML 代码、另建临时 `.json` 文件、执行 `pip install`、联网下载字体或手工二次转码。
     - 本 Skill 只交付唯一 `.mp4` 视频，严禁交付交互 HTML 页面或网页卡片。

4. **按 stdout JSON 推进与私下视觉质检**：
   - 脚本退出码 `0` 时，`stdout` 输出单个 JSON，包含 `artifact.relative_path`（最终 MP4）与 `qa.keyframes_relative_path`（`work/qa_keyframes.png` 6 帧 2×3 联系表）。
   - **私下质检与发布严格隔离**：先用宿主文件查看能力**仅私下读取** `qa.keyframes_relative_path` 核验画面，切勿在质检阶段对外发布联系表。
   - **视觉验收门槛**：
     - 上下 50/50 齐平分割，上半幅四色纯色卡片（青/暖黄/天蓝/暖黄）饱和干净；
     - 黑色等宽打字机日记居中排布 2～3 行，无缺字方块、无行间重叠、无左右裁边，闪烁光标清晰可见；
     - 句中嵌入的 6 块矩形小图锐利清晰，与下半幅照片同步挖出的同色矩形缺口一一对应；
     - 下半幅照片淡入自然，主体焦点居中舒适，无异常旋转或拉伸变形。
   - 若某页构图偏移或句子过长导致拥挤，全任务最多做 **1 次**有依据的 JSON 修正（调焦或精简句长）并重跑同一命令，重新私下验收。

5. **仅发布唯一最终 `.mp4` 并收尾**：
   - 验收通过后，通过宿主媒体发布通道**仅发布唯一最终**的 `.mp4` 视频文件（`artifact.relative_path`）。
   - 若宿主工具将**读取列表与发布列表分开**，将最终 `.mp4` 相对路径同时原样填入两者，**严禁**将 `work/qa_keyframes.png` 或任何 `work/` 内部文件混入发布列表。
   - 发布完成后用简洁自然的中文告知用户成片已完成，不暴露沙箱路径、内部工具名或脚本文件名。

---

## 常用配置示例

```text
# 1. 四图完整照片日记（默认 21.47s 原版四段节奏，无外配乐时干净静音）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/photo_diary' --config-json '{"sources": ["inputs/p1.jpg", "inputs/p2.jpg", "inputs/p3.jpg", "inputs/p4.jpg"], "texts": ["Window light fell cleanly across the quiet avenue.", "Slow afternoon indoors before stepping back out.", "Evening breeze along the trees with warm company.", "Cream knit sleeves and a cold pink cup for the walk."]}'

# 2. 单图或双图也能流畅出片，并支持自定义每页秒数与中文日记
python3 '<包相对路径>/scripts/render.py' --out 'outputs/photo_diary' --config-json '{"sources": ["inputs/p1.jpg", "inputs/p2.jpg"], "seconds_per_page": 4.0, "texts": ["推开窗看见整条街慢慢亮起暮色。", "留住这一刻安安静静的房间与光影。", "把傍晚的风折进六块小小的画面里。", "手心的甜度刚好够走完回家的路。"]}'

# 3. 混入本地授权背景音乐（不填 bgm_path 且无参考音轨时默认干净无声）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/photo_diary' --config-json '{"sources": ["inputs/p1.jpg", "inputs/p2.jpg", "inputs/p3.jpg", "inputs/p4.jpg"], "bgm_path": "inputs/bgm.m4a", "texts": ["Morning light across the avenue.", "Quiet room before stepping out.", "Evening breeze beside the trees.", "Warm knit sleeves and an iced pink drink."]}'
```

---

## 随包资源

- `scripts/render.py`：离线确定性照片日记分屏渲染与 `ffmpeg` H.264 管道编码脚本。
- `references/params.md`：完整 JSON 参数表、节奏配置与错误码说明。
- `assets/fonts/CourierPrime-Bold.ttf`：上半幅打字机主标题等宽粗体字体。
- `assets/fonts/CourierPrime-Regular.ttf`：配套复古打字机常规字体。
- `assets/fonts/NotoSansSC-Bold.ttf`：简体中文离线无缝兜底字体。
- `assets/fonts/OFL.txt`：随包字体 SIL Open Font License 1.1 授权文本。

---

## 停止准则

- 任意数量（1～N 张）与纵横比的照片均可直接渲染出片，不因张数不足或构图紧凑拒绝用户素材。
- 修正达到 1 次上限后仍未通过质检，或沙箱缺少 `ffmpeg`、媒体发布受阻时立即停止，用自然简洁的中文如实说明状态，**绝不发布缺陷视频**。
