from yt_dlp import YoutubeDL

from backend.utils import apply_auth_options, friendly_error, is_valid_url

ALLOWED_HEIGHTS = [2160, 1440, 1080, 720, 480, 360, 240, 144]


def _format_rank(fmt: dict) -> tuple:
    """Rank video formats at the same height, preferring MP4/H.264 compatibility."""
    ext = (fmt.get("ext") or "").lower()
    vcodec = (fmt.get("vcodec") or "").lower()
    is_h264_mp4 = 1 if (ext == "mp4" and (vcodec.startswith("avc") or "h264" in vcodec)) else 0
    is_mp4 = 1 if ext == "mp4" else 0
    has_audio = 1 if (fmt.get("acodec") not in (None, "none")) else 0
    bitrate = fmt.get("tbr") or fmt.get("vbr") or 0
    fps = fmt.get("fps") or 0
    return (is_h264_mp4, is_mp4, has_audio, fps, bitrate)


class PreviewManager:
    def __init__(self):
        self.ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "socket_timeout": 15,
        }

    def get_info(
        self,
        url: str,
        cookies_from_browser: str | None = None,
        cookies_file: str | None = None,
    ) -> dict:
        url = (url or "").strip()
        if not is_valid_url(url):
            return {"error": "Please enter a valid URL starting with http:// or https://."}

        try:
            opts = dict(self.ydl_opts)
            apply_auth_options(opts, cookies_from_browser, cookies_file)
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if not info:
                return {"error": "Could not retrieve media information."}

            # If a playlist slipped through (e.g. direct playlist URL), preview first entry.
            if info.get("_type") == "playlist":
                entries = [e for e in (info.get("entries") or []) if e]
                if not entries:
                    return {"error": "This playlist appears to be empty."}
                info = entries[0]

            formats = [
                f for f in (info.get("formats") or [])
                if f.get("vcodec") != "none" and f.get("format_id")
            ]

            qualities: dict[str, str] = {}
            for height in ALLOWED_HEIGHTS:
                candidates = [f for f in formats if f.get("height") == height]
                if not candidates:
                    continue
                best = max(candidates, key=_format_rank)
                qualities[f"{height}p"] = best["format_id"]

            # Instagram and some other extractors may omit standard heights.
            if not qualities:
                if formats:
                    best_any = max(
                        formats,
                        key=lambda f: (f.get("height") or 0, *_format_rank(f)),
                    )
                    label = f"{best_any['height']}p" if best_any.get("height") else "Best"
                    qualities[label] = best_any["format_id"]
                else:
                    qualities["Best"] = "best"

            return {
                "title": info.get("title") or "Untitled Media",
                "channel": info.get("uploader") or info.get("channel") or info.get("creator") or "Unknown",
                "duration": info.get("duration"),
                "thumbnail": info.get("thumbnail"),
                "views": info.get("view_count"),
                "qualities": qualities,
                "extractor": info.get("extractor_key") or info.get("extractor") or "",
                "webpage_url": info.get("webpage_url") or url,
            }

        except Exception as e:
            return {"error": friendly_error(e)}
