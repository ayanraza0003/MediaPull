import os
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
import yt_dlp
from PIL import Image

from backend.downloader import DownloadCancelled, Downloader
from backend.ffmpeg import is_ffmpeg_available
from backend.preview import PreviewManager
from backend.settings import SettingsManager
from backend.thumbnail import ThumbnailManager
from backend.utils import (
    APP_NAME,
    APP_VERSION,
    format_duration,
    format_eta,
    format_speed,
    format_views,
    friendly_error,
    is_valid_url,
    resource_path,
)
from ui.styles import (
    ACCENT,
    ACCENT_GLOW,
    ACCENT_HOV,
    BG,
    BORDER,
    BORDER_SOFT,
    ERROR,
    ERROR_BDR,
    ERROR_BG,
    SUCCESS,
    SUCCESS_BDR,
    SUCCESS_BG,
    SUCCESS_HOV,
    SURFACE,
    SURFACE_2,
    SURFACE_3,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    WARNING,
    make_font,
)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

AUDIO_BITRATES = ["320", "192", "128"]


class AyanDownloaderPro(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self.title(f"Ayan Downloader Pro v{APP_VERSION}")
        self._set_icon()

        self.geometry("1000x730")
        self.minsize(920, 680)
        self._center(1000, 730)

        self.settings = SettingsManager()
        self.preview_manager = PreviewManager()
        self.thumbnail_manager = ThumbnailManager()

        initial_mode = self.settings.get("default_mode", "video")
        if initial_mode not in ("video", "audio"):
            initial_mode = "video"

        initial_bitrate = str(self.settings.get("audio_bitrate", "192"))
        if initial_bitrate not in AUDIO_BITRATES:
            initial_bitrate = "192"

        self.mode = ctk.StringVar(value=initial_mode)
        self.folder = ctk.StringVar(value=self.settings.get_download_folder())
        self.url_var = ctk.StringVar()
        self.audio_bitrate = initial_bitrate

        self._preview_after_id: str | None = None
        self._preview_req_id = 0
        self._last_info: dict | None = None
        self._last_url = ""
        self._thumbnail_img: ctk.CTkImage | None = None
        self._logo_img: ctk.CTkImage | None = None

        self.selected_quality: str | None = None
        self.selected_format: str | None = None
        self.quality_chips: list[tuple[ctk.CTkFrame, ctk.CTkLabel, str]] = []

        self._downloader: Downloader | None = None
        self._is_downloading = False
        self._ffmpeg_ok = is_ffmpeg_available()

        self._build_header()
        self._build_main()
        self._build_footer()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _set_icon(self) -> None:
        try:
            icon_path = resource_path("assets/app.ico")
            if icon_path.exists():
                self.iconbitmap(str(icon_path))
        except Exception:
            pass

    def _center(self, w: int, h: int) -> None:
        self.update_idletasks()
        x = (self.winfo_screenwidth() - w) // 2
        y = max((self.winfo_screenheight() - h) // 2, 0)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _safe_after(self, delay_ms: int, callback, *args) -> None:
        """Schedule a callback on the main thread only if the window still exists."""
        try:
            if self.winfo_exists():
                self.after(delay_ms, callback, *args)
        except Exception:
            pass

    def _on_close(self) -> None:
        if self._downloader is not None:
            self._downloader.cancel()
        if self._preview_after_id:
            try:
                self.after_cancel(self._preview_after_id)
            except Exception:
                pass
        self.destroy()

    # =================== HEADER ===================
    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent", height=92)
        header.pack(fill="x", padx=28, pady=(20, 6))
        header.pack_propagate(False)

        logo_path = resource_path("assets/logo.png")
        if logo_path.exists():
            try:
                with Image.open(logo_path) as raw_logo:
                    self._logo_img = ctk.CTkImage(
                        light_image=raw_logo.copy(),
                        dark_image=raw_logo.copy(),
                        size=(64, 64),
                    )
                ctk.CTkLabel(header, image=self._logo_img, text="").pack(
                    side="left", padx=(0, 18)
                )
            except Exception:
                pass

        text_wrap = ctk.CTkFrame(header, fg_color="transparent")
        text_wrap.pack(side="left", anchor="w")
        ctk.CTkLabel(
            text_wrap, text="AYAN DOWNLOADER PRO",
            font=make_font(24, "bold"), text_color=TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            text_wrap, text="Fast  •  High Quality  •  Video & MP3 Audio",
            font=make_font(13), text_color=TEXT_DIM,
        ).pack(anchor="w", pady=(2, 1))
        ctk.CTkLabel(
            text_wrap, text="Powered by yt-dlp + FFmpeg",
            font=make_font(11), text_color=TEXT_MUTED,
        ).pack(anchor="w")

        self.status_pill = ctk.CTkFrame(
            header, fg_color=SURFACE_2, corner_radius=999,
            border_width=1, border_color=BORDER, height=34,
        )
        self.status_lbl = ctk.CTkLabel(
            self.status_pill, text="●  Ready",
            font=make_font(12, "bold"), text_color=ACCENT,
        )
        self.status_lbl.pack(padx=14, pady=6)

        about_btn = ctk.CTkButton(
            header, text="ℹ  About", width=92, height=34,
            corner_radius=999, font=make_font(12, "bold"),
            fg_color=SURFACE_2, hover_color=SURFACE_3,
            border_width=1, border_color=BORDER,
            text_color=TEXT, command=self.show_about,
        )
        about_btn.pack(side="right", padx=(10, 0), pady=10)
        self.status_pill.pack(side="right", pady=10)

    def _set_status(self, text: str, color: str = ACCENT) -> None:
        self.status_lbl.configure(text=f"●  {text}", text_color=color)

    # =================== MAIN CARD ===================
    def _build_main(self) -> None:
        scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent",
            scrollbar_button_color=SURFACE_3,
            scrollbar_button_hover_color=BORDER,
        )
        scroll.pack(fill="both", expand=True, padx=28, pady=(6, 6))

        card = ctk.CTkFrame(
            scroll, fg_color=SURFACE, corner_radius=20,
            border_width=1, border_color=BORDER_SOFT,
        )
        card.pack(fill="x", padx=2, pady=2)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=26, pady=22)

        self._section_url(inner)
        self._section_preview(inner)
        self._section_mode(inner)
        self._section_folder(inner)
        self._section_actions(inner)
        self._section_progress(inner)

    # ---- URL ----
    def _section_url(self, parent) -> None:
        ctk.CTkLabel(
            parent, text="Paste Video URL",
            font=make_font(13, "bold"), text_color=TEXT_DIM,
        ).pack(anchor="w", pady=(0, 8))

        box = ctk.CTkFrame(
            parent, fg_color=SURFACE_2, corner_radius=14,
            border_width=1, border_color=BORDER, height=56,
        )
        box.pack(fill="x")
        box.pack_propagate(False)

        self.url_entry = ctk.CTkEntry(
            box, textvariable=self.url_var,
            placeholder_text="Paste YouTube or Instagram URL here…",
            font=make_font(14), text_color=TEXT,
            placeholder_text_color=TEXT_MUTED,
            fg_color="transparent", border_width=0, height=54,
        )
        self.url_entry.pack(side="left", fill="both", expand=True, padx=(18, 8))
        self.url_entry.bind("<Return>", lambda _e: self._trigger_preview_now())
        self.url_entry.bind("<KeyRelease>", self._schedule_preview)

        ctk.CTkButton(
            box, text="Clear", width=70, height=38,
            corner_radius=10, font=make_font(12, "bold"),
            fg_color="transparent", hover_color=SURFACE_3,
            text_color=TEXT_DIM, command=self._clear_url,
        ).pack(side="right", padx=(0, 8))

        ctk.CTkButton(
            box, text="📋  Paste", width=106, height=38,
            corner_radius=10, font=make_font(12, "bold"),
            fg_color=SURFACE_3, hover_color=BORDER,
            text_color=TEXT, command=self._paste,
        ).pack(side="right", padx=(0, 6))

    def _clear_url(self) -> None:
        if self._preview_after_id:
            self.after_cancel(self._preview_after_id)
            self._preview_after_id = None
        self._preview_req_id += 1
        self.url_var.set("")
        self._reset_preview()

    def _paste(self) -> None:
        try:
            url = self.clipboard_get().strip()
        except Exception:
            return

        if not url:
            return

        self.url_var.set(url)
        self._trigger_preview_now()

    def _trigger_preview_now(self) -> None:
        if self._preview_after_id:
            self.after_cancel(self._preview_after_id)
            self._preview_after_id = None
        self.load_preview(self.url_var.get().strip())

    def _schedule_preview(self, _event=None) -> None:
        url = self.url_var.get().strip()
        if url == self._last_url and self._last_info is not None:
            return
        if self._preview_after_id:
            self.after_cancel(self._preview_after_id)
        self._preview_after_id = self.after(700, self.load_preview, url)

    # ---- Preview ----
    def _section_preview(self, parent) -> None:
        wrap = ctk.CTkFrame(
            parent, fg_color=SURFACE_2, corner_radius=16,
            border_width=1, border_color=BORDER, height=132,
        )
        wrap.pack(fill="x", pady=(16, 0))
        wrap.pack_propagate(False)

        self.thumb_frame = ctk.CTkFrame(
            wrap, width=180, height=104, corner_radius=12, fg_color=ACCENT
        )
        self.thumb_frame.pack(side="left", padx=14, pady=14)
        self.thumb_frame.pack_propagate(False)

        self.thumb_label = ctk.CTkLabel(
            self.thumb_frame, text="▶",
            font=make_font(28, "bold"), text_color="#FFFFFF",
        )
        self.thumb_label.pack(expand=True, fill="both")

        info = ctk.CTkFrame(wrap, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=(4, 16), pady=14)

        self.title_lbl = ctk.CTkLabel(
            info, text="Paste a link to preview your media",
            font=make_font(15, "bold"), text_color=TEXT,
            anchor="w", justify="left", wraplength=640,
        )
        self.title_lbl.pack(anchor="w", fill="x")

        self.meta_lbl = ctk.CTkLabel(
            info, text="Channel  •  Duration  •  Views",
            font=make_font(12), text_color=TEXT_DIM,
            anchor="w", justify="left", wraplength=640,
        )
        self.meta_lbl.pack(anchor="w", fill="x", pady=(4, 10))

        self.chips = ctk.CTkFrame(info, fg_color="transparent")
        self.chips.pack(anchor="w", fill="x")

    def _clear_chips(self) -> None:
        for widget in self.chips.winfo_children():
            widget.destroy()
        self.quality_chips = []

    def _reset_preview(self) -> None:
        self._last_info = None
        self._last_url = ""
        self.selected_quality = None
        self.selected_format = None
        self._thumbnail_img = None
        self._clear_chips()
        self.thumb_label.configure(image="", text="▶")
        self.title_lbl.configure(text="Paste a link to preview your media", text_color=TEXT)
        self.meta_lbl.configure(text="Channel  •  Duration  •  Views", text_color=TEXT_DIM)
        if not self._is_downloading:
            self._set_status("Ready", ACCENT)

    def load_preview(self, url: str) -> None:
        url = (url or "").strip()
        if not url:
            self._reset_preview()
            return

        if not is_valid_url(url):
            self._last_info = None
            self._last_url = url
            self.selected_quality = None
            self.selected_format = None
            self._clear_chips()
            self.thumb_label.configure(image="", text="!")
            self.title_lbl.configure(text="Invalid URL", text_color=ERROR)
            self.meta_lbl.configure(
                text="Enter a valid link starting with http:// or https://",
                text_color=TEXT_DIM,
            )
            if not self._is_downloading:
                self._set_status("Invalid URL", WARNING)
            return

        self._preview_req_id += 1
        req_id = self._preview_req_id
        self._last_url = url
        self._last_info = None
        self.selected_quality = None
        self.selected_format = None
        self._clear_chips()
        self.thumb_label.configure(image="", text="…")
        self.title_lbl.configure(text="Fetching media info…", text_color=TEXT)
        self.meta_lbl.configure(text="Please wait a moment…", text_color=TEXT_DIM)
        if not self._is_downloading:
            self._set_status("Fetching", ACCENT_GLOW)

        threading.Thread(
            target=self._fetch_preview_worker,
            args=(req_id, url),
            daemon=True,
        ).start()

    def _fetch_preview_worker(self, req_id: int, url: str) -> None:
        info = self.preview_manager.get_info(url)
        if req_id != self._preview_req_id:
            return

        thumb_image = None
        if "error" not in info and info.get("thumbnail"):
            try:
                thumb_image = self.thumbnail_manager.get_image(info["thumbnail"])
            except Exception:
                thumb_image = None

        if req_id != self._preview_req_id:
            return

        self._safe_after(0, self._apply_preview_result, req_id, url, info, thumb_image)

    def _apply_preview_result(
        self, req_id: int, url: str, info: dict, thumb_image: Image.Image | None
    ) -> None:
        if req_id != self._preview_req_id:
            return

        if "error" in info:
            self._last_info = None
            self.selected_quality = None
            self.selected_format = None
            self._clear_chips()
            self._thumbnail_img = None
            self.thumb_label.configure(image="", text="✕")
            self.title_lbl.configure(text="Could not load preview", text_color=ERROR)
            self.meta_lbl.configure(text=info["error"], text_color=TEXT_DIM)
            if not self._is_downloading:
                self._set_status("Error", ERROR)
            return

        self._last_info = info
        self._last_url = url

        title = info.get("title") or "Untitled Media"
        if len(title) > 90:
            title = title[:87].rstrip() + "..."
        self.title_lbl.configure(text=title, text_color=TEXT)

        parts = [info.get("channel") or "Unknown"]
        dur = format_duration(info.get("duration"))
        if dur != "N/A":
            parts.append(dur)
        views = format_views(info.get("views"))
        if views:
            parts.append(views)
        extractor = info.get("extractor")
        if extractor:
            parts.append(extractor)

        self.meta_lbl.configure(text="  •  ".join(parts), text_color=TEXT_DIM)

        if thumb_image is not None:
            self._thumbnail_img = ctk.CTkImage(
                light_image=thumb_image,
                dark_image=thumb_image,
                size=(180, 104),
            )
            self.thumb_label.configure(text="", image=self._thumbnail_img)
        else:
            self._thumbnail_img = None
            self.thumb_label.configure(image="", text="▶")

        self._render_quality_chips()
        if not self._is_downloading:
            self._set_status("Ready", ACCENT)

    def _render_quality_chips(self) -> None:
        self._clear_chips()
        if self._last_info is None:
            return

        if self.mode.get() == "audio":
            for br in AUDIO_BITRATES:
                label_text = f"MP3 {br}k"
                self._create_chip(
                    label=label_text,
                    value=br,
                    on_click=lambda b=br: self._select_audio_bitrate(b),
                )
            self._select_audio_bitrate(self.audio_bitrate)
            return

        qualities = self._last_info.get("qualities") or {"Best": "best"}
        for quality, fmt_id in qualities.items():
            self._create_chip(
                label=quality,
                value=quality,
                on_click=lambda q=quality, f=fmt_id: self._select_quality(q, f),
            )

        first_quality, first_format = next(iter(qualities.items()))
        self._select_quality(first_quality, first_format)

    def _create_chip(self, label: str, value: str, on_click) -> None:
        chip = ctk.CTkFrame(
            self.chips, fg_color=SURFACE_3, corner_radius=999,
            border_width=1, border_color=BORDER, cursor="hand2",
        )
        chip.pack(side="left", padx=(0, 6))

        lbl = ctk.CTkLabel(
            chip, text=label, font=make_font(11, "bold"), text_color=TEXT_DIM
        )
        lbl.pack(padx=11, pady=3)

        chip.bind("<Button-1>", lambda _e: on_click())
        lbl.bind("<Button-1>", lambda _e: on_click())
        self.quality_chips.append((chip, lbl, value))

    def _highlight_chip(self, active_value: str) -> None:
        for chip, lbl, value in self.quality_chips:
            if value == active_value:
                chip.configure(fg_color="#2B1D45", border_color=ACCENT)
                lbl.configure(text_color="#FFFFFF")
            else:
                chip.configure(fg_color=SURFACE_3, border_color=BORDER)
                lbl.configure(text_color=TEXT_DIM)

    def _select_quality(self, quality: str, format_id: str) -> None:
        self.selected_quality = quality
        self.selected_format = format_id
        self._highlight_chip(quality)

    def _select_audio_bitrate(self, bitrate: str) -> None:
        self.audio_bitrate = bitrate
        self.selected_quality = f"MP3-{bitrate}k"
        self.selected_format = "bestaudio"
        self.settings.set("audio_bitrate", bitrate)
        self._highlight_chip(bitrate)

    # ---- Mode cards ----
    def _section_mode(self, parent) -> None:
        ctk.CTkLabel(
            parent, text="Download Mode",
            font=make_font(13, "bold"), text_color=TEXT_DIM,
        ).pack(anchor="w", pady=(18, 8))

        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x")
        row.grid_columnconfigure((0, 1), weight=1, uniform="m")

        self.card_video = self._mode_card(
            row, "🎥", "Video (MP4)",
            "Selected resolution merged with best audio", "video",
        )
        self.card_video.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.card_audio = self._mode_card(
            row, "🎵", "MP3 Audio",
            "Extract audio and convert to MP3 via FFmpeg", "audio",
        )
        self.card_audio.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._refresh_mode()

    def _mode_card(self, parent, icon: str, title: str, desc: str, value: str):
        card = ctk.CTkFrame(
            parent, fg_color=SURFACE_2, corner_radius=14,
            border_width=1, border_color=BORDER, height=88,
        )
        card.pack_propagate(False)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=12)

        ic = ctk.CTkLabel(inner, text=icon, font=make_font(26))
        ic.pack(side="left", padx=(0, 14))

        txt = ctk.CTkFrame(inner, fg_color="transparent")
        txt.pack(side="left", fill="both", expand=True)

        t = ctk.CTkLabel(txt, text=title, font=make_font(14, "bold"), text_color=TEXT)
        t.pack(anchor="w")
        d = ctk.CTkLabel(txt, text=desc, font=make_font(12), text_color=TEXT_DIM)
        d.pack(anchor="w")

        dot = ctk.CTkFrame(
            inner, width=18, height=18, corner_radius=999,
            fg_color=SURFACE_3, border_width=1, border_color=BORDER,
        )
        dot.pack(side="right")
        dot.pack_propagate(False)

        card._dot = dot
        card._value = value

        for w in (card, inner, ic, txt, t, d):
            w.bind("<Button-1>", lambda _e, v=value: self._set_mode(v))
            w.configure(cursor="hand2")
        return card

    def _set_mode(self, value: str) -> None:
        if self._is_downloading:
            return
        self.mode.set(value)
        self.settings.set("default_mode", value)
        self._refresh_mode()
        if self._last_info is not None:
            self._render_quality_chips()

    def _refresh_mode(self) -> None:
        for card in (self.card_video, self.card_audio):
            selected = card._value == self.mode.get()
            card.configure(
                border_color=ACCENT if selected else BORDER,
                fg_color="#221733" if selected else SURFACE_2,
                border_width=2 if selected else 1,
            )
            card._dot.configure(
                fg_color=ACCENT if selected else SURFACE_3,
                border_color=ACCENT_GLOW if selected else BORDER,
            )

    # ---- Folder ----
    def _section_folder(self, parent) -> None:
        ctk.CTkLabel(
            parent, text="Download Location",
            font=make_font(13, "bold"), text_color=TEXT_DIM,
        ).pack(anchor="w", pady=(18, 8))

        box = ctk.CTkFrame(
            parent, fg_color=SURFACE_2, corner_radius=14,
            border_width=1, border_color=BORDER, height=64,
        )
        box.pack(fill="x")
        box.pack_propagate(False)

        ic_wrap = ctk.CTkFrame(
            box, width=40, height=40, corner_radius=10, fg_color=SURFACE_3
        )
        ic_wrap.pack(side="left", padx=(14, 12), pady=12)
        ic_wrap.pack_propagate(False)
        ctk.CTkLabel(ic_wrap, text="📁", font=make_font(18)).pack(expand=True)

        txt = ctk.CTkFrame(box, fg_color="transparent")
        txt.pack(side="left", fill="both", expand=True, pady=10)
        ctk.CTkLabel(
            txt, text="Saved to", font=make_font(11), text_color=TEXT_MUTED
        ).pack(anchor="w")
        ctk.CTkLabel(
            txt, textvariable=self.folder,
            font=make_font(13, "bold"), text_color=TEXT,
        ).pack(anchor="w")

        ctk.CTkButton(
            box, text="Browse", width=100, height=38,
            corner_radius=10, font=make_font(12, "bold"),
            fg_color=SURFACE_3, hover_color=BORDER,
            text_color=TEXT, command=self._browse,
        ).pack(side="right", padx=14)

    def _browse(self) -> None:
        path = filedialog.askdirectory(initialdir=self.folder.get())
        if path:
            normalized = str(Path(path))
            self.folder.set(normalized)
            self.settings.set("download_folder", normalized)

    # ---- Action buttons ----
    def _section_actions(self, parent) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(22, 4))

        self.dl_btn = ctk.CTkButton(
            row, text="⬇   DOWNLOAD", height=54, corner_radius=16,
            font=make_font(15, "bold"), fg_color=ACCENT, hover_color=ACCENT_HOV,
            text_color="#FFFFFF", command=self._start_download,
        )
        self.dl_btn.pack(side="left", fill="x", expand=True)

        self.cancel_btn = ctk.CTkButton(
            row, text="✕  Cancel", width=130, height=54, corner_radius=16,
            font=make_font(14, "bold"), fg_color=ERROR_BG, hover_color=ERROR_BDR,
            border_width=1, border_color=ERROR_BDR,
            text_color=ERROR, command=self._cancel_download,
        )

    # ---- Progress & Result Cards ----
    def _section_progress(self, parent) -> None:
        self.prog_card = ctk.CTkFrame(
            parent, fg_color=SURFACE_2, corner_radius=16,
            border_width=1, border_color=BORDER,
        )
        self.prog_card.pack(fill="x", pady=(18, 0))

        top = ctk.CTkFrame(self.prog_card, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(16, 6))
        self.state_lbl = ctk.CTkLabel(
            top, text="Idle", font=make_font(14, "bold"),
            text_color=TEXT, anchor="w", justify="left", wraplength=700,
        )
        self.state_lbl.pack(side="left", fill="x", expand=True)
        self.pct_lbl = ctk.CTkLabel(
            top, text="0%", font=make_font(14, "bold"), text_color=ACCENT_GLOW
        )
        self.pct_lbl.pack(side="right", padx=(10, 0))

        self.bar = ctk.CTkProgressBar(
            self.prog_card, height=10, corner_radius=8,
            progress_color=ACCENT, fg_color=SURFACE_3,
        )
        self.bar.set(0)
        self.bar.pack(fill="x", padx=20, pady=(2, 10))

        meta = ctk.CTkFrame(self.prog_card, fg_color="transparent")
        meta.pack(fill="x", padx=20, pady=(0, 16))
        self.speed_lbl = ctk.CTkLabel(
            meta, text="Speed —", font=make_font(12), text_color=TEXT_DIM
        )
        self.speed_lbl.pack(side="left")
        self.eta_lbl = ctk.CTkLabel(
            meta, text="ETA —", font=make_font(12), text_color=TEXT_DIM
        )
        self.eta_lbl.pack(side="right")

        # Success card
        self.success_card = ctk.CTkFrame(
            parent, fg_color=SUCCESS_BG, corner_radius=16,
            border_width=1, border_color=SUCCESS_BDR,
        )
        s_inner = ctk.CTkFrame(self.success_card, fg_color="transparent")
        s_inner.pack(fill="x", padx=20, pady=16)

        check = ctk.CTkFrame(
            s_inner, width=44, height=44, corner_radius=22, fg_color=SUCCESS
        )
        check.pack(side="left", padx=(0, 14))
        check.pack_propagate(False)
        ctk.CTkLabel(
            check, text="✓", font=make_font(22, "bold"), text_color="#FFFFFF"
        ).pack(expand=True)

        s_txt = ctk.CTkFrame(s_inner, fg_color="transparent")
        s_txt.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(
            s_txt, text="Download Completed Successfully",
            font=make_font(14, "bold"), text_color=TEXT,
        ).pack(anchor="w")
        self.success_detail_lbl = ctk.CTkLabel(
            s_txt, text="Your file is ready in the destination folder.",
            font=make_font(12), text_color=TEXT_DIM,
        )
        self.success_detail_lbl.pack(anchor="w")

        actions = ctk.CTkFrame(s_inner, fg_color="transparent")
        actions.pack(side="right")
        ctk.CTkButton(
            actions, text="Open Folder", height=36, width=120,
            corner_radius=10, font=make_font(12, "bold"),
            fg_color=SUCCESS, hover_color=SUCCESS_HOV,
            command=self._open_folder,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="Download Another", height=36, width=150,
            corner_radius=10, font=make_font(12, "bold"),
            fg_color=SURFACE_3, hover_color=BORDER,
            text_color=TEXT, command=self._reset_progress,
        ).pack(side="left")

        # Error card
        self.error_card = ctk.CTkFrame(
            parent, fg_color=ERROR_BG, corner_radius=16,
            border_width=1, border_color=ERROR_BDR,
        )
        e_inner = ctk.CTkFrame(self.error_card, fg_color="transparent")
        e_inner.pack(fill="x", padx=20, pady=16)

        err_icon = ctk.CTkFrame(
            e_inner, width=44, height=44, corner_radius=22, fg_color=ERROR_BDR
        )
        err_icon.pack(side="left", padx=(0, 14))
        err_icon.pack_propagate(False)
        ctk.CTkLabel(
            err_icon, text="!", font=make_font(22, "bold"), text_color="#FFFFFF"
        ).pack(expand=True)

        e_txt = ctk.CTkFrame(e_inner, fg_color="transparent")
        e_txt.pack(side="left", fill="both", expand=True, padx=(0, 12))
        ctk.CTkLabel(
            e_txt, text="Download Failed",
            font=make_font(14, "bold"), text_color=ERROR,
        ).pack(anchor="w")
        self.error_detail_lbl = ctk.CTkLabel(
            e_txt, text="", font=make_font(12), text_color=TEXT_DIM,
            anchor="w", justify="left", wraplength=540,
        )
        self.error_detail_lbl.pack(anchor="w", fill="x")

        ctk.CTkButton(
            e_inner, text="Dismiss", height=36, width=100,
            corner_radius=10, font=make_font(12, "bold"),
            fg_color=SURFACE_3, hover_color=BORDER,
            text_color=TEXT, command=self._reset_progress,
        ).pack(side="right")

    # =================== FOOTER ===================
    def _build_footer(self) -> None:
        bar = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=0, height=34)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)

        ffmpeg_text = "●  FFmpeg Ready" if self._ffmpeg_ok else "●  FFmpeg Missing"
        ffmpeg_color = SUCCESS if self._ffmpeg_ok else WARNING
        ctk.CTkLabel(
            bar, text=ffmpeg_text, font=make_font(11, "bold"), text_color=ffmpeg_color
        ).pack(side="left", padx=14)

        ctk.CTkLabel(
            bar, text=f"yt-dlp {yt_dlp.version.__version__}  ·  v{APP_VERSION}  ·  Ayan Downloader Pro",
            font=make_font(11), text_color=TEXT_MUTED,
        ).pack(side="right", padx=14)

    # =================== DOWNLOAD FLOW ===================
    def _open_folder(self) -> None:
        folder = self.folder.get()
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except Exception:
            pass

    def _show_card(self, target: ctk.CTkFrame) -> None:
        for card in (self.prog_card, self.success_card, self.error_card):
            card.pack_forget()
        target.pack(fill="x", pady=(18, 0))

    def _reset_progress(self) -> None:
        self._show_card(self.prog_card)
        self.bar.set(0)
        self.pct_lbl.configure(text="0%")
        self.state_lbl.configure(text="Idle", text_color=TEXT)
        self.speed_lbl.configure(text="Speed —")
        self.eta_lbl.configure(text="ETA —")
        self.cancel_btn.pack_forget()
        self.dl_btn.configure(state="normal")
        self._set_status("Ready", ACCENT)

    def _start_download(self) -> None:
        url = self.url_var.get().strip()
        if not is_valid_url(url):
            self._show_error("Please enter a valid video URL starting with http:// or https://.")
            return

        save_path = self.folder.get().strip()
        if not save_path:
            self._show_error("Please select a download folder.")
            return

        # Only reuse preview-selected format when it belongs to the current URL.
        if url == self._last_url and self._last_info is not None:
            format_id = self.selected_format or "best"
            quality_name = self.selected_quality or (
                f"MP3-{self.audio_bitrate}k" if self.mode.get() == "audio" else "Best"
            )
        else:
            format_id = "best"
            quality_name = (
                f"MP3-{self.audio_bitrate}k" if self.mode.get() == "audio" else "Best"
            )

        self._is_downloading = True
        self._show_card(self.prog_card)
        self.bar.set(0)
        self.pct_lbl.configure(text="0%")
        self.speed_lbl.configure(text="Speed —")
        self.eta_lbl.configure(text="ETA —")
        self.state_lbl.configure(text="Preparing download…", text_color=TEXT)
        self._set_status("Downloading", ACCENT_GLOW)

        self.dl_btn.configure(state="disabled")
        self.cancel_btn.pack(side="right", padx=(10, 0))
        self.cancel_btn.configure(state="normal")

        self._downloader = Downloader(
            url=url,
            save_path=save_path,
            format_id=format_id,
            quality_name=quality_name,
            mode=self.mode.get(),
            audio_bitrate=self.audio_bitrate,
            progress_hook=self._on_progress_hook,
            postprocessor_hook=self._on_postprocessor_hook,
        )

        threading.Thread(
            target=self._download_worker,
            args=(self._downloader,),
            daemon=True,
        ).start()

    def _cancel_download(self) -> None:
        if self._downloader is not None:
            self._downloader.cancel()
            self.cancel_btn.configure(state="disabled")
            self.state_lbl.configure(text="Cancelling…", text_color=WARNING)
            self._set_status("Cancelling", WARNING)

    def _download_worker(self, downloader: Downloader) -> None:
        try:
            downloader.download()
            self._safe_after(0, self._on_download_success, downloader.mode, downloader.quality_name)
        except DownloadCancelled:
            self._safe_after(0, self._on_download_cancelled)
        except Exception as e:
            self._safe_after(0, self._show_error, friendly_error(e))
        finally:
            self._safe_after(0, self._finish_download_state)

    def _finish_download_state(self) -> None:
        self._is_downloading = False
        self._downloader = None
        self.cancel_btn.pack_forget()
        self.dl_btn.configure(state="normal")

    def _on_download_success(self, mode: str, quality_name: str) -> None:
        label = (
            f"MP3 saved ({quality_name})."
            if mode == "audio"
            else f"Video saved ({quality_name})."
        )
        self.success_detail_lbl.configure(text=label)
        self._show_card(self.success_card)
        self._set_status("Done", SUCCESS)

    def _on_download_cancelled(self) -> None:
        self._show_card(self.prog_card)
        self.state_lbl.configure(text="Download cancelled", text_color=WARNING)
        self.speed_lbl.configure(text="Speed —")
        self.eta_lbl.configure(text="ETA —")
        self._set_status("Cancelled", WARNING)

    def _show_error(self, message: str) -> None:
        self.error_detail_lbl.configure(text=message)
        self._show_card(self.error_card)
        self._set_status("Error", ERROR)

    def _on_progress_hook(self, data: dict) -> None:
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes") or 0
            percent = (downloaded / total) if total else None
            speed = data.get("speed")
            eta = data.get("eta")
            self._safe_after(0, self._update_progress_ui, percent, speed, eta)
        elif status == "finished":
            self._safe_after(0, self._set_processing_state, "Processing media…")

    def _on_postprocessor_hook(self, data: dict) -> None:
        if data.get("status") == "started":
            pp = (data.get("postprocessor") or "").lower()
            if "extractaudio" in pp:
                msg = "Converting audio to MP3…"
            elif "merger" in pp:
                msg = "Merging video and audio…"
            else:
                msg = "Finalizing file…"
            self._safe_after(0, self._set_processing_state, msg)

    def _update_progress_ui(
        self, percent: float | None, speed, eta
    ) -> None:
        if not self._is_downloading:
            return
        if percent is not None:
            clamped = max(0.0, min(1.0, percent))
            self.bar.set(clamped)
            self.pct_lbl.configure(text=f"{clamped * 100:.1f}%")
        self.speed_lbl.configure(text=f"Speed  {format_speed(speed)}")
        self.eta_lbl.configure(text=f"ETA  {format_eta(eta)}")
        self.state_lbl.configure(text="Downloading…", text_color=TEXT)

    def _set_processing_state(self, message: str) -> None:
        if not self._is_downloading:
            return
        self.bar.set(1.0)
        self.pct_lbl.configure(text="100%")
        self.state_lbl.configure(text=message, text_color=ACCENT_GLOW)
        self.speed_lbl.configure(text="Speed —")
        self.eta_lbl.configure(text="ETA —")
        self._set_status("Processing", ACCENT_GLOW)

    # =================== ABOUT ===================
    def show_about(self) -> None:
        about = ctk.CTkToplevel(self)
        about.title("About Ayan Downloader Pro")
        about.geometry("420x360")
        about.resizable(False, False)
        about.configure(fg_color=SURFACE)
        about.grab_set()

        ctk.CTkLabel(
            about, text=APP_NAME, font=make_font(22, "bold"), text_color=ACCENT
        ).pack(pady=(24, 4))
        ctk.CTkLabel(
            about, text=f"Version {APP_VERSION}",
            font=make_font(13), text_color=TEXT_DIM,
        ).pack()

        ctk.CTkLabel(
            about, text="Developed by", font=make_font(12), text_color=TEXT_MUTED
        ).pack(pady=(20, 2))
        ctk.CTkLabel(
            about, text="Ayan Raza", font=make_font(16, "bold"), text_color=TEXT
        ).pack()

        ffmpeg_status = "Detected" if self._ffmpeg_ok else "Not found"
        ctk.CTkLabel(
            about,
            text=(
                f"yt-dlp: {yt_dlp.version.__version__}\n"
                f"FFmpeg: {ffmpeg_status}\n"
                f"CustomTkinter: {ctk.__version__}"
            ),
            justify="center",
            font=make_font(13),
            text_color=TEXT_DIM,
        ).pack(pady=18)

        ctk.CTkLabel(
            about, text="© 2026 Ayan Downloader Pro",
            font=make_font(11), text_color=TEXT_MUTED,
        ).pack()

        ctk.CTkButton(
            about, text="Close", width=120, corner_radius=10,
            fg_color=ACCENT, hover_color=ACCENT_HOV, command=about.destroy,
        ).pack(pady=18)
