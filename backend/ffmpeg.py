import sys
from pathlib import Path

from backend.utils import get_ffmpeg_dir


def find_ffmpeg() -> Path | None:
    """Return the path to the ffmpeg executable, or None if unavailable."""
    ffmpeg_dir = get_ffmpeg_dir()
    if not ffmpeg_dir:
        return None

    exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    candidate = Path(ffmpeg_dir) / exe_name
    return candidate if candidate.is_file() else None


def is_ffmpeg_available() -> bool:
    """Return True if a usable ffmpeg executable can be found."""
    return find_ffmpeg() is not None
