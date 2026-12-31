import base64
import colorsys
from io import BytesIO

import requests
from PIL import Image, ImageOps

DEFAULT_PALETTE = ("#FF5E62", "#FF9F43")


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _boost_glow_color(h: float, s: float, v: float) -> str:
    """Normalize extracted color into a rich, crisp glow hex with strong contrast."""
    s_out = max(0.68, min(0.90, s * 1.18))
    v_out = max(0.68, min(0.84, v * 1.02))
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s_out, v_out)
    return _rgb_to_hex((int(r * 255), int(g * 255), int(b * 255)))


def extract_palette(img: Image.Image) -> tuple[str, str]:
    """Extract two complementary vibrant ambient glow colors from a thumbnail."""
    tiny = img.convert("RGB").resize((48, 48), Image.Resampling.BILINEAR)
    pixels = list(tiny.getdata())

    # 18 hue buckets (20 deg each) weighted by saturation & mid-high brightness
    buckets: list[dict] = [{"w": 0.0, "h": 0.0, "s": 0.0, "v": 0.0} for _ in range(18)]
    for r, g, b in pixels:
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if v < 0.16 or s < 0.18:
            continue
        # Favor rich mid-bright tones over washed-out highlights
        lum_weight = 1.0 if v < 0.92 else 0.55
        weight = (s ** 1.4) * (v ** 0.7) * lum_weight
        idx = int(h * 18) % 18
        bkt = buckets[idx]
        bkt["w"] += weight
        bkt["h"] += h * weight
        bkt["s"] += s * weight
        bkt["v"] += v * weight

    ranked = [(i, b) for i, b in enumerate(buckets) if b["w"] > 1.2]
    ranked.sort(key=lambda item: item[1]["w"], reverse=True)

    if not ranked:
        return DEFAULT_PALETTE

    idx1, b1 = ranked[0]
    h1 = b1["h"] / b1["w"]
    s1 = b1["s"] / b1["w"]
    v1 = b1["v"] / b1["w"]
    primary = _boost_glow_color(h1, s1, v1)

    # Pick a distinct second hue at least 2 buckets away (~40 deg) for rich gradient depth
    secondary = None
    for idx2, b2 in ranked[1:]:
        dist = min(abs(idx1 - idx2), 18 - abs(idx1 - idx2))
        if dist >= 2:
            h2 = b2["h"] / b2["w"]
            s2 = b2["s"] / b2["w"]
            v2 = b2["v"] / b2["w"]
            secondary = _boost_glow_color(h2, s2, v2)
            break

    if secondary is None:
        # Analogous shift keeps monochromatic thumbnails feeling lush, not flat
        secondary = _boost_glow_color((h1 + 0.11) % 1.0, max(s1, 0.70), max(v1, 0.85))

    return (primary, secondary)


class ThumbnailManager:
    def get_image(self, url: str | None, size: tuple[int, int] = (640, 360)) -> Image.Image | None:
        if not url:
            return None
        response = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()
        with Image.open(BytesIO(response.content)) as img:
            converted = img.convert("RGB")
            return ImageOps.contain(converted, size, method=Image.Resampling.LANCZOS)

    def fetch_payload(self, url: str | None, max_size: tuple[int, int] = (900, 900)) -> dict | None:
        if not url:
            return None
        response = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()

        with Image.open(BytesIO(response.content)) as img:
            converted = img.convert("RGB")
            palette = extract_palette(converted)
            is_vertical = converted.height > converted.width * 1.08

            resized = ImageOps.contain(converted, max_size, method=Image.Resampling.LANCZOS)
            buf = BytesIO()
            resized.save(buf, format="JPEG", quality=88, optimize=True)
            encoded = base64.b64encode(buf.getvalue()).decode("ascii")

            return {
                "data_url": f"data:image/jpeg;base64,{encoded}",
                "palette": list(palette),
                "is_vertical": is_vertical,
            }
