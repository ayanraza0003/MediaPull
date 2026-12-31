from io import BytesIO

import requests
from PIL import Image, ImageOps


class ThumbnailManager:
    def get_image(self, url: str | None, size: tuple[int, int] = (180, 104)) -> Image.Image | None:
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
            return ImageOps.fit(converted, size, method=Image.Resampling.LANCZOS)
