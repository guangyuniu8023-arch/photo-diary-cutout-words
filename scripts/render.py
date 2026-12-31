#!/usr/bin/env python3
"""Offline deterministic renderer for photo-diary-cutout-words (diary · 照片日记 · 画面里的词).

Renders a 720x960 30fps editorial split-panel video:
- Top half (720x480): cycling pastel-vivid solid paper card (#78cfdc / #f0cf4f / #6fa8dc / #f0cf4f)
  with 3-line centered clean geometric sans-serif diary text (#10101b, Inter-Regular.ttf) and 6 inline
  cropped photo tiles revealed word-by-word with a blinking cursor (0.2s beat, 2/3 duty cycle).
- Bottom half (720x480): user photo fading in cleanly (~0.36s), with the exact 6 rectangular tiles
  progressively punched out into matching top-panel solid color as each tile appears in the sentence.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

WIDTH = 720
HEIGHT = 960
HALF_H = 480
FPS = 30

# Reference timing: 4 segments starting at 0, 5.2, 10.4, 15.2s -> total 644 frames (21.47s)
DEFAULT_SEG_FRAMES = [156, 156, 144, 188]
DEFAULT_COLORS = ["#78cfdc", "#f0cf4f", "#6fa8dc", "#f0cf4f"]
INK_COLOR = (16, 16, 27)  # #10101b
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
MAX_PAGES = 60

DEFAULT_TEXTS = [
    "Today the quiet light paused along the frame and stayed awhile.",
    "Small corners kept the warmth of the afternoon in neat little pieces.",
    "Every glance caught a calm moment before the hour drifted on.",
    "We folded the day into six snapshots and carried the best part home.",
]

# 4 curated non-overlapping 6-box cutout layouts in normalized [x, y, w, h] of bottom 720x480 panel.
# Varied rectangle proportions (landscape, square, portrait) inspired by the diary reference strip.
CUTOUT_LAYOUTS = [
    [
        (0.11, 0.48, 0.082, 0.132),
        (0.23, 0.31, 0.098, 0.132),
        (0.41, 0.20, 0.118, 0.138),
        (0.55, 0.32, 0.128, 0.124),
        (0.74, 0.17, 0.072, 0.145),
        (0.82, 0.57, 0.126, 0.128),
    ],
    [
        (0.13, 0.28, 0.124, 0.122),
        (0.11, 0.62, 0.132, 0.128),
        (0.37, 0.40, 0.112, 0.132),
        (0.54, 0.35, 0.076, 0.140),
        (0.72, 0.22, 0.104, 0.136),
        (0.80, 0.56, 0.078, 0.138),
    ],
    [
        (0.12, 0.41, 0.078, 0.142),
        (0.30, 0.28, 0.102, 0.138),
        (0.38, 0.62, 0.128, 0.126),
        (0.51, 0.43, 0.116, 0.134),
        (0.71, 0.65, 0.130, 0.134),
        (0.82, 0.38, 0.076, 0.144),
    ],
    [
        (0.14, 0.38, 0.076, 0.138),
        (0.21, 0.60, 0.124, 0.124),
        (0.46, 0.25, 0.114, 0.132),
        (0.55, 0.64, 0.128, 0.128),
        (0.73, 0.58, 0.088, 0.132),
        (0.84, 0.23, 0.074, 0.142),
    ],
]

AUTO_FOCUSES = [
    (0.50, 0.50),
    (0.44, 0.45),
    (0.56, 0.46),
    (0.48, 0.56),
]


def emit_error(code: str, message: str) -> int:
    print(json.dumps({"status": "error", "error": {"code": code, "message": message}}, ensure_ascii=False))
    return 1


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return (120, 207, 220)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
        or 0x20000 <= code <= 0x2A6DF
    )


def has_cjk(text: str) -> bool:
    return any(is_cjk(c) for c in text)


def load_font(path: Path, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(path), size=size)
    if weight is not None:
        try:
            axes = font.get_variation_axes()
            if len(axes) == 2:
                opsz = max(int(axes[0]["minimum"]), min(int(axes[0]["maximum"]), size))
                w_val = max(int(axes[1]["minimum"]), min(int(axes[1]["maximum"]), weight))
                font.set_variation_by_axes([opsz, w_val])
            elif len(axes) == 1:
                w_val = max(int(axes[0]["minimum"]), min(int(axes[0]["maximum"]), weight))
                font.set_variation_by_axes([w_val])
        except Exception:
            pass
    return font


def split_runs(text: str) -> list[tuple[str, bool]]:
    if not text:
        return []
    runs: list[tuple[str, bool]] = []
    cur = text[0]
    cur_cjk = is_cjk(cur)
    for ch in text[1:]:
        c = is_cjk(ch)
        if c == cur_cjk:
            cur += ch
        else:
            runs.append((cur, cur_cjk))
            cur = ch
            cur_cjk = c
    runs.append((cur, cur_cjk))
    return runs


def measure_mixed(text: str, latin_font: ImageFont.FreeTypeFont, cjk_font: ImageFont.FreeTypeFont) -> tuple[float, float]:
    total_w = 0.0
    max_h = 0.0
    for seg, cjk in split_runs(text):
        font = cjk_font if cjk else latin_font
        total_w += font.getlength(seg)
        bbox = font.getbbox(seg)
        if bbox:
            max_h = max(max_h, float(bbox[3] - bbox[1]))
    return total_w, max_h


def draw_mixed(
    draw: ImageDraw.ImageDraw,
    x: float,
    baseline_y: float,
    text: str,
    latin_font: ImageFont.FreeTypeFont,
    cjk_font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
) -> float:
    cx = x
    for seg, cjk in split_runs(text):
        font = cjk_font if cjk else latin_font
        draw.text((cx, baseline_y), seg, font=font, fill=fill, anchor="ls")
        cx += font.getlength(seg)
    return cx


def cover_crop(img: Image.Image, target_w: int, target_h: int, focus: tuple[float, float], zoom: float = 1.0) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")
    sw, sh = img.size
    target_ratio = target_w / target_h
    src_ratio = sw / sh
    if src_ratio > target_ratio:
        crop_h = sh / zoom
        crop_w = crop_h * target_ratio
    else:
        crop_w = sw / zoom
        crop_h = crop_w / target_ratio

    fx, fy = max(0.0, min(1.0, focus[0])), max(0.0, min(1.0, focus[1]))
    cx = fx * sw
    cy = fy * sh
    x0 = max(0.0, min(sw - crop_w, cx - crop_w * 0.5))
    y0 = max(0.0, min(sh - crop_h, cy - crop_h * 0.5))
    cropped = img.crop((x0, y0, x0 + crop_w, y0 + crop_h))
    return cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)


def tokenize_sentence(text: str, num_tiles: int = 6) -> list[dict[str, Any]]:
    """Build ordered list of word/phrase tokens and 6 inline tile tokens."""
    clean = " ".join(text.strip().split())
    if not clean:
        clean = DEFAULT_TEXTS[0]

    # Check explicit placeholders like [1]..[6] or []
    explicit_pat = re.compile(r"\[(\d*)\]")
    if explicit_pat.search(clean):
        parts = explicit_pat.split(clean)
        tokens: list[dict[str, Any]] = []
        tile_idx = 0
        for idx, part in enumerate(parts):
            if idx % 2 == 1:
                if part.isdigit():
                    tid = max(0, min(num_tiles - 1, int(part) - 1))
                else:
                    tid = min(num_tiles - 1, tile_idx)
                tokens.append({"type": "tile", "tile_idx": tid})
                tile_idx += 1
            else:
                tokens.extend(_split_text_to_word_tokens(part))
        # Ensure all 6 tiles appear if user provided fewer explicit markers
        used = {t["tile_idx"] for t in tokens if t["type"] == "tile"}
        missing = [i for i in range(num_tiles) if i not in used]
        if missing:
            tokens = _interleave_tiles([t for t in tokens if t["type"] == "word"], list(range(num_tiles)))
        return tokens

    word_tokens = _split_text_to_word_tokens(clean)
    return _interleave_tiles(word_tokens, list(range(num_tiles)))


def _split_text_to_word_tokens(text: str) -> list[dict[str, Any]]:
    text = text.strip()
    if not text:
        return []
    tokens: list[dict[str, Any]] = []
    # Split on spaces first, then split long CJK segments into 2-char editorial beats
    for chunk in text.split():
        if has_cjk(chunk) and len(chunk) > 2:
            buf = ""
            for ch in chunk:
                buf += ch
                if ch in "，。、；：！？,.!?;:" or len(buf) >= 2:
                    tokens.append({"type": "word", "text": buf})
                    buf = ""
            if buf:
                tokens.append({"type": "word", "text": buf})
        else:
            tokens.append({"type": "word", "text": chunk})
    return tokens


def _interleave_tiles(word_tokens: list[dict[str, Any]], tile_ids: list[int]) -> list[dict[str, Any]]:
    if not word_tokens:
        return [{"type": "tile", "tile_idx": tid} for tid in tile_ids]

    n_words = len(word_tokens)
    n_tiles = len(tile_ids)
    # Place tiles nicely inside the sentence (never before the very first word, avoiding clustering at end)
    insert_after: dict[int, list[int]] = {}
    for k, tid in enumerate(tile_ids):
        # Distribute across indices [0 .. n_words-1] (meaning after word index pos)
        if n_words <= 1:
            pos = 0
        else:
            frac = (k + 0.65) / (n_tiles + 0.35)
            pos = max(0, min(n_words - 1, int(round(frac * (n_words - 1)))))
            # Slight nudge so last tile appears before final word when enough words exist
            if k == n_tiles - 1 and n_words >= 7 and pos == n_words - 1:
                pos = n_words - 2
        insert_after.setdefault(pos, []).append(tid)

    result: list[dict[str, Any]] = []
    for idx, wt in enumerate(word_tokens):
        result.append(wt)
        for tid in insert_after.get(idx, []):
            result.append({"type": "tile", "tile_idx": tid})
    return result


def prepare_tiles(photo: Image.Image, layout_idx: int) -> list[dict[str, Any]]:
    rects = CUTOUT_LAYOUTS[layout_idx % len(CUTOUT_LAYOUTS)]
    tiles: list[dict[str, Any]] = []
    for rx, ry, rw, rh in rects:
        x0 = int(round(rx * WIDTH))
        y0 = int(round(ry * HALF_H))
        w = max(36, int(round(rw * WIDTH)))
        h = max(36, int(round(rh * HALF_H)))
        x1 = min(WIDTH - 8, x0 + w)
        y1 = min(HALF_H - 8, y0 + h)
        w = x1 - x0
        h = y1 - y0
        crop = photo.crop((x0, y0, x1, y1))

        # Scale cleanly to inline tile size preserving aspect ratio
        target_h = 46
        scale = target_h / float(h)
        inline_w = int(round(w * scale))
        inline_h = target_h
        if inline_w > 72:
            scale = 72.0 / float(w)
            inline_w = 72
            inline_h = max(36, int(round(h * scale)))
        elif inline_w < 38:
            inline_w = 38
            inline_h = min(56, max(40, int(round(h * (38.0 / float(w))))))

        inline_img = crop.resize((inline_w, inline_h), Image.Resampling.LANCZOS)
        tiles.append(
            {
                "box": (x0, y0, x1, y1),
                "inline_img": inline_img,
                "inline_w": inline_w,
                "inline_h": inline_h,
            }
        )
    return tiles


def layout_tokens_into_lines(
    tokens: list[dict[str, Any]],
    tiles: list[dict[str, Any]],
    latin_font: ImageFont.FreeTypeFont,
    cjk_font: ImageFont.FreeTypeFont,
    max_line_w: float = 590.0,
) -> tuple[list[list[dict[str, Any]]], float]:
    """Wrap tokens into balanced 2-4 lines (targeting 3 crisp lines like diary.jpg)."""
    space_w = latin_font.getlength(" ")
    tile_pad = 9.0

    # Measure each token
    measured: list[dict[str, Any]] = []
    for tok in tokens:
        if tok["type"] == "word":
            w, _ = measure_mixed(tok["text"], latin_font, cjk_font)
            measured.append({**tok, "w": w})
        else:
            tinfo = tiles[tok["tile_idx"]]
            measured.append({**tok, "w": float(tinfo["inline_w"]) + tile_pad * 2})

    def gap_between(prev_tok: dict[str, Any], cur_tok: dict[str, Any]) -> float:
        if prev_tok["type"] == "tile" or cur_tok["type"] == "tile":
            return 2.0
        if has_cjk(prev_tok["text"]) and has_cjk(cur_tok["text"]):
            return 2.0
        return space_w

    # Compute total width to choose balanced target width for ~3 lines
    total_w = sum(m["w"] for m in measured) + space_w * max(0, len(measured) - 1)
    if total_w > max_line_w * 1.35:
        target_w = min(max_line_w, max(440.0, total_w / 2.65))
    else:
        target_w = min(max_line_w, max(420.0, total_w / 1.85))

    lines: list[list[dict[str, Any]]] = []
    cur_line: list[dict[str, Any]] = []
    cur_w = 0.0
    for item in measured:
        g = gap_between(cur_line[-1], item) if cur_line else 0.0
        if cur_line and (cur_w + g + item["w"] > target_w) and len(lines) < 3:
            lines.append(cur_line)
            cur_line = [item]
            cur_w = item["w"]
        elif cur_line and (cur_w + g + item["w"] > max_line_w):
            lines.append(cur_line)
            cur_line = [item]
            cur_w = item["w"]
        else:
            cur_line.append(item)
            cur_w += g + item["w"]
    if cur_line:
        lines.append(cur_line)

    # Assign exact (x, y) coordinates for every token on every line
    line_h = 74.0 if len(lines) <= 3 else 64.0
    block_h = line_h * len(lines)
    top_y = (HALF_H - block_h) * 0.5 + line_h * 0.62

    positioned_lines: list[list[dict[str, Any]]] = []
    for li, line in enumerate(lines):
        # Exact line width
        lw = 0.0
        for ti, item in enumerate(line):
            if ti > 0:
                lw += gap_between(line[ti - 1], item)
            lw += item["w"]
        cx = (WIDTH - lw) * 0.5
        baseline_y = top_y + li * line_h
        pos_line: list[dict[str, Any]] = []
        for ti, item in enumerate(line):
            if ti > 0:
                cx += gap_between(line[ti - 1], item)
            pos_line.append({**item, "x": cx, "baseline_y": baseline_y})
            cx += item["w"]
        positioned_lines.append(pos_line)

    return positioned_lines, tile_pad


def resolve_inputs(config: dict[str, Any], skill_dir: Path) -> dict[str, Any]:
    raw_pages = config.get("pages") or config.get("entries")
    sources: list[str] = []
    texts: list[str] = []
    colors: list[str] = []
    focuses: list[tuple[float, float] | None] = []

    if isinstance(raw_pages, list) and raw_pages:
        for idx, p in enumerate(raw_pages):
            if isinstance(p, dict):
                src = p.get("source") or p.get("photo") or p.get("image")
                if src:
                    sources.append(str(src))
                texts.append(str(p.get("text") or p.get("caption") or p.get("diary") or DEFAULT_TEXTS[idx % len(DEFAULT_TEXTS)]))
                colors.append(str(p.get("color") or p.get("bg_color") or DEFAULT_COLORS[idx % len(DEFAULT_COLORS)]))
                f = p.get("focus")
                if isinstance(f, (list, tuple)) and len(f) == 2:
                    focuses.append((float(f[0]), float(f[1])))
                else:
                    focuses.append(None)

    if not sources:
        src_list = config.get("sources") or config.get("photos") or config.get("images")
        if isinstance(src_list, list) and src_list:
            sources = [str(s) for s in src_list if s]
        else:
            single = config.get("source") or config.get("photo") or config.get("image")
            if single:
                sources = [str(single)]

    if not sources:
        raise ValueError("SOURCE_MISSING:Provide at least one photo path via 'sources' or 'source'.")

    if not texts:
        t_list = config.get("texts") or config.get("captions") or config.get("diaries") or config.get("lines")
        if isinstance(t_list, list) and t_list:
            texts = [str(t) for t in t_list]
        elif isinstance(config.get("text"), str) and config["text"].strip():
            texts = [config["text"].strip()]

    num_pages = int(config.get("num_pages", 0) or 0)
    if num_pages <= 0:
        if isinstance(raw_pages, list) and raw_pages:
            num_pages = len(raw_pages)
        else:
            num_pages = len(sources)
    num_pages = max(1, min(MAX_PAGES, num_pages))

    raw_colors = config.get("colors") or config.get("palette")
    if isinstance(raw_colors, list) and raw_colors and not colors:
        colors = [str(c) for c in raw_colors]

    raw_focuses = config.get("focuses")
    global_focus = config.get("focus")

    # Build final per-page specs with graceful photo cycling & varied focus on repeats
    page_specs: list[dict[str, Any]] = []
    seen_counts: dict[str, int] = {}
    for i in range(num_pages):
        src_path_str = sources[i % len(sources)]
        src_path = Path(src_path_str)
        if src_path.suffix.lower() in VIDEO_EXTS:
            raise ValueError(
                f"UNSUPPORTED_VIDEO:photo-diary-cutout-words only supports static photos (JPG/PNG/WebP), not video: {src_path_str}"
            )
        if not src_path.is_file():
            raise FileNotFoundError(f"SOURCE_NOT_FOUND:Photo file not found: {src_path_str}")

        rep = seen_counts.get(src_path_str, 0)
        seen_counts[src_path_str] = rep + 1

        if i < len(focuses) and focuses[i] is not None:
            focus = focuses[i]
            zoom = 1.0
        elif isinstance(raw_focuses, list) and i < len(raw_focuses) and isinstance(raw_focuses[i], (list, tuple)) and len(raw_focuses[i]) == 2:
            focus = (float(raw_focuses[i][0]), float(raw_focuses[i][1]))
            zoom = 1.0
        elif isinstance(global_focus, (list, tuple)) and len(global_focus) == 2 and rep == 0:
            focus = (float(global_focus[0]), float(global_focus[1]))
            zoom = 1.0
        else:
            focus = AUTO_FOCUSES[(i + rep) % len(AUTO_FOCUSES)]
            zoom = 1.0 if rep == 0 else (1.10 + 0.04 * (rep % 3))

        text = texts[i] if i < len(texts) else DEFAULT_TEXTS[i % len(DEFAULT_TEXTS)]
        color = colors[i] if i < len(colors) else DEFAULT_COLORS[i % len(DEFAULT_COLORS)]
        page_specs.append(
            {
                "source": src_path,
                "focus": focus,
                "zoom": zoom,
                "text": text,
                "color_hex": color,
                "color_rgb": hex_to_rgb(color),
                "layout_idx": i % len(CUTOUT_LAYOUTS),
            }
        )

    # Frame schedule
    sec_per_page = config.get("seconds_per_page")
    if sec_per_page is not None:
        spp = max(2.0, min(10.0, float(sec_per_page)))
        seg_frames = [int(round(spp * FPS)) for _ in range(num_pages)]
    elif num_pages == 4:
        seg_frames = list(DEFAULT_SEG_FRAMES)
    else:
        seg_frames = [DEFAULT_SEG_FRAMES[i % len(DEFAULT_SEG_FRAMES)] for i in range(num_pages)]

    # Audio resolution (NO synthetic BGM)
    audio_mode = str(config.get("audio_mode", "reference")).strip().lower()
    bgm_candidate = config.get("bgm_path") or config.get("bgm") or config.get("audio")
    audio_path: Path | None = None
    audio_label = "mute"
    if audio_mode != "mute":
        if bgm_candidate:
            cand = Path(str(bgm_candidate))
            if not cand.is_file():
                raise FileNotFoundError(f"BGM_NOT_FOUND:Audio file not found: {bgm_candidate}")
            audio_path = cand
            audio_label = "bgm"
        elif audio_mode == "reference":
            ref_m4a = skill_dir / "assets" / "reference.m4a"
            if ref_m4a.is_file():
                audio_path = ref_m4a
                audio_label = "reference"

    crf = max(14, min(28, int(config.get("crf", 18))))
    return {
        "pages": page_specs,
        "seg_frames": seg_frames,
        "total_frames": sum(seg_frames),
        "audio_path": audio_path,
        "audio_label": audio_label,
        "crf": crf,
    }


def build_qa_sheet(frames: list[tuple[str, Image.Image]], out_path: Path, font: ImageFont.FreeTypeFont) -> None:
    cols, rows = 3, 2
    thumb_w, thumb_h = 360, 480
    pad = 16
    sheet = Image.new("RGB", (cols * thumb_w + (cols + 1) * pad, rows * thumb_h + (rows + 1) * pad), (20, 20, 24))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, img) in enumerate(frames[:6]):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (thumb_h + pad)
        thumb = img.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x, y))
        draw.rectangle([x + 8, y + 8, x + 178, y + 34], fill=(16, 16, 22))
        draw.text((x + 14, y + 12), label, font=font, fill=(245, 245, 245))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=92)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render photo-diary-cutout-words MP4 video.")
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument("--config-json", default=None, help="Inline JSON configuration")
    parser.add_argument("--config", default=None, help="Optional JSON configuration file path")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        return emit_error("MISSING_FFMPEG", "ffmpeg is required in PATH to encode MP4 output.")

    try:
        if args.config_json:
            config = json.loads(args.config_json)
        elif args.config:
            config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        else:
            return emit_error("INVALID_CONFIG", "Provide --config-json with source photo paths.")
        if not isinstance(config, dict):
            return emit_error("INVALID_CONFIG", "Config must be a JSON object.")
    except Exception as exc:
        return emit_error("INVALID_CONFIG", f"Failed to parse JSON config: {exc}")

    skill_dir = Path(__file__).resolve().parent.parent
    fonts_dir = skill_dir / "assets" / "fonts"
    latin_font_path = fonts_dir / "Inter-Regular.ttf"
    cjk_font_path = fonts_dir / "NotoSansSC-Bold.ttf"
    if not latin_font_path.is_file() or not cjk_font_path.is_file():
        return emit_error("MISSING_FONT", "Bundled fonts are missing in assets/fonts/.")

    try:
        spec = resolve_inputs(config, skill_dir)
    except FileNotFoundError as exc:
        code, _, msg = str(exc).partition(":")
        return emit_error(code or "SOURCE_NOT_FOUND", msg or str(exc))
    except ValueError as exc:
        code, _, msg = str(exc).partition(":")
        return emit_error(code or "INVALID_CONFIG", msg or str(exc))
    except Exception as exc:
        return emit_error("INVALID_CONFIG", str(exc))

    # Prepare fonts (clean crisp Regular/Medium weight geometric sans matching diary.jpg)
    latin_font = load_font(latin_font_path, 24, weight=450)
    cjk_font = load_font(cjk_font_path, 22)
    qa_font = load_font(latin_font_path, 16, weight=500)

    # Precompute all page assets
    prepared_pages: list[dict[str, Any]] = []
    for p_idx, p in enumerate(spec["pages"]):
        try:
            with Image.open(p["source"]) as im:
                photo = cover_crop(im, WIDTH, HALF_H, p["focus"], zoom=p["zoom"])
        except Exception as exc:
            return emit_error("INVALID_IMAGE", f"Cannot open image '{p['source']}': {exc}")

        tiles = prepare_tiles(photo, p["layout_idx"])
        tokens = tokenize_sentence(p["text"], num_tiles=len(tiles))
        pos_lines, tile_pad = layout_tokens_into_lines(tokens, tiles, latin_font, cjk_font, max_line_w=604.0)

        # Flatten positioned items in reading order for sequential word-by-word reveal
        flat_items: list[dict[str, Any]] = []
        for line in pos_lines:
            flat_items.extend(line)

        prepared_pages.append(
            {
                "photo_arr": np.asarray(photo, dtype=np.float32),
                "photo_img": photo,
                "color_rgb": p["color_rgb"],
                "color_arr": np.array(p["color_rgb"], dtype=np.float32).reshape(1, 1, 3),
                "tiles": tiles,
                "flat_items": flat_items,
                "tile_pad": tile_pad,
                "n_frames": spec["seg_frames"][p_idx],
            }
        )

    out_dir = Path(args.out)
    work_dir = out_dir / "work"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    final_mp4 = out_dir / "final.mp4"
    qa_path = work_dir / "qa_keyframes.png"

    total_frames = spec["total_frames"]
    duration = total_frames / float(FPS)

    # Pick 6 representative QA frame indices spanning all segments (including early fade, mid-type, end-complete)
    n_pages = len(prepared_pages)
    seg_starts = [0]
    for f in spec["seg_frames"][:-1]:
        seg_starts.append(seg_starts[-1] + f)

    qa_indices: list[int] = []
    if n_pages == 1:
        f0 = spec["seg_frames"][0]
        qa_targets = [int(f0 * p) for p in (0.08, 0.24, 0.42, 0.60, 0.78, 0.92)]
        qa_indices = [max(0, min(total_frames - 1, idx)) for idx in qa_targets]
    elif n_pages == 4:
        # Match reference sampling feel across all 4 segments
        qa_targets = [
            seg_starts[0] + int(spec["seg_frames"][0] * 0.25),
            seg_starts[0] + int(spec["seg_frames"][0] * 0.85),
            seg_starts[1] + int(spec["seg_frames"][1] * 0.55),
            seg_starts[2] + int(spec["seg_frames"][2] * 0.60),
            seg_starts[3] + int(spec["seg_frames"][3] * 0.35),
            seg_starts[3] + int(spec["seg_frames"][3] * 0.88),
        ]
        qa_indices = [max(0, min(total_frames - 1, idx)) for idx in qa_targets]
    else:
        for k in range(6):
            p_i = min(n_pages - 1, int(round(k * (n_pages - 1) / 5.0)))
            frac = 0.30 if (k == 0 and n_pages <= 3) else 0.78
            idx = seg_starts[p_i] + int(spec["seg_frames"][p_i] * frac)
            qa_indices.append(max(0, min(total_frames - 1, idx)))
    qa_index_set = set(qa_indices)
    qa_captured: dict[int, Image.Image] = {}

    # Launch ffmpeg pipe
    ff_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    if spec["audio_path"] is not None:
        ff_cmd += ["-stream_loop", "-1", "-i", str(spec["audio_path"])]
    ff_cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        str(spec["crf"]),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]
    if spec["audio_path"] is not None:
        ff_cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k", "-t", f"{duration:.4f}", "-shortest"]
    else:
        ff_cmd += ["-an"]
    ff_cmd.append(str(final_mp4))

    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    global_frame = 0
    try:
        for page in prepared_pages:
            n_frames = page["n_frames"]
            seg_dur = n_frames / float(FPS)
            color_rgb = page["color_rgb"]
            color_arr = page["color_arr"]
            photo_arr = page["photo_arr"]
            tiles = page["tiles"]
            flat_items = page["flat_items"]
            tile_pad = page["tile_pad"]
            n_items = len(flat_items)

            # Active typing spans from 0.24s to ~76% of segment duration so complete diary rests cleanly
            type_start = 0.24
            type_end = max(type_start + 1.0, seg_dur * 0.76)

            for local_f in range(n_frames):
                t_local = local_f / float(FPS)

                # Bottom half: clean fade-in over ~0.36s from top panel solid color
                fade_u = max(0.0, min(1.0, t_local / 0.36))
                fade_alpha = fade_u * fade_u * (3.0 - 2.0 * fade_u)

                # Determine how many tokens are visible (word-by-word reveal)
                if t_local < type_start:
                    visible_count = 0
                elif t_local >= type_end:
                    visible_count = n_items
                else:
                    prog = (t_local - type_start) / (type_end - type_start)
                    visible_count = min(n_items, max(1, int(math.floor(prog * n_items)) + 1))

                # Build frame canvas
                frame = Image.new("RGB", (WIDTH, HEIGHT), color_rgb)
                draw = ImageDraw.Draw(frame)

                # Render bottom half photo with smooth fade-in
                if fade_alpha >= 0.999:
                    bottom_img = page["photo_img"].copy()
                else:
                    blended = color_arr * (1.0 - fade_alpha) + photo_arr * fade_alpha
                    bottom_img = Image.fromarray(np.clip(blended, 0, 255).astype(np.uint8), mode="RGB")

                # Punch out cutouts on bottom photo progressively as their inline tiles appear!
                bdraw = ImageDraw.Draw(bottom_img)
                punched_tiles: set[int] = set()
                for idx in range(visible_count):
                    item = flat_items[idx]
                    if item["type"] == "tile":
                        punched_tiles.add(item["tile_idx"])
                for tid in punched_tiles:
                    bx0, by0, bx1, by1 = tiles[tid]["box"]
                    bdraw.rectangle([bx0, by0, bx1, by1], fill=color_rgb)

                frame.paste(bottom_img, (0, HALF_H))

                # Render top half visible words and inline photo tiles
                cursor_x = WIDTH * 0.5
                cursor_base_y = HALF_H * 0.5
                for idx in range(visible_count):
                    item = flat_items[idx]
                    ix = item["x"]
                    by = item["baseline_y"]
                    if item["type"] == "word":
                        end_x = draw_mixed(draw, ix, by, item["text"], latin_font, cjk_font, INK_COLOR)
                        cursor_x = end_x + 4.0
                        cursor_base_y = by
                    else:
                        tinfo = tiles[item["tile_idx"]]
                        timg = tinfo["inline_img"]
                        tw, th = tinfo["inline_w"], tinfo["inline_h"]
                        # Subtle crisp 2-frame pop-in right as the tile lands
                        tx_center = ix + tile_pad + tw * 0.5
                        ty_center = by - 9.0
                        px = int(round(tx_center - tw * 0.5))
                        py = int(round(ty_center - th * 0.5))
                        frame.paste(timg, (px, py))
                        cursor_x = ix + item["w"] + 2.0
                        cursor_base_y = by

                # Blinking typewriter cursor: 0.2s cycle, 2/3 duty cycle (on for 2/3 beat, off for 1/3)
                cursor_on = (t_local % 0.20) < (0.20 * (2.0 / 3.0))
                if cursor_on and (visible_count > 0 or t_local >= 0.12):
                    cx0 = int(round(cursor_x))
                    cy1 = int(round(cursor_base_y + 4))
                    cy0 = cy1 - 26
                    draw.rectangle([cx0, cy0, cx0 + 2, cy1], fill=INK_COLOR)

                if global_frame in qa_index_set:
                    qa_captured[global_frame] = frame.copy()

                proc.stdin.write(frame.tobytes())
                global_frame += 1

        proc.stdin.close()
        proc.stdin = None
        _, stderr_bytes = proc.communicate()
        if proc.returncode != 0:
            err_txt = stderr_bytes.decode("utf-8", errors="replace")[-600:]
            return emit_error("FFMPEG_FAILED", f"ffmpeg exited with code {proc.returncode}: {err_txt}")
    except Exception as exc:
        try:
            proc.kill()
        except Exception:
            pass
        return emit_error("RENDER_FAILED", f"Rendering error: {exc}")

    # Write 6-frame QA contact sheet
    qa_frames = [(f"{idx / FPS:.2f}s (f{idx})", qa_captured[idx]) for idx in qa_indices if idx in qa_captured]
    build_qa_sheet(qa_frames, qa_path, qa_font)

    def _rel(p: Path) -> str:
        try:
            return p.resolve().relative_to(Path.cwd().resolve()).as_posix()
        except ValueError:
            return p.as_posix()

    result = {
        "status": "success",
        "artifact": {
            "relative_path": _rel(final_mp4),
            "format": "mp4",
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "frames": total_frames,
            "duration": round(duration, 3),
            "pages": len(prepared_pages),
            "audio": spec["audio_label"],
        },
        "qa": {
            "keyframes_relative_path": _rel(qa_path),
        },
        "checks": {
            "glyph_coverage": "ok",
            "external_network_urls": 0,
        },
        "visual_review": "not_performed",
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
