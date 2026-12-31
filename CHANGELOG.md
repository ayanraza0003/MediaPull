# Changelog

All notable changes to this project will be documented in this file.

---

## [v1.1.0] - 2026-12-31

### Added

* Cancel button to stop active downloads cleanly (`DownloadCancelled`)
* Selectable MP3 bitrate chips (`320k`, `192k`, `128k`) persisted in settings
* Clear button in the URL bar and dedicated readable error card
* FFmpeg detection status indicator in the footer and `yt-dlp`/FFmpeg versions in About
* Post-processor status messages (`Converting audio to MP3...`, `Merging video and audio...`)
* Shared backend utility module (`backend/utils.py`) and FFmpeg detection helper (`backend/ffmpeg.py`)
* New frosted-glass **Dynamic Media Glow** UI built with `pywebview` (Windows Edge WebView2) in `ui/web/` + `ui/bridge.py`, featuring a warm off-white porcelain theme, glowing gradient-stroked borders, and live thumbnail palette adaptation (`extract_palette` in `backend/thumbnail.py`)
* Optional Browser Cookies (`Chrome`, `Edge`, `Firefox`, `Brave`) and `cookies.txt` file picker in the new Settings modal (`%APPDATA%\MediaPull\config.json`)
* Automatic local JS runtime detection (`deno`, `node`, `bun`) passed to `yt-dlp` via `js_runtimes`

### Fixed

* Real MP3 conversion using `FFmpegExtractAudio` (removed forced `merge_output_format: "mp4"` in audio mode and fixed `[MP3-<bitrate>k]` output naming)
* Preview quality filtering no longer drops VP9/AV1 (`webm`) 1080p/1440p/4K streams while still preferring H.264/MP4 when tied
* Added `Best` format fallback for Instagram and extractors without standard height metadata
* Moved preview and thumbnail fetching to a background thread with request IDs to prevent UI freezing and stale results
* Wired up `SettingsManager` using `%APPDATA%\MediaPull\config.json` so installed builds can persist settings
* Fixed stale `selected_format` / `selected_quality` across URL and mode switches
* Fixed thumbnail play-button overlay collision and added aspect-preserving thumbnail resizing (`ImageOps.fit`)
* Made progress and error UI callbacks thread-safe and wrapped long titles/errors cleanly
* Improved error messages for `HTTP 429` rate-limiting, bot/sign-in verification, and locked browser cookie databases
* Updated `yt-dlp` requirement to `>=2026.12.12` and removed unused `ffmpeg-python`

### Changed

* Renamed project and application from *Ayan Downloader Pro* to **MediaPull**
* Replaced the legacy CustomTkinter UI (`ui/main_window.py`, `ui/styles.py`) with the `pywebview` WebView2 frontend (`ui/bridge.py`, `ui/web/`)
* Updated `requirements.txt` and `MediaPull.spec` to bundle `pywebview`, `pythonnet`, and `ui/web`
* Removed empty placeholder files (`ui/preview.py`, `ui/progress.py`)
* Excluded unnecessary `ffplay.exe` from PyInstaller bundling in `MediaPull.spec`
* Switched `installer.iss` from hardcoded paths to relative paths and bumped version to `1.1.0`

---

## [v1.0.0] - 2026-06-27

### 🎉 Initial Public Release

### Added

* Modern desktop UI built with CustomTkinter
* YouTube video downloading
* MP3 audio extraction
* Instagram media downloading
* Video thumbnail preview
* Download progress tracking
* Automatic FFmpeg integration
* Windows installer
* GitHub Releases support

### Improved

* Better user interface
* Cleaner project structure
* Bundled dependencies for standalone distribution

### Fixed

* FFmpeg packaging
* Asset loading after PyInstaller build
* Installer generation issues
* Thumbnail preview restoration
