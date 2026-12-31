import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

APP_NAME = "MediaPull"
APP_VERSION = "1.1.0"

_ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


def resource_path(relative_path: str) -> Path:
    """Return absolute path to a bundled resource in dev or PyInstaller builds."""
    try:
        base_path = Path(sys._MEIPASS)
    except AttributeError:
        base_path = Path(__file__).resolve().parent.parent

    return base_path / relative_path


def get_app_data_dir() -> Path:
    """Return a writable per-user directory for configuration and app data."""
    if sys.platform == "win32":
        root = os.environ.get("APPDATA") or str(Path.home())
        data_dir = Path(root) / APP_NAME
    else:
        data_dir = Path.home() / f".{APP_NAME.lower()}"

    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_default_download_dir() -> Path:
    """Return the user's default Downloads folder."""
    downloads = Path.home() / "Downloads"
    return downloads if downloads.exists() else Path.home()


def get_ffmpeg_dir() -> str | None:
    """Return the directory containing ffmpeg, preferring bundled bin/."""
    bundled = resource_path("bin")
    exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"

    if (bundled / exe_name).is_file():
        return str(bundled)

    found = shutil.which("ffmpeg")
    if found:
        return str(Path(found).resolve().parent)

    return None


def get_js_runtimes() -> dict[str, dict]:
    """Return available JS runtimes in yt-dlp's documented js_runtimes format."""
    runtimes: dict[str, dict] = {}
    for name in ("deno", "node", "bun"):
        found = shutil.which(name)
        if found:
            runtimes[name] = {"path": str(Path(found).resolve())}
    return runtimes


def apply_auth_options(
    ydl_opts: dict,
    cookies_from_browser: str | None = None,
    cookies_file: str | None = None,
) -> dict:
    """Apply documented yt-dlp JS runtime and optional user cookie settings."""
    js_runtimes = get_js_runtimes()
    if js_runtimes:
        ydl_opts["js_runtimes"] = js_runtimes

    if cookies_file and Path(cookies_file).is_file():
        ydl_opts["cookiefile"] = str(cookies_file)
    elif cookies_from_browser:
        browser = cookies_from_browser.strip().lower()
        if browser in {"chrome", "edge", "firefox", "brave"}:
            ydl_opts["cookiesfrombrowser"] = (browser,)

    return ydl_opts


def is_valid_url(url: str) -> bool:
    """Return True if the string looks like a valid http(s) URL."""
    if not url or not isinstance(url, str):
        return False

    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False

    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and "." in parsed.netloc


def format_duration(seconds) -> str:
    """Format duration in seconds as H:MM:SS or M:SS."""
    if not isinstance(seconds, (int, float)) or seconds <= 0:
        return "N/A"

    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)

    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_views(views) -> str:
    """Format integer view counts cleanly."""
    if not isinstance(views, int) or views < 0:
        return ""
    return f"{views:,} views"


def format_speed(bytes_per_sec) -> str:
    """Format download speed in MB/s or KB/s."""
    if not bytes_per_sec or bytes_per_sec <= 0:
        return "—"

    mb = bytes_per_sec / (1024 * 1024)
    if mb >= 1:
        return f"{mb:.2f} MB/s"
    kb = bytes_per_sec / 1024
    return f"{kb:.0f} KB/s"


def format_eta(seconds) -> str:
    """Format ETA in seconds as M:SS or Xs."""
    if seconds is None or seconds < 0:
        return "—"

    total = int(seconds)
    if total < 60:
        return f"{total}s"
    minutes, secs = divmod(total, 60)
    return f"{minutes}:{secs:02d}"


def strip_ansi(text: str) -> str:
    """Remove ANSI color escape sequences from CLI tool error strings."""
    return _ANSI_ESCAPE_RE.sub("", text).strip()


def friendly_error(error: Exception | str) -> str:
    """Convert raw yt-dlp/network errors into concise, user-friendly text."""
    raw = strip_ansi(str(error))
    raw = re.sub(r"^ERROR:\s*", "", raw)
    lower = raw.lower()

    if "private video" in lower or "this video is private" in lower:
        return "This media is private and cannot be accessed."
    if "could not copy chrome cookie database" in lower or (
        "cookie" in lower and ("permission denied" in lower or "locked" in lower or "in use" in lower)
    ):
        return "Browser cookie file is locked. Close that browser or select a cookies.txt file in Settings."
    if "http error 429" in lower or "too many requests" in lower:
        return "Rate-limited by the platform (HTTP 429). Wait a bit or sign in via Settings → Cookies."
    if "sign in to confirm" in lower or "login required" in lower or "use --cookies" in lower:
        return "Platform requires sign-in verification. Enable your browser cookies or a cookies.txt file in Settings → Cookies."
    if "video unavailable" in lower or "not available" in lower:
        return "This video is unavailable or has been removed."
    if "unsupported url" in lower:
        return "This URL is not supported."
    if "ffmpeg" in lower and ("not found" in lower or "not installed" in lower):
        return "FFmpeg was not found. Make sure bin/ffmpeg.exe is present."
    if "http error 403" in lower:
        return "Access denied (HTTP 403). Try updating yt-dlp or check if the video is restricted."
    if "http error 404" in lower:
        return "Media not found (HTTP 404). Check the link and try again."
    if "timed out" in lower or "failed to resolve" in lower or "getaddrinfo" in lower:
        return "Network error. Check your internet connection and try again."

    if len(raw) > 160:
        return raw[:157].rstrip() + "..."
    return raw or "An unexpected error occurred."
