---
name: photo-diary-cutout-words
description: 将用户上传的 1～N 张静态照片离线渲染为 3:4 竖版「照片日记 · 画面里的词」杂志分屏短视频（720×960、30fps H.264 MP4）。仅支持图片（支持单张或多张，1～N 张不限张数，每张生成 1 页约 5.2 秒挖空日记，4 张即原版 21.47 秒，不强制补页、四色纸板与 4 套挖空版式自动循环）。上半幅纯色卡面（#78cfdc / #f0cf4f / #6fa8dc / #f0cf4f）默认采用清透干净的无衬线常规体纯英文排版（Inter-Regular.ttf，#10101b，默认纯英文画面文案）配 0.2 秒闪烁光标逐词打出三行英文日记；下半幅原照柔淡入场，同步按序挖空 6 块矩形色块并将对应照片碎片嵌入上方句中。适用于单图或多图照片日记短视频，不支持视频素材、静图修图或无文字相册。
license: "MIT"
---

# 照片日记 · 画面里的词 / Photo Diary · Words in the Picture

**看图写日记短句 → 投放照片与完整 Skill 包 → 执行包内唯一固定脚本 → 私下验收 6 帧质检图 → 仅发布唯一最终 `.mp4`。**

本 Skill 完全离线运行（仅依赖 Python 标准库、`Pillow`、`NumPy` 与本地 `ffmpeg`，零联网、零额外装包），将用户上传的 **1～N 张静态照片**渲染为 720×960、30fps 的高清 H.264 `yuv420p` MP4 短视频（默认 `audio_mode: "reference"`：若提供 `bgm_path` 或随包存在参考音轨则混音，否则输出干净无声 MP4，严禁程序合成 BGM）。

- **输入规则**：**仅支持图片（JPG/PNG/WebP），不支持视频**（核心视觉需从下半幅静态照片直接挖出 6 块矩形碎片嵌回上方句子中）。**支持单张或多张，1～N 张不限张数**，每张照片默认生成 1 页挖空日记（1 张 ≈ 5.2 秒，3 张 ≈ 15.2 秒，4 张 ≈ 21.47 秒，N 张自动循环四色纸板与 4 套挖空版式，绝不强制补凑页数）。

---

## 执行流程

1. **看图定焦与原创日记文案（必做）**：
   - 接收用户上传的 **1～N 张静态照片**（JPG/PNG/WebP）。若缺少照片或误传视频，请提醒用户提供静态照片后再执行。
   - 逐张细看每张照片真实内容（主体、光线、动作、场景物件与情绪），确定对应焦点 `focuses`（如人像偏上 `[0.5, 0.42]`、手持物偏下 `[0.5, 0.56]`）。
   - **画面文字语言铁律**：画面内文字严格默认保持纯英文（与原片英文排版美学一致）：哪怕用户用中文发指令，画面里生成的全部文案也必须写自然、克制、贴合画面的英文，切勿自行写成中文以免违和；仅当用户明确要求「文字改成中文」或亲自给出指定中文词句时，才可使用中文。
   - **严禁照搬模板套话、编造画面未出现的天气或写幼稚贴标签文案**：
     - 必须依据每张照片里真实可见的细节，为 **每一张上传的照片** 各写 1 句自然、克制、有画面感的英文日记短句（传 N 张即写 N 句，每句约 8～14 个英文词，便于排成疏朗三行）；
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
     - 上下 50/50 齐平分割，上半幅纯色卡片（青/暖黄/天蓝/暖黄循环）饱和干净；
     - 黑色无衬线常规体英文日记（`Inter-Regular.ttf`）居中排布 2～3 行，轻盈锐利、无缺字方块、无行间重叠、无左右裁边，闪烁光标清晰可见；
     - 句中嵌入的 6 块矩形小图锐利清晰，与下半幅照片同步挖出的同色矩形缺口一一对应；
     - 下半幅照片淡入自然，主体焦点居中舒适，无异常旋转或拉伸变形，每页文案与对应照片高度契合。
   - 若某页构图偏移或句子过长导致拥挤，全任务最多做 **1 次**有依据的 JSON 修正（调焦或精简句长）并重跑同一命令，重新私下验收。

5. **仅发布唯一最终 `.mp4` 并收尾**：
   - 验收通过后，通过宿主媒体发布通道**仅发布唯一最终**的 `.mp4` 视频文件（`artifact.relative_path`）。
   - 若宿主工具将**读取列表与发布列表分开**，将最终 `.mp4` 相对路径同时原样填入两者，**严禁**将 `work/qa_keyframes.png` 或任何 `work/` 内部文件混入发布列表。
   - 发布完成后用简洁自然的中文告知用户成片已完成，不暴露沙箱路径、内部工具名或脚本文件名。

---

## 常用配置示例

```text
# 1. 单张照片 -> 直接生成 1 页精致挖空日记（约 5.2s，不强制重复补页）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/photo_diary' --config-json '{"sources": ["inputs/p1.jpg"], "texts": ["Knit sleeves, iced pink milk, and a tiny plush bunny hanging on for the walk."]}'

# 2. 四图完整照片日记（默认 21.47s 原版四段节奏，支持任意 1～N 张）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/photo_diary' --config-json '{"sources": ["inputs/p1.jpg", "inputs/p2.jpg", "inputs/p3.jpg", "inputs/p4.jpg"], "texts": ["Window light fell cleanly across the quiet avenue.", "Slow afternoon indoors before stepping back out.", "Evening breeze along the trees with warm company.", "Cream knit sleeves and a cold pink cup for the walk."]}'

# 3. 多图英文日记 + 自定义每页秒数与可选本地授权音频
python3 '<包相对路径>/scripts/render.py' --out 'outputs/photo_diary' --config-json '{"sources": ["inputs/p1.jpg", "inputs/p2.jpg", "inputs/p3.jpg"], "seconds_per_page": 4.5, "bgm_path": "inputs/bgm.m4a", "texts": ["Late afternoon light stretched slowly across the quiet street.", "A calm room holding the last amber glow before dusk.", "Folding the evening breeze into six tiny pieces of today."]}'
```

---

## 随包资源

- `scripts/render.py`：离线确定性照片日记分屏渲染与 `ffmpeg` H.264 管道编码脚本。
- `references/params.md`：完整 JSON 参数表、节奏配置与错误码说明。
- `assets/fonts/Inter-Regular.ttf`：上半幅清透现代的无衬线常规体英文日记主字体（默认纯英文排版）。
- `assets/fonts/NotoSansSC-Bold.ttf`：仅在用户明确指定中文文案时的字形兜底。
- `assets/fonts/OFL.txt`：随包字体 SIL Open Font License 1.1 授权文本。

---

## 停止准则

- 仅支持静态图片（1～N 张任意数量均可直接出片，绝不因张数少于 4 张或多于 8 张拒收）；若用户仅上传视频，说明本玩法需静态照片挖空并请其提供图片。
- 修正达到 1 次上限后仍未通过质检，或沙箱缺少 `ffmpeg`、媒体发布受阻时立即停止，用自然简洁的中文如实说明状态，**绝不发布缺陷视频**。
