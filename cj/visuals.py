"""Visual beats, in the grammar of "Swiss Motion Graphics" (International Typographic Style in
motion): a modular 12-column grid, one neo-grotesque typeface, ONE signal colour, flush-left giant
numerals next to tiny technical notes, grid rules, and snap/wipe entrances instead of fades.
Picked (from the Lemo-Opuscar style library) as the best fit for a text-heavy movie/show "hook -
stat - verdict" breakdown channel. Every beat is built from the title's OWN official TMDB art -
poster, backdrop or cast photo - sitting as the grid's "artifact" half of a spread. There is no
generic stock imagery anywhere in this pipeline: nothing on screen is unrelated to the title.

Two touches are borrowed from a second Lemo-Opuscar style, Halftone Dossier (a retro print case-file
look), to give the channel's closing verdict more punch: a halftone dot screen printed into the
shadows of every poster/backdrop still (so the art reads as "entertainment press", not a flat photo),
and a tilted, worn-ink "stamp" that slams onto the grid for the final verdict, carrying only a real
TMDB rating - never an invented opinion."""
import math
import random
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config, tmdb

W, H, FPS = config.W, config.H, config.FPS
M, GUT, COLS = config.MARGIN, config.GUTTER, config.GRID_COLS
COL_W = (W - 2 * M - (COLS - 1) * GUT) / COLS
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]


def col_x(i):
    """Left edge in px of grid column i (0-indexed, 0..COLS)."""
    return M + i * (COL_W + GUT)


def _font(size, head=True):
    path = config.first_existing(config.HEAD_FONT_CANDIDATES if head else config.BODY_FONT_CANDIDATES)
    return ImageFont.truetype(path, size)


def _mono(size):
    return ImageFont.truetype(config.first_existing(config.MONO_FONT_CANDIDATES), size)


def _fit_lines(draw, text, font_fn, max_w, start_size, min_size=40, max_lines=3):
    size = start_size
    while size >= min_size:
        font = font_fn(size)
        words, lines, cur = text.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if draw.textlength(t, font=font) <= max_w:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        if len(lines) <= max_lines and all(draw.textlength(l, font=font) <= max_w for l in lines):
            return font, lines
        size -= 6
    return font_fn(min_size), lines


def _grid_bg(signal_bar=True):
    """Flat ink page with faint grid rules - the Swiss grammar's base (no gradients, no glow)."""
    img = Image.new("RGB", (W, H), config.INK)
    d = ImageDraw.Draw(img)
    for i in range(COLS + 1):
        x = col_x(i) if i < COLS else col_x(COLS - 1) + COL_W
        d.line([(x, 0), (x, H)], fill=config.GRID_LINE, width=1)
    d.line([(0, M), (W, M)], fill=config.GRID_LINE, width=1)
    d.line([(0, H - M), (W, H - M)], fill=config.GRID_LINE, width=1)
    if signal_bar:
        d.rectangle([0, 0, 10, H], fill=config.SIGNAL)
    return img, d


def _optical_left(d, text, font, x):
    """Giant numerals/headlines sit optically flush-left: subtract the glyph's own left bearing."""
    l, _, _, _ = d.textbbox((0, 0), text, font=font)
    return x - l


def _caption_row(d, text, x, y, color=None):
    """A small technical note with a 1px rule above it, as the style's caption rows."""
    f = _mono(28)
    d.line([(x, y), (x + 360, y)], fill=config.GRID_LINE, width=1)
    d.text((x, y + 10), text.upper(), font=f, fill=color or config.GREY)
    return y + 10 + 34


def stat_card(beat, out_png):
    """Extreme scale contrast: a giant numeral flush-left in the signal colour, next to a tiny
    technical note - the style's native "snap = beat" move for a rating/verdict figure."""
    img, d = _grid_bg()
    big = beat.get("big", "")
    font, _ = _fit_lines(d, big, lambda s: _font(s), W - 2 * M - 260, 420, 140, 1)
    x0 = col_x(0)
    y0 = M + 90
    d.text((_optical_left(d, big, font, x0), y0), big, font=font, fill=config.SIGNAL)
    bb = d.textbbox((x0, y0), big, font=font)
    y = bb[3] + 56
    lf, llines = _fit_lines(d, beat.get("label", ""), lambda s: _font(s, head=False), W - 2 * M - 400, 58, 36, 2)
    for l in llines:
        d.text((x0, y), l, font=lf, fill=config.WHITE)
        y += lf.size + 14
    if beat.get("source"):
        _caption_row(d, "SOURCE: " + beat["source"], x0, y + 24)
    _caption_row(d, "DATA POINT", col_x(COLS - 2), H - M - 48)
    img.save(out_png)


def title_card(beat, out_png):
    """A bold flush-left headline on the grid, one signal-colour rule marking it as a chapter
    card - the style's "programme" move, never centred, never glowing."""
    img, d = _grid_bg()
    text = beat.get("text", "").upper()
    x0 = col_x(0)
    font, lines = _fit_lines(d, text, lambda s: _font(s), W - 2 * M - 160, 160, 72, 3)
    total_h = len(lines) * (font.size + 14)
    y = (H - total_h) / 2
    d.rectangle([x0, y - 44, x0 + 160, y - 32], fill=config.SIGNAL)
    for l in lines:
        d.text((_optical_left(d, l, font, x0), y), l, font=font, fill=config.WHITE)
        y += font.size + 14
    _caption_row(d, "CHAPTER", x0, y + 30)
    img.save(out_png)


def _caption_poster(img_path, caption, out_png):
    """A small on-screen label over a poster/backdrop still, set like a museum-label caption row
    rather than a lower-third bar."""
    img = Image.open(img_path).convert("RGB")
    if caption:
        d = ImageDraw.Draw(img)
        f = _mono(min(34, img.width // 32))
        pad = 22
        d.rectangle([pad - 10, img.height - 70, pad + d.textlength(caption.upper(), font=f) + 20, img.height - 28],
                   fill=(17, 17, 17))
        d.line([(pad - 10, img.height - 70), (pad + 60, img.height - 70)], fill=config.SIGNAL, width=3)
        d.text((pad, img.height - 60), caption.upper(), font=f, fill=config.WHITE)
    img.save(out_png, quality=92)
    return out_png


def _hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _halftone_duotone(img: Image.Image, step=16, ink_hex=None, strength=0.75):
    """Borrowed from Halftone Dossier: a classic rotated dot-screen printed into the photo's OWN
    shadows (bigger ink dots where it's already dark, none in the highlights) - baked once into the
    still before Ken Burns, so it costs nothing per frame. The colour photo stays fully readable;
    it just now reads as press print instead of a flat screenshot."""
    ink = _hex_rgb(ink_hex or config.INK)
    base = img.convert("RGBA")
    w, h = base.size
    gray = np.asarray(base.convert("L"), dtype=np.float32) / 255.0
    angle = math.radians(18)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    dots = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    diag = int((w ** 2 + h ** 2) ** 0.5)
    for gy in range(-diag, diag, step):
        for gx in range(-diag, diag, step):
            cx = gx * cos_a - gy * sin_a + w / 2
            cy = gx * sin_a + gy * cos_a + h / 2
            ix, iy = int(cx), int(cy)
            if not (0 <= ix < w and 0 <= iy < h):
                continue
            lum = float(gray[iy, ix])
            if lum > 0.62:  # highlights/midtones stay clean photo - dots only print into the shadows
                continue
            density = (0.62 - lum) / 0.62
            r = density * step * 0.56 * strength
            if r < 0.6:
                continue
            a = int(200 * min(1.0, density * 1.3))
            dd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ink + (a,))
    return Image.alpha_composite(base, dots).convert("RGB")


def _stamp_layer(beat):
    """Halftone Dossier's signature move, reserved for this channel's closing verdict only: a tilted,
    worn-ink rubber stamp. text/sub come straight from a real TMDB rating (see main.py) - never an
    invented opinion."""
    text = (beat.get("text") or "").upper()
    sub = beat.get("sub", "")
    tmp_img = Image.new("RGB", (10, 10))
    d = ImageDraw.Draw(tmp_img)
    font = _font(118)
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 90, 70
    sw, sh = int(tw + pad_x * 2), int(th + pad_y * 2 + (46 if sub else 0))
    stamp = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle([10, 10, sw - 10, sh - 10], radius=22, outline=config.SIGNAL, width=11)
    sd.rounded_rectangle([26, 26, sw - 26, sh - 26], radius=12, outline=config.SIGNAL, width=4)
    sd.text((sw / 2 - bbox[0] - tw / 2, pad_y - bbox[1]), text, font=font, fill=config.SIGNAL)
    if sub:
        sf = _mono(32)
        sbbox = d.textbbox((0, 0), sub.upper(), font=sf)
        sd.text((sw / 2 - (sbbox[2] - sbbox[0]) / 2, sh - pad_y - 6), sub.upper(), font=sf, fill=config.SIGNAL)
    # worn-ink grain: knock small random holes out of the stamp's alpha
    alpha = np.array(stamp.split()[3], dtype=np.float32)
    rng = np.random.RandomState(7)
    alpha *= (rng.random(alpha.shape) > 0.07)
    stamp.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    return stamp.rotate(-7, expand=True, resample=Image.BICUBIC)


def _stamp_slam(base_img: Image.Image, stamp_img: Image.Image, frames, out_mp4: Path):
    """Stamp-slam entrance: scales in from ~2.6x with one small overshoot bounce, then holds - the one
    deliberate departure from this channel's usual snap/wipe grammar, used only for the verdict stamp."""
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *X264, str(out_mp4)],
                            stdin=subprocess.PIPE)
    slam = min(10, max(1, frames - 2))
    cx, cy = W // 2, H // 2
    for i in range(frames):
        if i < slam:
            t = (i + 1) / slam
            scale = 2.6 - 1.6 * min(t, 0.8) / 0.8 if t <= 0.8 else 1.0 - 0.055 * math.sin((t - 0.8) / 0.2 * math.pi)
        else:
            scale = 1.0
        frame = base_img.copy()
        sw, sh = max(1, int(stamp_img.width * scale)), max(1, int(stamp_img.height * scale))
        s = stamp_img.resize((sw, sh), Image.BICUBIC)
        frame.paste(s, (cx - sw // 2, cy - sh // 2), s)
        proc.stdin.write(np.asarray(frame.convert("RGB"), dtype=np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()


def _spread_poster(img_path, caption, out_png, left_w=None):
    """The grid's "spread" move: a left programme page (ink, a thin technical note, the signal
    rule) and a right artifact page (the actual poster/backdrop still) - so the title's own art
    sits inside the grid system instead of filling the frame edge to edge."""
    left_cols = 3
    left_w = left_w if left_w is not None else int(col_x(left_cols) - GUT / 2)
    img = Image.new("RGB", (W, H), config.INK)
    art = Image.open(img_path).convert("RGB")
    art_w, art_h = W - left_w, H
    scale = max(art_w / art.width, art_h / art.height)
    art = art.resize((int(art.width * scale) + 1, int(art.height * scale) + 1))
    cl = (art.width - art_w) // 2
    ct = (art.height - art_h) // 2
    art = art.crop((cl, ct, cl + art_w, ct + art_h))
    art = _halftone_duotone(art)
    img.paste(art, (left_w, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 10, H], fill=config.SIGNAL)
    d.line([(left_w, 0), (left_w, H)], fill=config.SIGNAL, width=3)
    for i in range(left_cols + 1):
        x = col_x(i) if i <= left_cols else left_w
        d.line([(x, 0), (x, H)], fill=config.GRID_LINE, width=1)
    if caption:
        f, lines = _fit_lines(d, caption.upper(), lambda s: _font(s, head=False), left_w - M - 20, 52, 30, 4)
        y = H / 2 - len(lines) * (f.size + 10) / 2
        for l in lines:
            d.text((col_x(0), y), l, font=f, fill=config.WHITE)
            y += f.size + 10
    _caption_row(d, "ON SCREEN", col_x(0), H - M - 48)
    img.save(out_png, quality=92)
    return out_png


def _wipe_reveal(build_frame, frames, out_mp4: Path, wipe_frames=10):
    """The style's entrance grammar: a hard vertical wipe-reveal (never a fade), landing on the
    beat, then a held frame. build_frame(revealed_frac) -> PIL.Image at that reveal fraction."""
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", *X264, str(out_mp4)], stdin=subprocess.PIPE)
    try:
        n = min(wipe_frames, max(1, frames - 1))
        for i in range(frames):
            frac = min(1.0, (i + 1) / n) if i < n else 1.0
            img = build_frame(frac)
            proc.stdin.write(np.asarray(img.convert("RGB"), dtype=np.uint8).tobytes())
    finally:
        proc.stdin.close()
        proc.wait()


def _wipe_mask_compose(base: Image.Image, full: Image.Image, frac: float, x0: int):
    """Reveal `full` over `base` with a hard-edged vertical wipe moving left-to-right from x0 -
    a knife-edge, not a crossfade, per the style's motion rules."""
    if frac >= 1.0:
        return full
    out = base.copy()
    reveal_w = int((W - x0) * max(0.0, frac))
    if reveal_w > 0:
        box = full.crop((x0, 0, x0 + reveal_w, H))
        out.paste(box, (x0, 0))
    return out


def render_beat(beat, dur, out_mp4: Path, poster: "tmdb.Poster", posters, backdrops, cast, tmp: Path):
    """Render one beat to an exact-length 1920x1080 silent clip. Every "poster" beat uses ONLY this title's
    own official art (poster/backdrop/cast photo, all from TMDB) - never generic/unrelated stock imagery."""
    t = beat["type"]
    tmp.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(round(dur * FPS)))
    if t == "poster":
        pools = {"poster": posters, "backdrop": backdrops, "cast": cast}
        want = beat.get("pick") or "backdrop"
        order = [want] + [k for k in ("backdrop", "poster", "cast") if k != want]
        path = None
        for key in order:
            pool = pools.get(key) or []
            if not pool:
                continue
            try:
                path = poster.pick_unused(pool, size="w500" if key == "cast" else "w1280")
                break
            except Exception as e:
                print(f"  {key} image failed, trying next pool:", e)
        if path is None:
            # last resort: an on-brand title card (still this title's own words) - never a stock photo
            full_png = tmp / (out_mp4.stem + "_full.png")
            base_img, _ = _grid_bg(signal_bar=True)
            title_card({"text": beat.get("caption") or ""}, full_png)
            full_img = Image.open(full_png).convert("RGB")
            _wipe_reveal(lambda frac: _wipe_mask_compose(base_img, full_img, frac, int(col_x(0))), frames, out_mp4)
            return
        labeled = tmp / (out_mp4.stem + "_poster.jpg")
        crop_left = int(col_x(3) - config.GUTTER / 2)
        _spread_poster(path, beat.get("caption", ""), labeled, crop_left)
        _ken_burns_spread(labeled, crop_left, frames, out_mp4, tmp / (out_mp4.stem + "_art.jpg"))
        return
    if t == "stamp":
        base_img, _ = _grid_bg(signal_bar=True)
        stamp_img = _stamp_layer(beat)
        _stamp_slam(base_img, stamp_img, frames, out_mp4)
        return
    base_img, _ = _grid_bg(signal_bar=(t == "title"))
    full_png = tmp / (out_mp4.stem + "_full.png")
    (stat_card if t == "stat" else title_card)(beat, full_png)
    full_img = Image.open(full_png).convert("RGB")
    x0 = int(col_x(0))
    _wipe_reveal(lambda frac: _wipe_mask_compose(base_img, full_img, frac, x0), frames, out_mp4)


def _ken_burns(img_path, frames, out_mp4, zoom_speed=0.0007):
    """Smooth Ken Burns pan over a whole frame."""
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
          f"zoompan=z='min(zoom+{zoom_speed},1.18)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":s={W}x{H}:fps={FPS},setsar=1")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(img_path), "-vf", vf,
                    "-frames:v", str(frames), *X264, str(out_mp4)], check=True)


def _ken_burns_spread(labeled_path, crop_left, frames, out_mp4, art_tmp: Path, zoom_speed=0.0007):
    """Pans only the artifact (right) column of a poster spread, then overlays it back onto the
    static left programme panel (caption + signal rule) - so the pan never crops that text away."""
    art_w = W - crop_left
    Image.open(labeled_path).crop((crop_left, 0, W, H)).save(art_tmp, quality=92)
    art_vf = (f"scale={art_w * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={art_w * 2}:{H * 2},"
              f"zoompan=z='min(zoom+{zoom_speed},1.18)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":s={art_w}x{H}:fps={FPS},setsar=1[art]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(art_tmp), "-loop", "1",
                    "-i", str(labeled_path), "-filter_complex",
                    f"[0:v]{art_vf};[1:v][art]overlay={crop_left}:0:shortest=1,setsar=1",
                    "-frames:v", str(frames), *X264, str(out_mp4)], check=True)


def thumbnail(script, backdrop_path, out_jpg: Path):
    """Swiss-grid thumbnail: a giant flush-left rating numeral in the signal colour, a bold
    headline under it, and the poster/backdrop as the grid's artifact column on the right -
    designed, not a full-bleed still with stroked text."""
    tw, th = 1280, 720
    m, gut, cols = 48, 14, 12
    col_w = (tw - 2 * m - (cols - 1) * gut) / cols

    def cx(i):
        return m + i * (col_w + gut)

    img = Image.new("RGB", (tw, th), config.INK)
    try:
        art_cols = 5
        art_x = int(cx(cols - art_cols))
        art = Image.open(backdrop_path).convert("RGB")
        art_w, art_h = tw - art_x, th
        scale = max(art_w / art.width, art_h / art.height)
        art = art.resize((int(art.width * scale) + 1, int(art.height * scale) + 1))
        cl, ct = (art.width - art_w) // 2, (art.height - art_h) // 2
        art = art.crop((cl, ct, cl + art_w, ct + art_h))
        art = _halftone_duotone(art, step=10)
        img.paste(art, (art_x, 0))
    except Exception as e:
        print("  thumbnail bg fallback:", e)
        art_x = tw

    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 10, th], fill=config.SIGNAL)
    d.line([(art_x, 0), (art_x, th)], fill=config.SIGNAL, width=4)
    text = script.get("thumbnail_text", "WATCH THIS?").upper()
    big = script.get("thumbnail_big", "")
    y = 56
    if big:
        bf, _ = _fit_lines(d, big, lambda s: _font(s), art_x - m - 20, 260, 120, 1)
        d.text((_optical_left(d, big, bf, m), y), big, font=bf, fill=config.SIGNAL,
               stroke_width=4, stroke_fill=config.INK)
        bb = d.textbbox((m, y), big, font=bf)
        y = bb[3] + 30
    font, lines = _fit_lines(d, text, lambda s: _font(s), art_x - m - 20, 110, 56, 3)
    for l in lines:
        d.text((_optical_left(d, l, font, m), y), l, font=font, fill=config.WHITE,
               stroke_width=5, stroke_fill=config.INK)
        y += font.size + 10
    cf = _mono(28)
    d.text((m, th - 56), config.CHANNEL_NAME.upper(), font=cf, fill=config.GREY)
    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=60))
    img.save(out_jpg, quality=92)
    return out_jpg
