# 参数与字段说明 · photo-diary-cutout-words

## 固定输出规格

- **画幅与分辨率**：`720 × 960`（3:4 竖屏，上下等分各 `720 × 480`）
- **帧率与默认时长**：`30 fps`，默认 4 段共 `644` 帧（`21.47` 秒，分段起点 `0 / 5.2 / 10.4 / 15.2` 秒）；也可通过 `seconds_per_page` 自定义每页时长
- **视频编码**：H.264（`libx264`）、`yuv420p`、`+faststart`、默认 `crf=18`
- **音频策略**：默认 `audio_mode: "reference"`（若提供 `bgm_path` 或包内存在 `assets/reference.m4a` 则混入音轨，否则输出干净无声 MP4 `-an`，严禁程序合成 BGM）
- **质检产物**：`<out>/work/qa_keyframes.png`（6 帧 2×3 联系表，仅私下验收，严禁对外发布）

## JSON 配置字段

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `sources` | `string[]` | 必填（兼容单图 `source`） | 1～N 张照片的沙箱相对路径；照片少于页数时自动循环并变换构图焦点与轻缩放，绝不报错 |
| `texts` | `string[]` | 4 段默认英文日记 | 每页对应的 1 句日记短文（兼容 `captions` / `diaries`）；支持中英混排，可选 `[1]`–`[6]` 或 `[]` 显式指定 6 块图块落位 |
| `focuses` | `[number, number][]` | 自动轮换 | 每页下半幅照片裁切焦点 `[fx, fy]`（0.0–1.0），兼容全局 `focus` |
| `colors` | `string[]` | `["#78cfdc", "#f0cf4f", "#6fa8dc", "#f0cf4f"]` | 每页上半幅纯色纸板及底图挖空颜色（青/暖黄/天蓝/暖黄循环） |
| `pages` | `object[]` | 可选 | 结构化逐页写法，每项支持 `source`、`text`、`focus`、`color` |
| `num_pages` | `integer` | `4`（1–8） | 总页数；未显式指定时默认 4 页 |
| `seconds_per_page` | `number` | 原版节奏 | 可选统一每页时长（2.0–10.0 秒）；不填时保持原片 `5.2 / 5.2 / 4.8 / 6.27s` 节奏 |
| `audio_mode` | `string` | `"reference"` | `"reference"`（优先 `bgm_path`，其次包内参考音频，否则静音）或 `"mute"`（强制静音） |
| `bgm_path` | `string` | 无 | 可选本地授权音频相对路径（兼容别名 `bgm` / `audio`） |
| `crf` | `integer` | `18` | H.264 压缩质量（14–28，越小越清晰） |

## stdout 返回结构

```json
{
  "status": "success",
  "artifact": {
    "relative_path": "outputs/photo_diary/final.mp4",
    "format": "mp4",
    "width": 720,
    "height": 960,
    "fps": 30,
    "frames": 644,
    "duration": 21.467,
    "pages": 4,
    "audio": "mute"
  },
  "qa": {
    "keyframes_relative_path": "outputs/photo_diary/work/qa_keyframes.png"
  },
  "checks": {
    "glyph_coverage": "ok",
    "external_network_urls": 0
  },
  "visual_review": "not_performed"
}
```

## 常见错误码与处置

- `INVALID_CONFIG`：检查 `--config-json` 是否为合法 JSON，英文撇号在 Shell 单引号中需转义为 `'\''`。
- `SOURCE_MISSING` / `SOURCE_NOT_FOUND` / `INVALID_IMAGE`：核对照片是否已投放到沙箱工作区且路径有效。
- `MISSING_FFMPEG` / `FFMPEG_FAILED`：沙箱缺少或无法执行 `ffmpeg`，停止任务并向用户如实说明。
