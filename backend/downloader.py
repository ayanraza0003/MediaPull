import threading
from pathlib import Path
from typing import Callable

import yt_dlp

from backend.ffmpeg import is_ffmpeg_available
from backend.utils import apply_auth_options, get_ffmpeg_dir, is_valid_url


class DownloadCancelled(Exception):
    """Raised when the user cancels an active download."""


class Downloader:
    def __init__(
        self,
        url: str,
        save_path: str,
        format_id: str | None = None,
        quality_name: str = "Best",
        mode: str = "video",
        audio_bitrate: str = "192",
        progress_hook: Callable[[dict], None] | None = None,
        postprocessor_hook: Callable[[dict], None] | None = None,
        cookies_from_browser: str | None = None,
        cookies_file: str | None = None,
    ):
        self.url = (url or "").strip()
        self.save_path = save_path
        self.format_id = format_id or "best"
        self.quality_name = quality_name or ("MP3" if mode == "audio" else "Best")
        self.mode = mode
        self.audio_bitrate = str(audio_bitrate or "192")
        self.progress_hook = progress_hook
        self.postprocessor_hook = postprocessor_hook
        self.cookies_from_browser = cookies_from_browser
        self.cookies_file = cookies_file
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        """Signal the active download to stop on the next progress tick."""
        self._cancelled.set()

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()

    def _wrapped_progress_hook(self, data: dict) -> None:
        if self._cancelled.is_set():
            raise DownloadCancelled("Download cancelled by user.")
        if self.progress_hook:
            self.progress_hook(data)

    def _wrapped_postprocessor_hook(self, data: dict) -> None:
        if self._cancelled.is_set():
            raise DownloadCancelled("Download cancelled by user.")
        if self.postprocessor_hook:
            self.postprocessor_hook(data)

    def build_options(self) -> dict:
        ffmpeg_dir = get_ffmpeg_dir()
        has_ffmpeg = is_ffmpeg_available()

        save_dir = Path(self.save_path)
        save_dir.mkdir(parents=True, exist_ok=True)

        ydl_opts: dict = {
            "progress_hooks": [self._wrapped_progress_hook],
            "postprocessor_hooks": [self._wrapped_postprocessor_hook],
            "noplaylist": True,
            "windowsfilenames": True,
            "quiet": True,
            "no_warnings": True,
            "retries": 3,
            "fragment_retries": 3,
            "socket_timeout": 20,
        }

        if ffmpeg_dir:
            ydl_opts["ffmpeg_location"] = ffmpeg_dir

        apply_auth_options(ydl_opts, self.cookies_from_browser, self.cookies_file)

        if self.mode == "audio":
            if not has_ffmpeg:
                raise RuntimeError("FFmpeg is required for MP3 conversion but was not found.")

            ydl_opts["format"] = "bestaudio/best"
            ydl_opts["outtmpl"] = str(save_dir / f"%(title)s [MP3-{self.audio_bitrate}k].%(ext)s")
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": self.audio_bitrate,
                }
            ]
        else:
            safe_quality = self.quality_name.replace("/", "-").replace("\\", "-")
            ydl_opts["outtmpl"] = str(save_dir / f"%(title)s [{safe_quality}].%(ext)s")

            if has_ffmpeg:
                if self.format_id and self.format_id != "best":
                    ydl_opts["format"] = (
                        f"{self.format_id}+bestaudio[ext=m4a]/"
                        f"{self.format_id}+bestaudio/"
                        f"{self.format_id}/"
                        "bestvideo+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
                    )
                else:
                    ydl_opts["format"] = (
                        "bestvideo+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
                    )
                ydl_opts["merge_output_format"] = "mp4"
            else:
                ydl_opts["format"] = "best"

        return ydl_opts

    def download(self) -> None:
        if not is_valid_url(self.url):
            raise ValueError("Please enter a valid URL starting with http:// or https://.")

        if self._cancelled.is_set():
            raise DownloadCancelled("Download cancelled by user.")

        ydl_opts = self.build_options()

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([self.url])
