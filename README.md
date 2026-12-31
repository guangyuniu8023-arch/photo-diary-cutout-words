# photo-diary-cutout-words (照片日记 · 画面里的词)

In-app Agent skill: vertical 3:4 editorial photo diary video (`720×960`, 30fps, 21.47s MP4 for 4 photos; 1–N photos supported at 1 page per photo) featuring cycling pastel-vivid solid top cards (`#78cfdc` / `#f0cf4f` / `#6fa8dc` / `#f0cf4f`), word-by-word clean regular sans-serif English diary sentences (`#10101b`, `Inter-Regular.ttf`) with a blinking cursor, and 6 crisp rectangular photo tiles progressively punched out of the bottom photograph and embedded inline inside the text.

- **Effect ID**: `diary`
- **Output**: MP4 `720×960` · 30fps · 21.47s (or configurable `seconds_per_page`)
- **In-App Compliant**: 100% offline deterministic rendering (Python stdlib + Pillow + NumPy + ffmpeg), bundled OFL fonts (`Inter-Regular.ttf` for clean pure-English default, `NotoSansSC-Bold.ttf` for explicit Chinese fallback), zero external APIs or runtime downloads.

## Quick Usage

See [SKILL.md](SKILL.md) for the full in-app execution contract and [references/params.md](references/params.md) for all JSON parameters.

```bash
python3 scripts/render.py --out outputs --config-json '{"sources": ["p1.jpg", "p2.jpg", "p3.jpg", "p4.jpg"], "texts": ["First diary line.", "Second diary line.", "Third diary line.", "Fourth diary line."]}'
```

## License

MIT (see [LICENSE](LICENSE); bundled fonts licensed under SIL OFL 1.1 in `assets/fonts/OFL.txt`).
