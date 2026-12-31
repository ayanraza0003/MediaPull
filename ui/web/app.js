(() => {
  "use strict";

  const state = {
    mode: "video",
    audioBitrate: "192",
    audioBitrates: ["320", "192", "128"],
    folder: "",
    cookiesBrowser: "",
    cookiesFile: "",
    defaultPalette: ["#FF5E62", "#FF9F43"],
    lastUrl: "",
    lastInfo: null,
    selectedFormat: null,
    selectedQuality: null,
    isDownloading: false,
    previewReqId: 0,
    debounceTimer: null,
  };

  const $ = (id) => document.getElementById(id);

  function hexToRgba(hex, alpha) {
    const clean = (hex || "#FF5E62").replace("#", "");
    const n = parseInt(clean.length === 3
      ? clean.split("").map((c) => c + c).join("")
      : clean, 16);
    const r = (n >> 16) & 255;
    const g = (n >> 8) & 255;
    const b = n & 255;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function compactPath(path) {
    if (!path) return "Downloads";
    if (path.length <= 30) return path;
    const parts = path.split(/[\\/]+/).filter(Boolean);
    if (parts.length <= 3) return path;
    return `${parts[0]}\\…\\${parts[parts.length - 2]}\\${parts[parts.length - 1]}`;
  }

  function applyPalette(palette, thumbUrl) {
    const [c1, c2] = (palette && palette.length >= 2) ? palette : state.defaultPalette;
    const root = document.documentElement.style;
    root.setProperty("--glow-1", c1);
    root.setProperty("--glow-2", c2);
    root.setProperty("--glow-1-soft", hexToRgba(c1, 0.28));
    root.setProperty("--glow-2-soft", hexToRgba(c2, 0.24));
    root.setProperty("--glow-1-bdr", hexToRgba(c1, 0.56));
    root.setProperty("--glow-2-bdr", hexToRgba(c2, 0.54));
    root.setProperty("--glow-1-halo", hexToRgba(c1, 0.14));
    root.setProperty("--glow-2-halo", hexToRgba(c2, 0.12));

    const ambient = $("ambientThumb");
    if (thumbUrl) {
      ambient.style.backgroundImage = `url("${thumbUrl}")`;
      ambient.classList.add("visible");
    } else {
      ambient.classList.remove("visible");
    }
  }

  function setStatus(label, kind = "ready") {
    $("statusText").textContent = label;
    $("statusPill").dataset.state = kind;
  }

  function showPreviewLayer(which) {
    $("emptyState").classList.toggle("hidden", which !== "empty");
    $("loadingState").classList.toggle("hidden", which !== "loading");
    $("errorPreview").classList.toggle("hidden", which !== "error");
    const img = $("thumbImg");
    const badges = $("floatingBadges");
    if (which === "image") {
      img.classList.remove("hidden");
      requestAnimationFrame(() => img.classList.add("visible"));
      badges.classList.remove("hidden");
    } else {
      img.classList.remove("visible");
      img.classList.add("hidden");
      badges.classList.add("hidden");
      $("thumbStage").classList.remove("is-vertical");
      $("thumbBackdrop").style.backgroundImage = "";
    }
  }

  function resetPreview() {
    state.lastInfo = null;
    state.lastUrl = "";
    state.selectedFormat = null;
    state.selectedQuality = null;
    applyPalette(state.defaultPalette, "");
    showPreviewLayer("empty");
    $("mediaTitle").textContent = "Ready when you are";
    $("mediaTitle").classList.add("is-idle");
    $("mediaChannel").textContent = "Supports HD video & crisp MP3 audio";
    $("viewsSep").classList.add("hidden");
    $("mediaViews").classList.add("hidden");
    renderQualityChips();
    if (!state.isDownloading) setStatus("Ready", "ready");
  }

  function renderQualityChips() {
    const grid = $("chipGrid");
    grid.innerHTML = "";
    grid.classList.remove("cols-3", "cols-1");

    if (state.mode === "audio") {
      $("qualityLabel").textContent = "Bitrate";
      $("qualityHint").textContent = "MP3 · FFmpeg";
      grid.classList.add("cols-3");
      state.audioBitrates.forEach((br) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "q-chip" + (state.audioBitrate === br ? " active" : "");
        btn.textContent = `${br} kbps`;
        btn.onclick = () => selectAudioBitrate(br);
        grid.appendChild(btn);
      });
      state.selectedFormat = "bestaudio";
      state.selectedQuality = `MP3-${state.audioBitrate}k`;
      return;
    }

    $("qualityLabel").textContent = "Quality";
    if (!state.lastInfo || !state.lastInfo.qualities?.length) {
      $("qualityHint").textContent = "Auto-picks best stream";
      grid.classList.add("cols-1");
      const ph = document.createElement("button");
      ph.type = "button";
      ph.className = "q-chip placeholder";
      ph.disabled = true;
      ph.textContent = "Best available · load a link to pick resolution";
      grid.appendChild(ph);
      return;
    }

    const qualities = state.lastInfo.qualities;
    $("qualityHint").textContent = `${qualities.length} streams found`;
    qualities.forEach((q, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      const isSelected = state.selectedQuality
        ? state.selectedQuality === q.label
        : idx === 0;
      btn.className = "q-chip" + (isSelected ? " active" : "");
      btn.textContent = q.label;
      btn.onclick = () => selectVideoQuality(q.label, q.format_id);
      grid.appendChild(btn);
    });

    if (!state.selectedQuality) {
      state.selectedQuality = qualities[0].label;
      state.selectedFormat = qualities[0].format_id;
    }
  }

  function selectVideoQuality(label, formatId) {
    state.selectedQuality = label;
    state.selectedFormat = formatId;
    document.querySelectorAll("#chipGrid .q-chip").forEach((el) => {
      el.classList.toggle("active", el.textContent === label);
    });
  }

  function selectAudioBitrate(br) {
    state.audioBitrate = br;
    state.selectedFormat = "bestaudio";
    state.selectedQuality = `MP3-${br}k`;
    document.querySelectorAll("#chipGrid .q-chip").forEach((el) => {
      el.classList.toggle("active", el.textContent === `${br} kbps`);
    });
    api()?.set_audio_bitrate(br);
  }

  function setMode(mode, persist = true) {
    if (state.isDownloading) return;
    state.mode = mode;
    $("modeSegmented").dataset.active = mode;
    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === mode);
    });
    if (persist) api()?.set_mode(mode);
    renderQualityChips();
  }

  function updateClearVisibility() {
    const hasText = $("urlInput").value.trim().length > 0;
    $("clearBtn").classList.toggle("hidden", !hasText);
  }

  function showDock(which) {
    $("progressState").classList.toggle("hidden", which !== "progress");
    $("successBanner").classList.toggle("hidden", which !== "success");
    $("errorBanner").classList.toggle("hidden", which !== "error");
  }

  function resetDock() {
    showDock("progress");
    const fill = $("progressFill");
    fill.classList.remove("indeterminate", "cancelled");
    fill.style.width = "0%";
    $("progLabel").textContent = "Idle";
    $("progStats").textContent = "0%";
    $("downloadBtn").disabled = false;
    $("ctaText").textContent = "Download";
    $("cancelBtn").classList.add("hidden");
    if (!state.isDownloading) setStatus("Ready", "ready");
  }

  async function triggerPreview(url) {
    const clean = (url || "").trim();
    updateClearVisibility();
    if (!clean) {
      api()?.cancel_preview();
      resetPreview();
      return;
    }

    state.lastUrl = clean;
    state.lastInfo = null;
    state.selectedFormat = null;
    state.selectedQuality = null;

    const res = await api()?.preview_url(clean);
    if (!res) return;
    state.previewReqId = res.req_id;

    if (res.status === "empty") {
      resetPreview();
    } else if (res.status === "invalid") {
      showPreviewLayer("error");
      $("errorPreviewMsg").textContent = res.error;
      $("mediaTitle").textContent = "Invalid URL";
      $("mediaTitle").classList.remove("is-idle");
      $("mediaChannel").textContent = "Check that link and try again";
      $("viewsSep").classList.add("hidden");
      $("mediaViews").classList.add("hidden");
      renderQualityChips();
      if (!state.isDownloading) setStatus("Invalid URL", "warning");
    } else if (res.status === "loading") {
      showPreviewLayer("loading");
      $("mediaTitle").textContent = "Fetching media info…";
      $("mediaTitle").classList.add("is-idle");
      $("mediaChannel").textContent = "Contacting source";
      $("viewsSep").classList.add("hidden");
      $("mediaViews").classList.add("hidden");
      renderQualityChips();
      if (!state.isDownloading) setStatus("Fetching", "fetching");
    }
  }

  function schedulePreview() {
    updateClearVisibility();
    clearTimeout(state.debounceTimer);
    const val = $("urlInput").value.trim();
    if (val === state.lastUrl && state.lastInfo) return;
    state.debounceTimer = setTimeout(() => triggerPreview(val), 600);
  }

  async function startDownload() {
    const url = $("urlInput").value.trim();
    if (!url) {
      $("errorText").textContent = "Paste a video link first.";
      showDock("error");
      setStatus("Missing URL", "warning");
      return;
    }

    const usePreview = url === state.lastUrl && state.lastInfo !== null;
    const params = {
      url,
      folder: state.folder,
      mode: state.mode,
      audio_bitrate: state.audioBitrate,
      format_id: usePreview ? (state.selectedFormat || "best") : (state.mode === "audio" ? "bestaudio" : "best"),
      quality_name: usePreview
        ? (state.selectedQuality || (state.mode === "audio" ? `MP3-${state.audioBitrate}k` : "Best"))
        : (state.mode === "audio" ? `MP3-${state.audioBitrate}k` : "Best"),
    };

    const res = await api()?.start_download(params);
    if (!res || !res.ok) {
      $("errorText").textContent = res?.error || "Unable to start download.";
      showDock("error");
      setStatus("Error", "error");
      return;
    }

    state.isDownloading = true;
    showDock("progress");
    const fill = $("progressFill");
    fill.classList.remove("indeterminate", "cancelled");
    fill.style.width = "2%";
    $("progLabel").textContent = "Preparing stream…";
    $("progStats").textContent = "0%";
    $("downloadBtn").disabled = true;
    $("ctaText").textContent = "Downloading…";
    $("cancelBtn").classList.remove("hidden");
    setStatus("Downloading", "downloading");
  }

  function api() {
    return window.pywebview && window.pywebview.api;
  }

  // Callbacks pushed from Python bridge
  window.__mp = {
    onPreviewResult(data) {
      if (data.req_id !== state.previewReqId) return;

      if (data.status === "error") {
        state.lastInfo = null;
        showPreviewLayer("error");
        $("errorPreviewMsg").textContent = data.error || "Could not load preview";
        $("mediaTitle").textContent = "Preview unavailable";
        $("mediaTitle").classList.remove("is-idle");
        $("mediaChannel").textContent = "You can still try downloading the link";
        $("viewsSep").classList.add("hidden");
        $("mediaViews").classList.add("hidden");
        renderQualityChips();
        if (!state.isDownloading) setStatus("Error", "error");
        return;
      }

      state.lastInfo = data;
      state.selectedFormat = null;
      state.selectedQuality = null;

      $("mediaTitle").textContent = data.title;
      $("mediaTitle").classList.remove("is-idle");
      $("mediaChannel").textContent = data.channel;

      if (data.views) {
        $("viewsSep").classList.remove("hidden");
        $("mediaViews").classList.remove("hidden");
        $("mediaViews").textContent = data.views;
      } else {
        $("viewsSep").classList.add("hidden");
        $("mediaViews").classList.add("hidden");
      }

      if (data.extractor) {
        $("platformBadge").textContent = data.extractor;
        $("platformBadge").classList.remove("hidden");
      } else {
        $("platformBadge").classList.add("hidden");
      }

      if (data.duration) {
        $("durationBadge").textContent = data.duration;
        $("durationBadge").classList.remove("hidden");
      } else {
        $("durationBadge").classList.add("hidden");
      }

      applyPalette(data.palette, data.thumbnail);

      if (data.thumbnail) {
        const img = $("thumbImg");
        img.src = data.thumbnail;
        $("thumbStage").classList.toggle("is-vertical", Boolean(data.is_vertical));
        $("thumbBackdrop").style.backgroundImage = data.is_vertical ? `url("${data.thumbnail}")` : "";
        showPreviewLayer("image");
      } else {
        showPreviewLayer("empty");
      }

      renderQualityChips();
      if (!state.isDownloading) setStatus("Ready", "ready");
    },

    onDownloadEvent(ev) {
      const fill = $("progressFill");
      if (ev.type === "progress") {
        fill.classList.remove("indeterminate", "cancelled");
        const pct = ev.percent !== null && ev.percent !== undefined
          ? Math.round(ev.percent * 100)
          : null;
        if (pct !== null) {
          fill.style.width = `${Math.max(2, pct)}%`;
          $("progLabel").textContent = `Downloading · ${pct}%`;
        } else {
          $("progLabel").textContent = "Downloading…";
        }
        $("progStats").textContent = `${ev.speed || "—"}  ·  ${ev.eta || "—"}`;
      } else if (ev.type === "processing") {
        fill.classList.add("indeterminate");
        $("progLabel").textContent = ev.message || "Processing…";
        $("progStats").textContent = "Finalizing";
        setStatus("Processing", "processing");
      } else if (ev.type === "success") {
        state.isDownloading = false;
        $("downloadBtn").disabled = false;
        $("ctaText").textContent = "Download";
        $("cancelBtn").classList.add("hidden");
        $("successText").textContent = ev.mode === "audio"
          ? `Saved MP3 (${ev.quality_name})`
          : `Saved video (${ev.quality_name})`;
        showDock("success");
        setStatus("Done", "done");
      } else if (ev.type === "cancelled") {
        state.isDownloading = false;
        $("downloadBtn").disabled = false;
        $("ctaText").textContent = "Download";
        $("cancelBtn").classList.add("hidden");
        fill.classList.remove("indeterminate");
        fill.classList.add("cancelled");
        $("progLabel").textContent = "Cancelled";
        $("progStats").textContent = "—";
        setStatus("Cancelled", "warning");
      } else if (ev.type === "error") {
        state.isDownloading = false;
        $("downloadBtn").disabled = false;
        $("ctaText").textContent = "Download";
        $("cancelBtn").classList.add("hidden");
        $("errorText").textContent = ev.message || "Download failed";
        showDock("error");
        setStatus("Error", "error");
      }
    },
  };

  async function init() {
    const s = await api().get_initial_state();
    state.mode = s.mode;
    state.audioBitrate = s.audio_bitrate;
    state.audioBitrates = s.audio_bitrates;
    state.folder = s.folder;
    state.defaultPalette = s.default_palette;

    if (s.logo_data_url) {
      $("appLogo").src = s.logo_data_url;
      $("aboutLogo").src = s.logo_data_url;
    }

    $("versionTag").textContent = `v${s.version}`;
    $("footerVer").textContent = `v${s.version}`;
    $("ytdlpTag").textContent = `yt-dlp ${s.ytdlp_version}`;
    $("aboutSub").textContent = `v${s.version} · by Ayan Raza`;
    $("aboutYtdlp").textContent = s.ytdlp_version;
    $("aboutFfmpeg").textContent = s.ffmpeg_ok ? "Detected" : "Missing";
    $("aboutUi").textContent = `WebView2 · pywebview ${s.pywebview_version}`;

    const ff = $("ffmpegStatus");
    if (s.ffmpeg_ok) {
      ff.classList.remove("missing");
      ff.querySelector("span:last-child").textContent = "FFmpeg ready";
    } else {
      ff.classList.add("missing");
      ff.querySelector("span:last-child").textContent = "FFmpeg missing";
    }

    $("folderPath").textContent = compactPath(s.folder);
    $("folderPath").title = s.folder;

    // Cookie & JS runtime settings
    state.cookiesBrowser = s.cookies_browser || "";
    state.cookiesFile = s.cookies_file || "";
    const refreshCookiesUi = () => {
      document.querySelectorAll("#cookieBrowserGrid .q-chip").forEach((btn) => {
        btn.classList.toggle("active", (btn.dataset.browser || "") === state.cookiesBrowser);
      });
      const fileLbl = $("cookiesFilePath");
      if (state.cookiesFile) {
        fileLbl.textContent = compactPath(state.cookiesFile);
        fileLbl.title = state.cookiesFile;
        $("clearCookiesFileBtn").classList.remove("hidden");
      } else {
        fileLbl.textContent = "None selected";
        fileLbl.title = "";
        $("clearCookiesFileBtn").classList.add("hidden");
      }
    };
    refreshCookiesUi();
    $("settingsJsRuntime").textContent = (s.js_runtimes && s.js_runtimes.length)
      ? s.js_runtimes.join(", ")
      : "None found";

    setMode(s.mode, false);
    applyPalette(s.defaultPalette, "");

    // Wire events
    $("urlInput").addEventListener("input", schedulePreview);
    $("urlInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        clearTimeout(state.debounceTimer);
        triggerPreview($("urlInput").value);
      }
    });
    $("clearBtn").addEventListener("click", () => {
      clearTimeout(state.debounceTimer);
      $("urlInput").value = "";
      updateClearVisibility();
      triggerPreview("");
      $("urlInput").focus();
    });
    $("pasteBtn").addEventListener("click", async () => {
      const res = await api().paste_clipboard();
      if (res?.text) {
        $("urlInput").value = res.text;
        updateClearVisibility();
        clearTimeout(state.debounceTimer);
        triggerPreview(res.text);
      }
    });

    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => setMode(btn.dataset.mode));
    });

    $("browseBtn").addEventListener("click", async () => {
      const res = await api().choose_folder();
      if (res?.folder) {
        state.folder = res.folder;
        $("folderPath").textContent = compactPath(res.folder);
        $("folderPath").title = res.folder;
      }
    });

    $("downloadBtn").addEventListener("click", startDownload);
    $("cancelBtn").addEventListener("click", () => {
      $("progLabel").textContent = "Cancelling…";
      setStatus("Cancelling", "warning");
      api().cancel_download();
    });
    $("openFolderBtn").addEventListener("click", () => api().open_folder(state.folder));
    $("resetBtn").addEventListener("click", resetDock);
    $("dismissErrorBtn").addEventListener("click", resetDock);

    // Settings modal
    $("settingsBtn").addEventListener("click", () => $("settingsModal").classList.remove("hidden"));
    $("closeSettingsBtn").addEventListener("click", () => $("settingsModal").classList.add("hidden"));
    $("settingsModal").addEventListener("click", (e) => {
      if (e.target === $("settingsModal")) $("settingsModal").classList.add("hidden");
    });
    document.querySelectorAll("#cookieBrowserGrid .q-chip").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const res = await api().set_cookies_browser(btn.dataset.browser || "");
        state.cookiesBrowser = res?.cookies_browser ?? "";
        refreshCookiesUi();
      });
    });
    $("chooseCookiesFileBtn").addEventListener("click", async () => {
      const res = await api().choose_cookies_file();
      if (res?.cookies_file) {
        state.cookiesFile = res.cookies_file;
        refreshCookiesUi();
      }
    });
    $("clearCookiesFileBtn").addEventListener("click", async () => {
      await api().clear_cookies_file();
      state.cookiesFile = "";
      refreshCookiesUi();
    });

    // About modal
    $("aboutBtn").addEventListener("click", () => $("aboutModal").classList.remove("hidden"));
    $("closeAboutBtn").addEventListener("click", () => $("aboutModal").classList.add("hidden"));
    $("aboutModal").addEventListener("click", (e) => {
      if (e.target === $("aboutModal")) $("aboutModal").classList.add("hidden");
    });
    $("githubBtn").addEventListener("click", () => {
      api().open_external("https://github.com/ayanraza0003/MediaPull");
    });

    // Keyboard shortcut
    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "l") {
        e.preventDefault();
        $("urlInput").focus();
        $("urlInput").select();
      } else if (e.key === "Escape") {
        $("aboutModal").classList.add("hidden");
        $("settingsModal").classList.add("hidden");
      }
    });
  }

  window.addEventListener("pywebviewready", init);
})();
