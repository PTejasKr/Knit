# Knit Optional Extras (`extras/`)

These modules are **decoupled from Knit's lean core** (`scripts/`). They are **never imported or executed automatically** during normal renders — run them manually when needed, or install them into your agent CLI folders via:

```bash
# Windows
powershell -ExecutionPolicy Bypass -File install.ps1 -WithExtras

# macOS / Linux
./install.sh --with-extras
```

## Manual Commands

| Module | Purpose | Manual Invocation |
|---|---|---|
| `generate_images.py` | AI / procedural plates (`Nano Banana`, `Imagen`, `Fal`, `Wikimedia`, `procedural`) + Head-Tail continuity & OpenCV/LAB QA | `python extras/generate_images.py --storyboard my_demo/storyboard.json --qa-continuity` |
| `font_pairing.py` | Scan OS fonts, check contrast clashes, synthesize & save dynamic pairs to `modules/fonts.json` | `python extras/font_pairing.py --pair "Georgia+Calibri" --name corp --save --verify` |
| `color_grade.py` | Filmic Rec.709 LUT grading (`modules/color_science.json`) | `python extras/color_grade.py --input in.png --output out.png --profile editorial_noir` |
| `fetch_images.py` | Download Creative Commons / PD reference images from Wikimedia Commons | `python extras/fetch_images.py "search query" my_demo --count 3` |

## Opting In From `render_video.py`

- **Image generation:** pass `--with-image-gen` (or `--image-engine <backend>`). *(Upgrade note: `image_prompt`/`visual` scenes no longer trigger generation automatically without this flag.)*
- **Fal upload consent:** when using `FAL_KEY` / `fal.run`, uploads are **blocked by default** until you pass `--allow-fal-upload` (or set `KNIT_ALLOW_FAL_UPLOAD=1`, or answer `y` at an interactive prompt).
- **Color grading:** pass `--color-grade <profile>` (default is `none` — clean neutral Rec.709).
- **Custom/unlisted fonts:** pass a non-builtin `"font_pair"` or `"fonts"` map in `storyboard.json` (the 7 built-in pairings use zero extra imports).
