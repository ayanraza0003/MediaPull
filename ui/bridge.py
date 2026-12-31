import base64
import ctypes
import json
import os
import threading
import time
import webbrowser
from pathlib import Path

import webview
import yt_dlp

from backend.downloader import DownloadCancelled, Downloader
from backend.ffmpeg import is_ffmpeg_available
from backend.preview import PreviewManager
from backend.settings import SettingsManager
from backend.thumbnail import DEFAULT_PALETTE, ThumbnailManager
from backend.utils import (
    APP_NAME,
    APP_VERSION,
    format_duration,
    format_eta,
    format_speed,
    format_views,
    friendly_error,
    get_js_runtimes,
    is_valid_url,
    resource_path,
)

AUDIO_BITRATES = ["320", "192", "128"]
COOKIE_BROWSERS = ["", "chrome", "edge", "firefox", "brave"]


def _read_clipboard_windows() -> str:
    """Read plain Unicode text from the Windows clipboard without Tkinter."""
    cf_unicodetext = 13
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.GetClipboardData.restype = ctypes.c_void_p

    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(cf_unicodetext)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr) or ""
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _logo_data_url() -> str:
    logo_path = resource_path("assets/logo.png")
    if not logo_path.exists():
        return ""
    encoded = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


class MediaPullBridge:
    """Python API exposed directly to the MediaPull WebView2 frontend."""

    def __init__(self):
        self._window: webview.Window | None = None
        self.settings = SettingsManager()
        self.preview_manager = PreviewManager()
        self.thumbnail_manager = ThumbnailManager()
        self._ffmpeg_ok = is_ffmpeg_available()

        self._lock = threading.Lock()
        self._preview_req_id = 0
        self._downloader: Downloader | None = None
        self._is_downloading = False
        self._last_progress_emit = 0.0
        self._logo_url = _logo_data_url()

    def attach_window(self, window: webview.Window) -> None:
        self._window = window

    def _emit(self, fn_name: str, payload: dict) -> None:
        if self._window is None:
            return
        try:
            js = f"window.__mp && window.__mp.{fn_name}({json.dumps(payload)})"
            self._window.evaluate_js(js)
        except Exception:
            pass

    # ---------- Initialization & Settings ----------
    def get_initial_state(self) -> dict:
        mode = self.settings.get("default_mode", "video")
        if mode not in ("video", "audio"):
            mode = "video"
        bitrate = str(self.settings.get("audio_bitrate", "192"))
        if bitrate not in AUDIO_BITRATES:
            bitrate = "192"
        return {
            "app_name": APP_NAME,
            "version": APP_VERSION,
            "ytdlp_version": yt_dlp.version.__version__,
            "ffmpeg_ok": self._ffmpeg_ok,
            "js_runtimes": list(get_js_runtimes().keys()),
            "mode": mode,
            "audio_bitrate": bitrate,
            "audio_bitrates": AUDIO_BITRATES,
            "folder": self.settings.get_download_folder(),
            "cookies_browser": self.settings.get("cookies_browser", ""),
            "cookies_file": self.settings.get("cookies_file", ""),
            "default_palette": list(DEFAULT_PALETTE),
            "logo_data_url": self._logo_url,
            "pywebview_version": getattr(webview, "__version__", "installed"),
        }

    def set_cookies_browser(self, browser: str) -> dict:
        b = str(browser or "").strip().lower()
        if b not in COOKIE_BROWSERS:
            b = ""
        self.settings.set("cookies_browser", b)
        return {"cookies_browser": b}

    def choose_cookies_file(self) -> dict:
        if self._window is None:
            return {"cookies_file": self.settings.get("cookies_file", "")}
        try:
            dialog_type = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
            if dialog_type is None:
                dialog_type = webview.OPEN_DIALOG
            result = self._window.create_file_dialog(
                dialog_type,
                file_types=("Cookies files (*.txt)", "All files (*.*)"),
            )
            if result and len(result) > 0:
                chosen = str(Path(result[0]))
                self.settings.set("cookies_file", chosen)
                return {"cookies_file": chosen}
        except Exception:
            pass
        return {"cookies_file": self.settings.get("cookies_file", "")}

    def clear_cookies_file(self) -> dict:
        self.settings.set("cookies_file", "")
        return {"cookies_file": ""}

    def set_mode(self, mode: str) -> dict:
        if mode in ("video", "audio"):
            self.settings.set("default_mode", mode)
        return {"mode": self.settings.get("default_mode", "video")}

    def set_audio_bitrate(self, bitrate: str) -> dict:
        br = str(bitrate)
        if br in AUDIO_BITRATES:
            self.settings.set("audio_bitrate", br)
        return {"audio_bitrate": str(self.settings.get("audio_bitrate", "192"))}

    def paste_clipboard(self) -> dict:
        try:
            text = _read_clipboard_windows().strip()
        except Exception:
            text = ""
        return {"text": text}

    def choose_folder(self) -> dict:
        if self._window is None:
            return {"folder": self.settings.get_download_folder()}
        try:
            dialog_type = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
            if dialog_type is None:
                dialog_type = webview.FOLDER_DIALOG
            result = self._window.create_file_dialog(
                dialog_type,
                directory=self.settings.get_download_folder(),
            )
            if result and len(result) > 0:
                normalized = str(Path(result[0]))
                self.settings.set("download_folder", normalized)
                return {"folder": normalized}
        except Exception:
            pass
        return {"folder": self.settings.get_download_folder()}

    def open_folder(self, folder: str | None = None) -> dict:
        target = folder or self.settings.get_download_folder()
        try:
            Path(target).mkdir(parents=True, exist_ok=True)
            os.startfile(target)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_external(self, url: str) -> dict:
        if is_valid_url(url):
            webbrowser.open(url)
            return {"ok": True}
        return {"ok": False}

    # ---------- Preview ----------
    def preview_url(self, url: str) -> dict:
        clean = (url or "").strip()
        with self._lock:
            self._preview_req_id += 1
            req_id = self._preview_req_id

        if not clean:
            return {"req_id": req_id, "status": "empty"}

        if not is_valid_url(clean):
            return {"req_id": req_id, "status": "invalid", "error": "URL must start with http:// or https://"}

        threading.Thread(
            target=self._preview_worker,
            args=(req_id, clean),
            daemon=True,
        ).start()
        return {"req_id": req_id, "status": "loading"}

    def cancel_preview(self) -> None:
        with self._lock:
            self._preview_req_id += 1

    def _preview_worker(self, req_id: int, url: str) -> None:
        info = self.preview_manager.get_info(
            url,
            cookies_from_browser=self.settings.get("cookies_browser", "") or None,
            cookies_file=self.settings.get("cookies_file", "") or None,
        )
        with self._lock:
            if req_id != self._preview_req_id:
                return

        if "error" in info:
            self._emit("onPreviewResult", {
                "req_id": req_id,
                "url": url,
                "status": "error",
                "error": info["error"],
            })
            return

        thumb_payload = None
        if info.get("thumbnail"):
            try:
                thumb_payload = self.thumbnail_manager.fetch_payload(info["thumbnail"])
            except Exception:
                thumb_payload = None

        with self._lock:
            if req_id != self._preview_req_id:
                return

        dur = format_duration(info.get("duration"))
        views = format_views(info.get("views"))
        qualities_map = info.get("qualities") or {"Best": "best"}
        qualities = [{"label": k, "format_id": v} for k, v in qualities_map.items()]

        self._emit("onPreviewResult", {
            "req_id": req_id,
            "url": url,
            "status": "ok",
            "title": info.get("title") or "Untitled Media",
            "channel": info.get("channel") or "Unknown",
            "duration": "" if dur == "N/A" else dur,
            "views": views or "",
            "extractor": info.get("extractor") or "",
            "qualities": qualities,
            "thumbnail": thumb_payload["data_url"] if thumb_payload else "",
            "palette": thumb_payload["palette"] if thumb_payload else list(DEFAULT_PALETTE),
            "is_vertical": thumb_payload["is_vertical"] if thumb_payload else False,
        })

    # ---------- Download ----------
    def start_download(self, params: dict) -> dict:
        if self._is_downloading:
            return {"ok": False, "error": "A download is already in progress."}

        url = str(params.get("url") or "").strip()
        if not is_valid_url(url):
            return {"ok": False, "error": "Enter a valid http:// or https:// URL."}

        save_path = str(params.get("folder") or self.settings.get_download_folder()).strip()
        if not save_path:
            return {"ok": False, "error": "Choose a destination folder."}

        mode = str(params.get("mode") or "video")
        if mode not in ("video", "audio"):
            mode = "video"

        audio_bitrate = str(params.get("audio_bitrate") or "192")
        if audio_bitrate not in AUDIO_BITRATES:
            audio_bitrate = "192"

        format_id = str(params.get("format_id") or ("bestaudio" if mode == "audio" else "best"))
        quality_name = str(
            params.get("quality_name")
            or (f"MP3-{audio_bitrate}k" if mode == "audio" else "Best")
        )

        self._is_downloading = True
        self._last_progress_emit = 0.0

        downloader = Downloader(
            url=url,
            save_path=save_path,
            format_id=format_id,
            quality_name=quality_name,
            mode=mode,
            audio_bitrate=audio_bitrate,
            progress_hook=self._on_progress,
            postprocessor_hook=self._on_postprocessor,
            cookies_from_browser=self.settings.get("cookies_browser", "") or None,
            cookies_file=self.settings.get("cookies_file", "") or None,
        )
        self._downloader = downloader

        threading.Thread(
            target=self._download_worker,
            args=(downloader,),
            daemon=True,
        ).start()
        return {"ok": True}

    def cancel_download(self) -> dict:
        if self._downloader is not None:
            self._downloader.cancel()
            return {"ok": True}
        return {"ok": False}

    def shutdown(self) -> None:
        self.cancel_preview()
        if self._downloader is not None:
            self._downloader.cancel()

    def _download_worker(self, downloader: Downloader) -> None:
        try:
            downloader.download()
            self._emit("onDownloadEvent", {
                "type": "success",
                "mode": downloader.mode,
                "quality_name": downloader.quality_name,
            })
        except DownloadCancelled:
            self._emit("onDownloadEvent", {"type": "cancelled"})
        except Exception as e:
            self._emit("onDownloadEvent", {
                "type": "error",
                "message": friendly_error(e),
            })
        finally:
            self._is_downloading = False
            self._downloader = None

    def _on_progress(self, data: dict) -> None:
        status = data.get("status")
        if status == "downloading":
            now = time.monotonic()
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes") or 0
            percent = (downloaded / total) if total else None
            # Throttle updates to keep UI buttery smooth
            if (now - self._last_progress_emit) < 0.065 and (percent is None or percent < 0.999):
                return
            self._last_progress_emit = now
            self._emit("onDownloadEvent", {
                "type": "progress",
                "percent": max(0.0, min(1.0, percent)) if percent is not None else None,
                "speed": format_speed(data.get("speed")),
                "eta": format_eta(data.get("eta")),
            })
        elif status == "finished":
            self._emit("onDownloadEvent", {
                "type": "processing",
                "message": "Processing media…",
            })

    def _on_postprocessor(self, data: dict) -> None:
        if data.get("status") == "started":
            pp = (data.get("postprocessor") or "").lower()
            if "extractaudio" in pp:
                msg = "Converting audio to MP3…"
            elif "merger" in pp:
                msg = "Merging video & audio…"
            else:
                msg = "Finalizing file…"
            self._emit("onDownloadEvent", {
                "type": "processing",
                "message": msg,
            })
