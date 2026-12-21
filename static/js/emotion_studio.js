/**
 * EMOTION STUDIO (Real-Time Facial Emotion Recognition + Match/Change Mood Recommender)
 * Also coordinates Persistent Mini-Player Shuffle/Repeat/Favorite ❤️, Home Dashboard Mood Cards,
 * Music Library Favorites/Listening History, Genre-to-Emotion connection, and Light/Dark Theme Settings.
 */
(function () {
  function esc(txt) {
    return String(txt || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function toast(msg, type = "info") {
    if (typeof window.AcousticToast === "function") window.AcousticToast(msg, type);
  }

  const EMO_DISPLAY_META = {
    Happy: { mood: "Energetic, Cheerful & Upbeat", badgeColor: "#30d158" },
    Sad: { mood: "Comforting, Mellow & Acoustic", badgeColor: "#64d2ff" },
    Angry: { mood: "Calming, Ambient & Soft Rock", badgeColor: "#ff9f0a" },
    Fearful: { mood: "Relaxing, Peaceful & Instrumental", badgeColor: "#bf5af2" },
    Disgusted: { mood: "Refreshing & Uplifting", badgeColor: "#5ac8fa" },
    Surprised: { mood: "Exciting & Energetic", badgeColor: "#ff375f" },
    Neutral: { mood: "Balanced, Chill & Lo-Fi", badgeColor: "#8e8e93" },
  };

  function greetingText() {
    const h = new Date().getHours();
    if (h < 12) return "Good Morning";
    if (h < 17) return "Good Afternoon";
    return "Good Evening";
  }

  // Expose player state flags globally so emotune.js / app.js can obey Shuffle & Repeat seamlessly
  window.AcousticPlayerPrefs = {
    shuffle: false,
    repeat: "off", // "off" | "all" | "one"
    favoritesMap: new Set(),
    favoritesList: [],
    historyList: [],
    currentTrackObj: null,
  };

  document.addEventListener("DOMContentLoaded", () => {
    // -----------------------------------------------------------------------
    // 1. Theme System (Apple Music Light / Obsidian Dark) & Settings Page
    // -----------------------------------------------------------------------
    const themeToggleBtn = document.getElementById("settings-theme-toggle");
    const themeLabelEl = document.getElementById("settings-theme-label");
    const setLangEl = document.getElementById("settings-pref-language");
    const setModeEl = document.getElementById("settings-pref-mood-mode");
    const setGenresEl = document.getElementById("settings-pref-genres");
    const setConsentEl = document.getElementById("settings-save-emotion-consent");
    const setSaveBtn = document.getElementById("settings-save-btn");

    function applyTheme(mode) {
      const isLight = String(mode || "dark").toLowerCase() === "light";
      document.body.classList.toggle("theme-light", isLight);
      try { localStorage.setItem("acoustic_theme", isLight ? "light" : "dark"); } catch (_) { }
      if (themeLabelEl) themeLabelEl.textContent = isLight ? "Apple Music Light Mode" : "Obsidian Dark Mode";
      if (themeToggleBtn) themeToggleBtn.textContent = isLight ? "Switch to Dark Mode" : "Switch to Light Mode";
    }

    try {
      const savedTheme = localStorage.getItem("acoustic_theme");
      if (savedTheme) applyTheme(savedTheme);
    } catch (_) { }

    if (themeToggleBtn) {
      themeToggleBtn.addEventListener("click", async () => {
        const nextMode = document.body.classList.contains("theme-light") ? "dark" : "light";
        applyTheme(nextMode);
        try {
          await fetch("/api/preferences", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ theme: nextMode }),
          });
        } catch (_) { }
      });
    }

    async function loadUserPreferences() {
      try {
        const res = await fetch("/api/preferences");
        const d = await res.json();
        if (!d.success || !d.preferences) return;
        const p = d.preferences;
        if (p.theme) applyTheme(p.theme);
        if (setLangEl && p.preferred_language) setLangEl.value = p.preferred_language;
        if (setModeEl && p.default_mood_mode) setModeEl.value = p.default_mood_mode;
        if (setGenresEl && p.preferred_genres !== undefined) setGenresEl.value = p.preferred_genres;
        if (setConsentEl) setConsentEl.checked = p.save_emotion_consent === "1";

        const studioConsent = document.getElementById("es-consent-save-checkbox");
        if (studioConsent) studioConsent.checked = p.save_emotion_consent === "1";
        const studioLang = document.getElementById("es-pref-language");
        if (studioLang && p.preferred_language) studioLang.value = p.preferred_language;
      } catch (_) { }
    }

    if (setSaveBtn) {
      setSaveBtn.addEventListener("click", async () => {
        try {
          const payload = {
            theme: document.body.classList.contains("theme-light") ? "light" : "dark",
            preferred_language: setLangEl ? setLangEl.value : "English",
            default_mood_mode: setModeEl ? setModeEl.value : "match",
            preferred_genres: setGenresEl ? setGenresEl.value.trim() : "",
            save_emotion_consent: setConsentEl && setConsentEl.checked ? "1" : "0",
          };
          const res = await fetch("/api/preferences", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          const d = await res.json();
          if (d.success) toast("Settings saved cleanly.", "success");
        } catch (e) {
          toast(e.message, "error");
        }
      });
    }

    // -----------------------------------------------------------------------
    // 2. Mini-Player Shuffle, Repeat, Favorites ❤️, Listening History & Home Mood Cards
    // -----------------------------------------------------------------------
    const favBtn = document.getElementById("player-fav-btn");
    const shuffleBtn = document.getElementById("player-shuffle-btn");
    const repeatBtn = document.getElementById("player-repeat-btn");
    const queueBtn = document.getElementById("player-queue-btn");

    function trackIdentifier(t) {
      if (!t) return "";
      if (t.youtube_id) return `yt:${t.youtube_id}`;
      return `ta:${(t.title || "").toLowerCase()}_${(t.artist || "").toLowerCase()}`;
    }

    function updatePlayerHeartUi() {
      if (!favBtn) return;
      const cur = window.AcousticPlayerPrefs.currentTrackObj;
      const isFav = cur && window.AcousticPlayerPrefs.favoritesMap.has(trackIdentifier(cur));
      favBtn.classList.toggle("active", Boolean(isFav));
      favBtn.title = isFav ? "Remove from Favorites" : "Save to Favorites";
    }

    function renderFavoritesList() {
      const grid = document.getElementById("library-favorites-grid");
      const countBadge = document.getElementById("library-favorites-count");
      const favs = window.AcousticPlayerPrefs.favoritesList || [];
      if (countBadge) countBadge.textContent = `${favs.length} Favorites`;
      if (!grid) return;
      if (favs.length === 0) {
        grid.innerHTML = `<div style="color:#8e8e93; font-size:13px; padding:16px;">No favorite tracks yet. Click the ❤️ heart on any playing song to save it here.</div>`;
        return;
      }
      grid.innerHTML = favs.map((s, idx) => `
        <div class="song-reco-card">
          <div class="song-reco-top">
            <div class="song-reco-art">${s.artwork_url ? `<img src="${esc(s.artwork_url)}" alt="Cover" style="width:100%;height:100%;object-fit:cover;">` : "&#9835;"}</div>
            <div class="song-reco-meta">
              <div class="song-reco-title">${esc(s.title)}</div>
              <div class="song-reco-artist">${esc(s.artist)}</div>
            </div>
          </div>
          <div class="song-reco-badges">
            <span class="song-reco-pill">${esc(s.language || "Global")}</span>
            <span class="song-reco-pill">${esc(s.genre || "Music")}</span>
          </div>
          <div class="song-reco-actions">
            <button type="button" class="action-pill-btn primary fav-play-btn" data-idx="${idx}" style="flex:1; justify-content:center; padding:6px 10px; font-size:11px;">&#9654; Play</button>
            <button type="button" class="action-pill-btn fav-del-btn" data-id="${s.id}" style="padding:6px 10px; font-size:11px;">Remove</button>
          </div>
        </div>`).join("");

      grid.querySelectorAll(".fav-play-btn").forEach((b) => {
        b.addEventListener("click", () => {
          const item = favs[Number(b.dataset.idx)];
          if (item && window.EmotunePlayer) window.EmotunePlayer.playSong(item, favs);
        });
      });
      grid.querySelectorAll(".fav-del-btn").forEach((b) => {
        b.addEventListener("click", async () => {
          const res = await fetch("/api/favorites", {
            method: "DELETE",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: Number(b.dataset.id) }),
          });
          const d = await res.json();
          if (d.success) syncFavorites(d.favorites || []);
        });
      });
    }

    function renderListeningHistoryList() {
      const tbody = document.getElementById("listening-history-tbody");
      const homeRecent = document.getElementById("home-recent-listens-grid");
      const list = window.AcousticPlayerPrefs.historyList || [];
      if (tbody) {
        tbody.innerHTML = list.length === 0
          ? `<tr><td colspan="5" style="text-align:center; color:#8e8e93; padding:20px;">Play any track to populate your Listening History.</td></tr>`
          : list.map((it, idx) => `
            <tr>
              <td><strong style="color:var(--text-white);">${esc(it.title)}</strong></td>
              <td>${esc(it.artist || "Artist")}</td>
              <td><span class="song-reco-pill">${esc(it.emotion_context || it.genre || "Music")}</span></td>
              <td style="font-size:12px; color:#8e8e93;">${esc(it.played_at || "")}</td>
              <td><button type="button" class="action-pill-btn primary lh-play-btn" data-idx="${idx}" style="padding:4px 10px; font-size:11px;">&#9654; Play</button></td>
            </tr>`).join("");
        tbody.querySelectorAll(".lh-play-btn").forEach((b) => {
          b.addEventListener("click", () => {
            const item = list[Number(b.dataset.idx)];
            if (item && window.EmotunePlayer) window.EmotunePlayer.playSong(item, list);
          });
        });
      }
      if (homeRecent) {
        const top = list.slice(0, 6);
        homeRecent.innerHTML = top.length === 0
          ? `<div style="color:#8e8e93; font-size:12.5px;">Start playing songs in Emotion Studio or Discover to see Recently Played tracks here.</div>`
          : top.map((s, idx) => `
            <div class="home-recent-card home-play-recent" data-idx="${idx}">
              <div style="font-weight:700; font-size:13.5px; color:var(--text-white); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${esc(s.title)}</div>
              <div style="font-size:12px; color:#8e8e93; margin-top:2px;">${esc(s.artist)}</div>
              <div style="font-size:11px; color:#fa2d48; margin-top:6px;">&#9654; Play &bull; ${esc(s.emotion_context || s.genre || "Stream")}</div>
            </div>`).join("");
        homeRecent.querySelectorAll(".home-play-recent").forEach((card) => {
          card.addEventListener("click", () => {
            const item = top[Number(card.dataset.idx)];
            if (item && window.EmotunePlayer) window.EmotunePlayer.playSong(item, list);
          });
        });
      }
    }

    function syncFavorites(favs) {
      window.AcousticPlayerPrefs.favoritesList = favs || [];
      window.AcousticPlayerPrefs.favoritesMap = new Set((favs || []).map(trackIdentifier));
      updatePlayerHeartUi();
      renderFavoritesList();
    }

    async function loadFavoritesAndHistory() {
      try {
        const [fRes, hRes] = await Promise.all([fetch("/api/favorites"), fetch("/api/listening-history")]);
        const fData = await fRes.json();
        const hData = await hRes.json();
        if (fData.success) syncFavorites(fData.favorites || []);
        if (hData.success) {
          window.AcousticPlayerPrefs.historyList = hData.history || [];
          renderListeningHistoryList();
        }
      } catch (_) { }
    }

    if (favBtn) {
      favBtn.addEventListener("click", async () => {
        const cur = window.AcousticPlayerPrefs.currentTrackObj;
        if (!cur || !cur.title) {
          toast("Play a track first to add it to Favorites.", "info");
          return;
        }
        const id = trackIdentifier(cur);
        const already = window.AcousticPlayerPrefs.favoritesMap.has(id);
        try {
          const res = await fetch("/api/favorites", {
            method: already ? "DELETE" : "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(already ? { track_key: id, youtube_id: cur.youtube_id || "" } : { track: cur }),
          });
          const d = await res.json();
          if (d.success) {
            syncFavorites(d.favorites || []);
            toast(already ? `Removed "${cur.title}" from Favorites.` : `Saved "${cur.title}" to Favorites ❤️`, "success");
          }
        } catch (e) {
          toast(e.message, "error");
        }
      });
    }

    if (shuffleBtn) {
      shuffleBtn.addEventListener("click", () => {
        window.AcousticPlayerPrefs.shuffle = !window.AcousticPlayerPrefs.shuffle;
        shuffleBtn.classList.toggle("active", window.AcousticPlayerPrefs.shuffle);
        toast(window.AcousticPlayerPrefs.shuffle ? "Shuffle enabled" : "Shuffle off", "info");
      });
    }

    if (repeatBtn) {
      repeatBtn.addEventListener("click", () => {
        const order = ["off", "all", "one"];
        const idx = order.indexOf(window.AcousticPlayerPrefs.repeat);
        const next = order[(idx + 1) % order.length];
        window.AcousticPlayerPrefs.repeat = next;
        repeatBtn.classList.toggle("active", next !== "off");
        repeatBtn.dataset.mode = next;
        repeatBtn.title = `Repeat: ${next.toUpperCase()}`;
        toast(`Repeat mode: ${next === "one" ? "Repeat One" : next === "all" ? "Repeat Queue" : "Off"}`, "info");
      });
    }

    if (queueBtn) {
      queueBtn.addEventListener("click", () => {
        const navEmo = document.querySelector('.nav-link[data-page="emotion-dj"]');
        if (navEmo) navEmo.click();
        const stg = document.getElementById("emotune-player-stage");
        if (stg) stg.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }

    window.__onAcousticTrackStarted = async (trackObj, emotionContext = "") => {
      if (!trackObj || !trackObj.title) return;
      window.AcousticPlayerPrefs.currentTrackObj = trackObj;
      updatePlayerHeartUi();
      try {
        const payload = { ...trackObj, emotion_context: emotionContext || trackObj.emotion_context || "" };
        const res = await fetch("/api/listening-history", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ track: payload }),
        });
        const d = await res.json();
        if (d.success && Array.isArray(d.history)) {
          window.AcousticPlayerPrefs.historyList = d.history;
          renderListeningHistoryList();
        }
      } catch (_) { }
    };

    // Home Personalized Greeting + Mood Playlists
    const greetingEl = document.getElementById("home-greeting-title");
    if (greetingEl) greetingEl.textContent = `${greetingText()} — Your AI Music Studio`;
    const homeMoodGrid = document.getElementById("home-mood-playlists-grid");
    if (homeMoodGrid) {
      const moods = [
        { emo: "Happy", sub: "Energetic, cheerful, upbeat", color: "#30d158" },
        { emo: "Sad", sub: "Comforting, mellow, acoustic", color: "#64d2ff" },
        { emo: "Angry", sub: "Calming, ambient, soft rock", color: "#ff9f0a" },
        { emo: "Fearful", sub: "Relaxing, peaceful, instrumental", color: "#bf5af2" },
        { emo: "Surprised", sub: "Exciting & vibrant groove", color: "#ff375f" },
        { emo: "Neutral", sub: "Balanced, chill & lo-fi", color: "#8e8e93" },
      ];
      homeMoodGrid.innerHTML = moods.map((m) => `
        <div class="genre-preview-card home-mood-card" data-emo="${m.emo}" style="border-left: 3px solid ${m.color};">
          <div style="font-size:15px; font-weight:700; color:var(--text-white);">${m.emo} Mix</div>
          <div style="font-size:12px; color:#8e8e93; margin-top:4px;">${m.sub}</div>
          <div style="font-size:11px; color:${m.color}; font-weight:600; margin-top:10px;">&#9654; Launch Playlist</div>
        </div>`).join("");

      homeMoodGrid.querySelectorAll(".home-mood-card").forEach((c) => {
        c.addEventListener("click", () => {
          const emo = c.dataset.emo;
          const esNav = document.querySelector('.nav-link[data-page="emotion-studio"]');
          if (esNav) esNav.click();
          const ovSel = document.getElementById("es-manual-emotion");
          if (ovSel) ovSel.value = emo;
          void fetchFacialRecommendations(true);
        });
      });
    }

    const heroStudioBtn = document.getElementById("hero-emotion-studio-cta");
    if (heroStudioBtn) {
      heroStudioBtn.addEventListener("click", () => {
        const nav = document.querySelector('.nav-link[data-page="emotion-studio"]');
        if (nav) nav.click();
      });
    }

    // -----------------------------------------------------------------------
    // 3. EMOTION STUDIO — Live OpenCV + FER-2013 Webcam Detection & Smoothing
    // -----------------------------------------------------------------------
    const videoEl = document.getElementById("es-webcam-video");
    const overlayCanvas = document.getElementById("es-face-overlay");
    const captureCanvas = document.createElement("canvas");
    const startCamBtn = document.getElementById("es-start-cam-btn");
    const stopCamBtn = document.getElementById("es-stop-cam-btn");
    const detectOnceBtn = document.getElementById("es-detect-reco-btn");

    const faceBadgeEl = document.getElementById("es-face-badge");
    const camEmptyOverlay = document.getElementById("es-cam-placeholder");
    const detEmotionEl = document.getElementById("es-detected-emotion");
    const detConfEl = document.getElementById("es-detected-conf");
    const moodMapEl = document.getElementById("es-mapped-mood");
    const probBarsEl = document.getElementById("es-prob-bars");
    const sessionHistEl = document.getElementById("es-session-history");
    const homeEmoBadge = document.getElementById("home-current-emotion-pill");

    const manualEmoSel = document.getElementById("es-manual-emotion");
    const modeMatchRadio = document.getElementById("es-mode-match");
    const modeChangeRadio = document.getElementById("es-mode-change");
    const targetMoodWrap = document.getElementById("es-target-mood-wrap");
    const targetMoodSel = document.getElementById("es-target-mood");
    const prefLangSel = document.getElementById("es-pref-language");
    const genreHintInput = document.getElementById("es-genre-hint");
    const consentSaveCb = document.getElementById("es-consent-save-checkbox");
    const recoGridEl = document.getElementById("es-reco-grid");
    const recoHeaderSub = document.getElementById("es-reco-sub");
    const camErrorBanner = document.getElementById("es-cam-error-banner");

    if (!startCamBtn || !videoEl) {
      void loadUserPreferences();
      void loadFavoritesAndHistory();
      return;
    }

    let camStream = null;
    let pollTimer = null;
    let isAnalyzingFrame = false;
    let smoothedProbs = null;
    let currentStableEmotion = "Neutral";
    let currentConfidence = 0;
    let sessionEmotionLog = [];
    let recommendedHistoryIds = [];

    function setCamError(msg = "") {
      if (!camErrorBanner) return;
      camErrorBanner.textContent = msg;
      camErrorBanner.style.display = msg ? "block" : "none";
    }

    function drawOverlayBox(bbox, label, conf) {
      if (!overlayCanvas || !videoEl) return;
      const w = videoEl.clientWidth || 640;
      const h = videoEl.clientHeight || 480;
      if (overlayCanvas.width !== w) overlayCanvas.width = w;
      if (overlayCanvas.height !== h) overlayCanvas.height = h;
      const ctx = overlayCanvas.getContext("2d");
      ctx.clearRect(0, 0, w, h);
      if (!bbox) return;

      // Mirror X coordinate horizontally to align with mirrored webcam video while keeping text un-mirrored
      const bw = bbox.w * w;
      const bh = bbox.h * h;
      const x = w - (bbox.x * w + bw);
      const y = bbox.y * h;

      ctx.strokeStyle = "#fa2d48";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, bw, bh, 12);
      else ctx.rect(x, y, bw, bh);
      ctx.stroke();

      const tag = `${label} (${Math.round(conf)}%)`;
      ctx.font = "600 13px -apple-system, Inter, sans-serif";
      const tw = ctx.measureText(tag).width + 16;
      const ty = Math.max(24, y - 8);
      ctx.fillStyle = "rgba(250, 45, 72, 0.9)";
      ctx.fillRect(x, ty - 20, tw, 24);
      ctx.fillStyle = "#fff";
      ctx.fillText(tag, x + 8, ty - 3);
    }

    function updateSmoothedProbs(rawProbs) {
      const alpha = 0.42;
      if (!smoothedProbs) {
        smoothedProbs = { ...rawProbs };
      } else {
        for (const k of Object.keys(rawProbs)) {
          smoothedProbs[k] = alpha * (rawProbs[k] || 0) + (1 - alpha) * (smoothedProbs[k] || 0);
        }
      }
      const ranked = Object.entries(smoothedProbs).sort((a, b) => b[1] - a[1]);
      return {
        emotion: ranked[0][0],
        confidence: Math.round(ranked[0][1] * 10) / 10,
        ranked,
      };
    }

    function renderEmotionVisuals(emotion, confidence, ranked) {
      currentStableEmotion = emotion;
      currentConfidence = confidence;
      const meta = EMO_DISPLAY_META[emotion] || EMO_DISPLAY_META.Neutral;

      if (detEmotionEl) {
        detEmotionEl.textContent = emotion;
        detEmotionEl.style.color = meta.badgeColor;
      }
      if (detConfEl) detConfEl.textContent = `Confidence: ${confidence}%`;
      if (moodMapEl) moodMapEl.textContent = `Suggested Mood: ${meta.mood}`;
      if (homeEmoBadge) homeEmoBadge.textContent = `Detected Emotion: ${emotion} (${confidence}%)`;

      if (probBarsEl && ranked) {
        probBarsEl.innerHTML = ranked.map(([emo, pct]) => {
          const val = Math.round(pct * 10) / 10;
          return `
            <div class="emotune-prob-row">
              <span>${esc(emo)}</span>
              <div class="emotune-prob-track"><div class="emotune-prob-fill" style="width:${Math.min(100, val)}%"></div></div>
              <span style="text-align:right; color:var(--text-secondary);">${val}%</span>
            </div>`;
        }).join("");
      }
    }

    function recordSessionEmotionPoint(emotion, confidence) {
      const nowStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      const last = sessionEmotionLog[0];
      if (!last || last.emotion !== emotion) {
        sessionEmotionLog.unshift({ emotion, confidence, time: nowStr });
        sessionEmotionLog = sessionEmotionLog.slice(0, 12);
        if (sessionHistEl) {
          sessionHistEl.innerHTML = sessionEmotionLog
            .map((it) => `<span class="sp-chip">${esc(it.time)} &bull; <strong>${esc(it.emotion)}</strong> (${it.confidence}%)</span>`)
            .join("");
        }
        if (consentSaveCb && consentSaveCb.checked) {
          void fetch("/api/facial/sessions", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              consent_given: true,
              detected_emotion: emotion,
              confirmed_emotion: (manualEmoSel && manualEmoSel.value) || emotion,
              confidence_pct: confidence,
              mode: modeChangeRadio && modeChangeRadio.checked ? "change" : "match",
              target_mood: targetMoodSel ? targetMoodSel.value : "",
            }),
          }).catch(() => { });
        }
      }
    }

    async function processLiveFrame(triggerAutoReco = false) {
      if (isAnalyzingFrame || !camStream || videoEl.readyState < 2) return;
      isAnalyzingFrame = true;
      try {
        const vw = videoEl.videoWidth || 640;
        const vh = videoEl.videoHeight || 480;
        captureCanvas.width = vw;
        captureCanvas.height = vh;
        const cctx = captureCanvas.getContext("2d");
        cctx.drawImage(videoEl, 0, 0, vw, vh);
        const b64 = captureCanvas.toDataURL("image/jpeg", 0.8);

        const res = await fetch("/api/facial/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ image: b64 }),
        });
        const d = await res.json();
        if (!d.success) {
          setCamError(d.error || "Frame analysis failed.");
          return;
        }
        if (!d.face_detected) {
          if (faceBadgeEl) {
            faceBadgeEl.textContent = "Searching for Face...";
            faceBadgeEl.classList.remove("ready");
          }
          drawOverlayBox(null);
          return;
        }
        if (faceBadgeEl) {
          faceBadgeEl.textContent = `Face Detected • ${d.detected_emotion}`;
          faceBadgeEl.classList.add("ready");
        }
        const smooth = updateSmoothedProbs(d.probabilities || {});
        drawOverlayBox(d.bbox, smooth.emotion, smooth.confidence);
        renderEmotionVisuals(smooth.emotion, smooth.confidence, smooth.ranked);
        recordSessionEmotionPoint(smooth.emotion, smooth.confidence);

        if (triggerAutoReco) {
          await fetchFacialRecommendations(true);
        }
      } catch (err) {
        setCamError(err.message);
      } finally {
        isAnalyzingFrame = false;
      }
    }

    async function startCameraDetection() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCamError("Webcam capture requires HTTPS or localhost in this browser.");
        toast("Camera API unavailable in this browser.", "error");
        return;
      }
      stopCameraDetection();
      setCamError("");
      try {
        camStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
          audio: false,
        });
        videoEl.srcObject = camStream;
        await videoEl.play();
        if (camEmptyOverlay) camEmptyOverlay.style.display = "none";
        startCamBtn.disabled = true;
        stopCamBtn.disabled = false;
        if (faceBadgeEl) faceBadgeEl.textContent = "Camera Active • Scanning Face...";
        toast("Real-time facial emotion detection started.", "success");

        // Poll frames smoothly every 1.4s (never storing images to disk)
        setTimeout(() => void processLiveFrame(true), 600);
        pollTimer = setInterval(() => void processLiveFrame(false), 1400);
      } catch (err) {
        stopCameraDetection();
        const msg = err.name === "NotAllowedError"
          ? "Camera permission denied. Allow camera access in browser settings or pick an emotion manually below."
          : err.name === "NotFoundError"
            ? "No webcam found on this device. You can still select your mood manually below."
            : `Camera error: ${err.message}`;
        setCamError(msg);
        toast(msg, "error");
      }
    }

    function stopCameraDetection() {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
      if (camStream) {
        camStream.getTracks().forEach((tr) => tr.stop());
        camStream = null;
      }
      if (videoEl) videoEl.srcObject = null;
      if (camEmptyOverlay) camEmptyOverlay.style.display = "flex";
      drawOverlayBox(null);
      startCamBtn.disabled = false;
      stopCamBtn.disabled = true;
      if (faceBadgeEl) {
        faceBadgeEl.textContent = "Camera Stopped • Privacy Protected";
        faceBadgeEl.classList.remove("ready");
      }
    }

    async function fetchFacialRecommendations(autoPlayFirst = false) {
      const mode = modeChangeRadio && modeChangeRadio.checked ? "change" : "match";
      const overrideEmo = manualEmoSel ? manualEmoSel.value : "";
      const activeEmo = overrideEmo || currentStableEmotion || "Neutral";
      const targetMood = targetMoodSel ? targetMoodSel.value : "Cheerful & Upbeat";
      const lang = prefLangSel ? prefLangSel.value : "English";
      const genreHint = (genreHintInput && genreHintInput.value.trim()) || window.__lastClassifiedGenre || "";

      if (detectOnceBtn) {
        detectOnceBtn.disabled = true;
        detectOnceBtn.textContent = "Curating Music...";
      }
      if (recoGridEl && window.AcousticMotion) {
        window.AcousticMotion.renderSkeletonCards(recoGridEl, 6, 3);
      }
      try {
        const res = await fetch("/api/facial/recommend", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            detected_emotion: currentStableEmotion,
            manual_emotion: overrideEmo,
            mode,
            target_mood: targetMood,
            preferred_language: lang,
            genre_hint: genreHint,
            exclude_ids: recommendedHistoryIds.slice(-16),
            limit: 10,
          }),
        });
        const d = await res.json();
        if (!d.success) throw new Error(d.error || "Recommendation failed.");
        const recs = d.recommendations || [];
        recs.forEach((r) => {
          if (r.youtube_id && !recommendedHistoryIds.includes(r.youtube_id)) {
            recommendedHistoryIds.push(r.youtube_id);
          }
        });
        if (recoHeaderSub) {
          recoHeaderSub.textContent = `${mode === "change" ? "Change My Mood" : "Match My Mood"} (${activeEmo}) -> ${d.target_mood_label}${genreHint ? ` • Genre Boost: ${genreHint}` : ""}`;
        }
        renderStudioRecoCards(recs, activeEmo);
        if (autoPlayFirst && recs.length > 0 && window.EmotunePlayer) {
          window.EmotunePlayer.playSong(recs[0], recs);
        }
      } catch (err) {
        toast(err.message, "error");
      } finally {
        if (detectOnceBtn) {
          detectOnceBtn.disabled = false;
          detectOnceBtn.textContent = "Recommend Music for Mood";
        }
      }
    }

    function renderStudioRecoCards(items, emoLabel) {
      if (!recoGridEl) return;
      if (!items || items.length === 0) {
        recoGridEl.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:24px; color:#8e8e93;">No playable tracks matched this combination yet. Try another mood or language.</div>`;
        return;
      }
      recoGridEl.innerHTML = items.map((s, idx) => `
        <div class="song-reco-card">
          <div class="song-reco-top">
            <div class="song-reco-art">${s.artwork_url ? `<img src="${esc(s.artwork_url)}" alt="Cover" style="width:100%;height:100%;object-fit:cover;">` : "&#9835;"}</div>
            <div class="song-reco-meta">
              <div class="song-reco-title" title="${esc(s.title)}">${esc(s.title)}</div>
              <div class="song-reco-artist" title="${esc(s.artist)}">${esc(s.artist)}</div>
            </div>
          </div>
          <div class="song-reco-badges">
            <span class="song-reco-pill fit">${s.relevance_score || 92}% Fit</span>
            <span class="song-reco-pill">${esc(s.language || "Global")}</span>
            <span class="song-reco-pill">${esc(s.estimated_bpm ? `${s.estimated_bpm} BPM` : "Matched")}</span>
          </div>
          <div style="font-size:11px; color:#8e8e93; line-height:1.4;">${esc(s.explanation || s.reason || "")}</div>
          <div class="song-reco-actions">
            <button type="button" class="action-pill-btn primary es-play-btn" data-idx="${idx}" style="flex:1; justify-content:center; padding:6px 10px; font-size:11px;">&#9654; Play</button>
            <button type="button" class="action-pill-btn es-fav-btn" data-idx="${idx}" title="Save Favorite" style="padding:6px 10px; font-size:11px;">&#9825;</button>
          </div>
        </div>`).join("");

      recoGridEl.querySelectorAll(".es-play-btn").forEach((b) => {
        b.addEventListener("click", () => {
          const item = items[Number(b.dataset.idx)];
          if (item && window.EmotunePlayer) {
            item.emotion_context = emoLabel;
            window.EmotunePlayer.playSong(item, items);
          }
        });
      });
      recoGridEl.querySelectorAll(".es-fav-btn").forEach((b) => {
        b.addEventListener("click", async () => {
          const item = items[Number(b.dataset.idx)];
          if (!item) return;
          const res = await fetch("/api/favorites", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ track: item }),
          });
          const d = await res.json();
          if (d.success) {
            syncFavorites(d.favorites || []);
            toast(`Saved "${item.title}" to Favorites ❤️`, "success");
          }
        });
      });
    }

    startCamBtn.addEventListener("click", () => void startCameraDetection());
    stopCamBtn.addEventListener("click", stopCameraDetection);
    if (detectOnceBtn) detectOnceBtn.addEventListener("click", () => void fetchFacialRecommendations(false));
    if (modeMatchRadio && modeChangeRadio && targetMoodWrap) {
      const syncModeUi = () => {
        targetMoodWrap.style.display = modeChangeRadio.checked ? "block" : "none";
      };
      modeMatchRadio.addEventListener("change", syncModeUi);
      modeChangeRadio.addEventListener("change", syncModeUi);
    }

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden" && camStream) {
        stopCameraDetection();
        toast("Webcam stopped automatically because tab moved to background.", "info");
      }
    });

    // Global hook so Genre Analyzer can connect directly to Emotion Studio / Recommendations
    window.__connectGenreToRecommendations = (genreName) => {
      if (!genreName) return;
      window.__lastClassifiedGenre = genreName;
      if (genreHintInput) genreHintInput.value = genreName;
      const esNav = document.querySelector('.nav-link[data-page="emotion-studio"]');
      if (esNav) esNav.click();
      void fetchFacialRecommendations(false);
    };

    void loadUserPreferences();
    void loadFavoritesAndHistory();
  });
})();
