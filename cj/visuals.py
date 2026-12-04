"""Visual beats: TMDB official poster/backdrop stills (the title itself), Pixabay stock video/photos
(generic cinema-vibe filler only, never the film's own scenes), and stat/title cards."""
import hashlib
import re
import subprocess
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config, tmdb

W, H, FPS = config.W, config.H, config.FPS
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]
FALLBACK_QUERIES = ["movie theater", "cinema lights", "red carpet", "popcorn", "film reel", "city skyline night"]


class Stock:
    """Pixabay search with de-duplication across the whole video. Generic cinema b-roll only -
    never searched with the film/show's own title or character names."""

    def __init__(self, cache: Path):
        self.cache = cache
        self.cache.mkdir(parents=True, exist_ok=True)
        self.used = set()
        raw = config.env("PIXABAY_API_KEY")
        m = re.search(r"key=([^&\s]+)", raw)
        self.key = m.group(1) if m else raw
        self._results = {}

    def _search(self, kind, query):
        k = (kind, query)
        if k not in self._results:
            url = "https://pixabay.com/api/videos/" if kind == "video" else "https://pixabay.com/api/"
            params = {"key": self.key, "q": query[:90], "per_page": 30, "safesearch": "true"}
            if kind == "photo":
                params.update(image_type="photo", orientation="horizontal", min_width=1600)
            try:
                r = requests.get(url, params=params, timeout=40)
                r.raise_for_status()
                self._results[k] = r.json().get("hits", [])
            except Exception as e:
                print("  pixabay error", query, str(e).split(" for url")[0])
                self._results[k] = []
        return self._results[k]

    def _download(self, url, suffix):
        name = hashlib.md5(url.encode()).hexdigest() + suffix
        p = self.cache / name
        if not p.exists():
            with requests.get(url, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(p, "wb") as f:
                    for c in r.iter_content(1 << 20):
                        f.write(c)
        return p

    def get(self, query, prefer="video"):
        words = query.split()
        variants = [query]
        if len(words) > 2:
            variants.append(" ".join(words[:2]))
        if len(words) > 1:
            variants.append(words[-1])
        variants += FALLBACK_QUERIES
        kinds = ["video", "photo"] if prefer == "video" else ["photo", "video"]
        for q in variants:
            for kind in kinds:
                for hit in self._search(kind, q):
                    hid = (kind, hit["id"])
                    if hid in self.used:
                        continue
                    if kind == "video":
                        vids = hit.get("videos", {})
                        pick = None
                        for size in ("large", "medium"):
                            v = vids.get(size) or {}
                            if v.get("url") and v.get("width", 0) >= 1280:
                                pick = v["url"]
                                break
                        if not pick or hit.get("duration", 0) < 4:
                            continue
                        self.used.add(hid)
                        return self._download(pick, ".mp4"), "video"
                    url = hit.get("largeImageURL")
                    if url:
                        self.used.add(hid)
                        return self._download(url, ".jpg"), "photo"
        raise RuntimeError(f"No stock media found for '{query}'")


def _font(size, head=True):
    path = config.first_existing(config.HEAD_FONT_CANDIDATES if head else config.BODY_FONT_CANDIDATES)
    return ImageFont.truetype(path, size)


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


def _bg():
    img = Image.new("RGB", (W, H), config.NAVY)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        c = tuple(int(a + (b - a) * t) for a, b in zip((24, 12, 24), (10, 5, 10)))
        d.line([(0, y), (W, y)], fill=c)
    return img


def _draw_center(d, text, font, y_top, fill, **kw):
    l, t, r, b = d.textbbox((0, 0), text, font=font, stroke_width=kw.get("stroke_width", 0))
    d.text(((W - (r - l)) / 2 - l, y_top - t), text, font=font, fill=fill, **kw)
    return y_top + (b - t)


def stat_card(beat, out_png):
    img = _bg()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 24, H], fill=config.RED)
    big = beat.get("big", "")
    font, _ = _fit_lines(d, big, lambda s: _font(s), W - 300, 280, 110, 1)
    lf, llines = _fit_lines(d, beat.get("label", ""), lambda s: _font(s, head=False), W - 420, 64, 40, 2)
    bl, bt, br, bb = d.textbbox((0, 0), big, font=font)
    big_h = bb - bt
    line_h = [d.textbbox((0, 0), l, font=lf)[3] - d.textbbox((0, 0), l, font=lf)[1] for l in llines]
    block = big_h + 60 + sum(line_h) + 18 * (len(llines) - 1)
    y = max(90, (860 - block) / 2)
    y = _draw_center(d, big, font, y, config.GOLD, stroke_width=3, stroke_fill="#000000")
    y += 60
    for l, h in zip(llines, line_h):
        _draw_center(d, l, lf, y, config.WHITE)
        y += h + 18
    if beat.get("source"):
        sf = _font(30, head=False)
        _draw_center(d, "Source: " + beat["source"], sf, min(y + 30, 880), config.GREY)
    img.save(out_png)


def title_card(beat, out_png):
    img = _bg()
    d = ImageDraw.Draw(img)
    text = beat.get("text", "").upper()
    font, lines = _fit_lines(d, text, lambda s: _font(s), W - 360, 170, 80, 3)
    total = len(lines) * (font.size + 16)
    y = (860 - total) / 2 + 40
    bar_y = y - 50
    d.rectangle([(W - 220) / 2, bar_y, (W + 220) / 2, bar_y + 14], fill=config.RED)
    for l in lines:
        tw = d.textlength(l, font=font)
        d.text(((W - tw) / 2, y), l, font=font, fill=config.WHITE)
        y += font.size + 16
    img.save(out_png)


def _caption_poster(img_path, caption, out_png):
    """Overlay a thin gradient + optional small on-screen label on a poster/backdrop still."""
    img = Image.open(img_path).convert("RGB")
    if caption:
        d = ImageDraw.Draw(img)
        f = _font(min(54, img.width // 20), head=False)
        pad = 24
        tw = d.textlength(caption.upper(), font=f)
        d.rectangle([pad - 12, img.height - 120, pad + tw + 12, img.height - 60], fill=(0, 0, 0))
        d.text((pad, img.height - 112), caption.upper(), font=f, fill=config.GOLD)
    img.save(out_png, quality=92)
    return out_png


def render_beat(beat, dur, out_mp4: Path, stock: Stock, poster: "tmdb.Poster", posters, backdrops, tmp: Path):
    """Render one beat to an exact-length 1920x1080 silent clip."""
    t = beat["type"]
    tmp.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(round(dur * FPS)))
    vf_cover = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
    if t == "poster":
        try:
            pool = posters if beat.get("pick") == "poster" else backdrops
            pool = pool or posters or backdrops
            path = poster.pick_unused(pool)
            labeled = tmp / (out_mp4.stem + "_poster.jpg")
            _caption_poster(path, beat.get("caption", ""), labeled)
            _ken_burns(labeled, frames, out_mp4)
            return
        except Exception as e:
            print("  poster failed, using stock:", e)
            beat = {"type": "stock", "query": "cinema lights"}
            t = "stock"
    if t in ("stat", "title"):
        png = tmp / (out_mp4.stem + ".png")
        (stat_card if t == "stat" else title_card)(beat, png)
        _punch_in(png, frames, out_mp4)
        return
    path, kind = stock.get(beat.get("query", "movie theater"))
    if kind == "photo":
        _ken_burns(path, frames, out_mp4)
    else:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(path),
                        "-vf", f"{vf_cover},fps={FPS},eq=brightness=-0.03:saturation=1.05",
                        "-frames:v", str(frames), *X264, str(out_mp4)], check=True)


def _punch_in(img_path, frames, out_mp4):
    z = "if(lte(on,8),1.22-0.22*on/8,1+0.0005*(on-8))"
    vf = (f"scale={W * 2}:{H * 2},zoompan=z='{z}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":s={W}x{H}:fps={FPS},setsar=1")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(img_path), "-vf", vf,
                    "-frames:v", str(frames), *X264, str(out_mp4)], check=True)


def _ken_burns(img_path, frames, out_mp4, zoom_speed=0.0007):
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
          f"zoompan=z='min(zoom+{zoom_speed},1.18)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":s={W}x{H}:fps={FPS},setsar=1")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(img_path), "-vf", vf,
                    "-frames:v", str(frames), *X264, str(out_mp4)], check=True)


def thumbnail(script, backdrop_path, out_jpg: Path):
    try:
        bg = Image.open(backdrop_path).convert("RGB")
    except Exception as e:
        print("  thumbnail bg fallback:", e)
        bg = _bg()
    tw, th = 1280, 720
    scale = max(tw / bg.width, th / bg.height)
    bg = bg.resize((int(bg.width * scale) + 1, int(bg.height * scale) + 1))
    left = (bg.width - tw) // 2
    top = (bg.height - th) // 2
    bg = bg.crop((left, top, left + tw, top + th))
    shade = Image.new("L", (tw, th))
    sd = ImageDraw.Draw(shade)
    for x in range(tw):
        sd.line([(x, 0), (x, th)], fill=int(215 * max(0, 1 - x / (tw * 0.75))))
    dark = Image.new("RGB", (tw, th), (10, 5, 12))
    img = Image.composite(dark, bg, shade)
    d = ImageDraw.Draw(img)
    text = script.get("thumbnail_text", "WATCH THIS?").upper()
    font, lines = _fit_lines(d, text, lambda s: _font(s), 700, 170, 80, 3)
    y = (th - len(lines) * (font.size + 8)) / 2 - 20
    for i, l in enumerate(lines):
        color = config.GOLD if i == len(lines) - 1 else config.WHITE
        d.text((60, y), l, font=font, fill=color, stroke_width=6, stroke_fill="black")
        y += font.size + 8
    d.rectangle([60, y + 40, 260, y + 56], fill=config.RED)
    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=60))
    img.save(out_jpg, quality=90)
    return out_jpg
