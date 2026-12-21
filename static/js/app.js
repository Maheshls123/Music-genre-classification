/**
 * ACOUSTIC AI LAB — MUSIC INTELLIGENCE & DEEP LEARNING PLATFORM
 * Studio-Grade Interactive Application Logic
 * Vanilla JavaScript (ES6+), Fetch API, HTML5 Audio API, Canvas Waveform Visualizer
 */

document.addEventListener("DOMContentLoaded", () => {
  // =========================================================================
  // EPIC-INSPIRED PRELOADER, AMBIENT VIBE ENGINE & MOTION INIT
  // =========================================================================
  const introVeil = document.getElementById("intro-veil");
  const introSkipBtn = document.getElementById("intro-skip-btn");
  const introProgressBar = document.getElementById("intro-progress-bar");
  const motion = window.AcousticMotion || null;

  function setIntroProgress(fraction) {
    if (!introProgressBar) return;
    const clamped = Math.max(0.14, Math.min(1, Number(fraction) || 0.14));
    introProgressBar.style.transform = `scaleX(${clamped.toFixed(2)})`;
  }

  function dismissIntroVeil() {
    if (!introVeil) return;
    setIntroProgress(1);
    introVeil.style.pointerEvents = "none";
    introVeil.classList.add("hidden");
    setTimeout(() => {
      introVeil.style.display = "none";
    }, 260);
    try { sessionStorage.setItem("acoustic_intro_done", "1"); } catch (e) {}
  }

  if (introVeil) {
    let alreadyShown = false;
    try { alreadyShown = sessionStorage.getItem("acoustic_intro_done") === "1"; } catch (e) {}
    if (alreadyShown || (motion && motion.prefersReduced())) {
      introVeil.style.pointerEvents = "none";
      introVeil.style.display = "none";
    } else {
      introVeil.addEventListener("click", dismissIntroVeil);
      introVeil.addEventListener("touchstart", dismissIntroVeil, { passive: true });
      if (introSkipBtn) {
        introSkipBtn.addEventListener("click", (e) => { e.stopPropagation(); dismissIntroVeil(); });
        introSkipBtn.addEventListener("touchstart", (e) => { e.stopPropagation(); dismissIntroVeil(); }, { passive: true });
      }
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && !introVeil.classList.contains("hidden")) dismissIntroVeil();
      });

      // Resolve preloader smoothly based on actual fonts + DOM + /api/health readiness (never blocking long)
      const fontsReady = (document.fonts && document.fonts.ready)
        ? document.fonts.ready.then(() => setIntroProgress(0.62)).catch(() => {})
        : Promise.resolve().then(() => setIntroProgress(0.62));
      const winReady = document.readyState === "complete"
        ? Promise.resolve().then(() => setIntroProgress(0.84))
        : new Promise((res) => window.addEventListener("load", () => { setIntroProgress(0.84); res(); }, { once: true }));
      const minVisualBreath = new Promise((res) => setTimeout(res, 680));
      const hardCap = new Promise((res) => setTimeout(res, 1750));

      Promise.race([Promise.all([fontsReady, winReady, minVisualBreath]), hardCap]).then(() => {
        setIntroProgress(1);
        setTimeout(dismissIntroVeil, 180);
      });
    }
  }

  function applySongVibe(data) {
    if (!data) return;
    const gStr = `${data.predicted_genre || ""} ${data.base_gtzan_genre || ""}`.toLowerCase();
    const moodStr = ((data.structure_and_mood || {}).primary_mood || "").toLowerCase();
    const bpmVal = Number(data.audio_metadata?.bpm || data.bpm || 110);
    // Subtle breathing duration anchored cleanly to half-time or slow tempo so it never flickers fast
    const rawBeat = 60 / Math.max(55, Math.min(180, bpmVal));
    const calmBeat = Math.max(0.75, Math.min(1.6, rawBeat * (rawBeat < 0.6 ? 2.0 : 1.0)));

    let vibe = { name: "Apple Crimson", pri: "#fa2d48", tint: "rgba(250, 45, 72, 0.08)", soft: "rgba(95, 16, 32, 0.07)" };
    if (/(classical|baroque|romantic|symphony|neo-classical|chamber|kannada instrumental|carnatic|hindustani)/.test(gStr)) {
      vibe = { name: "Concert Gold", pri: "#d4a359", tint: "rgba(212, 163, 89, 0.08)", soft: "rgba(92, 62, 24, 0.07)" };
    } else if (/(metal|hard rock|punk|grunge|thrash|death|rock|arena)/.test(gStr)) {
      vibe = { name: "Obsidian Ember", pri: "#e11d48", tint: "rgba(225, 29, 72, 0.09)", soft: "rgba(127, 29, 29, 0.08)" };
    } else if (/(jazz|blues|soul|r&b)/.test(gStr)) {
      vibe = { name: "Midnight Sapphire", pri: "#3b82f6", tint: "rgba(59, 130, 246, 0.08)", soft: "rgba(180, 83, 9, 0.06)" };
    } else if (/(electronic|edm|house|techno|trance|hip-hop|hiphop|trap|rap|disco|synth)/.test(gStr)) {
      vibe = { name: "Cyber Indigo", pri: "#6366f1", tint: "rgba(99, 102, 241, 0.09)", soft: "rgba(6, 182, 212, 0.06)" };
    } else if (/(reggae|dub|folk|country|ambient|calm)/.test(gStr) || moodStr.includes("calm")) {
      vibe = { name: "Nocturnal Emerald", pri: "#10b981", tint: "rgba(16, 185, 129, 0.07)", soft: "rgba(15, 118, 110, 0.07)" };
    } else if (/(telugu|tollywood|kannada|tamil|hindi|bollywood|filmi|romantic|pop)/.test(gStr)) {
      vibe = { name: "Velvet Rose", pri: "#fa2d48", tint: "rgba(250, 45, 72, 0.08)", soft: "rgba(131, 24, 67, 0.07)" };
    }

    const root = document.documentElement;
    root.style.setProperty("--vibe-primary", vibe.pri);
    root.style.setProperty("--vibe-tint", vibe.tint);
    root.style.setProperty("--vibe-tint-soft", vibe.soft);
    root.style.setProperty("--vibe-beat-dur", `${calmBeat.toFixed(2)}s`);

    const pill = document.getElementById("header-vibe-pill");
    const pillTxt = document.getElementById("header-vibe-text");
    if (pill && pillTxt) {
      pill.style.display = "inline-flex";
      pillTxt.textContent = `${vibe.name} • ${Math.round(bpmVal)} BPM`;
    }

    // Stagger subtle entrance animation on visible result sections
    if (resultsSection) {
      const cards = resultsSection.querySelectorAll(".song-hero-showcase, .compact-telemetry-bar, .results-hero-grid > div, .dashboard-card");
      cards.forEach((card, i) => {
        card.classList.remove("stagger-in");
        void card.offsetWidth;
        card.style.animationDelay = `${Math.min(i * 45, 360)}ms`;
        card.classList.add("stagger-in");
      });
    }
  }

  // =========================================================================
  // STATE MANAGEMENT
  // =========================================================================
  const state = {
    currentPage: "home",
    stagedFile: null,
    stagedAudioUrl: null,
    currentTrack: null, // { title, subtitle, url, genre }
    isPlaying: false,
    audioContext: null,
    cachedGenres: [],
    historyCache: [],
    modelMetrics: null
  };

  // DOM Elements
  const globalAudio = document.getElementById("global-audio-element");
  const navLinks = document.querySelectorAll(".nav-link");
  const pageViews = document.querySelectorAll(".page-view");
  const pageTitle = document.getElementById("current-page-title");
  const pageSubtitle = document.getElementById("current-page-subtitle");
  const toastContainer = document.getElementById("toast-container");

  // Analyzer Elements
  const dropZone = document.getElementById("drop-zone");
  const fileInput = document.getElementById("audio-file-input");
  const browseBtn = document.getElementById("browse-files-btn");
  const stagingCard = document.getElementById("audio-staging-card");
  const stagedFileName = document.getElementById("staged-file-name");
  const stagedFileSize = document.getElementById("staged-file-size");
  const removeStagedBtn = document.getElementById("remove-staged-file");
  const runAnalysisBtn = document.getElementById("run-analysis-btn");
  const loadingState = document.getElementById("analysis-loading-state");
  const resultsSection = document.getElementById("analysis-results-section");
  const waveformCanvas = document.getElementById("waveform-preview-canvas");
  const stagedPlayToggle = document.getElementById("staged-play-toggle");
  const stagedTimeLabel = document.getElementById("staged-time-label");

  // Player Elements
  const playerArtBox = document.getElementById("player-art-box");
  const playerTitle = document.getElementById("player-track-title");
  const playerSubtitle = document.getElementById("player-track-subtitle");
  const playerPlayToggle = document.getElementById("player-play-toggle");
  const playerPlayIcon = document.getElementById("player-play-icon");
  const scrubSlider = document.getElementById("player-scrub-slider");
  const currentTimeLabel = document.getElementById("player-current-time");
  const totalTimeLabel = document.getElementById("player-total-time");
  const volumeSlider = document.getElementById("player-volume-slider");
  const muteBtn = document.getElementById("player-mute-btn");
  const volumeIcon = document.getElementById("volume-icon");

  // =========================================================================
  // UTILITIES & TOASTS
  // =========================================================================
  function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.innerHTML = `<span>${message}</span>`;
    toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateX(100%)";
      setTimeout(() => toast.remove(), 350);
    }, 4000);
  }

  function formatTime(seconds) {
    if (isNaN(seconds) || seconds < 0) return "0:00";
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs < 10 ? "0" : ""}${secs}`;
  }

  function formatBytes(bytes, decimals = 1) {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(decimals))} ${sizes[i]}`;
  }

  // =========================================================================
  // NAVIGATION ROUTER
  // =========================================================================
  const pageMeta = {
    home: {
      title: "Home",
      subtitle: "AI-Powered Music Intelligence & Deep Learning Platform"
    },
    analyzer: {
      title: "Song & Genre Analyzer",
      subtitle: "Every-Second Audio Deconstruction, Identification & Ensemble Classification"
    },
    audiolab: {
      title: "Audio Analysis Laboratory",
      subtitle: "Waveform, STFT Spectrum, MFCC, Centroid, Rolloff, ZCR & Tempo Telemetry"
    },
    structure: {
      title: "Song Structure & Emotional Mood",
      subtitle: "Model-Estimated Sections (Intro/Verse/Chorus/Outro) & Mood Attributes"
    },
    discover: {
      title: "Discover Genres",
      subtitle: "Apple Music Browse & Searchable 15,000+ Global Genre Directory"
    },
    "emotion-studio": {
      title: "Emotion Studio (Facial AI)",
      subtitle: "Real-Time FER-2013 Expression Recognition, Match/Change Mood & Adaptive Playlists"
    },
    "emotion-dj": {
      title: "EMOTUNE Voice & Emotion AI",
      subtitle: "Apple Music Emotion-Aware Voice Discovery & Embedded YouTube Player"
    },
    sonicplay: {
      title: "SonicPlay Voice-Activated Analysis",
      subtitle: 'Hands-Free "HEY SONICPLAY" Wake Word, Auto Silence VAD & Multi-Model Audio AI'
    },
    library: {
      title: "Music Library & Listening History",
      subtitle: "Favorites, Recently Played Songs, Analysis History & Side-by-Side Comparison"
    },
    dashboard: {
      title: "Machine Learning Dashboard",
      subtitle: "Genuine Evaluation, Model Comparison & Confusion Matrix"
    },
    about: {
      title: "About the Project",
      subtitle: "Academic Methodology, CNN+LightGBM Ensemble & GTZAN Integrity"
    },
    settings: {
      title: "Settings & Appearance",
      subtitle: "Apple Music Light / Dark Mode, Preferred Language & Privacy Controls"
    }
  };

  function closeMobileSidebar() {
    const sb = document.getElementById("app-sidebar");
    const bd = document.getElementById("sidebar-backdrop");
    if (sb) sb.classList.remove("open");
    if (bd) bd.classList.remove("open");
  }

  function navigateTo(pageId) {
    if (!pageMeta[pageId]) pageId = "home";
    state.currentPage = pageId;
    closeMobileSidebar();

    // Update Nav links & sliding editorial rail
    let activeNavEl = null;
    navLinks.forEach(link => {
      if (link.dataset.page === pageId) {
        link.classList.add("active");
        activeNavEl = link;
      } else {
        link.classList.remove("active");
      }
    });
    if (motion && activeNavEl) motion.updateNavIndicator(activeNavEl);

    // Sync Android Bottom Navigation Bar active state
    document.querySelectorAll("#android-bottom-nav .android-nav-item[data-page]").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.page === pageId);
    });

    // Update Views
    let activeViewEl = null;
    pageViews.forEach(view => {
      if (view.id === `page-${pageId}`) {
        view.classList.add("active");
        activeViewEl = view;
      } else {
        view.classList.remove("active");
      }
    });

    // Update Header & scroll content pane cleanly to top
    pageTitle.textContent = pageMeta[pageId].title;
    pageSubtitle.textContent = pageMeta[pageId].subtitle;
    const cb = document.querySelector(".content-body");
    if (cb) cb.scrollTo({ top: 0, behavior: "smooth" });
    if (motion && activeViewEl) motion.observeScrollReveals(activeViewEl);

    // Trigger page-specific data refresh
    if (pageId === "discover") loadGenres();
    if (pageId === "emotion-dj") initEmotionDjShowcase();
    if (pageId === "library") loadHistory();
    if (pageId === "dashboard") loadDashboardMetrics();
    if (pageId === "audiolab" && currentAnalysisData) renderAudioLaboratory(currentAnalysisData);
    if (pageId === "structure" && currentAnalysisData) renderStructureAndMood(currentAnalysisData);
  }

  function toggleMobileSidebar() {
    const sb = document.getElementById("app-sidebar");
    const bd = document.getElementById("sidebar-backdrop");
    if (sb) sb.classList.toggle("open");
    if (bd) bd.classList.toggle("open");
  }

  const mobileMenuBtn = document.getElementById("mobile-menu-btn");
  const sidebarBackdrop = document.getElementById("sidebar-backdrop");
  const androidMoreBtn = document.getElementById("android-nav-more-btn");
  if (mobileMenuBtn) mobileMenuBtn.addEventListener("click", toggleMobileSidebar);
  if (androidMoreBtn) androidMoreBtn.addEventListener("click", toggleMobileSidebar);
  if (sidebarBackdrop) sidebarBackdrop.addEventListener("click", closeMobileSidebar);

  navLinks.forEach(link => {
    link.addEventListener("click", () => navigateTo(link.dataset.page));
  });
  document.querySelectorAll("#android-bottom-nav .android-nav-item[data-page]").forEach(btn => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.page));
  });

  // Global CTAs
  document.getElementById("header-analyze-btn").addEventListener("click", () => navigateTo("analyzer"));
  document.getElementById("hero-analyze-cta").addEventListener("click", () => navigateTo("analyzer"));
  document.getElementById("hero-discover-cta").addEventListener("click", () => navigateTo("discover"));
  document.getElementById("home-view-all-genres").addEventListener("click", () => navigateTo("discover"));
  const homeEmotuneCta = document.getElementById("hero-emotune-cta");
  if (homeEmotuneCta) homeEmotuneCta.addEventListener("click", () => navigateTo("emotion-dj"));
  const homeLibLink = document.getElementById("home-open-library-link");
  if (homeLibLink) homeLibLink.addEventListener("click", () => navigateTo("library"));
  const labGotoBtn = document.getElementById("audiolab-goto-analyzer-btn");
  if (labGotoBtn) labGotoBtn.addEventListener("click", () => navigateTo("analyzer"));
  const structGotoBtn = document.getElementById("structure-goto-analyzer-btn");
  if (structGotoBtn) structGotoBtn.addEventListener("click", () => navigateTo("analyzer"));

  // =========================================================================
  // SYSTEM HEALTH & STATUS CHECK
  // =========================================================================
  async function checkHealth() {
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      const dot = document.getElementById("sidebar-status-dot");
      const text = document.getElementById("sidebar-status-text");

      if (data.model_loaded) {
        dot.className = "status-dot";
        text.textContent = "PyTorch CNN Active";
      } else {
        dot.className = "status-dot inactive";
        text.textContent = "Model Initializing";
      }
    } catch (e) {
      console.warn("Health check unreachable:", e);
    }
  }

  // =========================================================================
  // GENRE ANALYZER & AUDIO UPLOAD
  // =========================================================================
  browseBtn.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("click", (e) => {
    if (e.target !== browseBtn) fileInput.click();
  });

  // Drag and drop event handlers
  ["dragenter", "dragover"].forEach(event => {
    dropZone.addEventListener(event, (e) => {
      e.preventDefault();
      dropZone.classList.add("drag-over");
    });
  });

  ["dragleave", "drop"].forEach(event => {
    dropZone.addEventListener(event, (e) => {
      e.preventDefault();
      dropZone.classList.remove("drag-over");
    });
  });

  dropZone.addEventListener("drop", (e) => {
    if (e.dataTransfer.files.length > 0) {
      handleFileSelected(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener("change", (e) => {
    if (e.target.files.length > 0) {
      handleFileSelected(e.target.files[0]);
    }
  });

  function handleFileSelected(file) {
    const validExtensions = ["wav", "mp3", "ogg", "flac", "m4a"];
    const ext = file.name.split(".").pop().toLowerCase();

    if (!validExtensions.includes(ext)) {
      showToast(`Unsupported audio format (.${ext}). Please select WAV, MP3, OGG, or FLAC.`, "error");
      return;
    }

    if (file.size > 50 * 1024 * 1024) {
      showToast("File size exceeds 50 MB limit.", "error");
      return;
    }

    state.stagedFile = file;
    state.stagedAudioUrl = URL.createObjectURL(file);

    stagedFileName.textContent = file.name;
    stagedFileSize.textContent = `${formatBytes(file.size)} • ${ext.toUpperCase()} Audio`;

    dropZone.style.display = "none";
    stagingCard.style.display = "flex";
    resultsSection.style.display = "none";

    // Draw audio waveform visualization preview on canvas
    renderAudioWaveform(file);
    setupStagedAudioPreview(state.stagedAudioUrl);
  }

  removeStagedBtn.addEventListener("click", () => {
    state.stagedFile = null;
    if (state.stagedAudioUrl) URL.revokeObjectURL(state.stagedAudioUrl);
    state.stagedAudioUrl = null;
    fileInput.value = "";

    stagingCard.style.display = "none";
    dropZone.style.display = "block";
    resultsSection.style.display = "none";
  });

  // Waveform Canvas Visualizer
  function renderAudioWaveform(file) {
    const canvas = waveformCanvas;
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.parentElement.clientWidth;
    const height = 60;

    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.scale(dpr, dpr);

    // Read audio buffer using Web Audio API for true waveform rendering
    const reader = new FileReader();
    reader.onload = async (e) => {
      try {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        const tempCtx = new AudioContext();
        const buffer = await tempCtx.decodeAudioData(e.target.result);
        const data = buffer.getChannelData(0);

        ctx.clearRect(0, 0, width, height);

        // Draw sleek Apple Music gradient bars
        const step = Math.ceil(data.length / (width / 4));
        const amp = height / 2;

        const gradient = ctx.createLinearGradient(0, 0, width, 0);
        gradient.addColorStop(0, "#fa2d48");
        gradient.addColorStop(0.5, "#fc3c44");
        gradient.addColorStop(1, "#f27121");
        ctx.fillStyle = gradient;

        for (let i = 0; i < width; i += 4) {
          let min = 1.0;
          let max = -1.0;
          for (let j = 0; j < step; j++) {
            const datum = data[(i / 4) * step + j];
            if (datum < min) min = datum;
            if (datum > max) max = datum;
          }
          const barHeight = Math.max(3, (max - min) * amp * 0.9);
          ctx.beginPath();
          ctx.roundRect(i, (height - barHeight) / 2, 2.5, barHeight, 1.5);
          ctx.fill();
        }
      } catch (err) {
        // Fallback procedural waveform if audio decode fails in browser
        drawFallbackWaveform(ctx, width, height);
      }
    };
    reader.readAsArrayBuffer(file);
  }

  function drawFallbackWaveform(ctx, width, height) {
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#fa2d48";
    for (let i = 0; i < width; i += 4) {
      const barHeight = Math.max(4, Math.sin(i * 0.08) * Math.cos(i * 0.03) * (height / 2.2) + (height / 3));
      ctx.beginPath();
      ctx.roundRect(i, (height - barHeight) / 2, 2.5, barHeight, 1.5);
      ctx.fill();
    }
  }

  // Staged Preview Mini Audio Player
  let stagedAudio = null;
  function setupStagedAudioPreview(url) {
    if (stagedAudio) {
      stagedAudio.pause();
      stagedAudio = null;
    }
    stagedAudio = new Audio(url);
    stagedAudio.addEventListener("timeupdate", () => {
      stagedTimeLabel.textContent = `${formatTime(stagedAudio.currentTime)} / ${formatTime(stagedAudio.duration || 0)}`;
    });
    stagedAudio.addEventListener("ended", () => {
      stagedPlayToggle.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>';
    });

    stagedPlayToggle.onclick = () => {
      if (stagedAudio.paused) {
        stagedAudio.play();
        stagedPlayToggle.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16"></rect><rect x="14" y="4" width="4" height="16"></rect></svg>';
      } else {
        stagedAudio.pause();
        stagedPlayToggle.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>';
      }
    };
  }

  // =========================================================================
  // RUN AI PREDICTION (GENUINE REAL-TIME BACKEND PROGRESS TRACKING)
  // =========================================================================
  const errorStatePanel = document.getElementById("analysis-error-state");
  const errorMessageEl = document.getElementById("analysis-error-message");
  const retryAnalysisBtn = document.getElementById("analysis-retry-btn");
  const resetFileAnalysisBtn = document.getElementById("analysis-reset-file-btn");

  async function executeAudioAnalysis() {
    if (!state.stagedFile) {
      showToast("Please upload an audio file first.", "error");
      return;
    }

    if (stagedAudio) stagedAudio.pause();
    if (errorStatePanel) errorStatePanel.style.display = "none";

    // Show genuine scanner stage
    stagingCard.style.display = "none";
    loadingState.style.display = "flex";
    resultsSection.style.display = "none";
    if (motion) motion.resetAnalysisStages();

    const jobId = `job_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
    let pollActive = true;

    const pollProgress = async () => {
      while (pollActive) {
        try {
          const pRes = await fetch(`/api/predict/progress/${encodeURIComponent(jobId)}`);
          if (pRes.ok) {
            const pData = await pRes.json();
            if (pData && pData.success && motion) {
              motion.updateAnalysisStage(pData);
            }
          }
        } catch (e) {}
        await new Promise((r) => setTimeout(r, 320));
      }
    };
    const pollPromise = pollProgress();

    const formData = new FormData();
    formData.append("audio", state.stagedFile);
    formData.append("job_id", jobId);
    const segStartInput = document.getElementById("seg-start-input");
    const segEndInput = document.getElementById("seg-end-input");
    if (segStartInput && segStartInput.value !== "") {
      formData.append("start_sec", segStartInput.value);
    }
    if (segEndInput && segEndInput.value !== "") {
      formData.append("end_sec", segEndInput.value);
    }

    try {
      const response = await fetch("/api/predict", {
        method: "POST",
        body: formData
      });

      pollActive = false;
      const data = await response.json();

      if (!response.ok || !data.success) {
        throw new Error(data.error || "Prediction request failed.");
      }

      if (motion) {
        motion.updateAnalysisStage({
          status: "done",
          current_stage: "finalizing",
          stage_label: "Preparing final results",
          detail: "All analysis stages completed cleanly.",
          completed_stages: [
            "preparing", "features", "notes", "patterns", "genres",
            "metadata", "instruments", "visuals", "finalizing"
          ]
        });
      }

      displayResults(data);
      showToast(`Classified as ${data.predicted_genre} (${data.confidence}%)`, "success");

      const rt = data.recognized_track || {};
      const heroArt = rt.artwork_url || rt.thumbnail
        || (data.platform_matches && (data.platform_matches.find(p => p.artwork_url || p.artwork)?.artwork_url || data.platform_matches.find(p => p.artwork)?.artwork))
        || "";
      const artistSub = rt.artist && rt.artist !== "Featured Artist" ? `${rt.artist} • ` : "";

      // Auto-load into persistent player with real thumbnail and title
      playTrack({
        title: rt.title || data.filename,
        subtitle: `${artistSub}${data.predicted_genre} (${Number(data.confidence).toFixed(1)}%)`,
        url: data.file_url,
        genre: data.predicted_genre,
        artwork: heroArt
      });

    } catch (err) {
      pollActive = false;
      loadingState.style.display = "none";
      if (errorStatePanel && errorMessageEl) {
        errorMessageEl.textContent = err.message || "Unexpected error while analysing audio.";
        errorStatePanel.style.display = "flex";
      } else {
        stagingCard.style.display = "flex";
      }
      showToast(err.message, "error");
    } finally {
      pollActive = false;
      await pollPromise.catch(() => {});
    }
  }

  runAnalysisBtn.addEventListener("click", executeAudioAnalysis);
  if (retryAnalysisBtn) retryAnalysisBtn.addEventListener("click", executeAudioAnalysis);
  if (resetFileAnalysisBtn) {
    resetFileAnalysisBtn.addEventListener("click", () => {
      if (errorStatePanel) errorStatePanel.style.display = "none";
      if (dropZone) dropZone.style.display = "block";
      if (stagingCard) stagingCard.style.display = "none";
      if (fileInput) fileInput.click();
    });
  }

  // =========================================================================
  // CHART.JS VISUALIZATION ENGINE & DYNAMICS
  // =========================================================================
  function createChart(canvas, config) {
    const finalCfg = motion ? motion.applyChartPreset(config) : config;
    return new Chart(canvas, finalCfg);
  }
  let currentDistributionChart = null;
  let currentTimelineChart = null;
  let currentRadarChart = null;
  let currentPitchContourChart = null;
  let activeDistributionChartType = 'bar';
  let activeDistributionScope = '15k';
  let currentAnalysisData = null;

  const DIST_PALETTE = [
    "#fa2d48", "#ff375f", "#ff6961", "#ff9f0a", "#ffd60a",
    "#30d158", "#64d2ff", "#0a84ff", "#bf5af2", "#ac8e68"
  ];

  const GENRE_COLORS = {
    "Blues": { border: "#2a5298", bg: "rgba(42, 82, 152, 0.7)", glow: "rgba(42, 82, 152, 0.35)" },
    "Classical": { border: "#e0a96d", bg: "rgba(224, 169, 109, 0.8)", glow: "rgba(224, 169, 109, 0.35)" },
    "Country": { border: "#f27121", bg: "rgba(242, 113, 33, 0.75)", glow: "rgba(242, 113, 33, 0.35)" },
    "Disco": { border: "#ff9500", bg: "rgba(255, 149, 0, 0.75)", glow: "rgba(255, 149, 0, 0.35)" },
    "Hiphop": { border: "#bf5af2", bg: "rgba(191, 90, 242, 0.75)", glow: "rgba(191, 90, 242, 0.35)" },
    "Jazz": { border: "#ffd60a", bg: "rgba(255, 214, 10, 0.8)", glow: "rgba(255, 214, 10, 0.35)" },
    "Metal": { border: "#98989d", bg: "rgba(152, 152, 157, 0.75)", glow: "rgba(152, 152, 157, 0.35)" },
    "Pop": { border: "#ff2d55", bg: "rgba(255, 45, 85, 0.75)", glow: "rgba(255, 45, 85, 0.35)" },
    "Reggae": { border: "#30d158", bg: "rgba(48, 209, 88, 0.75)", glow: "rgba(48, 209, 88, 0.35)" },
    "Rock": { border: "#fa2d48", bg: "rgba(250, 45, 72, 0.8)", glow: "rgba(250, 45, 72, 0.35)" }
  };

  function getGenreColor(genre) {
    return GENRE_COLORS[genre] || { border: "#fa2d48", bg: "rgba(250, 45, 72, 0.7)", glow: "rgba(250, 45, 72, 0.3)" };
  }

  // Setup distribution toggle buttons & 15k/10-class scope toggle
  document.querySelectorAll(".chart-toggle-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".chart-toggle-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      activeDistributionChartType = btn.dataset.chart;
      if (currentAnalysisData) {
        renderDistributionChart(currentAnalysisData, activeDistributionChartType);
      }
    });
  });

  const distScopeWrap = document.getElementById("dist-scope-toggles");
  if (distScopeWrap) {
    distScopeWrap.querySelectorAll(".note-filter-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        distScopeWrap.querySelectorAll(".note-filter-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        activeDistributionScope = btn.dataset.scope || "15k";
        if (currentAnalysisData) {
          renderDistributionChart(currentAnalysisData, activeDistributionChartType);
          renderProbabilityBarsList(currentAnalysisData);
        }
      });
    });
  }

  function getActiveDistributionMap(data) {
    const t14Mean = data?.taxonomy_14k?.mean_distribution;
    if (activeDistributionScope === "15k" && t14Mean && Object.keys(t14Mean).length > 0) {
      return { map: t14Mean, is15k: true };
    }
    return { map: data?.probabilities || {}, is15k: false };
  }

  function renderDistributionChart(data, chartType = 'bar') {
    const canvas = document.getElementById("genre-distribution-chart");
    if (!canvas || typeof Chart === "undefined") return;

    if (currentDistributionChart) {
      currentDistributionChart.destroy();
      currentDistributionChart = null;
    }

    const { map: probs, is15k } = getActiveDistributionMap(data);
    const titleEl = document.getElementById("dist-card-title");
    const subEl = document.getElementById("dist-card-subtitle");
    if (titleEl) {
      titleEl.textContent = is15k
        ? "100% Overall Mean Genre Distribution (15,310 Genres)"
        : "10-Class GTZAN Neural Base Distribution";
    }
    if (subEl) {
      subEl.textContent = is15k
        ? `Normalized 100.0% mean share across the top matching styles out of ${(data?.taxonomy_14k?.total_genres_evaluated || 15310).toLocaleString()} genres`
        : "Weighted mean across 1s slices from the 10-class trained PyTorch CNN + LightGBM ensemble";
    }

    const distTypePill = document.getElementById("dist-chart-type-pill");
    const distTypeDesc = document.getElementById("dist-chart-type-desc");
    if (distTypePill) {
      const modeName = chartType === "doughnut"
        ? "Doughnut Proportion Chart"
        : chartType === "radar"
          ? "Polar Spider Radar Chart"
          : "Vertical Bar Chart";
      const scopeName = is15k ? "100% Overall Mean Across 15,395 Genres" : "10-Class GTZAN Neural Base";
      distTypePill.textContent = `Graph Type: ${modeName} (${scopeName})`;
    }
    if (distTypeDesc) {
      distTypeDesc.textContent = is15k
        ? "Displays normalized genre shares summing to 100.0% across the top matching global micro-genres (click Bar, Donut, or Radar to switch)."
        : "Shows raw averaged probability across the 10 benchmark GTZAN classes predicted by the PyTorch CNN + LightGBM ensemble.";
    }

    const labels = Object.keys(probs);
    const values = Object.values(probs);
    const borderColors = labels.map((g, idx) => is15k ? DIST_PALETTE[idx % DIST_PALETTE.length] : getGenreColor(g).border);
    const bgColors = labels.map((g, idx) => is15k ? `${DIST_PALETTE[idx % DIST_PALETTE.length]}cc` : getGenreColor(g).bg);

    let config;

    if (chartType === 'doughnut') {
      config = {
        type: 'doughnut',
        data: {
          labels: labels,
          datasets: [{
            data: values,
            backgroundColor: bgColors,
            borderColor: borderColors,
            borderWidth: 1.5,
            hoverOffset: 6
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: '68%',
          plugins: {
            legend: {
              position: 'right',
              labels: {
                color: '#f5f5f7',
                font: { size: 11, family: 'Inter, -apple-system, sans-serif' },
                boxWidth: 12,
                padding: 8
              }
            },
            tooltip: {
              backgroundColor: 'rgba(18, 18, 22, 0.95)',
              titleColor: '#fff',
              bodyColor: '#a1a1a6',
              borderColor: 'rgba(255, 255, 255, 0.1)',
              borderWidth: 1,
              callbacks: {
                label: (ctx) => ` ${ctx.label}: ${ctx.raw.toFixed(1)}%`
              }
            }
          }
        }
      };
    } else if (chartType === 'radar') {
      config = {
        type: 'radar',
        data: {
          labels: labels,
          datasets: [{
            label: 'Genre Footprint (%)',
            data: values,
            borderColor: '#fa2d48',
            backgroundColor: 'rgba(250, 45, 72, 0.28)',
            borderWidth: 2,
            pointBackgroundColor: '#fa2d48',
            pointBorderColor: '#ffffff',
            pointRadius: 3
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            r: {
              angleLines: { color: 'rgba(255, 255, 255, 0.08)' },
              grid: { color: 'rgba(255, 255, 255, 0.08)' },
              pointLabels: {
                color: '#a1a1a6',
                font: { size: 11, family: 'Inter, -apple-system, sans-serif' }
              },
              ticks: { display: false, backdropColor: 'transparent' }
            }
          },
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: 'rgba(18, 18, 22, 0.95)',
              callbacks: {
                label: (ctx) => ` ${ctx.label}: ${ctx.raw.toFixed(1)}%`
              }
            }
          }
        }
      };
    } else {
      // Default Horizontal Bar Chart
      config = {
        type: 'bar',
        data: {
          labels: labels,
          datasets: [{
            label: 'Confidence (%)',
            data: values,
            backgroundColor: bgColors,
            borderColor: borderColors,
            borderWidth: 1,
            borderRadius: 6
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          indexAxis: 'y',
          scales: {
            x: {
              beginAtZero: true,
              max: Math.min(100, Math.ceil((Math.max(...values) + 10) / 10) * 10),
              grid: { color: 'rgba(255, 255, 255, 0.06)' },
              ticks: {
                color: '#6e6e73',
                callback: (v) => `${v}%`,
                font: { size: 10 }
              }
            },
            y: {
              grid: { display: false },
              ticks: {
                color: '#f5f5f7',
                font: { size: 11, weight: '600', family: 'Inter, -apple-system, sans-serif' }
              }
            }
          },
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: 'rgba(18, 18, 22, 0.95)',
              titleColor: '#fff',
              bodyColor: '#a1a1a6',
              borderColor: 'rgba(255, 255, 255, 0.1)',
              borderWidth: 1,
              callbacks: {
                label: (ctx) => ` ${ctx.raw.toFixed(1)}% Confidence`
              }
            }
          }
        }
      };
    }

    currentDistributionChart = createChart(canvas, config);
  }

  function renderProbabilityBarsList(data) {
    const list = document.getElementById("genre-probabilities-list");
    if (!list) return;
    list.innerHTML = "";

    const { map: probs, is15k } = getActiveDistributionMap(data);
    const topGenre = is15k
      ? (data?.taxonomy_14k?.primary_micro_genre || Object.keys(probs)[0] || "")
      : (data?.base_gtzan_genre || data?.predicted_genre || "");

    Object.entries(probs).forEach(([gName, pct], idx) => {
      const val = Number(pct || 0);
      const isTop = gName.toLowerCase() === topGenre.toLowerCase() || (is15k && idx === 0);
      const col = is15k ? DIST_PALETTE[idx % DIST_PALETTE.length] : getGenreColor(gName).border;
      const bgCol = is15k ? `${DIST_PALETTE[idx % DIST_PALETTE.length]}cc` : getGenreColor(gName).bg;

      const row = document.createElement("div");
      row.className = `genre-bar-row ${isTop ? "top-pred" : ""}`;
      row.innerHTML = `
        <span class="genre-bar-label" title="${gName}" style="${isTop ? `color: ${col};` : ''}">${gName}</span>
        <div class="genre-bar-track">
          <div class="genre-bar-fill" style="width: 0%; background: ${isTop ? 'var(--accent-gradient)' : bgCol};"></div>
        </div>
        <span class="genre-bar-pct">${val.toFixed(1)}%</span>
      `;
      list.appendChild(row);

      setTimeout(() => {
        const fill = row.querySelector(".genre-bar-fill");
        if (fill) fill.style.width = `${Math.max(2, Math.min(100, val * (is15k ? 2.5 : 1.0)))}%`;
      }, 45);
    });
  }

  function renderTimelineEvolutionChart(timeline) {
    const canvas = document.getElementById("timeline-evolution-chart");
    if (!canvas || !timeline || timeline.length === 0 || typeof Chart === "undefined") return;

    if (currentTimelineChart) {
      currentTimelineChart.destroy();
      currentTimelineChart = null;
    }

    // Determine top 4 genres by overall average in this timeline
    const genreSums = {};
    timeline.forEach(slice => {
      Object.entries(slice.probabilities || {}).forEach(([genre, prob]) => {
        genreSums[genre] = (genreSums[genre] || 0) + prob;
      });
    });

    const topGenres = Object.entries(genreSums)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4)
      .map(entry => entry[0]);

    const labels = timeline.map(s => s.timestamp);

    const datasets = topGenres.map(genre => {
      const color = getGenreColor(genre);
      return {
        label: genre,
        data: timeline.map(s => (s.probabilities ? s.probabilities[genre] || 0 : 0)),
        borderColor: color.border,
        backgroundColor: color.glow,
        borderWidth: 2,
        tension: 0.35,
        fill: true,
        pointRadius: 0,
        pointHoverRadius: 6,
        pointHoverBackgroundColor: color.border,
        pointHoverBorderColor: '#ffffff'
      };
    });

    currentTimelineChart = createChart(canvas, {
      type: 'line',
      data: {
        labels: labels,
        datasets: datasets
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
          mode: 'index',
          intersect: false
        },
        scales: {
          x: {
            grid: { color: 'rgba(255, 255, 255, 0.05)' },
            ticks: {
              color: '#86868b',
              maxTicksLimit: 18,
              font: { size: 10 }
            },
            title: {
              display: true,
              text: 'Every-Second Track Timeline (0:00 to Completion)',
              color: '#6e6e73',
              font: { size: 11 }
            }
          },
          y: {
            beginAtZero: true,
            max: 100,
            grid: { color: 'rgba(255, 255, 255, 0.06)' },
            ticks: {
              color: '#86868b',
              callback: (v) => `${v}%`,
              font: { size: 10 }
            },
            title: {
              display: true,
              text: 'Genre Probability',
              color: '#6e6e73',
              font: { size: 11 }
            }
          }
        },
        plugins: {
          legend: {
            position: 'top',
            labels: {
              color: '#f5f5f7',
              font: { size: 11, weight: '600', family: 'Inter, -apple-system, sans-serif' },
              boxWidth: 14,
              padding: 12
            }
          },
          tooltip: {
            backgroundColor: 'rgba(18, 18, 22, 0.95)',
            titleColor: '#fff',
            bodyColor: '#a1a1a6',
            borderColor: 'rgba(255, 255, 255, 0.12)',
            borderWidth: 1,
            padding: 10,
            callbacks: {
              title: (items) => {
                const idx = items[0].dataIndex;
                const slice = timeline[idx];
                const stateLbl = slice.state ? ` • ${slice.state}` : '';
                const dbLbl = slice.rms_db !== undefined ? ` (${slice.rms_db} dB)` : '';
                return `Sec ${slice.timestamp} (${slice.start_sec}s-${slice.end_sec}s)${stateLbl}${dbLbl}`;
              },
              afterTitle: (items) => {
                const slice = timeline[items[0].dataIndex];
                const notePart = slice.note ? `Note: ${slice.note}${slice.frequency_hz ? ` (${slice.frequency_hz} Hz)` : ''}` : '';
                const chordPart = slice.chord ? `Chord: ${slice.chord}` : '';
                return [notePart, chordPart].filter(Boolean).join(' • ');
              },
              label: (ctx) => ` ${ctx.dataset.label}: ${ctx.raw.toFixed(1)}%`
            }
          }
        }
      }
    });
  }

  function renderAcousticRadarChart(dna) {
    const canvas = document.getElementById("acoustic-radar-chart");
    if (!canvas || typeof Chart === "undefined") return;

    if (currentRadarChart) {
      currentRadarChart.destroy();
      currentRadarChart = null;
    }

    const defaultDna = {
      "Rhythmic Drive (BPM)": 65,
      "Acoustic Energy": 70,
      "Spectral Brightness": 60,
      "Percussive Attack": 55,
      "Dynamic Contrast": 65,
      "Harmonic Richness": 75
    };

    const finalDna = (dna && Object.keys(dna).length > 0) ? dna : defaultDna;
    const labels = Object.keys(finalDna);
    const values = Object.values(finalDna);

    currentRadarChart = createChart(canvas, {
      type: 'radar',
      data: {
        labels: labels,
        datasets: [{
          label: 'Acoustic Signature',
          data: values,
          borderColor: '#fa2d48',
          backgroundColor: 'rgba(250, 45, 72, 0.22)',
          borderWidth: 2,
          pointBackgroundColor: '#fa2d48',
          pointBorderColor: '#ffffff',
          pointBorderWidth: 1.5,
          pointRadius: 4,
          pointHoverRadius: 6
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          r: {
            beginAtZero: true,
            max: 100,
            angleLines: { color: 'rgba(255, 255, 255, 0.08)' },
            grid: { color: 'rgba(255, 255, 255, 0.08)' },
            pointLabels: {
              color: '#f5f5f7',
              font: { size: 11, weight: '500', family: 'Inter, -apple-system, sans-serif' }
            },
            ticks: { display: false, backdropColor: 'transparent' }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: 'rgba(18, 18, 22, 0.95)',
            borderColor: 'rgba(255, 255, 255, 0.1)',
            borderWidth: 1,
            callbacks: {
              label: (ctx) => ` Score: ${ctx.raw}/100`
            }
          }
        }
      }
    });
  }

  function displayResults(data) {
    loadingState.style.display = "none";
    resultsSection.style.display = "flex";
    currentAnalysisData = data;

    const meta = data.audio_metadata || {};
    const duration = meta.duration || 0;
    const slicesCount = data.num_slices_evaluated || 1;

    // Coverage Banner
    const isMatched = Boolean(data.recognized_track && data.recognized_track.matched_catalog);
    const genre = data.predicted_genre || "Classical";
    const coverageBadge = document.getElementById("res-coverage-badge");
    if (coverageBadge) {
      coverageBadge.textContent = isMatched
        ? `100% Full Song • ${slicesCount}s (1s / slice)`
        : `100% Audio • ${slicesCount}s (1s / slice)`;
    }

    const displayTitle = (data.recognized_track && data.recognized_track.title)
      ? (data.recognized_track.artist ? `${data.recognized_track.title} • ${data.recognized_track.artist}` : data.recognized_track.title)
      : (data.filename || "Full Audio Deconstruction & Classification");
    const trackTitleEl = document.getElementById("res-track-title");
    if (trackTitleEl) trackTitleEl.textContent = displayTitle;

    const covDescEl = document.getElementById("res-coverage-desc");
    if (covDescEl) {
      if (isMatched) {
        covDescEl.textContent = `Divided & read every 1-second window across ${slicesCount} seconds (${formatTime(duration)} total, including quiet/silent pauses) — overall genre ${genre}.`;
      } else {
        covDescEl.textContent = `Divided & read every 1-second window across ${slicesCount} seconds (${formatTime(duration)} total, including quiet/silent pauses) — classified as ${genre}.`;
      }
    }

    const statGenreEl = document.getElementById("res-stat-genre");
    if (statGenreEl) statGenreEl.textContent = genre;

    const statGenreLblEl = document.getElementById("res-stat-genre-lbl");
    if (statGenreLblEl) statGenreLblEl.textContent = "Classified Genre";

    const statCovEl = document.getElementById("res-stat-coverage");
    if (statCovEl) statCovEl.textContent = "100%";

    const statSlicesEl = document.getElementById("res-stat-slices");
    if (statSlicesEl) statSlicesEl.textContent = `${slicesCount} (1s/slice)`;

    const statDurationEl = document.getElementById("res-stat-duration");
    if (statDurationEl) statDurationEl.textContent = formatTime(duration);

    // Top Result Card + Secondary Genres + Explainability
    window.__lastClassifiedGenre = genre;
    const genreRecoBtn = document.getElementById("analyzer-recommend-genre-btn");
    if (genreRecoBtn) {
      genreRecoBtn.onclick = () => {
        if (typeof window.__connectGenreToRecommendations === "function") {
          window.__connectGenreToRecommendations(genre);
        }
      };
    }
    document.getElementById("res-top-genre").textContent = genre;
    const confVal = data.confidence !== undefined ? Number(data.confidence).toFixed(1) : "95.0";
    const meanShare = data.taxonomy_14k?.primary_mean_share;
    document.getElementById("res-top-confidence").textContent = meanShare
      ? `${confVal}% Fit (${Number(meanShare).toFixed(1)}% of 100% Overall Mean)`
      : `${confVal}%`;

    const secGenresEl = document.getElementById("res-secondary-genres");
    if (secGenresEl) {
      const t14List = data.taxonomy_14k?.top_classified_genres || [];
      const chips = [];
      if (data.base_gtzan_genre && data.base_gtzan_genre !== genre) {
        chips.push(`<span class="sec-genre-pill">Core Family: ${data.base_gtzan_genre} ${Number(data.base_gtzan_confidence || 0).toFixed(1)}%</span>`);
      }
      t14List.slice(1, 5).forEach(s => {
        chips.push(`<span class="sec-genre-pill">${s.name} &bull; ${Number(s.mean_share_pct || 0).toFixed(1)}%</span>`);
      });
      if (chips.length === 0) {
        (data.secondary_genres || []).forEach(s => {
          chips.push(`<span class="sec-genre-pill">${s.genre} ${Number(s.confidence).toFixed(1)}%</span>`);
        });
      }
      secGenresEl.innerHTML = chips.join("");
    }
    const explEl = document.getElementById("res-genre-explanation");
    if (explEl) {
      explEl.textContent = data.genre_explanation || `Classified as ${genre} via weighted CNN, LightGBM DCT-MFCC, and catalog feature fusion.`;
    }

    document.getElementById("res-bpm").textContent = meta.bpm ? `${meta.bpm} BPM` : "120.0 BPM";
    document.getElementById("res-duration").textContent = `${duration}s`;
    document.getElementById("res-sample-rate").textContent = meta.sample_rate ? `${meta.sample_rate.toLocaleString()} Hz` : "22,050 Hz";
    document.getElementById("res-energy").textContent = meta.rms_energy ? meta.rms_energy.toFixed(3) : "0.142";

    // 1. Render Interactive Probability Distribution Chart (Bar / Donut / Radar)
    renderDistributionChart(data, activeDistributionChartType);

    // 1B. Render Top High-Confidence Genres from 14,000+ Global Taxonomy
    renderTaxonomy14K(data.taxonomy_14k || {});

    // 2. Render Full Song Timeline Evolution Graph
    if (data.timeline && data.timeline.length > 0) {
      renderTimelineEvolutionChart(data.timeline);
    }

    // 3. Render Acoustic Audio DNA Radar
    const dna = data.acoustic_dna || meta.acoustic_dna;
    renderAcousticRadarChart(dna);

    // Probability Bars List (100% Overall Mean across 15,310+ or 10-Class Base)
    renderProbabilityBarsList(data);

    // Spectrogram Image with Editorial Wipe Reveal
    const specImg = document.getElementById("res-spectrogram-img");
    specImg.src = data.spectrogram_url;
    if (motion) motion.revealMaskedImage(specImg);

    // 4. Render 100% Accurate Song Recognition & Fingerprint Landmark
    if (data.recognized_track) {
      renderRecognizedTrack(data.recognized_track);
    }

    // 5. Render Accurate Instrument Detection Breakdown
    if (data.instruments_analysis) {
      renderInstrumentsSection(data.instruments_analysis);
    }

    // 6. Render Real User Reviews & AI Sentiment Intelligence
    if (data.reviews_summary || data.reviews_list) {
      renderReviewsSection(data.reviews_summary, data.reviews_list || []);
    }

    // 7. Render Cross-Platform Matches (YouTube, Spotify, Apple, JioSaavn, Amazon, Deezer, SoundCloud)
    renderPlatformMatches(data.platform_matches || []);

    // 8. Render Deep Musical Analysis (Chords, Pitch Contour, Polyphony, Piano-Roll & Chroma Heatmap)
    renderChordTimeline(data.chords || []);
    renderPitchContourChart(data.pitch_contour_samples || []);
    renderPolyphonicPitchGrid(data.polyphonic_pitch_profile || []);
    renderPianoRollAndChroma(data);

    // 9. Sync Audio Laboratory & Structure/Mood Views + Action Buttons
    renderAudioLaboratory(data);
    renderStructureAndMood(data);
    wireHeroAnalysisActions(data);

    // 10. Render AI Music Intelligence Executive Insights & Apply Song Vibe
    renderAiInsights(data);
    applySongVibe(data);

    // Disclaimer
    if (data.disclaimer) {
      document.getElementById("res-disclaimer-text").textContent = data.disclaimer;
    }

    // Scroll smoothly to results
    resultsSection.scrollIntoView({ behavior: "smooth" });
  }

  function seekPlayerToSecond(sec) {
    if (!globalAudio || !globalAudio.src) return;
    const t = Math.max(0, Number(sec) || 0);
    globalAudio.currentTime = t;
    if (globalAudio.paused) {
      globalAudio.play().then(() => {
        state.isPlaying = true;
        updatePlayButton(true);
      }).catch(() => {});
    }
  }

  // =========================================================================
  // SONG RECOGNITION, INSTRUMENT DETECTION & REVIEWS RENDERERS
  // =========================================================================
  function renderRecognizedTrack(rec) {
    const card = document.getElementById("song-identity-card");
    if (!card) return;

    rec = rec || {};
    const isMatched = Boolean(rec.matched_catalog);
    const tagContainer = document.getElementById("res-match-tag-container");
    const tagText = document.getElementById("res-match-tag");
    const engineEl = document.getElementById("res-rec-engine");
    const notesEl = document.getElementById("res-rec-notes-display");
    const noteCountEl = document.getElementById("res-rec-note-count");
    const motifEl = document.getElementById("res-rec-motif-analysis");

    if (tagText) {
      tagText.textContent = isMatched 
        ? (rec.match_type || "100% Exact Song Recognition & Acoustic Match")
        : "Normal Audio Recording • Custom / Uncataloged";
    }

    if (tagContainer) {
      if (isMatched) {
        tagContainer.style.background = "rgba(48, 209, 88, 0.15)";
        tagContainer.style.color = "#30d158";
        tagContainer.style.borderColor = "rgba(48, 209, 88, 0.35)";
      } else {
        tagContainer.style.background = "rgba(255, 255, 255, 0.08)";
        tagContainer.style.color = "#a1a1a6";
        tagContainer.style.borderColor = "rgba(255, 255, 255, 0.15)";
      }
    }

    if (engineEl) {
      const eng = rec.engine_used || "Acoustic Note Matcher";
      engineEl.innerHTML = `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg><span>${eng}</span>`;
      if (eng.toLowerCase().includes("groq")) {
        engineEl.style.color = "#ff9500";
        engineEl.style.borderColor = "rgba(255, 149, 0, 0.3)";
        engineEl.style.background = "rgba(255, 149, 0, 0.12)";
      } else {
        engineEl.style.color = "#a1a1a6";
        engineEl.style.borderColor = "rgba(255, 255, 255, 0.1)";
        engineEl.style.background = "rgba(255, 255, 255, 0.06)";
      }
    }

    // Detected Notes Display (Strict 1-second progression across entire recording including quiet/silent pauses)
    let rawNotes = (currentAnalysisData && Array.isArray(currentAnalysisData.music_notes)) ? currentAnalysisData.music_notes : [];
    let notes = rec.detected_notes || [];
    if ((!notes || notes.length === 0) && rawNotes.length > 0) {
      notes = rawNotes.map(n => n.note).filter(Boolean);
    }

    const silentCount = rawNotes.filter(n => n.is_silent).length;
    const renderNotesWithMode = (filterMode = "all") => {
      if (!notesEl) return;
      if (rawNotes.length > 0) {
        let filtered = rawNotes;
        if (filterMode === "active") {
          filtered = rawNotes.filter(n => !n.is_silent);
        } else if (filterMode === "silent") {
          filtered = rawNotes.filter(n => Boolean(n.is_silent));
        }

        if (filtered.length === 0) {
          notesEl.innerHTML = `<span style="color: #86868b; font-size: 12px;">No ${filterMode === "silent" ? "quiet/silent" : "active"} seconds detected in this track.</span>`;
          return;
        }

        notesEl.innerHTML = filtered.map(n => {
          const secVal = n.start_time !== undefined ? Number(n.start_time) : (n.second !== undefined ? Number(n.second) : 0);
          const tStr = n.timestamp || `${Math.floor(secVal / 60)}:${String(Math.floor(secVal % 60)).padStart(2, '0')}`;
          const hzStr = n.frequency_hz && n.frequency_hz > 0 ? `${n.frequency_hz} Hz` : '0 Hz';
          const dbStr = n.rms_db !== undefined ? ` • ${n.rms_db} dB` : '';
          const stateStr = n.state || (n.is_silent ? 'Quiet / Pause' : 'Active Music');
          const labelTxt = n.is_silent
            ? (n.note && n.note !== 'Rest' ? `${n.note} (Quiet)` : 'Rest')
            : (n.note || 'Rest');
          const cls = n.is_silent ? 'note-second-chip quiet-sec' : 'note-second-chip';
          return `<span class="${cls}" data-sec="${secVal}" title="${tStr} • ${stateStr} • ${hzStr}${dbStr}">${labelTxt}<small>${tStr}</small></span>`;
        }).join('');

        notesEl.querySelectorAll('.note-second-chip').forEach(chip => {
          chip.addEventListener('click', () => seekPlayerToSecond(chip.dataset.sec));
        });
      } else if (notes.length > 0) {
        notesEl.innerHTML = notes.map(n => `<span class="note-second-chip">${n}</span>`).join('');
      } else {
        notesEl.textContent = "No discrete pitched melodic notes isolated across this recording.";
      }
    };

    renderNotesWithMode("all");

    const filterWrap = document.getElementById("note-filter-tabs");
    if (filterWrap) {
      const btns = filterWrap.querySelectorAll(".note-filter-btn");
      btns.forEach(btn => {
        btn.classList.toggle("active", btn.dataset.filter === "all");
        btn.onclick = () => {
          btns.forEach(b => b.classList.remove("active"));
          btn.classList.add("active");
          renderNotesWithMode(btn.dataset.filter || "all");
        };
      });
    }

    if (noteCountEl) {
      const totalCount = rawNotes.length > 0 ? rawNotes.length : notes.length;
      noteCountEl.textContent = rawNotes.length > 0
        ? `${totalCount} Seconds Read (${silentCount} Quiet/Silent)`
        : `${totalCount} Melodic Notes Extracted`;
    }

    if (motifEl) {
      if (rec.notes_motif_analysis) {
        motifEl.style.display = "block";
        motifEl.textContent = rec.notes_motif_analysis;
      } else {
        motifEl.style.display = "none";
      }
    }

    document.getElementById("res-rec-title").textContent = rec.title || "Custom Audio Recording";
    document.getElementById("res-rec-artist").textContent = rec.artist || (isMatched ? "Commercial Release" : "Custom Audio / Normal Recording");
    document.getElementById("res-rec-key").textContent = rec.key || "Acoustic Key";
    document.getElementById("res-rec-tempo").textContent = rec.tempo || "Acoustic Tempo";
    document.getElementById("res-rec-fingerprint").textContent = rec.fingerprint || "AFP-CUSTOM";
    document.getElementById("res-rec-desc").textContent = rec.description || (isMatched 
      ? "Commercial release landmark & acoustic match." 
      : "This is a normal/custom audio recording. The extracted music notes and acoustic pattern do not match any commercial musical work in the catalog, and it carries no public reviews.");

    // Section A: Top Song Hero Metadata, Real Thumbnail & Quick Links
    const fallbackArt = "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=400&q=80";
    const matchedPlatArt = currentAnalysisData?.platform_matches && currentAnalysisData.platform_matches.find(p => p.artwork_url || p.artwork);
    const realArt = rec.artwork_url || rec.thumbnail || matchedPlatArt?.artwork_url || matchedPlatArt?.artwork || "";
    const albumArtEl = document.getElementById("res-album-art-img");
    const ambientEl = document.getElementById("song-hero-ambient");
    if (albumArtEl) {
      albumArtEl.onerror = () => {
        if (albumArtEl.src !== fallbackArt) albumArtEl.src = fallbackArt;
      };
      albumArtEl.src = realArt || fallbackArt;
    }
    if (ambientEl) {
      ambientEl.style.backgroundImage = `url("${realArt || fallbackArt}")`;
    }

    const artSrcBadge = document.getElementById("res-artwork-source-badge");
    if (artSrcBadge) {
      if (rec.artwork_source && realArt) {
        artSrcBadge.textContent = rec.artwork_source;
      } else if (realArt.includes("ytimg.com")) {
        artSrcBadge.textContent = "YouTube Thumbnail";
      } else if (realArt.includes("mzstatic.com")) {
        artSrcBadge.textContent = "Apple Music Cover";
      } else if (realArt.includes("saavncdn.com")) {
        artSrcBadge.textContent = "JioSaavn Cover";
      } else if (realArt.includes("/static/generated/covers/")) {
        artSrcBadge.textContent = "Embedded Cover";
      } else {
        artSrcBadge.textContent = "Acoustic Cover";
      }
    }

    const subgenrePill = document.getElementById("res-subgenre-pill");
    if (subgenrePill) {
      const taxTop = currentAnalysisData?.taxonomy_14k?.primary_micro_genre;
      const pillLabel = rec.subgenre || taxTop || "";
      if (pillLabel) {
        subgenrePill.textContent = pillLabel;
        subgenrePill.style.display = "inline-flex";
      } else {
        subgenrePill.style.display = "none";
      }
    }

    const verTypeEl = document.getElementById("res-version-type");
    if (verTypeEl) {
      verTypeEl.textContent = rec.version_type || (isMatched ? "Original Recording" : "Custom Audio");
    }
    const albumNameEl = document.getElementById("res-album-name");
    if (albumNameEl) {
      albumNameEl.textContent = rec.album || "Studio Master";
    }
    const relDateEl = document.getElementById("res-release-date");
    if (relDateEl) {
      const pMatch = currentAnalysisData?.platform_matches && currentAnalysisData.platform_matches.find(p => p.release_date && p.release_date !== "Catalog");
      relDateEl.textContent = rec.release_date || pMatch?.release_date || "Digital Master";
    }
    const heroDurEl = document.getElementById("res-hero-duration");
    if (heroDurEl) {
      const meta = currentAnalysisData?.audio_metadata || {};
      const durStr = formatTime(meta.duration || rec.duration || 0);
      const srKhz = meta.sample_rate ? `${(meta.sample_rate / 1000).toFixed(1)} kHz` : "22.1 kHz";
      heroDurEl.textContent = `${durStr} • ${srKhz}`;
    }
    const audioTypeEl = document.getElementById("res-audio-type");
    if (audioTypeEl) {
      audioTypeEl.textContent = rec.audio_type || "Musical Recording";
    }
    const ovGenreEl = document.getElementById("res-overview-genre");
    if (ovGenreEl) {
      const gName = currentAnalysisData?.predicted_genre || "Classified";
      const gConf = currentAnalysisData?.confidence !== undefined ? Number(currentAnalysisData.confidence).toFixed(1) : "95.0";
      ovGenreEl.textContent = `${gName} (${gConf}%)`;
    }
    const scaleEl = document.getElementById("res-musical-scale");
    if (scaleEl) {
      scaleEl.textContent = rec.scale || currentAnalysisData?.audio_metadata?.scale || "Natural Minor / Aeolian";
    }

    // Credits Strip (Primary/Featured Artist, Film, Composer, Lyricist, Cast, Label, Language)
    const creditsEl = document.getElementById("res-hero-credits-row");
    if (creditsEl) {
      const creditPairs = [
        ["Primary Artist", rec.primary_artist && rec.featured_artists ? rec.primary_artist : ""],
        ["Featured", rec.featured_artists],
        ["Film / Movie", rec.film_movie],
        ["Composer / Music", rec.composer],
        ["Lyricist / Writer", rec.lyricist],
        ["Starring / Cast", rec.starring],
        ["Label", rec.producer_label],
        ["Language", rec.language],
      ].filter(([, v]) => v && String(v).trim().length > 0);
      if (creditPairs.length > 0) {
        creditsEl.innerHTML = creditPairs.map(([k, v]) => `<div class="song-credit-pill"><span>${k}:</span> <strong>${v}</strong></div>`).join("");
        creditsEl.style.display = "flex";
      } else {
        creditsEl.innerHTML = "";
        creditsEl.style.display = "none";
      }
    }

    // Multi-Provider Recognition Cross-Check Table
    const provAgreeEl = document.getElementById("res-provider-agreement-badge");
    const provTbody = document.getElementById("provider-comparison-tbody");
    if (provAgreeEl) {
      provAgreeEl.textContent = rec.provider_agreement || (isMatched ? "Catalog Cross-Checked" : "Local Acoustic Audio Only");
    }
    if (provTbody) {
      const rows = rec.provider_comparison || [];
      if (rows.length > 0) {
        provTbody.innerHTML = rows.map(r => {
          const isHit = r.status === "Matched";
          const titleCell = r.url
            ? `<a href="${r.url}" target="_blank" rel="noopener noreferrer" style="color: #67e8f9; text-decoration: none; font-weight: 600;">${r.title || '--'}</a>`
            : `<span>${r.title || '--'}</span>`;
          return `
            <tr>
              <td style="font-weight: 600; color: #f8fafc;">${r.provider}</td>
              <td><span class="provider-status-pill ${isHit ? 'matched' : 'missed'}">${r.status}</span></td>
              <td>${titleCell}</td>
              <td style="color: #cbd5e1;">${r.artist || '--'}</td>
              <td style="color: #94a3b8;">${r.album || '--'}</td>
              <td style="color: #c4b5fd;">${r.genre || '--'}</td>
            </tr>
          `;
        }).join("");
      } else {
        provTbody.innerHTML = `<tr><td colspan="6" style="color:#94a3b8; text-align:center;">Offline or non-commercial recording — no online provider catalog match claimed.</td></tr>`;
      }
    }

    // Quick platform links right inside top Hero Card
    const heroLinksEl = document.getElementById("res-hero-platform-links");
    if (heroLinksEl) {
      const plats = (currentAnalysisData?.platform_matches || []).filter(p => p.direct_url && p.direct_url !== "#").slice(0, 6);
      if (isMatched && plats.length > 0) {
        heroLinksEl.innerHTML = plats.map(p => {
          const brand = getPlatformBrand(p.platform);
          return `<a href="${p.direct_url}" target="_blank" rel="noopener noreferrer" class="hero-stream-pill">${brand.iconSvg}<span>${p.platform}</span></a>`;
        }).join("");
        heroLinksEl.style.display = "flex";
      } else {
        heroLinksEl.innerHTML = "";
        heroLinksEl.style.display = "none";
      }
    }
  }

  function renderInstrumentsSection(instData) {
    const list = document.getElementById("instruments-presence-list");
    const freqGrid = document.getElementById("frequency-energy-grid");
    const orchBadge = document.getElementById("res-orchestration-type");
    const uncBox = document.getElementById("instruments-uncertainty-box");
    if (!list) return;

    if (orchBadge && instData.orchestration_type) {
      orchBadge.textContent = instData.orchestration_type;
    }

    if (uncBox) {
      if (instData.uncertainty_notice) {
        uncBox.style.display = "block";
        uncBox.textContent = instData.uncertainty_notice;
      } else {
        uncBox.style.display = "none";
      }
    }

    const instruments = instData.detected_instruments || [];
    if (instruments.length === 0) {
      list.innerHTML = `<div style="grid-column: 1/-1; padding: 18px; text-align: center; color: #86868b; font-size: 13px;">No isolated instruments confidently resolved above acoustic threshold.</div>`;
    } else {
      list.innerHTML = instruments.map(inst => {
        const isLatent = inst.status && inst.status.toLowerCase().includes("latent");
        const intervals = inst.active_intervals && inst.active_intervals.length > 0
          ? `<div style="margin-top: 6px; font-size: 10px; color: #a1a1a6;">Active Sections: ${inst.active_intervals.join(", ")}</div>`
          : "";
        return `
          <div class="instrument-row">
            <div class="inst-header">
              <div class="inst-title-box">
                <span class="inst-name">${inst.name}</span>
                <span class="inst-status-tag ${isLatent ? 'latent' : ''}">${inst.status || 'Active'}</span>
              </div>
              <span class="inst-pct-val">${inst.presence_pct}%</span>
            </div>
            <div class="inst-track">
              <div class="inst-fill" style="width: 0%;" data-target-width="${inst.presence_pct}%"></div>
            </div>
            <div class="inst-footer">
              <span><strong>Role:</strong> ${inst.role}</span>
              <span><strong>Register:</strong> ${inst.frequency_band}</span>
            </div>
            ${intervals}
          </div>
        `;
      }).join("");
    }

    // Animate instrument presence bars
    setTimeout(() => {
      list.querySelectorAll(".inst-fill").forEach(fill => {
        fill.style.width = fill.dataset.targetWidth;
      });
    }, 60);

    // Frequency bands energy
    if (freqGrid && instData.frequency_energy_distribution) {
      freqGrid.innerHTML = Object.entries(instData.frequency_energy_distribution).map(([band, val]) => `
        <div class="freq-band-tile">
          <span class="freq-band-lbl">${band}</span>
          <span class="freq-band-val">${val}%</span>
        </div>
      `).join("");
    }

    // Instrument Activity Timeline Chart across Track Sections
    renderInstrumentTimelineChart(instData.section_intervals || [], instruments);
  }

  const dynamicChartRegistry = {};
  function _mountChart(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return null;
    if (dynamicChartRegistry[canvasId]) {
      dynamicChartRegistry[canvasId].destroy();
    }
    dynamicChartRegistry[canvasId] = createChart(canvas, config);
    return dynamicChartRegistry[canvasId];
  }

  function renderInstrumentTimelineChart(sections, instruments) {
    if (!sections || sections.length === 0 || !instruments || instruments.length === 0) return;
    const labels = sections.map(s => s.formatted_interval);
    const palette = ["#8b5cf6", "#06b6d4", "#f59e0b", "#10b981", "#ec4899", "#3b82f6", "#f43f5e"];
    const datasets = instruments.slice(0, 6).map((inst, idx) => ({
      label: inst.name,
      data: sections.map(s => (s.instruments && s.instruments[inst.name] !== undefined ? s.instruments[inst.name] : inst.presence_pct)),
      borderColor: palette[idx % palette.length],
      backgroundColor: palette[idx % palette.length] + "28",
      borderWidth: 2,
      tension: 0.3,
      fill: false,
      pointRadius: 3
    }));

    _mountChart("instrument-timeline-chart", {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { grid: { color: "rgba(255,255,255,0.05)" }, ticks: { color: "#94a3b8", font: { size: 10 } } },
          y: { beginAtZero: true, max: 100, grid: { color: "rgba(255,255,255,0.06)" }, ticks: { color: "#94a3b8", callback: v => `${v}%` } }
        },
        plugins: { legend: { labels: { color: "#e2e8f0", font: { size: 11 } } } }
      }
    });
  }

  function wireHeroAnalysisActions(data) {
    const aid = data.analysis_id || data.id;
    const jsonBtn = document.getElementById("export-json-btn");
    const mdBtn = document.getElementById("export-md-btn");
    const labBtn = document.getElementById("open-audiolab-btn");
    const structBtn = document.getElementById("open-structure-btn");
    const reBtn = document.getElementById("reanalyze-segment-btn");

    if (jsonBtn) jsonBtn.onclick = () => aid && window.open(`/api/export/${aid}?format=json`, "_blank");
    if (mdBtn) mdBtn.onclick = () => aid && window.open(`/api/export/${aid}?format=md`, "_blank");
    if (labBtn) labBtn.onclick = () => navigateTo("audiolab");
    if (structBtn) structBtn.onclick = () => navigateTo("structure");
    if (reBtn) {
      reBtn.onclick = async () => {
        if (!data.id) return;
        const maxDur = Math.round(data.audio_metadata?.duration || 30);
        const rawRange = window.prompt(`Enter time range "start-end" in seconds (0 to ${maxDur}s), or leave blank for full song:`, `0-${maxDur}`);
        if (rawRange === null) return;
        let payload = { force: true };
        if (rawRange.trim().includes("-")) {
          const [a, b] = rawRange.split("-").map(v => parseFloat(v.trim()));
          if (!isNaN(a) && !isNaN(b) && b > a) {
            payload.start_sec = a;
            payload.end_sec = b;
          }
        }
        showToast("Re-analyzing audio window...", "info");
        try {
          const res = await fetch(`/api/history/${data.id}/reanalyze`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
          });
          const updated = await res.json();
          if (updated.success) {
            displayResults(updated);
            showToast(`Updated analysis (${updated.segment_label || 'Full Track'}): ${updated.predicted_genre}`, "success");
          } else {
            showToast(updated.error || "Segment reanalysis failed.", "error");
          }
        } catch (err) {
          showToast("Network error during segment reanalysis.", "error");
        }
      };
    }
  }

  function renderPianoRollAndChroma(data) {
    const prCanvas = document.getElementById("piano-roll-canvas");
    if (prCanvas) {
      const ctx = prCanvas.getContext("2d");
      const w = prCanvas.width, h = prCanvas.height;
      ctx.clearRect(0, 0, w, h);
      const notes = data.music_notes || [];
      const padL = 34, padR = 10, padT = 12, padB = 22;
      const plotW = w - padL - padR, plotH = h - padT - padB;
      const noteNames = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

      // Grid lines per octave C2..C7 (MIDI 36..96)
      ctx.strokeStyle = "rgba(255,255,255,0.06)";
      ctx.fillStyle = "#94a3b8";
      ctx.font = "10px Inter, sans-serif";
      for (let m = 36; m <= 96; m += 12) {
        const yPos = padT + plotH * (1 - (m - 36) / 60);
        ctx.beginPath();
        ctx.moveTo(padL, yPos);
        ctx.lineTo(w - padR, yPos);
        ctx.stroke();
        ctx.fillText(`C${Math.floor(m / 12) - 1}`, 6, yPos + 3);
      }

      if (notes.length > 0) {
        const barW = Math.max(2, plotW / notes.length);
        notes.forEach((n, idx) => {
          if (!n.frequency_hz || n.frequency_hz <= 25) return;
          const midi = Math.max(36, Math.min(95, Math.round(69 + 12 * Math.log2(n.frequency_hz / 440))));
          const yPos = padT + plotH * (1 - (midi - 36) / 60);
          const xPos = padL + idx * barW;
          ctx.fillStyle = n.is_silent ? "rgba(148, 163, 184, 0.55)" : (n.frequency_hz > 400 ? "#06b6d4" : "#8b5cf6");
          ctx.fillRect(xPos, yPos - 2.5, Math.max(2, barW - 0.5), 5);
        });
        ctx.fillStyle = "#94a3b8";
        ctx.fillText("0:00", padL, h - 6);
        const lastTs = notes[notes.length - 1].timestamp || `${notes.length}s`;
        ctx.fillText(lastTs, w - 38, h - 6);
      }
    }

    const chCanvas = document.getElementById("chroma-heatmap-canvas");
    const hm = data.audio_lab?.chroma_heatmap;
    if (chCanvas && hm && hm.matrix && hm.matrix.length > 0) {
      const ctx = chCanvas.getContext("2d");
      const w = chCanvas.width, h = chCanvas.height;
      ctx.clearRect(0, 0, w, h);
      const padL = 28, padR = 8, padT = 8, padB = 20;
      const plotW = w - padL - padR, plotH = h - padT - padB;
      const cols = hm.matrix.length;
      const colW = plotW / cols, rowH = plotH / 12;
      const pcNames = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

      ctx.font = "9.5px Inter, sans-serif";
      for (let r = 0; r < 12; r++) {
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(pcNames[11 - r], 5, padT + r * rowH + rowH * 0.72);
        for (let c = 0; c < cols; c++) {
          const val = Math.min(1, Math.max(0, hm.matrix[c][11 - r] || 0));
          const red = Math.round(18 + val * 121);
          const green = Math.round(24 + val * 168);
          const blue = Math.round(45 + val * 205);
          ctx.fillStyle = `rgb(${red}, ${green}, ${blue})`;
          ctx.fillRect(padL + c * colW, padT + r * rowH, colW + 0.5, rowH - 0.5);
        }
      }
      ctx.fillStyle = "#94a3b8";
      ctx.fillText(hm.timestamps?.[0] || "0:00", padL, h - 5);
      ctx.fillText(hm.timestamps?.[hm.timestamps.length - 1] || "", w - 38, h - 5);
    }
  }

  function renderAudioLaboratory(data) {
    const emptyEl = document.getElementById("audiolab-empty-state");
    const activeEl = document.getElementById("audiolab-active-content");
    const lab = data?.audio_lab || {};
    if (!lab.timestamps || lab.timestamps.length === 0) {
      if (emptyEl) emptyEl.style.display = "block";
      if (activeEl) activeEl.style.display = "none";
      return;
    }
    if (emptyEl) emptyEl.style.display = "none";
    if (activeEl) activeEl.style.display = "block";

    const lineOpts = (yTitle, tickCb) => ({
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { color: "rgba(255,255,255,0.04)" }, ticks: { color: "#94a3b8", maxTicksLimit: 12, font: { size: 10 } } },
        y: { grid: { color: "rgba(255,255,255,0.06)" }, ticks: { color: "#94a3b8", font: { size: 10 }, callback: tickCb || (v => v) }, title: { display: Boolean(yTitle), text: yTitle, color: "#64748b", font: { size: 10 } } }
      },
      plugins: { legend: { labels: { color: "#e2e8f0", font: { size: 10.5 } } } }
    });

    _mountChart("lab-waveform-chart", {
      type: "line",
      data: {
        labels: lab.timestamps,
        datasets: [
          { label: "Peak Amplitude", data: lab.waveform_peaks || [], borderColor: "#8b5cf6", backgroundColor: "rgba(139,92,246,0.16)", borderWidth: 1.6, fill: true, pointRadius: 0 },
          { label: "RMS Energy", data: lab.rms_series || [], borderColor: "#06b6d4", borderWidth: 1.8, fill: false, pointRadius: 0 }
        ]
      },
      options: lineOpts("Normalized Amp")
    });

    const stftBins = lab.stft_spectrum || [];
    _mountChart("lab-stft-chart", {
      type: "line",
      data: {
        labels: stftBins.map(b => `${Math.round(b.freq_hz)} Hz`),
        datasets: [{ label: "Mean Magnitude (dB)", data: stftBins.map(b => b.db), borderColor: "#06b6d4", backgroundColor: "rgba(6,182,212,0.18)", borderWidth: 2, fill: true, tension: 0.25, pointRadius: 1.5 }]
      },
      options: lineOpts("Magnitude (dB)", v => `${v} dB`)
    });

    const mfccs = lab.mfcc_profile || [];
    _mountChart("lab-mfcc-chart", {
      type: "bar",
      data: {
        labels: mfccs.map(m => m.coeff),
        datasets: [
          { label: "Mean Value", data: mfccs.map(m => m.mean), backgroundColor: "rgba(139,92,246,0.75)", borderRadius: 4 },
          { label: "Std Dev", data: mfccs.map(m => m.std), backgroundColor: "rgba(6,182,212,0.65)", borderRadius: 4 }
        ]
      },
      options: lineOpts("Coefficient")
    });

    _mountChart("lab-centroid-chart", {
      type: "line",
      data: {
        labels: lab.timestamps,
        datasets: [
          { label: "Spectral Centroid (Hz)", data: lab.centroid_series || [], borderColor: "#f59e0b", borderWidth: 1.8, fill: false, pointRadius: 0 },
          { label: "Spectral Rolloff (Hz)", data: lab.rolloff_series || [], borderColor: "#ec4899", borderWidth: 1.6, fill: false, pointRadius: 0 }
        ]
      },
      options: lineOpts("Frequency (Hz)", v => `${v} Hz`)
    });

    _mountChart("lab-zcr-chart", {
      type: "line",
      data: {
        labels: lab.timestamps,
        datasets: [
          { label: "Zero Crossing Rate", data: lab.zcr_series || [], borderColor: "#10b981", borderWidth: 1.8, yAxisID: "y", pointRadius: 0 },
          { label: "Spectral Bandwidth (Hz)", data: lab.bandwidth_series || [], borderColor: "#38bdf8", borderWidth: 1.5, yAxisID: "y1", pointRadius: 0 }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { grid: { color: "rgba(255,255,255,0.04)" }, ticks: { color: "#94a3b8", maxTicksLimit: 12, font: { size: 10 } } },
          y: { position: "left", grid: { color: "rgba(255,255,255,0.06)" }, ticks: { color: "#10b981", font: { size: 10 } }, title: { display: true, text: "ZCR", color: "#10b981", font: { size: 10 } } },
          y1: { position: "right", grid: { drawOnChartArea: false }, ticks: { color: "#38bdf8", font: { size: 10 } }, title: { display: true, text: "Hz", color: "#38bdf8", font: { size: 10 } } }
        },
        plugins: { legend: { labels: { color: "#e2e8f0", font: { size: 10.5 } } } }
      }
    });

    const am = data.audio_metadata || {};
    const beats = am.beat_times || [];
    const beatSub = document.getElementById("lab-tempo-subtitle");
    if (beatSub) {
      beatSub.textContent = `${am.bpm || 120} BPM • ${am.beat_count || beats.length} Onset Beats • Stability ${am.rhythm_stability_pct || 70}% • ${am.meter_estimate || '4/4'}`;
    }
    const ibis = [];
    for (let i = 1; i < beats.length; i++) {
      ibis.push(Number((beats[i] - beats[i - 1]).toFixed(2)));
    }
    _mountChart("lab-beats-chart", {
      type: "line",
      data: {
        labels: beats.slice(1).map(t => `${t.toFixed(1)}s`),
        datasets: [{ label: "Inter-Beat Interval (s)", data: ibis.length > 0 ? ibis : [0.5, 0.5], borderColor: "#a855f7", backgroundColor: "rgba(168,85,247,0.16)", fill: true, borderWidth: 1.8, pointRadius: 2 }]
      },
      options: lineOpts("Seconds / Beat")
    });

    const specLabImg = document.getElementById("lab-spectrogram-img");
    if (specLabImg && data.spectrogram_url) {
      specLabImg.src = data.spectrogram_url;
      if (motion) motion.revealMaskedImage(specLabImg);
    }
  }

  function renderStructureAndMood(data) {
    const emptyEl = document.getElementById("structure-empty-state");
    const activeEl = document.getElementById("structure-active-content");
    const sm = data?.structure_and_mood || {};
    if (!sm.sections || sm.sections.length === 0) {
      if (emptyEl) emptyEl.style.display = "block";
      if (activeEl) activeEl.style.display = "none";
      return;
    }
    if (emptyEl) emptyEl.style.display = "none";
    if (activeEl) activeEl.style.display = "block";

    const moodBadge = document.getElementById("struct-primary-mood-badge");
    if (moodBadge) moodBadge.textContent = `Estimated Primary Mood: ${sm.primary_mood || 'Balanced'}`;

    const discEl = document.getElementById("structure-estimation-disclaimer");
    if (discEl && sm.estimation_disclaimer) discEl.textContent = sm.estimation_disclaimer;

    const strip = document.getElementById("structure-sections-strip");
    if (strip) {
      strip.innerHTML = sm.sections.map(sec => `
        <div class="structure-segment-card" data-sec="${sec.start_sec}">
          <div style="font-size: 11px; color: #67e8f9; font-weight: 700;">${sec.timestamp}</div>
          <div style="font-size: 14px; font-weight: 700; color: #fff; margin: 4px 0;">${sec.label}</div>
          <div style="font-size: 11px; color: #94a3b8;">Energy Level: <strong>${sec.energy_pct}%</strong></div>
        </div>
      `).join("");
      strip.querySelectorAll(".structure-segment-card").forEach(el => {
        el.addEventListener("click", () => seekPlayerToSecond(el.dataset.sec));
      });
    }

    const lab = data.audio_lab || {};
    _mountChart("structure-energy-chart", {
      type: "line",
      data: {
        labels: lab.timestamps || sm.sections.map(s => s.timestamp),
        datasets: [{ label: "Track Energy Curve (RMS)", data: lab.rms_series || sm.sections.map(s => s.energy_pct), borderColor: "#06b6d4", backgroundColor: "rgba(6,182,212,0.18)", fill: true, tension: 0.3, pointRadius: 0 }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { grid: { color: "rgba(255,255,255,0.05)" }, ticks: { color: "#94a3b8", maxTicksLimit: 16, font: { size: 10 } } },
          y: { beginAtZero: true, grid: { color: "rgba(255,255,255,0.06)" }, ticks: { color: "#94a3b8", font: { size: 10 } } }
        },
        plugins: { legend: { labels: { color: "#e2e8f0" } } }
      }
    });

    const attrs = sm.attributes || {};
    const attrGrid = document.getElementById("mood-attributes-grid");
    if (attrGrid) {
      const items = [
        ["Energy", `${attrs.energy_pct ?? 0}%`, attrs.energy_pct ?? 0],
        ["Danceability", `${attrs.danceability_pct ?? 0}%`, attrs.danceability_pct ?? 0],
        ["Acousticness", `${attrs.acousticness_pct ?? 0}%`, attrs.acousticness_pct ?? 0],
        ["Valence (Positivity)", `${attrs.valence_pct ?? 0}%`, attrs.valence_pct ?? 0],
        ["Rhythmic Complexity", `${attrs.rhythmic_complexity_pct ?? 0}%`, attrs.rhythmic_complexity_pct ?? 0],
        ["Integrated Loudness", `${attrs.loudness_db ?? -18} dBFS`, Math.min(100, Math.max(5, 100 + Number(attrs.loudness_db ?? -18)))]
      ];
      attrGrid.innerHTML = items.map(([k, v, wPct]) => `
        <div class="attribute-meter-card">
          <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:6px;">
            <span style="color:#94a3b8;">${k}</span><strong style="color:#fff;">${v}</strong>
          </div>
          <div style="height:6px; background:rgba(255,255,255,0.08); border-radius:4px; overflow:hidden;">
            <div style="width:${wPct}%; height:100%; background:var(--accent-gradient);"></div>
          </div>
        </div>
      `).join("");
    }

    const moodScores = sm.mood_scores || {};
    _mountChart("mood-scores-chart", {
      type: "radar",
      data: {
        labels: Object.keys(moodScores),
        datasets: [{
          label: "Estimated Mood Profile (0-100)",
          data: Object.values(moodScores),
          borderColor: "#8b5cf6",
          backgroundColor: "rgba(139,92,246,0.24)",
          pointBackgroundColor: "#06b6d4",
          borderWidth: 2
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { r: { beginAtZero: true, max: 100, grid: { color: "rgba(255,255,255,0.08)" }, pointLabels: { color: "#e2e8f0", font: { size: 11 } }, ticks: { display: false } } },
        plugins: { legend: { display: false } }
      }
    });
  }

  // =========================================================================
  // SECTION D: PLATFORM MATCHES, SECTION B: MUSICAL ANALYSIS, & SECTION F: AI INSIGHTS
  // =========================================================================
  function getPlatformBrand(platform) {
    const p = (platform || "").toLowerCase();
    if (p.includes("youtube")) {
      return {
        name: "YouTube",
        color: "#ff0000",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#ff0000"><path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/></svg>`
      };
    }
    if (p.includes("spotify")) {
      return {
        name: "Spotify",
        color: "#1ed760",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#1ed760"><path d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/></svg>`
      };
    }
    if (p.includes("apple")) {
      return {
        name: "Apple Music",
        color: "#fc3c44",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#fc3c44"><path d="M18.71 19.5c-.83 1.24-1.71 2.45-3.05 2.47-1.34.03-1.77-.79-3.29-.79-1.53 0-2 .77-3.27.82-1.31.05-2.3-1.32-3.14-2.53C4.25 17 2.94 12.45 4.7 9.39c.87-1.52 2.43-2.48 4.12-2.51 1.28-.02 2.5.87 3.29.87.78 0 2.26-1.07 3.81-.91.65.03 2.47.26 3.64 1.98-.09.06-2.17 1.28-2.15 3.81.03 3.02 2.65 4.03 2.68 4.04-.03.07-.42 1.44-1.38 2.83M15.97 6.37c.62-.75 1.04-1.8 0.92-2.85-.9.04-1.99.6-2.63 1.35-.57.65-1.06 1.72-.93 2.74 1.01.08 2.02-.49 2.64-1.24z"/></svg>`
      };
    }
    if (p.includes("jiosaavn") || p.includes("saavn")) {
      return {
        name: "JioSaavn",
        color: "#00d2c4",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#00d2c4"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 15h-2v-6h2v6zm0-8h-2V7h2v2zm4 8h-2v-4h2v4zm0-6h-2V7h2v4z"/></svg>`
      };
    }
    if (p.includes("gaana")) {
      return {
        name: "Gaana",
        color: "#e72c30",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#e72c30"><circle cx="12" cy="12" r="10"/><path d="M9 9h6v2h-4v2h4v4H9v-2h4v-1H9V9z" fill="#fff"/></svg>`
      };
    }
    if (p.includes("amazon")) {
      return {
        name: "Amazon Music",
        color: "#00a8e1",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#00a8e1"><path d="M13.883 17.514c-2.47 1.838-6.05 2.825-9.155 1.488a.747.747 0 0 1-.097-1.286c2.39-1.674 5.385-2.265 8.243-1.424.363.107.56.495.27.794l.739.428zm1.096-1.326c-.313-.404-.775-.487-1.29-.27a14.28 14.28 0 0 0-4.522 3.193.473.473 0 0 0 .68.653c1.365-1.127 3.056-2.099 4.887-2.766a.545.545 0 0 0 .245-.81zM21.9 12A9.9 9.9 0 0 0 12 2.1 9.9 9.9 0 0 0 2.1 12 9.9 9.9 0 0 0 12 21.9 9.9 9.9 0 0 0 21.9 12z"/></svg>`
      };
    }
    if (p.includes("deezer")) {
      return {
        name: "Deezer",
        color: "#a238ff",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#a238ff"><rect x="2" y="16" width="3" height="5" rx="1"/><rect x="7" y="12" width="3" height="9" rx="1"/><rect x="12" y="8" width="3" height="13" rx="1"/><rect x="17" y="4" width="3" height="17" rx="1"/></svg>`
      };
    }
    if (p.includes("soundcloud")) {
      return {
        name: "SoundCloud",
        color: "#ff5500",
        iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="#ff5500"><path d="M11.56 8.87V17h8.17a3.52 3.52 0 0 0 3.52-3.52 3.53 3.53 0 0 0-3.11-3.5A5.6 5.6 0 0 0 9.8 6.42a5.49 5.49 0 0 0-.24.51c.67.57 1.34 1.23 2 1.94zm-1.85.95c-.32-.4-.68-.78-1.07-1.12V17h1.07V9.82zm-2.14.73c-.35-.23-.72-.41-1.07-.55V17h1.07v-6.45zm-2.14.36c-.35-.08-.71-.11-1.07-.11V17h1.07v-5.26z"/></svg>`
      };
    }
    return {
      name: platform,
      color: "#fa2d48",
      iconSvg: `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polygon points="10 8 16 12 10 16 10 8"></polygon></svg>`
    };
  }

  function renderPlatformMatches(matches) {
    const grid = document.getElementById("platform-matches-grid");
    const badge = document.getElementById("res-platform-matches-badge");
    if (!grid) return;

    if (!matches || matches.length === 0) {
      grid.innerHTML = `
        <div style="grid-column: 1 / -1; padding: 24px; text-align: center; color: #86868b; background: rgba(255, 255, 255, 0.02); border-radius: 12px; border: 1px dashed rgba(255, 255, 255, 0.08);">
          <p style="margin: 0; font-size: 13px;">No direct commercial releases cataloged for this audio file.</p>
        </div>
      `;
      if (badge) badge.textContent = "0 Platforms Matched";
      return;
    }

    if (badge) badge.textContent = `${matches.length} Platforms Matched`;

    grid.innerHTML = matches.map(m => {
      const brand = getPlatformBrand(m.platform);
      const confVal = m.confidence !== undefined ? `${Math.round(m.confidence)}% Match` : "100% Match";
      const url = m.url || "#";
      const statsNote = m.stats || (m.album ? `Album: ${m.album}` : "Digital Audio Release");

      return `
        <div class="platform-match-card">
          <div>
            <div class="platform-card-header">
              <div class="platform-logo-title">
                <span style="display: flex; align-items: center;">${brand.iconSvg}</span>
                <span>${brand.name}</span>
              </div>
              <span class="platform-match-pct">${confVal}</span>
            </div>
            <div class="platform-song-info">
              <div class="platform-track-name" title="${m.title}">${m.title}</div>
              <div class="platform-artist-name" title="${m.artist}">${m.artist}</div>
              <div class="platform-stat-note">
                <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>
                <span>${statsNote}</span>
              </div>
            </div>
          </div>
          <a href="${url}" target="_blank" rel="noopener noreferrer" class="platform-direct-btn">
            <span>Open in ${brand.name}</span>
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line></svg>
          </a>
        </div>
      `;
    }).join("");
  }

  function renderChordTimeline(chords) {
    const stream = document.getElementById("res-chord-timeline-stream");
    const countEl = document.getElementById("res-chord-count");
    if (!stream) return;

    if (!chords || chords.length === 0) {
      if (countEl) countEl.textContent = "0 Per-Second Chords";
      stream.innerHTML = `<span style="font-size: 12px; color: #86868b; padding: 6px;">Harmonic chord progression analysis complete. No distinct triadic chords detected.</span>`;
      return;
    }

    const silentChords = chords.filter(c => c.is_silent).length;
    if (countEl) {
      countEl.textContent = `${chords.length} Per-Second Chords (${silentChords} Quiet/Silent)`;
    }

    stream.innerHTML = chords.map(c => {
      const rawConf = c.confidence !== undefined ? Number(c.confidence) : 80;
      const pctConf = rawConf <= 1.0 ? Math.round(rawConf * 100) : Math.round(rawConf);
      const secVal = c.start_time !== undefined ? Number(c.start_time) : (c.second !== undefined ? Number(c.second) : 0);
      const cls = c.is_silent ? "chord-chip quiet-sec" : "chord-chip";
      const stateStr = c.state || (c.is_silent ? "Quiet / Pause" : "Active Music");
      const dbStr = c.rms_db !== undefined ? ` • ${c.rms_db} dB` : "";
      return `
      <div class="${cls}" data-sec="${secVal}" title="${c.timestamp || '0:00'} • ${stateStr}${dbStr} • Confidence: ${pctConf}%">
        <span>${c.is_silent ? `${c.chord}·R` : c.chord}</span>
        <span class="chord-chip-time">${c.timestamp || '0:00'}</span>
      </div>
    `;
    }).join("");

    stream.querySelectorAll(".chord-chip").forEach(chip => {
      chip.addEventListener("click", () => seekPlayerToSecond(chip.dataset.sec));
    });
  }

  function renderPitchContourChart(samples) {
    const canvas = document.getElementById("pitch-contour-chart");
    if (!canvas || typeof Chart === "undefined") return;

    if (currentPitchContourChart) {
      currentPitchContourChart.destroy();
      currentPitchContourChart = null;
    }

    if (!samples || samples.length === 0) {
      samples = [
        { time: 0.0, timestamp: "0:00", f0_hz: 220.0, note: "A3", state: "Active Music", is_silent: false },
        { time: 1.0, timestamp: "0:01", f0_hz: 246.9, note: "B3", state: "Active Music", is_silent: false },
        { time: 2.0, timestamp: "0:02", f0_hz: 261.6, note: "C4", state: "Active Music", is_silent: false }
      ];
    }

    // Plot EVERY 1-second slice without dropping any quiet or active second
    const displaySamples = samples;
    const labels = displaySamples.map(s => {
      if (s.timestamp) return s.timestamp;
      const t = Number(s.time || 0);
      return `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
    });
    const frequencies = displaySamples.map(s => (s.f0_hz !== null && s.f0_hz !== undefined ? Math.round(Number(s.f0_hz)) : 0));
    const notes = displaySamples.map(s => s.note || "Rest");
    const pointColors = displaySamples.map(s => (s.is_silent ? '#64748b' : '#fa2d48'));

    currentPitchContourChart = createChart(canvas, {
      type: 'line',
      data: {
        labels: labels,
        datasets: [{
          label: 'Every-Second Fundamental Frequency f0 (Hz)',
          data: frequencies,
          borderColor: '#fa2d48',
          backgroundColor: 'rgba(250, 45, 72, 0.12)',
          borderWidth: 1.8,
          tension: 0.22,
          fill: true,
          pointRadius: displaySamples.length > 180 ? 1.5 : 2.4,
          pointBackgroundColor: pointColors,
          pointBorderColor: pointColors,
          pointHoverRadius: 6,
          spanGaps: false
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
          mode: 'index',
          intersect: false
        },
        scales: {
          x: {
            grid: { color: 'rgba(255, 255, 255, 0.05)' },
            ticks: { color: '#86868b', maxTicksLimit: 18, font: { size: 10 } }
          },
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(255, 255, 255, 0.06)' },
            ticks: {
              color: '#86868b',
              callback: (v) => `${v} Hz`,
              font: { size: 10 }
            }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: 'rgba(18, 18, 22, 0.95)',
            titleColor: '#fff',
            bodyColor: '#a1a1a6',
            borderColor: 'rgba(255, 255, 255, 0.12)',
            borderWidth: 1,
            callbacks: {
              label: (ctx) => {
                const s = displaySamples[ctx.dataIndex] || {};
                const note = notes[ctx.dataIndex] || "Rest";
                const stateStr = s.state || (s.is_silent ? "Quiet / Pause" : "Active Music");
                const dbStr = s.rms_db !== undefined ? ` • ${s.rms_db} dB` : "";
                return ` f0: ${ctx.raw} Hz (${note} • ${stateStr}${dbStr})`;
              }
            }
          }
        }
      }
    });
  }

  function renderPolyphonicPitchGrid(profile) {
    const grid = document.getElementById("res-polyphonic-pitch-grid");
    if (!grid) return;

    if (!profile || profile.length === 0) {
      const pitchClasses = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
      profile = pitchClasses.map(p => ({ pitch_class: p, energy_pct: 8.3 }));
    }

    grid.innerHTML = profile.map(item => `
      <div class="polyphonic-bar-col">
        <span class="polyphonic-note-lbl">${item.pitch_class}</span>
        <div class="polyphonic-energy-track">
          <div class="polyphonic-energy-fill" style="height: ${Math.max(4, Math.min(100, (item.energy_pct || 8) * 3.5))}%;"></div>
        </div>
        <span class="polyphonic-pct-lbl">${(item.energy_pct || 0).toFixed(1)}%</span>
      </div>
    `).join("");
  }

  function renderAiInsights(data) {
    const card = document.getElementById("ai-insights-card");
    if (!card) return;

    const backendInsights = data.ai_insights || {};
    const key = data.audio_metadata?.key || data.recognized_track?.key || "Harmonic Center";
    const scale = data.audio_metadata?.scale || data.recognized_track?.scale || "Scale Mode";
    const bpm = data.audio_metadata?.bpm ? Number(data.audio_metadata.bpm).toFixed(1) : "120.0";
    const genre = data.predicted_genre || "Classical";
    const isCommercial = data.recognized_track && data.recognized_track.matched_catalog;

    // 1. Musical Characteristics
    const mEl = document.getElementById("insight-musicality");
    if (mEl) {
      mEl.textContent = backendInsights.musical_characteristics ||
        `Composed around ${key} (${scale}) at an estimated cadence of ${bpm} BPM. Characterized by harmonic resonance, melodic contour, and dynamic phrasing typical of ${genre} recordings.`;
    }

    // 2. Instrumentation & Arrangement
    const oEl = document.getElementById("insight-orchestration");
    if (oEl) {
      const orchType = data.instruments_analysis?.orchestration_type || "Instrumental Arrangement";
      const topInsts = (data.instruments_analysis?.detected_instruments || []).slice(0, 4).map(i => i.name).join(", ");
      oEl.textContent = backendInsights.instrumentation_arrangement ||
        `${orchType}. Distinct acoustic presence detected in ${topInsts || 'primary spectral formants'}, providing balanced frequency separation between lead melodic lines and rhythmic accompaniment.`;
    }

    // 3. Audience Feedback & Reception
    const aEl = document.getElementById("insight-audience");
    if (aEl) {
      if (backendInsights.audience_feedback) {
        aEl.textContent = backendInsights.audience_feedback;
      } else if (isCommercial) {
        const revSum = data.reviews_summary || {};
        const pos = revSum.positive_pct !== undefined ? revSum.positive_pct.toFixed(0) : "85";
        const avgR = revSum.average_rating ? revSum.average_rating.toFixed(1) : "4.5";
        const count = revSum.total_reviews || (data.reviews_list ? data.reviews_list.length : 0);
        aEl.textContent = `High listener acclaim across ${count} multi-platform social reviews, yielding an average rating of ${avgR} / 5.0 stars with ${pos}% positive sentiment polarity.`;
      } else {
        aEl.textContent = `Classified as a custom / non-commercial audio recording with no commercial catalog reviews or social discussion data.`;
      }
    }

    // 4. Curatorial Recommendation
    const rEl = document.getElementById("insight-recommendation");
    if (rEl) {
      rEl.textContent = backendInsights.curatorial_recommendation ||
        `Optimized for ${genre} thematic collections, dynamic soundtrack sync licensing, deep focus sessions, and analytical musicological study.`;
    }
  }

  // =========================================================================
  // RATINGS GRAPH & MULTI-PLATFORM SENTIMENT VISUALIZATION ENGINE
  // =========================================================================
  let currentRatingsChart = null;
  let activeRatingsChartType = 'stars';
  let cachedReviewsList = [];
  let activePlatformFilter = 'all';
  let activeStarFilter = 'all';

  document.querySelectorAll(".ratings-toggle-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".ratings-toggle-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      activeRatingsChartType = btn.dataset.chart;
      if (currentAnalysisData && currentAnalysisData.reviews_summary) {
        renderRatingsChart(currentAnalysisData.reviews_summary, activeRatingsChartType);
      }
    });
  });

  document.querySelectorAll(".platform-filter-chip").forEach(chip => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".platform-filter-chip").forEach(c => c.classList.remove("active"));
      chip.classList.add("active");
      activePlatformFilter = chip.dataset.platform;
      filterAndRenderReviews(cachedReviewsList, activePlatformFilter, activeStarFilter);
    });
  });

  document.querySelectorAll(".star-filter-chip").forEach(chip => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".star-filter-chip").forEach(c => c.classList.remove("active"));
      chip.classList.add("active");
      activeStarFilter = chip.dataset.stars;
      filterAndRenderReviews(cachedReviewsList, activePlatformFilter, activeStarFilter);
    });
  });

  function getPlatformClass(platform) {
    const p = (platform || "").toLowerCase();
    if (p.includes("youtube")) return "youtube";
    if (p.includes("google")) return "spotify";
    if (p.includes("wikipedia") || p.includes("critiquebrainz")) return "rateyourmusic";
    if (p.includes("reddit")) return "reddit";
    if (p.includes("twitter") || p.includes(" x") || p.startsWith("x ")) return "twitter";
    if (p.includes("tiktok")) return "tiktok";
    if (p.includes("spotify")) return "spotify";
    if (p.includes("rateyourmusic") || p.includes("rym")) return "rateyourmusic";
    return "general";
  }

  function getPlatformIcon(platform) {
    const p = (platform || "").toLowerCase();
    if (p.includes("youtube")) {
      return `<svg width="12" height="12" viewBox="0 0 24 24" fill="#ff0000"><path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/></svg>`;
    }
    if (p.includes("google")) {
      return `<svg width="12" height="12" viewBox="0 0 24 24" fill="#4285F4"><path d="M21.35 11.1h-9.17v2.73h6.51c-.33 3.81-3.5 5.44-6.5 5.44C8.36 19.27 5 16.25 5 12c0-4.1 3.2-7.27 7.2-7.27 3.09 0 4.9 1.97 4.9 1.97L19 4.72S16.56 2 12.1 2C6.42 2 2.03 6.8 2.03 12c0 5.05 4.13 10 10.22 10 5.35 0 9.25-3.67 9.25-9.09 0-1.15-.15-1.81-.15-1.81z"/></svg>`;
    }
    if (p.includes("wikipedia") || p.includes("critiquebrainz")) {
      return `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#ffd60a" stroke-width="2"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>`;
    }
    if (p.includes("reddit")) {
      return `<svg width="12" height="12" viewBox="0 0 24 24" fill="#ff5700"><circle cx="12" cy="12" r="10"/></svg>`;
    }
    if (p.includes("twitter") || p.includes(" x")) {
      return `<svg width="12" height="12" viewBox="0 0 24 24" fill="#1d9bf0"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg>`;
    }
    if (p.includes("tiktok")) {
      return `<svg width="12" height="12" viewBox="0 0 24 24" fill="#ff0050"><path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-5.2 1.74 2.89 2.89 0 0 1 2.31-4.64 2.93 2.93 0 0 1 .88.13V9.4a6.84 6.84 0 0 0-1-.05A6.33 6.33 0 0 0 3 15.68 6.34 6.34 0 0 0 9.35 22a6.33 6.33 0 0 0 6.33-6.32V8.92a8.31 8.31 0 0 0 4.91 1.6V7.08a4.83 4.83 0 0 1-1-.39z"/></svg>`;
    }
    if (p.includes("spotify")) {
      return `<svg width="12" height="12" viewBox="0 0 24 24" fill="#1ed760"><path d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/></svg>`;
    }
    return `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>`;
  }

  function renderRatingsChart(summary, chartType = 'stars') {
    const canvas = document.getElementById("reviews-ratings-chart");
    if (!canvas || typeof Chart === "undefined") return;

    if (currentRatingsChart) {
      currentRatingsChart.destroy();
      currentRatingsChart = null;
    }

    summary = summary || {};
    let config;

    const rTypePill = document.getElementById("ratings-chart-type-pill");
    const rTypeDesc = document.getElementById("ratings-chart-type-desc");
    if (rTypePill && rTypeDesc) {
      if (chartType === "platforms") {
        rTypePill.textContent = "Graph Type: Cross-Platform Average Vertical Bar Chart (0–5 Rating Scale)";
        rTypeDesc.textContent = "Compares average listener and critic star ratings across YouTube, Google, Wikipedia Critics, and CritiqueBrainz.";
      } else if (chartType === "sentiment") {
        rTypePill.textContent = "Graph Type: NLP Sentiment Polarity Doughnut Chart (% Split)";
        rTypeDesc.textContent = "Shows the percentage of Positive, Neutral, and Negative reactions classified by Natural Language Processing.";
      } else {
        rTypePill.textContent = "Graph Type: Clickable Horizontal Bar Chart (Star Ratings Distribution)";
        rTypeDesc.textContent = "Displays clickable 5-star to 1-star listener counts (click any bar to filter the live review comments below).";
      }
    }

    if (chartType === 'platforms') {
      const platObj = summary.platform_ratings || {
        "YouTube": { avg_rating: 4.8, count: 4 },
        "Reddit": { avg_rating: 4.7, count: 3 },
        "Twitter / X": { avg_rating: 4.9, count: 2 },
        "TikTok": { avg_rating: 4.5, count: 2 },
        "Spotify": { avg_rating: 4.8, count: 3 },
        "RateYourMusic": { avg_rating: 4.2, count: 2 }
      };

      const labels = Object.keys(platObj);
      const values = labels.map(p => platObj[p].avg_rating || 5.0);
      const counts = labels.map(p => platObj[p].count || 1);

      const colorMap = {
        "YouTube": { bg: "rgba(255, 51, 51, 0.82)", border: "#ff3333" },
        "Google Reviews": { bg: "rgba(10, 132, 255, 0.82)", border: "#0a84ff" },
        "CritiqueBrainz": { bg: "rgba(191, 90, 242, 0.82)", border: "#bf5af2" },
        "Wikipedia Critics": { bg: "rgba(255, 214, 10, 0.82)", border: "#ffd60a" },
        "Verified Listener": { bg: "rgba(48, 209, 88, 0.82)", border: "#30d158" },
        "Reddit": { bg: "rgba(255, 87, 0, 0.8)", border: "#ff5700" },
        "Twitter / X": { bg: "rgba(56, 189, 248, 0.8)", border: "#38bdf8" },
        "TikTok": { bg: "rgba(255, 45, 85, 0.8)", border: "#ff2d55" },
        "Spotify": { bg: "rgba(30, 215, 96, 0.8)", border: "#1ed760" },
        "RateYourMusic": { bg: "rgba(192, 132, 252, 0.8)", border: "#c084fc" }
      };

      const bgColors = labels.map(l => (colorMap[l] ? colorMap[l].bg : "rgba(250, 45, 72, 0.8)"));
      const borderColors = labels.map(l => (colorMap[l] ? colorMap[l].border : "#fa2d48"));

      config = {
        type: 'bar',
        data: {
          labels: labels,
          datasets: [{
            label: 'Average Star Rating (out of 5.0)',
            data: values,
            backgroundColor: bgColors,
            borderColor: borderColors,
            borderWidth: 1.5,
            borderRadius: 6
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            y: {
              min: 0,
              max: 5,
              grid: { color: 'rgba(255, 255, 255, 0.06)' },
              ticks: {
                color: '#a1a1a6',
                callback: (v) => `${v} ★`
              }
            },
            x: {
              grid: { display: false },
              ticks: { color: '#e5e5ea', font: { weight: '600' } }
            }
          },
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: 'rgba(18, 18, 22, 0.95)',
              callbacks: {
                label: (ctx) => ` Rating: ${ctx.raw.toFixed(2)} / 5.0 Stars (${counts[ctx.dataIndex]} reviews analyzed)`
              }
            }
          }
        }
      };

    } else if (chartType === 'sentiment') {
      const pos = summary.positive_pct !== undefined ? summary.positive_pct : 85.0;
      const neu = summary.neutral_pct !== undefined ? summary.neutral_pct : 15.0;
      const neg = summary.negative_pct !== undefined ? summary.negative_pct : 0.0;

      config = {
        type: 'doughnut',
        data: {
          labels: ['Positive Acclaim', 'Neutral Perspective', 'Critical Feedback'],
          datasets: [{
            data: [pos, neu, neg],
            backgroundColor: [
              'rgba(48, 209, 88, 0.85)',
              'rgba(142, 142, 147, 0.75)',
              'rgba(255, 69, 58, 0.85)'
            ],
            borderColor: ['#30d158', '#8e8e93', '#ff453a'],
            borderWidth: 2,
            hoverOffset: 6
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: '68%',
          plugins: {
            legend: {
              position: 'bottom',
              labels: {
                color: '#e5e5ea',
                boxWidth: 12,
                padding: 14,
                font: { size: 11, family: 'Inter, sans-serif' }
              }
            },
            tooltip: {
              backgroundColor: 'rgba(18, 18, 22, 0.95)',
              callbacks: {
                label: (ctx) => ` ${ctx.label}: ${ctx.raw.toFixed(1)}%`
              }
            }
          }
        }
      };

    } else {
      // Default: Star Ratings Distribution Histogram (5★ to 1★)
      const countsObj = summary.star_counts || { 5: 6, 4: 3, 3: 1, 2: 0, 1: 0 };
      const labels = ['5 Stars ★★★★★', '4 Stars ★★★★☆', '3 Stars ★★★☆☆', '2 Stars ★★☆☆☆', '1 Star ★☆☆☆☆'];
      const values = [countsObj[5] || 0, countsObj[4] || 0, countsObj[3] || 0, countsObj[2] || 0, countsObj[1] || 0];

      const bgColors = [
        'rgba(255, 214, 10, 0.85)',
        'rgba(255, 149, 0, 0.8)',
        'rgba(56, 189, 248, 0.75)',
        'rgba(191, 90, 242, 0.75)',
        'rgba(255, 69, 58, 0.75)'
      ];
      const borderColors = ['#ffd60a', '#ff9500', '#38bdf8', '#bf5af2', '#ff453a'];

      config = {
        type: 'bar',
        data: {
          labels: labels,
          datasets: [{
            label: 'Review Counts',
            data: values,
            backgroundColor: bgColors,
            borderColor: borderColors,
            borderWidth: 1.5,
            borderRadius: 6
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          indexAxis: 'y',
          onClick: (event, elements) => {
            if (elements && elements.length > 0) {
              const clickedIdx = elements[0].index;
              const starTarget = String(5 - clickedIdx);
              document.querySelectorAll(".star-filter-chip").forEach(c => {
                c.classList.toggle("active", c.dataset.stars === starTarget);
              });
              activeStarFilter = starTarget;
              filterAndRenderReviews(cachedReviewsList, activePlatformFilter, activeStarFilter);
              showToast(`Filtered to ${starTarget}-Star reviews`, "info");
            }
          },
          scales: {
            x: {
              beginAtZero: true,
              grid: { color: 'rgba(255, 255, 255, 0.06)' },
              ticks: { color: '#a1a1a6', precision: 0 }
            },
            y: {
              grid: { display: false },
              ticks: { color: '#e5e5ea', font: { weight: '600' } }
            }
          },
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: 'rgba(18, 18, 22, 0.95)',
              callbacks: {
                label: (ctx) => ` ${ctx.raw} listener reviews (${Math.round((ctx.raw / Math.max(1, values.reduce((a, b) => a + b, 0))) * 100)}% - Click to filter)`
              }
            }
          }
        }
      };
    }

    currentRatingsChart = createChart(canvas, config);
  }

  function filterAndRenderReviews(reviews, pFilter = activePlatformFilter, sFilter = activeStarFilter) {
    activePlatformFilter = pFilter;
    activeStarFilter = sFilter;
    const stream = document.getElementById("reviews-cards-stream");
    if (!stream) return;

    if (!reviews || reviews.length === 0) {
      stream.innerHTML = `
        <div style="padding: 36px 20px; text-align: center; color: #86868b; background: rgba(255, 255, 255, 0.02); border-radius: 12px; border: 1px dashed rgba(255, 255, 255, 0.08);">
          <p style="font-size: 15px; font-weight: 500; color: #f5f5f7; margin-bottom: 6px;">No Public Reviews</p>
          <p style="font-size: 13px; margin: 0; line-height: 1.5;">No reviews available for this track.</p>
        </div>
      `;
      return;
    }

    let filtered = reviews.filter(r => {
      let matchPlatform = true;
      if (pFilter !== 'all') {
        const src = `${r.source_platform || ""} ${r.source || ""}`.toLowerCase();
        if (pFilter === 'youtube') matchPlatform = src.includes('youtube');
        else if (pFilter === 'google') matchPlatform = src.includes('google');
        else if (pFilter === 'critics') matchPlatform = src.includes('wikipedia') || src.includes('critiquebrainz');
        else if (pFilter === 'reddit') matchPlatform = src.includes('reddit');
        else if (pFilter === 'twitter') matchPlatform = src.includes('twitter') || src.includes(' x') || src.startsWith('x ');
        else if (pFilter === 'tiktok') matchPlatform = src.includes('tiktok');
        else if (pFilter === 'spotify') matchPlatform = src.includes('spotify');
        else if (pFilter === 'listener') matchPlatform = src.includes('listener') || src.includes('submission');
      }

      let matchStar = true;
      if (sFilter !== 'all') {
        const targetRating = parseInt(sFilter);
        matchStar = (parseInt(r.rating) === targetRating);
      }

      return matchPlatform && matchStar;
    });

    if (filtered.length === 0) {
      const starLabel = sFilter === 'all' ? '' : `${sFilter}-Star `;
      const platLabel = pFilter === 'all' ? 'All Platforms' : pFilter.toUpperCase();
      stream.innerHTML = `
        <div style="padding: 30px 20px; text-align: center; color: #86868b; background: rgba(255, 255, 255, 0.02); border-radius: 12px; border: 1px dashed rgba(255, 255, 255, 0.08);">
          <p style="font-size: 14px; color: #f5f5f7; margin-bottom: 6px;">No ${starLabel}reviews found on ${platLabel}</p>
          <button type="button" class="btn-secondary" id="reset-review-filters-btn" style="margin-top: 8px; font-size: 12px; padding: 6px 14px; border-radius: 16px; cursor: pointer; background: rgba(255, 255, 255, 0.08); border: 1px solid rgba(255, 255, 255, 0.15); color: #fff;">
            Reset All Filters
          </button>
        </div>
      `;
      const resetBtn = document.getElementById("reset-review-filters-btn");
      if (resetBtn) {
        resetBtn.addEventListener("click", () => {
          document.querySelectorAll(".platform-filter-chip").forEach(c => c.classList.remove("active"));
          document.querySelector(".platform-filter-chip[data-platform='all']")?.classList.add("active");
          document.querySelectorAll(".star-filter-chip").forEach(c => c.classList.remove("active"));
          document.querySelector(".star-filter-chip[data-stars='all']")?.classList.add("active");
          activePlatformFilter = 'all';
          activeStarFilter = 'all';
          filterAndRenderReviews(reviews, 'all', 'all');
        });
      }
      return;
    }

    stream.innerHTML = filtered.map(r => {
      const stars = "★".repeat(r.rating) + "☆".repeat(Math.max(0, 5 - r.rating));
      const sent = r.sentiment_label || "positive";
      const srcName = r.source || "Social Media";
      const platClass = getPlatformClass(srcName);
      const platIcon = getPlatformIcon(srcName);

      return `
        <div class="review-item-card">
          <div class="review-item-header">
            <div class="review-author-stars">
              <span class="review-author-name">${r.username}</span>
              <span class="review-stars-display">${stars}</span>
            </div>
            <div class="review-badges-group">
              <span class="review-source-tag ${platClass}">${platIcon} ${srcName}</span>
              <span class="review-sent-badge ${sent}">${sent}</span>
            </div>
          </div>
          <p class="review-text-content">${r.review_text}</p>
          <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 8px;">
            <span class="review-date-foot">${r.created_at || 'Recently posted'}</span>
            ${r.url ? `<a href="${r.url}" target="_blank" rel="noopener noreferrer" class="review-direct-link" style="font-size: 11px; color: #38bdf8; text-decoration: none; display: inline-flex; align-items: center; gap: 3px;">Verify Review <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line></svg></a>` : ''}
          </div>
        </div>
      `;
    }).join("");
  }

  function renderReviewsSection(summary, reviews) {
    const audioTypeL = (currentAnalysisData?.recognized_track?.audio_type || "").toLowerCase();
    const isNonCommercial = audioTypeL.includes("speech") || audioTypeL.includes("ambient") || audioTypeL.includes("spoken");
    const graphSection = document.getElementById("ratings-graph-section");
    const tagsGrid = document.getElementById("emotional-tags-grid");
    const feedBadge = document.getElementById("feed-count-badge");

    summary = summary || {};
    cachedReviewsList = reviews || [];
    const count = cachedReviewsList.length || summary.total_reviews || 0;

    if (feedBadge) {
      const uniqSources = Array.from(new Set(cachedReviewsList.map(r => r.source_platform || r.source).filter(Boolean)));
      feedBadge.textContent = count > 0
        ? `${count} Reviews • ${uniqSources.slice(0, 3).join(", ")}${uniqSources.length > 3 ? " +more" : ""}`
        : "YouTube, Google Reviews & Website Users";
    }

    const avgEl = document.getElementById("reviews-avg-rating");
    const countEl = document.getElementById("reviews-count-label");
    const starsEl = document.getElementById("reviews-stars-visual");
    const posValEl = document.getElementById("sent-pos-val");
    const posFill = document.getElementById("sent-pos-fill");
    const neuValEl = document.getElementById("sent-neu-val");
    const neuFill = document.getElementById("sent-neu-fill");
    const negValEl = document.getElementById("sent-neg-val");
    const negFill = document.getElementById("sent-neg-fill");
    const sumEl = document.getElementById("reviews-ai-summary");
    const stream = document.getElementById("reviews-cards-stream");

    if (isNonCommercial || count === 0) {
      if (avgEl) avgEl.textContent = "N/A";
      if (countEl) {
        countEl.textContent = isNonCommercial
          ? "Unrated • Non-commercial / speech recording"
          : "0 live reviews found online yet";
      }
      if (starsEl) starsEl.textContent = "☆☆☆☆☆";
      if (posValEl) posValEl.textContent = "0.0%";
      if (posFill) posFill.style.width = "0%";
      if (neuValEl) neuValEl.textContent = "0.0%";
      if (neuFill) neuFill.style.width = "0%";
      if (negValEl) negValEl.textContent = "0.0%";
      if (negFill) negFill.style.width = "0%";
      if (sumEl) {
        sumEl.textContent = summary.summary || (
          isNonCommercial
            ? "This is a non-commercial / custom recording with no public commercial reviews."
            : "No live public reviews were found online for this track yet. Share the first real listener review on the left!"
        );
      }
      if (graphSection) graphSection.style.display = "none";
      if (stream) {
        stream.innerHTML = `
          <div style="padding: 36px 20px; text-align: center; color: #86868b; background: rgba(255, 255, 255, 0.02); border-radius: 12px; border: 1px dashed rgba(255, 255, 255, 0.08);">
            <p style="font-size: 15px; font-weight: 500; color: #f5f5f7; margin-bottom: 6px;">${isNonCommercial ? "No Public Reviews or Ratings" : "No Live Online Reviews Found Yet"}</p>
            <p style="font-size: 13px; margin: 0; line-height: 1.5;">${isNonCommercial ? "This file is classified as non-commercial audio and carries no public reviews." : "No real public comments matched online for this audio file. Submit your own review on the left to add it to the database."}</p>
          </div>
        `;
      }
      return;
    }

    if (graphSection) graphSection.style.display = "flex";

    const avgRating = summary.average_rating || 0.0;
    const posPct = summary.positive_pct !== undefined ? summary.positive_pct : 0.0;
    const neuPct = summary.neutral_pct !== undefined ? summary.neutral_pct : 0.0;
    const negPct = summary.negative_pct !== undefined ? summary.negative_pct : 0.0;

    // Ratings hero
    if (avgEl) avgEl.textContent = avgRating.toFixed(1);
    if (countEl) countEl.textContent = `Based on ${count} multi-platform social reviews`;

    // Stars visual string
    if (starsEl) {
      const fullStars = Math.round(avgRating);
      starsEl.textContent = "★".repeat(fullStars) + "☆".repeat(Math.max(0, 5 - fullStars));
    }

    // Sentiment meters
    if (posValEl) posValEl.textContent = `${posPct.toFixed(1)}%`;
    if (posFill) posFill.style.width = `${posPct}%`;
    if (neuValEl) neuValEl.textContent = `${neuPct.toFixed(1)}%`;
    if (neuFill) neuFill.style.width = `${neuPct}%`;
    if (negValEl) negValEl.textContent = `${negPct.toFixed(1)}%`;
    if (negFill) negFill.style.width = `${negPct}%`;

    // AI Summary
    if (sumEl && summary.summary) {
      sumEl.textContent = summary.summary;
    }

    // Render Ratings & Sentiment Graph
    renderRatingsChart(summary, activeRatingsChartType);

    // Emotional Tags Cloud
    if (tagsGrid) {
      const emoObj = summary.emotional_breakdown || {
        "Dramatic Tension": 95,
        "High Energy": 90,
        "Timeless Classic": 88,
        "Suspenseful Build": 85,
        "Epic Finale": 82
      };
      tagsGrid.innerHTML = Object.entries(emoObj).map(([tag, pct]) => `
        <span class="emotion-tag-pill">${tag} <strong>${pct}%</strong></span>
      `).join("");
    }

    // Update star badge counts
    const starCounts = summary.star_counts || {};
    [5, 4, 3, 2, 1].forEach(star => {
      const badge = document.getElementById(`star-count-badge-${star}`);
      if (badge) {
        const starNum = starCounts[star] || 0;
        badge.textContent = starNum > 0 ? starNum : '0';
      }
    });

    // Filter and Render Reviews stream with active platform and star filters
    filterAndRenderReviews(cachedReviewsList, activePlatformFilter, activeStarFilter);

    // Render Mentioned Instruments and Elements Tags
    const topicsGrid = document.getElementById("mentioned-topics-tags");
    if (topicsGrid) {
      const rawInsts = summary.mentioned_instruments || summary.most_mentioned_instruments || [];
      const rawElems = summary.mentioned_elements || summary.most_mentioned_elements || [];
      const insts = rawInsts.map(i => (typeof i === "string" ? i : i.instrument)).filter(Boolean);
      const elems = rawElems.map(e => (typeof e === "string" ? e : e.element)).filter(Boolean);
      const allTags = [
        ...insts.map(i => ({ name: i, type: 'inst' })),
        ...elems.map(e => ({ name: e, type: 'elem' }))
      ];
      if (allTags.length > 0) {
        topicsGrid.innerHTML = allTags.map(t => `
          <span style="display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 500; background: ${t.type === 'inst' ? 'rgba(255, 149, 0, 0.12)' : 'rgba(56, 189, 248, 0.12)'}; color: ${t.type === 'inst' ? '#ff9500' : '#38bdf8'}; border: 1px solid ${t.type === 'inst' ? 'rgba(255, 149, 0, 0.25)' : 'rgba(56, 189, 248, 0.25)'};">
            ${t.type === 'inst' ? '🎷' : '🎵'} ${t.name}
          </span>
        `).join("");
      } else {
        topicsGrid.innerHTML = `<span style="font-size: 11px; color: #86868b;">No specific instrument or musical element keywords extracted.</span>`;
      }
    }
  }

  // =========================================================================
  // INTERACTIVE STAR PICKER & REVIEW SUBMISSION HANDLER
  // =========================================================================
  let selectedStarRating = 5;
  const starLabels = {
    1: "1 / 5 Stars (Poor)",
    2: "2 / 5 Stars (Fair)",
    3: "3 / 5 Stars (Average)",
    4: "4 / 5 Stars (Very Good)",
    5: "5 / 5 Stars (Masterpiece)"
  };

  const starBtns = document.querySelectorAll(".star-btn");
  const starSelectedText = document.getElementById("star-selected-text");

  starBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      selectedStarRating = parseInt(btn.dataset.val);
      updateStarPickerUI(selectedStarRating);
    });
  });

  function updateStarPickerUI(val) {
    starBtns.forEach(b => {
      const bVal = parseInt(b.dataset.val);
      if (bVal <= val) {
        b.classList.add("active");
      } else {
        b.classList.remove("active");
      }
    });
    if (starSelectedText) {
      starSelectedText.textContent = starLabels[val] || `${val} / 5 Stars`;
    }
  }

  const submitReviewBtn = document.getElementById("submit-review-btn");
  if (submitReviewBtn) {
    submitReviewBtn.addEventListener("click", async () => {
      const usernameInput = document.getElementById("review-username");
      const reviewTextInput = document.getElementById("review-text-input");

      const username = usernameInput ? usernameInput.value.trim() || "Verified Listener" : "Verified Listener";
      const reviewText = reviewTextInput ? reviewTextInput.value.trim() : "";

      if (!reviewText) {
        showToast("Please write a review before submitting.", "error");
        return;
      }

      const analysisId = currentAnalysisData?.analysis_id || "";
      const songId = currentAnalysisData?.recognized_track?.id || analysisId || currentAnalysisData?.filename || "custom-audio";
      const songTitle = currentAnalysisData?.recognized_track?.title || currentAnalysisData?.filename || "Custom Audio Recording";

      try {
        submitReviewBtn.disabled = true;
        submitReviewBtn.textContent = "Analyzing Sentiment with AI...";

        const response = await fetch("/api/reviews", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            analysis_id: analysisId,
            song_id: songId,
            song_title: songTitle,
            username: username,
            rating: selectedStarRating,
            review_text: reviewText
          })
        });

        const data = await response.json();
        submitReviewBtn.disabled = false;
        submitReviewBtn.textContent = "Submit Review with Instant AI Sentiment";

        if (data.success) {
          showToast(data.message, "success");
          if (reviewTextInput) reviewTextInput.value = "";
          renderReviewsSection(data.summary, data.reviews);
        } else {
          showToast(data.error || "Failed to submit review.", "error");
        }
      } catch (err) {
        submitReviewBtn.disabled = false;
        submitReviewBtn.textContent = "Submit Review with Instant AI Sentiment";
        showToast("Network error submitting review.", "error");
      }
    });
  }

  // =========================================================================
  // APPLE MUSIC FROSTED MODAL & SPECTROGRAM ZOOM
  // =========================================================================
  const amModal = document.getElementById("am-modal-overlay");
  const amModalClose = document.getElementById("am-modal-close-btn");
  let lastFocusedBeforeModal = null;

  function openAmModal(eyebrow, title, bodyHtml) {
    if (!amModal) return;
    lastFocusedBeforeModal = document.activeElement;
    const eb = document.getElementById("am-modal-eyebrow");
    const tt = document.getElementById("am-modal-title");
    const bd = document.getElementById("am-modal-body");
    if (eb) eb.textContent = eyebrow || "Inspector";
    if (tt) tt.textContent = title || "Details";
    if (bd) bd.innerHTML = bodyHtml || "";
    amModal.classList.add("open");
    if (amModalClose) setTimeout(() => amModalClose.focus(), 60);
  }

  function closeAmModal() {
    if (!amModal || !amModal.classList.contains("open")) return;
    amModal.classList.remove("open");
    if (lastFocusedBeforeModal && typeof lastFocusedBeforeModal.focus === "function") {
      lastFocusedBeforeModal.focus();
      lastFocusedBeforeModal = null;
    }
  }

  if (amModalClose) amModalClose.addEventListener("click", closeAmModal);
  if (amModal) {
    amModal.addEventListener("click", (e) => {
      if (e.target === amModal) closeAmModal();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeAmModal();
  });

  function openSpectrogramZoom(imgId) {
    const imgEl = document.getElementById(imgId);
    const src = imgEl ? imgEl.src : "";
    if (!src) {
      showToast("No spectrogram image available yet.", "info");
      return;
    }
    openAmModal(
      "Time-Frequency Matrix",
      "Full-Duration Log-Mel Power Spectrogram",
      `<div style="background:#000; border-radius:14px; overflow:hidden; border:1px solid rgba(255,255,255,0.12);">
         <img src="${src}" alt="Zoomed Mel Spectrogram" style="width:100%; height:auto; display:block;">
       </div>
       <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px; gap:10px; flex-wrap:wrap;">
         <span style="font-size:12px; color:#8e8e93;">128 Mel Frequency Bins &bull; Full Song Log-Decibel Power Scale</span>
         <a href="${src}" download="mel_spectrogram.png" class="action-pill-btn primary" style="text-decoration:none;">Download PNG</a>
       </div>`
    );
  }

  const expandSpecBtn = document.getElementById("expand-spectrogram-btn");
  if (expandSpecBtn) expandSpecBtn.addEventListener("click", () => openSpectrogramZoom("res-spectrogram-img"));
  const labExpandSpecBtn = document.getElementById("lab-expand-spectrogram-btn");
  if (labExpandSpecBtn) labExpandSpecBtn.addEventListener("click", () => openSpectrogramZoom("lab-spectrogram-img"));

  function openGenreInspectorModal(g) {
    const scoreHtml = g.confidence !== undefined
      ? `<span class="taxonomy-score-pill">${Number(g.confidence).toFixed(1)}% Song Match</span>`
      : `<span class="taxonomy-rank-pill">${g.macro || "Style"}</span>`;
    const cuesHtml = (g.cues || []).map(c => `<span class="sec-genre-pill">${c}</span>`).join("");
    const instHtml = (g.instruments || []).map(i => `<span class="inst-tag">${i}</span>`).join("");
    const bpmText = g.bpm_range || (g.bpm_min && g.bpm_max ? `${g.bpm_min}–${g.bpm_max} BPM` : "Multi-tempo");

    openAmModal(
      `${g.macro || "Global Genre"} • ${g.region || "Global"}`,
      g.name,
      `<div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin-bottom:14px;">
         ${scoreHtml}
         <span class="taxonomy-rank-pill">${bpmText}</span>
         ${cuesHtml}
       </div>
       <p style="font-size:14px; color:#e5e5ea; line-height:1.65; margin-bottom:16px;">${g.desc || ""}</p>
       <div style="background:rgba(255,255,255,0.04); border-radius:12px; padding:14px; border:1px solid rgba(255,255,255,0.08); margin-bottom:14px;">
         <div style="font-size:11px; color:#8e8e93; text-transform:uppercase; letter-spacing:0.06em; font-weight:700; margin-bottom:8px;">Signature Instrumentation</div>
         <div class="instruments-tags">${instHtml || '<span class="inst-tag">Multi-instrumental</span>'}</div>
       </div>
       <button type="button" class="btn-primary" id="modal-stream-genre-yt-btn" style="width:100%; justify-content:center;">&#9654; Stream &ldquo;${String(g.name || "").replace(/"/g, "&quot;")}&rdquo; on YouTube (100M+ Catalog)</button>`
    );

    const streamGenreBtn = document.getElementById("modal-stream-genre-yt-btn");
    if (streamGenreBtn) {
      streamGenreBtn.addEventListener("click", async () => {
        streamGenreBtn.disabled = true;
        streamGenreBtn.textContent = "Searching YouTube...";
        try {
          const q = `${g.name || ""} ${g.region && g.region !== "Global" ? g.region : ""} official song`.trim();
          const res = await fetch(`/api/songs/search?q=${encodeURIComponent(q)}&limit=12`);
          const data = await res.json();
          const tracks = data.results || [];
          if (tracks.length > 0) {
            currentEmotionResults = tracks;
            playFullSong(tracks[0]);
            showToast(`Streaming ${g.name} via YouTube: "${tracks[0].title}"`, "success");
          } else {
            showToast("No playable YouTube tracks found for this genre right now.", "info");
          }
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          streamGenreBtn.disabled = false;
          streamGenreBtn.innerHTML = `&#9654; Stream &ldquo;${String(g.name || "").replace(/"/g, "&quot;")}&rdquo; on YouTube (100M+ Catalog)`;
        }
      });
    }
  }

  // =========================================================================
  // 14,000+ GENRE CLASSIFICATION FOR CURRENT SONG
  // =========================================================================
  function renderTaxonomy14K(taxData) {
    const sectionEl = document.getElementById("taxonomy-14k-section");
    const countBadge = document.getElementById("taxonomy-14k-count-badge");
    const macroEl = document.getElementById("taxonomy-macro-shares");
    const gridEl = document.getElementById("taxonomy-top-grid");
    const filterInput = document.getElementById("song-taxonomy-filter");
    const listTitle = document.getElementById("song-taxonomy-list-title");
    if (!sectionEl || !gridEl) return;

    const topList = taxData?.top_classified_genres || [];
    const totalEval = taxData?.total_genres_evaluated || 15310;
    const matchedTotal = taxData?.matching_genres_count || topList.length;
    if (countBadge) {
      countBadge.textContent = `${Number(matchedTotal).toLocaleString()} Matched / ${Number(totalEval).toLocaleString()} Evaluated`;
    }
    if (listTitle) {
      listTitle.textContent = `Showing Top ${topList.length} Closest Matches (${Number(matchedTotal).toLocaleString()} Strong Matches Across ${Number(totalEval).toLocaleString()} Genres)`;
    }

    if (topList.length === 0) {
      sectionEl.style.display = "none";
      return;
    }
    sectionEl.style.display = "flex";

    let activeSongMacro = "all";
    const applySongTaxonomyFilter = () => {
      const q = (filterInput ? filterInput.value : "").trim().toLowerCase();
      const filtered = topList.filter(g => {
        const mOk = activeSongMacro === "all" || g.macro === activeSongMacro;
        const qOk = !q || g.name.toLowerCase().includes(q) || g.macro.toLowerCase().includes(q) || g.region.toLowerCase().includes(q);
        return mOk && qOk;
      });
      drawGrid(filtered);
    };

    if (macroEl) {
      const shares = taxData.macro_family_shares || [];
      const allBtn = `<button type="button" class="macro-chip active" data-macro="all">All Matching (${topList.length})</button>`;
      const mBtns = shares.map(m =>
        `<button type="button" class="macro-chip" data-macro="${m.macro}">${m.macro} &bull; ${Number(m.share_pct).toFixed(1)}%</button>`
      ).join("");
      macroEl.innerHTML = allBtn + mBtns;
      macroEl.querySelectorAll(".macro-chip").forEach(btn => {
        btn.addEventListener("click", () => {
          macroEl.querySelectorAll(".macro-chip").forEach(b => b.classList.remove("active"));
          btn.classList.add("active");
          activeSongMacro = btn.dataset.macro || "all";
          applySongTaxonomyFilter();
        });
      });
    }

    // Horizontal Ranked Bar Chart of Top 12 Highest-Classified Genres
    const chartTop = topList.slice(0, 12);
    _mountChart("taxonomy-14k-chart", {
      type: "bar",
      data: {
        labels: chartTop.map(g => g.name),
        datasets: [{
          label: "Acoustic Match Fit (%)",
          data: chartTop.map(g => g.confidence),
          backgroundColor: chartTop.map((_, i) => i < 3 ? "rgba(250, 45, 72, 0.9)" : (i < 7 ? "rgba(255, 55, 95, 0.72)" : "rgba(191, 90, 242, 0.65)")),
          borderRadius: 6
        }]
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { beginAtZero: true, max: 100, grid: { color: "rgba(255,255,255,0.06)" }, ticks: { color: "#8e8e93", callback: v => `${v}%` } },
          y: { grid: { display: false }, ticks: { color: "#f5f5f7", font: { size: 11, weight: "600" } } }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              afterLabel: (ctx) => {
                const item = chartTop[ctx.dataIndex];
                if (!item) return "";
                const shareStr = item.mean_share_pct ? ` • ${Number(item.mean_share_pct).toFixed(1)}% Overall Mean` : "";
                return `${item.macro} (${item.region}) • ${item.bpm_range}${shareStr}`;
              }
            }
          }
        }
      }
    });

    const drawGrid = (items) => {
      if (!items || items.length === 0) {
        gridEl.innerHTML = `<div style="color:#8e8e93; font-size:12.5px; padding:12px;">No matching subgenres for this filter.</div>`;
        return;
      }
      gridEl.innerHTML = items.map(g => `
        <div class="taxonomy-match-tile ${g.rank <= 3 ? 'rank-top' : ''}" data-gid="${g.id}">
          <div class="taxonomy-rank-row">
            <span class="taxonomy-rank-pill">#${g.rank} &bull; ${g.macro}</span>
            <span class="taxonomy-score-pill">${Number(g.confidence).toFixed(1)}% Fit${g.mean_share_pct ? ` &bull; ${Number(g.mean_share_pct).toFixed(1)}%` : ''}</span>
          </div>
          <div style="font-size:14px; font-weight:700; color:#fff; line-height:1.25;">${g.name}</div>
          <div style="font-size:11px; color:#8e8e93;">${g.region} &bull; ${g.bpm_range}</div>
          <div class="taxonomy-cue-row">
            ${(g.cues || []).map(c => `<span class="taxonomy-cue-chip">${c}</span>`).join("")}
          </div>
        </div>
      `).join("");
      gridEl.querySelectorAll(".taxonomy-match-tile").forEach(tile => {
        tile.addEventListener("click", () => {
          const item = topList.find(x => x.id === tile.dataset.gid);
          if (item) openGenreInspectorModal(item);
        });
      });
    };

    drawGrid(topList);
    if (filterInput) {
      filterInput.value = "";
      filterInput.oninput = applySongTaxonomyFilter;
    }
  }

  // =========================================================================
  // DISCOVER PAGE (21 CORE + 15,000+ SEARCHABLE GENRE DIRECTORY)
  // =========================================================================
  const discoverState = {
    page: 1,
    perPage: 48,
    totalPages: 1,
    macro: "all",
    region: "",
    query: "",
    macrosLoaded: false,
    timer: null
  };

  async function fetchCatalogDirectory(page = 1) {
    discoverState.page = page;
    const grid = document.getElementById("discover-taxonomy-grid");
    const matchCountEl = document.getElementById("discover-match-count");
    const pageInfoEl = document.getElementById("discover-page-info");
    const prevBtn = document.getElementById("discover-prev-btn");
    const nextBtn = document.getElementById("discover-next-btn");
    const totalBadge = document.getElementById("discover-total-badge");

    if (grid && motion) motion.renderSkeletonCards(grid, 8, 3);

    const params = new URLSearchParams({
      q: discoverState.query,
      macro: discoverState.macro === "all" ? "" : discoverState.macro,
      region: discoverState.region,
      page: String(discoverState.page),
      per_page: String(discoverState.perPage)
    });

    try {
      const res = await fetch(`/api/genres?${params.toString()}`);
      const data = await res.json();
      if (!data.success) return;

      const totalCount = data.total_taxonomy_count || 15310;
      const matchedCount = data.matched_count || 0;
      discoverState.totalPages = data.total_pages || 1;

      if (totalBadge) totalBadge.textContent = `${totalCount.toLocaleString()} Genres Indexed`;
      if (matchCountEl) {
        const startN = matchedCount === 0 ? 0 : (discoverState.page - 1) * discoverState.perPage + 1;
        const endN = Math.min(matchedCount, discoverState.page * discoverState.perPage);
        matchCountEl.textContent = `Showing ${startN.toLocaleString()}–${endN.toLocaleString()} of ${matchedCount.toLocaleString()} genres`;
      }
      if (pageInfoEl) pageInfoEl.textContent = `Page ${discoverState.page} of ${discoverState.totalPages.toLocaleString()}`;
      if (prevBtn) prevBtn.disabled = discoverState.page <= 1;
      if (nextBtn) nextBtn.disabled = discoverState.page >= discoverState.totalPages;

      if (!discoverState.macrosLoaded && data.macro_counts) {
        discoverState.macrosLoaded = true;
        const chipsBox = document.getElementById("discover-macro-chips");
        if (chipsBox) {
          const allChip = `<button type="button" class="macro-chip active" data-macro="all">All Genres (${totalCount.toLocaleString()})</button>`;
          const mChips = data.macro_counts.map(mc =>
            `<button type="button" class="macro-chip" data-macro="${mc.macro}">${mc.macro} (${mc.count.toLocaleString()})</button>`
          ).join("");
          chipsBox.innerHTML = allChip + mChips;
          chipsBox.querySelectorAll(".macro-chip").forEach(btn => {
            btn.addEventListener("click", () => {
              chipsBox.querySelectorAll(".macro-chip").forEach(b => b.classList.remove("active"));
              btn.classList.add("active");
              discoverState.macro = btn.dataset.macro || "all";
              fetchCatalogDirectory(1);
            });
          });
        }
      }

      const items = data.catalog_genres || [];
      if (grid) {
        if (items.length === 0) {
          grid.innerHTML = `<div style="color:#8e8e93; padding:18px;">No genres matched your filter. Try another search term.</div>`;
        } else {
          grid.innerHTML = items.map(g => `
            <div class="taxonomy-match-tile" data-gid="${g.id}">
              <div class="taxonomy-rank-row">
                <span class="taxonomy-rank-pill" style="border-left: 3px solid ${g.color || '#fa2d48'};">${g.macro}</span>
                <span style="font-size:10.5px; color:#8e8e93;">${g.bpm_min}–${g.bpm_max} BPM</span>
              </div>
              <div style="font-size:13.5px; font-weight:700; color:#fff; line-height:1.25;">${g.name}</div>
              <div style="font-size:11px; color:#8e8e93;">${g.region} &bull; ${(g.instruments || []).slice(0, 3).join(", ")}</div>
            </div>
          `).join("");
          grid.querySelectorAll(".taxonomy-match-tile").forEach(el => {
            el.addEventListener("click", () => {
              const gObj = items.find(x => x.id === el.dataset.gid);
              if (gObj) openGenreInspectorModal(gObj);
            });
          });
        }
      }
    } catch (err) {
      console.warn("Catalog browse error:", err);
    }
  }

  // Bind Discover Directory Controls
  const discSearchInput = document.getElementById("discover-search-input");
  const discRegionSel = document.getElementById("discover-region-select");
  const discPrevBtn = document.getElementById("discover-prev-btn");
  const discNextBtn = document.getElementById("discover-next-btn");
  if (discSearchInput) {
    discSearchInput.addEventListener("input", () => {
      clearTimeout(discoverState.timer);
      discoverState.timer = setTimeout(() => {
        discoverState.query = discSearchInput.value.trim();
        fetchCatalogDirectory(1);
      }, 220);
    });
  }
  if (discRegionSel) {
    discRegionSel.addEventListener("change", () => {
      discoverState.region = discRegionSel.value || "";
      fetchCatalogDirectory(1);
    });
  }
  if (discPrevBtn) {
    discPrevBtn.addEventListener("click", () => {
      if (discoverState.page > 1) fetchCatalogDirectory(discoverState.page - 1);
    });
  }
  if (discNextBtn) {
    discNextBtn.addEventListener("click", () => {
      if (discoverState.page < discoverState.totalPages) fetchCatalogDirectory(discoverState.page + 1);
    });
  }

  async function loadGenres() {
    const container = document.getElementById("discover-genres-grid");
    const extContainer = document.getElementById("discover-extended-genres-grid");
    const homePreview = document.getElementById("home-genres-grid");

    if (state.cachedGenres.length > 0) {
      renderGenres(state.cachedGenres, container, homePreview);
      if (state.cachedExtendedGenres && extContainer) renderExtendedGenres(state.cachedExtendedGenres, extContainer);
      fetchCatalogDirectory(discoverState.page);
      return;
    }

    try {
      const res = await fetch("/api/genres");
      const data = await res.json();
      if (data.success && data.genres) {
        state.cachedGenres = data.genres;
        state.cachedExtendedGenres = data.extended_genres || [];
        renderGenres(data.genres, container, homePreview);
        if (extContainer) renderExtendedGenres(state.cachedExtendedGenres, extContainer);
        fetchCatalogDirectory(1);
      }
    } catch (e) {
      console.warn("Failed loading genres:", e);
    }
  }

  function renderExtendedGenres(extGenres, container) {
    if (!container || !extGenres) return;
    container.innerHTML = extGenres.map(g => `
      <div class="discover-card">
        <div class="discover-card-banner" style="background: linear-gradient(135deg, ${g.color || '#8b5cf6'} 0%, #161822 100%);">
          <h3>${g.name}</h3>
          <span style="font-size:10px; opacity:0.85;">${g.category || 'Extended Style'}</span>
        </div>
        <div class="discover-card-body">
          <p>${g.description}</p>
          <div>
            <div style="font-size: 11px; font-weight: 600; color: #86868b; text-transform: uppercase; margin-bottom: 6px;">Signature Instruments</div>
            <div class="instruments-tags">
              ${(g.instruments || []).map(inst => `<span class="inst-tag">${inst}</span>`).join("")}
            </div>
          </div>
        </div>
      </div>
    `).join("");
  }

  function renderGenres(genres, discoverContainer, homeContainer) {
    if (discoverContainer) {
      discoverContainer.innerHTML = genres.map(g => `
        <div class="discover-card">
          <div class="discover-card-banner" style="background: ${g.gradient};">
            <h3>${g.name}</h3>
          </div>
          <div class="discover-card-body">
            <p>${g.description}</p>
            <div>
              <div style="font-size: 11px; font-weight: 600; color: #86868b; text-transform: uppercase; margin-bottom: 6px;">Signature Instruments</div>
              <div class="instruments-tags">
                ${g.instruments.map(inst => `<span class="inst-tag">${inst}</span>`).join("")}
              </div>
            </div>
          </div>
        </div>
      `).join("");
    }

    if (homeContainer && homeContainer.children.length === 0) {
      homeContainer.innerHTML = genres.map(g => `
        <div class="genre-card" style="background: ${g.gradient};" onclick="window.navigateToGenre('${g.name}')">
          <div class="genre-card-title">${g.name}</div>
          <div class="genre-card-meta">Explore Acoustic Profile &rarr;</div>
          <div class="genre-card-badge"></div>
        </div>
      `).join("");
    }
  }

  window.navigateToGenre = () => {
    navigateTo("discover");
  };

  // =========================================================================
  // YOUR LIBRARY (HISTORY, SEARCH, EXPORT & 2-TRACK COMPARISON)
  // =========================================================================
  window.openSpectrogramUrlModal = (url) => {
    if (!url) return;
    openAmModal(
      "Time-Frequency Matrix",
      "Saved Log-Mel Power Spectrogram",
      `<div style="background:#000; border-radius:14px; overflow:hidden; border:1px solid rgba(255,255,255,0.12);">
         <img src="${url}" alt="Saved Mel Spectrogram" style="width:100%; height:auto; display:block;">
       </div>
       <div style="display:flex; justify-content:flex-end; margin-top:12px;">
         <a href="${url}" download="mel_spectrogram.png" class="action-pill-btn primary" style="text-decoration:none;">Download PNG</a>
       </div>`
    );
  };

  function renderHistoryTableRows(items) {
    const tbody = document.getElementById("library-table-body");
    const emptyState = document.getElementById("library-empty-state");
    if (!tbody) return;
    if (items && items.length > 0) {
      if (emptyState) emptyState.style.display = "none";
      tbody.innerHTML = items.map(item => `
        <tr data-id="${item.id}">
          <td>
            <div class="library-track-cell">
              <button class="btn-icon" onclick="window.playHistoryTrack('${item.file_url}', '${encodeURIComponent(item.filename)}', '${item.predicted_genre}', ${item.confidence})" title="Play Track">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>
              </button>
              <div>
                <div style="font-weight: 600; color: #fff;">${item.filename}</div>
                <div style="font-size: 11px; color: #8e8e93;">${item.sample_rate.toLocaleString()} Hz &bull; ${item.bpm || 120} BPM</div>
              </div>
            </div>
          </td>
          <td><span class="library-genre-tag">${item.predicted_genre}</span></td>
          <td style="font-weight: 600; color: #30d158;">${item.confidence}%</td>
          <td>${item.duration}s</td>
          <td>${item.created_at}</td>
          <td>
            <div style="display: flex; gap: 6px;">
              <button class="btn-icon" onclick="window.viewHistoryAnalysis(${item.id})" title="View Full Analysis & Charts">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"></line><line x1="12" y1="20" x2="12" y2="4"></line><line x1="6" y1="20" x2="6" y2="14"></line></svg>
              </button>
              <button class="btn-icon" onclick="window.open('/api/export/${item.id}?format=json', '_blank')" title="Export JSON Report">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>
              </button>
              <button class="btn-icon" onclick="window.openSpectrogramUrlModal('${item.spectrogram_url}')" title="View Spectrogram">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>
              </button>
              <button class="btn-icon" onclick="window.deleteHistoryTrack(${item.id})" title="Delete Record">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
              </button>
            </div>
          </td>
        </tr>
      `).join("");
    } else {
      tbody.innerHTML = "";
      if (emptyState) emptyState.style.display = "flex";
    }
  }

  function renderHomeRecentCards(items) {
    const hdr = document.getElementById("home-recent-header");
    const grid = document.getElementById("home-recent-grid");
    if (!grid || !hdr) return;
    if (!items || items.length === 0) {
      hdr.style.display = "none";
      grid.style.display = "none";
      return;
    }
    hdr.style.display = "flex";
    grid.style.display = "grid";
    grid.innerHTML = items.slice(0, 4).map(it => `
      <div class="home-recent-card" onclick="window.viewHistoryAnalysis(${it.id})">
        <div style="font-size: 11px; color: #fa2d48; font-weight: 700; text-transform: uppercase;">${it.predicted_genre} &bull; ${it.confidence}%</div>
        <div style="font-size: 14px; font-weight: 700; color: #fff; margin: 4px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">${it.filename}</div>
        <div style="font-size: 11.5px; color: #8e8e93;">${it.duration}s &bull; ${it.bpm || 120} BPM &bull; Click to Open</div>
      </div>
    `).join("");
  }

  async function loadHistory() {
    try {
      const res = await fetch("/api/history");
      const data = await res.json();
      const items = (data.success && data.history) ? data.history : [];
      state.historyCache = items;
      renderHistoryTableRows(items);
      renderHomeRecentCards(items);

      const selA = document.getElementById("compare-select-a");
      const selB = document.getElementById("compare-select-b");
      if (selA && selB) {
        const optsHtml = items.map(it => `<option value="${it.id}">${it.filename} (${it.predicted_genre})</option>`).join("");
        selA.innerHTML = `<option value="">Select Track A...</option>${optsHtml}`;
        selB.innerHTML = `<option value="">Select Track B...</option>${optsHtml}`;
        if (items.length >= 2) {
          selA.value = items[0].id;
          selB.value = items[1].id;
        }
      }
    } catch (e) {
      console.warn("Failed loading history:", e);
    }
  }

  const libSearchEl = document.getElementById("library-search-input");
  if (libSearchEl) {
    libSearchEl.addEventListener("input", () => {
      const q = libSearchEl.value.trim().toLowerCase();
      const filtered = state.historyCache.filter(it =>
        (it.filename || "").toLowerCase().includes(q) || (it.predicted_genre || "").toLowerCase().includes(q)
      );
      renderHistoryTableRows(filtered);
    });
  }

  const runCompareBtn = document.getElementById("run-compare-btn");
  if (runCompareBtn) {
    runCompareBtn.addEventListener("click", async () => {
      const id1 = document.getElementById("compare-select-a")?.value;
      const id2 = document.getElementById("compare-select-b")?.value;
      const panel = document.getElementById("compare-results-panel");
      if (!id1 || !id2) {
        showToast("Select two tracks to compare.", "info");
        return;
      }
      showToast("Computing side-by-side acoustic comparison...", "info");
      try {
        const res = await fetch(`/api/compare?id1=${encodeURIComponent(id1)}&id2=${encodeURIComponent(id2)}`);
        const data = await res.json();
        if (!data.success) {
          showToast(data.error || "Comparison failed.", "error");
          return;
        }
        const a = data.track_a, b = data.track_b;
        const cardHtml = (t, badge) => `
          <div class="compare-card">
            <div style="font-size:11px; color:#fa2d48; font-weight:700; text-transform:uppercase;">${badge}</div>
            <h4 style="color:#fff; margin:4px 0 2px;">${t.title}</h4>
            <div style="font-size:12px; color:#8e8e93; margin-bottom:10px;">${t.artist || 'Unknown Artist'}</div>
            <div style="font-size:12.5px; line-height:1.8; color:#e5e5ea;">
              <div><strong>Genre:</strong> ${t.genre} (${t.confidence}%)</div>
              <div><strong>Key &amp; Tempo:</strong> ${t.key_signature} &bull; ${t.bpm} BPM (${t.duration}s)</div>
              <div><strong>Mood Estimate:</strong> ${t.mood}</div>
              <div><strong>Energy / Dance / Valence:</strong> ${t.attributes?.energy_pct ?? '--'}% / ${t.attributes?.danceability_pct ?? '--'}% / ${t.attributes?.valence_pct ?? '--'}%</div>
              <div><strong>Instruments:</strong> ${(t.top_instruments || []).join(', ') || 'N/A'}</div>
              <div><strong>Primary Chords:</strong> ${(t.top_chords || []).join(' • ') || 'N/A'}</div>
            </div>
          </div>
        `;
        panel.style.display = "block";
        panel.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
            <h3 style="margin:0;">Side-by-Side Song Intelligence Comparison</h3>
            <span style="font-size:12px; color:#ff8598; font-weight:600;">Δ Tempo: ${Math.abs((a.bpm || 0) - (b.bpm || 0)).toFixed(1)} BPM &bull; ${a.genre === b.genre ? 'Same Primary Genre' : `${a.genre} vs ${b.genre}`}</span>
          </div>
          <div class="compare-tracks-grid">${cardHtml(a, 'Track A')}${cardHtml(b, 'Track B')}</div>
        `;
      } catch (e) {
        showToast("Network error running track comparison.", "error");
      }
    });
  }

  document.getElementById("refresh-library-btn").addEventListener("click", loadHistory);

  window.playHistoryTrack = (url, name, genre, conf) => {
    playTrack({
      title: decodeURIComponent(name),
      subtitle: `Predicted: ${genre} (${conf}%)`,
      url: url,
      genre: genre
    });
  };

  window.viewHistoryAnalysis = async (id) => {
    showToast("Loading 100% full song analysis & charts...", "info");
    try {
      const res = await fetch(`/api/history/${id}/reanalyze`, { method: "POST" });
      const data = await res.json();
      if (data.success) {
        navigateTo("analyzer");
        displayResults(data);
        const rt = data.recognized_track || {};
        const heroArt = rt.artwork_url || rt.thumbnail
          || (data.platform_matches && (data.platform_matches.find(p => p.artwork_url || p.artwork)?.artwork_url || data.platform_matches.find(p => p.artwork)?.artwork))
          || "";
        const artistSub = rt.artist && rt.artist !== "Featured Artist" ? `${rt.artist} • ` : "";
        playTrack({
          title: rt.title || data.filename,
          subtitle: `${artistSub}${data.predicted_genre} (${Number(data.confidence).toFixed(1)}%)`,
          url: data.file_url,
          genre: data.predicted_genre,
          artwork: heroArt
        });
        showToast(`Full 100% Analysis: ${data.predicted_genre} (${data.confidence}%)`, "success");
      } else {
        showToast(data.error || "Could not load track analysis.", "error");
      }
    } catch (e) {
      showToast("Network error loading track analysis.", "error");
    }
  };

  window.deleteHistoryTrack = async (id) => {
    try {
      const res = await fetch(`/api/history/${id}`, { method: "DELETE" });
      const data = await res.json();
      if (data.success) {
        showToast("History entry deleted.", "info");
        loadHistory();
      } else {
        showToast(data.error || "Failed to delete.", "error");
      }
    } catch (e) {
      showToast("Network error deleting entry.", "error");
    }
  };

  // =========================================================================
  // MACHINE LEARNING DASHBOARD METRICS (INTERACTIVE CHARTS + TABLES)
  // =========================================================================
  async function loadDashboardMetrics() {
    try {
      const res = await fetch("/api/model-metrics");
      const data = await res.json();

      if (data.success && data.metrics) {
        const m = data.metrics;
        state.modelMetrics = m;

        // Metric Stat Cards
        document.getElementById("dash-test-acc").textContent = `${(m.test_accuracy * 100).toFixed(1)}%`;
        document.getElementById("dash-track-acc").textContent = `${(m.track_test_accuracy * 100).toFixed(1)}%`;
        document.getElementById("dash-val-acc").textContent = `${(m.best_validation_accuracy * 100).toFixed(1)}%`;
        document.getElementById("dash-params").textContent = m.model_parameters ? m.model_parameters.toLocaleString() : "549,986";

        if (m.total_test_slices) {
          document.getElementById("dash-test-slices").textContent = `${m.total_test_slices.toLocaleString()} test slices`;
        }

        // Interactive Training & Validation Curves Chart (Real metrics from training_history.json)
        const th = m.training_history || {};
        if (th.train_acc && th.train_acc.length > 0) {
          const epochs = th.train_acc.map((_, i) => `Ep ${i + 1}`);
          _mountChart("dash-training-chart", {
            type: "line",
            data: {
              labels: epochs,
              datasets: [
                { label: "Train Acc (%)", data: th.train_acc.map(v => Number((v * 100).toFixed(1))), borderColor: "#8b5cf6", borderWidth: 2, pointRadius: 1.5, yAxisID: "y" },
                { label: "Val Acc (%)", data: (th.val_acc || []).map(v => Number((v * 100).toFixed(1))), borderColor: "#06b6d4", borderWidth: 2.2, pointRadius: 2, yAxisID: "y" },
                { label: "Train Loss", data: th.train_loss || [], borderColor: "#f59e0b", borderDash: [4, 4], borderWidth: 1.5, pointRadius: 0, yAxisID: "y1" },
                { label: "Val Loss", data: th.val_loss || [], borderColor: "#ef4444", borderDash: [4, 4], borderWidth: 1.5, pointRadius: 0, yAxisID: "y1" }
              ]
            },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              scales: {
                x: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { color: "rgba(255,255,255,0.04)" } },
                y: { position: "left", beginAtZero: true, max: 100, ticks: { color: "#06b6d4", callback: v => `${v}%` }, grid: { color: "rgba(255,255,255,0.06)" } },
                y1: { position: "right", beginAtZero: true, ticks: { color: "#f59e0b" }, grid: { drawOnChartArea: false } }
              },
              plugins: { legend: { labels: { color: "#e2e8f0", font: { size: 10.5 } } } }
            }
          });
        }

        const report = m.classification_report || {};
        const genreList = m.genres || [];
        if (genreList.length > 0) {
          _mountChart("dash-prf-chart", {
            type: "bar",
            data: {
              labels: genreList.map(g => g.charAt(0).toUpperCase() + g.slice(1)),
              datasets: [
                { label: "Precision (%)", data: genreList.map(g => Number(((report[g]?.precision || 0) * 100).toFixed(1))), backgroundColor: "#8b5cf6", borderRadius: 4 },
                { label: "Recall (%)", data: genreList.map(g => Number(((report[g]?.recall || 0) * 100).toFixed(1))), backgroundColor: "#06b6d4", borderRadius: 4 },
                { label: "F1-Score (%)", data: genreList.map(g => Number(((report[g]?.["f1-score"] || 0) * 100).toFixed(1))), backgroundColor: "#10b981", borderRadius: 4 }
              ]
            },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              scales: {
                x: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { display: false } },
                y: { beginAtZero: true, max: 100, ticks: { color: "#94a3b8", callback: v => `${v}%` }, grid: { color: "rgba(255,255,255,0.06)" } }
              },
              plugins: { legend: { labels: { color: "#e2e8f0", font: { size: 10.5 } } } }
            }
          });
        }

        if (m.model_comparison && m.model_comparison.length > 0) {
          _mountChart("dash-model-compare-chart", {
            type: "bar",
            data: {
              labels: m.model_comparison.map(c => c.name),
              datasets: [{
                label: "Accuracy (%)",
                data: m.model_comparison.map(c => c.score_pct),
                backgroundColor: ["#6366f1", "#f59e0b", "#06b6d4", "#10b981"],
                borderRadius: 6
              }]
            },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              scales: {
                x: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { display: false } },
                y: { beginAtZero: true, max: 100, ticks: { color: "#94a3b8", callback: v => `${v}%` }, grid: { color: "rgba(255,255,255,0.06)" } }
              },
              plugins: { legend: { display: false } }
            }
          });
        }

        const ds = m.dataset_splits || {};
        if (ds.train_slices) {
          _mountChart("dash-split-chart", {
            type: "doughnut",
            data: {
              labels: [
                `Train (${ds.train_tracks || 699} tracks / ${ds.train_slices} slices)`,
                `Validation (${ds.val_tracks || 149} tracks / ${ds.val_slices} slices)`,
                `Held-Out Test (${ds.test_tracks || 151} tracks / ${ds.test_slices} slices)`
              ],
              datasets: [{ data: [ds.train_slices, ds.val_slices, ds.test_slices], backgroundColor: ["#8b5cf6", "#06b6d4", "#10b981"], borderColor: "#11131a", borderWidth: 2 }]
            },
            options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom", labels: { color: "#e2e8f0", font: { size: 10.5 } } } } }
          });
        }

        // Interactive Confusion Matrix Table
        const cmDiv = document.getElementById("dash-cm-interactive");
        if (cmDiv && m.confusion_matrix && genreList.length > 0) {
          const mat = m.confusion_matrix;
          const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
          cmDiv.innerHTML = `
            <table class="cm-matrix-table">
              <thead><tr><th>True \\ Pred</th>${genreList.map(g => `<th>${cap(g)}</th>`).join("")}</tr></thead>
              <tbody>
                ${mat.map((row, rIdx) => {
                  const rowSum = row.reduce((a, b) => a + b, 0) || 1;
                  return `<tr><th style="text-align:left; padding-left:8px;">${cap(genreList[rIdx] || rIdx)}</th>${row.map((val, cIdx) => {
                    const intensity = val / rowSum;
                    const bg = rIdx === cIdx
                      ? `rgba(6, 182, 212, ${0.15 + intensity * 0.65})`
                      : (val > 0 ? `rgba(139, 92, 246, ${0.08 + intensity * 0.45})` : 'transparent');
                    return `<td style="background:${bg}; color:${val > 0 ? '#fff' : '#475569'}; font-weight:${rIdx === cIdx ? '700' : '400'};">${val}</td>`;
                  }).join("")}</tr>`;
                }).join("")}
              </tbody>
            </table>
          `;
        }

        // Cache-busted images with masked editorial reveal
        const ts = new Date().getTime();
        const cmImg = document.getElementById("dash-cm-img");
        const cvImg = document.getElementById("dash-curves-img");
        if (cmImg) {
          cmImg.src = `/static/generated/metrics/confusion_matrix.png?t=${ts}`;
          if (motion) motion.revealMaskedImage(cmImg);
        }
        if (cvImg) {
          cvImg.src = `/static/generated/metrics/training_curves.png?t=${ts}`;
          if (motion) motion.revealMaskedImage(cvImg);
        }

        // Classification Report Table
        const tbody = document.getElementById("dash-report-tbody");
        const rows = [];

        genreList.forEach(genre => {
          const stats = report[genre];
          if (stats) {
            rows.push(`
              <tr>
                <td>${genre.charAt(0).toUpperCase() + genre.slice(1)}</td>
                <td>${(stats.precision * 100).toFixed(1)}%</td>
                <td>${(stats.recall * 100).toFixed(1)}%</td>
                <td>${(stats["f1-score"] * 100).toFixed(1)}%</td>
                <td>${stats.support}</td>
              </tr>
            `);
          }
        });

        // Add Macro & Weighted Averages
        if (report["macro avg"]) {
          const ma = report["macro avg"];
          rows.push(`
            <tr class="highlight-row">
              <td>Macro Average</td>
              <td>${(ma.precision * 100).toFixed(1)}%</td>
              <td>${(ma.recall * 100).toFixed(1)}%</td>
              <td>${(ma["f1-score"] * 100).toFixed(1)}%</td>
              <td>${ma.support}</td>
            </tr>
          `);
        }

        tbody.innerHTML = rows.join("");
      }
    } catch (e) {
      console.warn("Failed loading metrics:", e);
    }
  }

  // =========================================================================
  // PERSISTENT BOTTOM MUSIC PLAYER (PURE HTML5 AUDIO — LOUDLY MP3 & LAB)
  // =========================================================================
  let loudlyConfiguredState = false;

  function setPlayerArtworkAndLabels(title, subtitle, artworkUrl) {
    playerTitle.textContent = title || "Unknown Track";
    playerSubtitle.textContent = subtitle || "Loudly Audio";
    if (!playerArtBox) return;
    const defaultSvg = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 18V5l12-2v13"></path><circle cx="6" cy="18" r="3"></circle><circle cx="18" cy="16" r="3"></circle></svg>';
    if (artworkUrl) {
      const img = document.createElement("img");
      img.src = artworkUrl;
      img.alt = title || "Track Cover";
      img.onerror = () => { playerArtBox.innerHTML = defaultSvg; };
      playerArtBox.innerHTML = "";
      playerArtBox.appendChild(img);
    } else {
      playerArtBox.innerHTML = defaultSvg;
    }
  }

  window.AcousticToast = showToast;

  function playFullSong(songItem) {
    if (!songItem) return;
    if (window.EmotunePlayer && typeof window.EmotunePlayer.playSong === "function") {
      window.EmotunePlayer.playSong(songItem, currentEmotionResults);
      return;
    }
    const streamUrl = songItem.local_audio_url || songItem.preview_url || "";
    if (!streamUrl) {
      showToast("No direct audio stream available for this entry.", "error");
      return;
    }
    playTrack({
      title: songItem.title || "Track",
      subtitle: `${songItem.artist || "Artist"} • ${songItem.source_platform || "Full Audio"}`,
      url: streamUrl,
      genre: songItem.genre || "Music",
      artwork: songItem.artwork_url || ""
    });
    showToast(`Playing: ${songItem.title || "Track"}`, "success");
  }

  function playTrack(track) {
    if (window.EmotunePlayer && typeof window.EmotunePlayer.onLocalAudioActivated === "function") {
      window.EmotunePlayer.onLocalAudioActivated();
    }
    state.currentTrack = track;
    globalAudio.src = track.url;
    setPlayerArtworkAndLabels(track.title, track.subtitle || "Full Acoustic Audio", track.artwork || "");
    if (typeof window.__onAcousticTrackStarted === "function") {
      void window.__onAcousticTrackStarted({
        title: track.title,
        artist: track.subtitle || "Studio Audio",
        local_audio_url: track.url,
        artwork_url: track.artwork || "",
        genre: track.genre || "Music",
      }, track.genre || "");
    }

    globalAudio.play().then(() => {
      state.isPlaying = true;
      updatePlayButton(true);
    }).catch(err => {
      console.log("Playback interaction required:", err);
    });
  }
  window.__acousticPlayLocalAudio = playTrack;

  function updatePlayButton(isPlaying) {
    const bar = document.querySelector(".music-player-bar");
    const backdrop = document.getElementById("vibe-ambient-backdrop");
    const vibeDot = document.getElementById("header-vibe-dot");
    if (bar) bar.classList.toggle("is-playing", Boolean(isPlaying));
    if (backdrop) backdrop.classList.toggle("playing-pulse", Boolean(isPlaying));
    if (vibeDot) vibeDot.classList.toggle("pulsing", Boolean(isPlaying));

    if (isPlaying) {
      playerPlayIcon.innerHTML = '<rect x="6" y="4" width="4" height="16"></rect><rect x="14" y="4" width="4" height="16"></rect>';
    } else {
      playerPlayIcon.innerHTML = '<polygon points="5 3 19 12 5 21 5 3"></polygon>';
    }
  }

  playerPlayToggle.addEventListener("click", () => {
    if (window.EmotunePlayer && window.EmotunePlayer.isYoutubeActive()) {
      window.EmotunePlayer.togglePlay();
      return;
    }
    if (!globalAudio.src) {
      if (window.EmotunePlayer && window.EmotunePlayer.next()) return;
      showToast("No track loaded in player.", "info");
      return;
    }
    if (globalAudio.paused) {
      globalAudio.play();
      state.isPlaying = true;
      updatePlayButton(true);
    } else {
      globalAudio.pause();
      state.isPlaying = false;
      updatePlayButton(false);
    }
  });

  const playerPrevBtn = document.getElementById("player-prev-btn");
  const playerNextBtn = document.getElementById("player-next-btn");

  function stepLibraryTrack(delta) {
    const items = state.historyCache || [];
    if (items.length <= 1 || !state.currentTrack) {
      if (globalAudio && globalAudio.src && !isNaN(globalAudio.duration)) {
        globalAudio.currentTime = Math.max(0, Math.min(globalAudio.duration, (globalAudio.currentTime || 0) + delta * 10));
        showToast(delta < 0 ? "Rewound 10s" : "Skipped +10s", "info");
      } else {
        showToast("Load or analyze tracks to skip in queue.", "info");
      }
      return;
    }
    const curUrl = state.currentTrack.url || "";
    let idx = items.findIndex(it => it.file_url === curUrl);
    if (idx === -1) idx = 0;
    const nextIdx = (idx + delta + items.length) % items.length;
    const nextItem = items[nextIdx];
    playTrack({
      title: nextItem.filename,
      subtitle: `Predicted: ${nextItem.predicted_genre} (${nextItem.confidence}%)`,
      url: nextItem.file_url,
      genre: nextItem.predicted_genre
    });
    showToast(`Now Playing: ${nextItem.filename}`, "info");
  }

  if (playerPrevBtn) playerPrevBtn.addEventListener("click", () => {
    if (window.EmotunePlayer && window.EmotunePlayer.isYoutubeActive() && window.EmotunePlayer.prev()) return;
    stepLibraryTrack(-1);
  });
  if (playerNextBtn) playerNextBtn.addEventListener("click", () => {
    if (window.EmotunePlayer && window.EmotunePlayer.isYoutubeActive() && window.EmotunePlayer.next()) return;
    stepLibraryTrack(1);
  });

  globalAudio.addEventListener("timeupdate", () => {
    if (!isNaN(globalAudio.duration) && globalAudio.duration > 0) {
      const pct = (globalAudio.currentTime / globalAudio.duration) * 100;
      scrubSlider.value = pct;
      scrubSlider.style.background = `linear-gradient(90deg, #fa2d48 ${pct}%, rgba(255,255,255,0.16) ${pct}%)`;
      currentTimeLabel.textContent = formatTime(globalAudio.currentTime);
      totalTimeLabel.textContent = formatTime(globalAudio.duration);

      // Synchronize live 1-second timeline indicator with playback
      if (currentAnalysisData && currentAnalysisData.timeline && currentAnalysisData.timeline.length > 0) {
        const curSec = globalAudio.currentTime;
        const sliceIdx = Math.min(
          currentAnalysisData.timeline.length - 1,
          Math.max(0, Math.floor(curSec))
        );
        const curSlice = currentAnalysisData.timeline[sliceIdx];
        const badge = document.getElementById("timeline-hover-text");
        if (curSlice && badge) {
          const noteLbl = curSlice.note ? ` • Note: ${curSlice.note}` : '';
          const chordLbl = curSlice.chord ? ` • Chord: ${curSlice.chord}` : '';
          const stateLbl = curSlice.is_silent ? ' • Quiet/Silent' : '';
          badge.textContent = `Playing ${formatTime(curSec)} • Sec ${sliceIdx + 1}/${currentAnalysisData.timeline.length}: ${curSlice.top_genre} (${curSlice.top_prob.toFixed(1)}%)${noteLbl}${chordLbl}${stateLbl}`;
        }
      }
    }
  });

  globalAudio.addEventListener("loadedmetadata", () => {
    totalTimeLabel.textContent = formatTime(globalAudio.duration);
  });

  globalAudio.addEventListener("ended", () => {
    state.isPlaying = false;
    updatePlayButton(false);
    scrubSlider.value = 0;
    currentTimeLabel.textContent = "0:00";
  });

  scrubSlider.addEventListener("input", (e) => {
    if (window.EmotunePlayer && window.EmotunePlayer.seekPct(parseFloat(e.target.value))) return;
    if (!isNaN(globalAudio.duration) && globalAudio.duration > 0) {
      const seekTime = (e.target.value / 100) * globalAudio.duration;
      globalAudio.currentTime = seekTime;
    }
  });

  // Volume & Mute
  volumeSlider.addEventListener("input", (e) => {
    const vol = parseFloat(e.target.value);
    globalAudio.volume = vol;
    globalAudio.muted = false;
    if (window.EmotunePlayer) window.EmotunePlayer.setVolume(vol, false);
  });

  muteBtn.addEventListener("click", () => {
    globalAudio.muted = !globalAudio.muted;
    if (window.EmotunePlayer) window.EmotunePlayer.setVolume(parseFloat(volumeSlider.value || "0.8"), globalAudio.muted);
    if (globalAudio.muted) {
      volumeIcon.innerHTML = '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><line x1="23" y1="9" x2="17" y2="15"></line><line x1="17" y1="9" x2="23" y2="15"></line>';
    } else {
      volumeIcon.innerHTML = '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"></path>';
    }
  });

  // =========================================================================
  // LOUDLY AI MUSIC STUDIO & EMOTION DJ (LOUDLY ONLY)
  // =========================================================================
  let emotionDjInitialized = false;
  const emotionSongsGrid = document.getElementById("emotion-songs-grid");
  const emotionChatMessages = document.getElementById("emotion-chat-messages");
  const emotionChatInput = document.getElementById("emotion-chat-input");
  const emotionChatSendBtn = document.getElementById("emotion-chat-send-btn");
  const globalSearchInput = document.getElementById("global-song-search-input");
  const globalSearchBtn = document.getElementById("global-song-search-btn");
  const emotionHeading = document.getElementById("emotion-results-heading");
  const emotionSub = document.getElementById("emotion-results-sub");
  const emotionCount = document.getElementById("emotion-results-count");

  function appendChatBubble(role, text, badgeText = "") {
    if (!emotionChatMessages) return;
    const div = document.createElement("div");
    div.className = `chat-bubble ${role}`;
    const safeHtml = String(text || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    div.innerHTML = `${badgeText ? `<div class="chat-emotion-badge">${badgeText}</div>` : ""}<div>${safeHtml}</div>`;
    emotionChatMessages.appendChild(div);
    emotionChatMessages.scrollTop = emotionChatMessages.scrollHeight;
  }

  function renderEmotionSongCards(items, headingText, subText) {
    if (!emotionSongsGrid) return;
    if (emotionHeading && headingText) emotionHeading.textContent = headingText;
    if (emotionSub && subText) emotionSub.textContent = subText;
    if (emotionCount) emotionCount.textContent = `${(items || []).length} Tracks`;

    if (!items || items.length === 0) {
      const qVal = globalSearchInput ? globalSearchInput.value.trim() : "";
      const actionBtn = loudlyConfiguredState
        ? `<button type="button" id="empty-loudly-generate-btn" class="action-pill-btn primary" style="margin-top:12px;">&#10024; Generate Loudly MP3${qVal ? ` for "${qVal.replace(/"/g, "&quot;")}"` : ""}</button>`
        : `<button type="button" id="empty-loudly-connect-btn" class="action-pill-btn primary" style="margin-top:12px;">Connect Loudly API Key Above</button>`;
      emotionSongsGrid.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:28px; color:#9ca3af;">
        <div>No matching tracks found for this query. Try another title, genre (e.g. jazz, classical, rock, hiphop), or language (e.g. hindi, kannada, spanish).</div>
        ${actionBtn}
      </div>`;
      const genBtn = document.getElementById("empty-loudly-generate-btn");
      if (genBtn) genBtn.addEventListener("click", () => triggerLoudlyGeneration(qVal));
      const connBtn = document.getElementById("empty-loudly-connect-btn");
      if (connBtn) connBtn.addEventListener("click", () => {
        if (loudlyKeyBox) loudlyKeyBox.style.display = "flex";
        if (loudlyKeyInput) loudlyKeyInput.focus();
      });
      return;
    }

    emotionSongsGrid.innerHTML = items.map((s, idx) => {
      const artHtml = s.artwork_url
        ? `<img src="${s.artwork_url}" alt="Cover" style="width:100%;height:100%;object-fit:cover;" onerror="this.style.display='none'">`
        : `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 18V5l12-2v13"></path><circle cx="6" cy="18" r="3"></circle><circle cx="18" cy="16" r="3"></circle></svg>`;
      return `
        <div class="song-reco-card">
          <div class="song-reco-top">
            <div class="song-reco-art">${artHtml}</div>
            <div class="song-reco-meta">
              <div class="song-reco-title" title="${(s.title || "").replace(/"/g, "&quot;")}">${s.title || "Track"}</div>
              <div class="song-reco-artist" title="${(s.artist || "").replace(/"/g, "&quot;")}">${s.artist || "Artist"}</div>
            </div>
          </div>
          <div class="song-reco-badges">
            <span class="song-reco-pill fit">${s.fit_pct ? `${s.fit_pct}% Match` : "Matched"}</span>
            <span class="song-reco-pill">${s.language || "Global"}</span>
            <span class="song-reco-pill">${s.source_platform || "Studio Library"}</span>
            <span class="song-reco-pill fit">Full Audio</span>
          </div>
          <div style="font-size: 11px; color: #9ca3af; line-height: 1.35;">${s.genre || s.reason || "Full Audio Ready"}</div>
          <div class="song-reco-actions">
            <button type="button" class="action-pill-btn primary emo-play-btn" data-idx="${idx}" style="flex:1; justify-content:center; padding:6px 10px; font-size:11px;">&#9654; Play Full Song</button>
            ${s.direct_url ? `<a href="${s.direct_url}" target="_blank" rel="noopener" class="action-pill-btn" style="flex:0.85; justify-content:center; text-decoration:none; padding:6px 8px; font-size:11px;">Open &#8599;</a>` : ""}
          </div>
        </div>
      `;
    }).join("");

    emotionSongsGrid.querySelectorAll(".emo-play-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const s = items[Number(btn.dataset.idx)];
        if (s) playFullSong(s);
      });
    });
  }

  async function sendEmotionChat(customPrompt = null) {
    const msg = (customPrompt !== null ? customPrompt : (emotionChatInput ? emotionChatInput.value : "")).trim();
    if (!msg) return;
    lastEmotionPrompt = msg;
    if (customPrompt === null && emotionChatInput) emotionChatInput.value = "";
    appendChatBubble("user", msg);
    if (emotionSongsGrid && motion) motion.renderSkeletonCards(emotionSongsGrid, 6, 3);

    try {
      const curCtx = currentAnalysisData && currentAnalysisData.recognized_track
        ? { title: currentAnalysisData.recognized_track.title, genre: currentAnalysisData.predicted_genre }
        : null;
      const res = await fetch("/api/emotion-chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg, language: "", current_song: curCtx, limit: 12 })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error || "Could not process prompt");
      lastEmotionKey = data.emotion_key || "chill_drive";
      currentEmotionResults = data.recommendations || [];
      appendChatBubble(
        "ai",
        data.ai_reply,
        `${data.detected_emotion} • ${data.target_bpm} • ${data.detected_language || "Global"}`
      );
      renderEmotionSongCards(
        currentEmotionResults,
        `Mood Matches: ${data.detected_emotion}`,
        `Target Tempo: ${data.target_bpm} • ${data.catalog_scope}`
      );
    } catch (e) {
      appendChatBubble("ai", `Error reaching Loudly emotion engine: ${e.message}`, "Notice");
    }
  }

  let lastEmotionPrompt = "";
  let lastEmotionKey = "chill_drive";
  let currentEmotionResults = [];
  const loudlyStatusPill = document.getElementById("loudly-status-pill");
  const loudlyKeyBox = document.getElementById("loudly-key-box");
  const loudlyKeyInput = document.getElementById("loudly-api-key-input");
  const loudlyConnectBtn = document.getElementById("loudly-connect-btn");
  const loudlyChangeKeyBtn = document.getElementById("loudly-change-key-btn");
  const loudlyGenerateBtn = document.getElementById("loudly-generate-btn");

  function updateLoudlyUi(configured) {
    loudlyConfiguredState = Boolean(configured);
    if (loudlyStatusPill) {
      loudlyStatusPill.textContent = configured
        ? "Loudly API: Connected • Only Active Song Source"
        : "Loudly API: Paste Key to Load & Generate Songs";
    }
    if (loudlyKeyBox) loudlyKeyBox.style.display = configured ? "none" : "flex";
    if (loudlyChangeKeyBtn) loudlyChangeKeyBtn.style.display = configured ? "inline-flex" : "none";
    if (loudlyGenerateBtn) loudlyGenerateBtn.style.display = configured ? "inline-flex" : "none";
  }

  async function checkLoudlyStatus() {
    try {
      const res = await fetch("/api/loudly/status");
      const d = await res.json();
      updateLoudlyUi(Boolean(d.configured));
    } catch (_) {
      updateLoudlyUi(false);
    }
  }

  if (loudlyChangeKeyBtn) {
    loudlyChangeKeyBtn.addEventListener("click", () => {
      if (loudlyKeyBox) loudlyKeyBox.style.display = "flex";
      if (loudlyKeyInput) loudlyKeyInput.focus();
    });
  }

  if (loudlyConnectBtn) {
    loudlyConnectBtn.addEventListener("click", async () => {
      const apiKey = loudlyKeyInput ? loudlyKeyInput.value.trim() : "";
      if (!apiKey) {
        showToast("Please paste your Loudly API key first.", "error");
        return;
      }
      loudlyConnectBtn.disabled = true;
      loudlyConnectBtn.textContent = "Verifying...";
      try {
        const res = await fetch("/api/loudly/configure", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ api_key: apiKey })
        });
        const d = await res.json();
        if (!d.success) throw new Error(d.error || "Could not verify Loudly key.");
        if (loudlyKeyInput) loudlyKeyInput.value = "";
        updateLoudlyUi(true);
        showToast(`Loudly API connected (${d.genres_count || 0} genres, ${d.cached_catalog_count || 0} catalog songs)!`, "success");
        runGlobalSongSearch();
      } catch (e) {
        showToast(e.message, "error");
      } finally {
        loudlyConnectBtn.disabled = false;
        loudlyConnectBtn.textContent = "Connect Loudly API";
      }
    });
  }

  async function triggerLoudlyGeneration(promptOverride = "") {
    const promptTxt = (
      (promptOverride || "").trim()
      || (emotionChatInput && emotionChatInput.value.trim())
      || (globalSearchInput && globalSearchInput.value.trim())
      || lastEmotionPrompt
      || "warm uplifting melodic pop song with full arrangement"
    );
    if (loudlyGenerateBtn) {
      loudlyGenerateBtn.disabled = true;
      loudlyGenerateBtn.textContent = "Creating MP3...";
    }
    appendChatBubble("user", `Create Loudly AI song: ${promptTxt}`);
    showToast("Composing full direct MP3 with Loudly API...", "info");
    try {
      const res = await fetch("/api/loudly/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: promptTxt, emotion: lastEmotionKey, duration: 120 })
      });
      const d = await res.json();
      if (!d.success || !d.track) throw new Error(d.error || "Loudly generation failed.");
      currentEmotionResults = [d.track, ...currentEmotionResults];
      appendChatBubble(
        "ai",
        `Created full-length direct MP3 **${d.track.title}** (${d.track.duration}s) via Loudly AI Studio and started audio playback.`,
        "Loudly AI Studio • Direct MP3"
      );
      renderEmotionSongCards(
        currentEmotionResults,
        "Loudly Generated & Matched Tracks",
        "Loudly Music API Only (Direct MP3s)"
      );
      playFullSong(d.track);
    } catch (e) {
      appendChatBubble("ai", `Loudly generation error: ${e.message}`, "Notice");
      showToast(e.message, "error");
    } finally {
      if (loudlyGenerateBtn) {
        loudlyGenerateBtn.disabled = false;
        loudlyGenerateBtn.innerHTML = "&#10024; Loudly MP3";
      }
    }
  }

  if (loudlyGenerateBtn) {
    loudlyGenerateBtn.addEventListener("click", () => triggerLoudlyGeneration(""));
  }

  let browseSongLimit = 48;
  let browsePage = 1;
  const emotionLoadMoreBtn = document.getElementById("emotion-load-more-btn");
  const emotionScopeBadge = document.getElementById("emotion-catalog-scope-badge");
  const globalSearchLangSelect = document.getElementById("global-search-lang-select");
  const headerYtSearchInput = document.getElementById("header-yt-search-input");
  const headerYtSearchBtn = document.getElementById("header-yt-search-btn");

  async function runGlobalSongSearch(resetLimit = true, autoGenerate = false) {
    if (resetLimit === true) {
      browseSongLimit = 48;
      browsePage = 1;
    } else {
      browsePage += 1;
    }
    const q = globalSearchInput ? globalSearchInput.value.trim() : "";
    const langSel = globalSearchLangSelect ? globalSearchLangSelect.value : "";
    if (emotionSongsGrid && motion) motion.renderSkeletonCards(emotionSongsGrid, 6, 3);
    if (autoGenerate && q && loudlyConfiguredState) {
      showToast(`Searching 100M+ YouTube songs for "${q}"...`, "info");
    }
    try {
      const params = new URLSearchParams({
        q,
        language: langSel,
        limit: String(browseSongLimit),
        page: String(browsePage),
        auto_generate: autoGenerate ? "1" : "0"
      });
      const res = await fetch(`/api/songs/search?${params.toString()}`);
      const data = await res.json();
      if (!data.success) throw new Error(data.error || "Search failed");
      if (emotionScopeBadge) {
        const cnt = Number(data.total_indexed || 0);
        emotionScopeBadge.textContent = `100M+ YouTube Live • ${cnt.toLocaleString()} Cached`;
      }
      currentEmotionResults = data.results || [];
      if (data.generated && currentEmotionResults.length > 0) {
        showToast(`Composed Loudly MP3 "${currentEmotionResults[0].title}" ready to play!`, "success");
      } else if (data.generation_error && currentEmotionResults.length === 0) {
        showToast(data.generation_error, "error");
      }
      renderEmotionSongCards(
        currentEmotionResults,
        q ? `Search Results: "${q}"` : `Live Global YouTube & Library (${langSel || "All Languages"})`,
        data.generation_error || data.catalog_scope
      );
    } catch (e) {
      showToast(e.message, "error");
    }
  }

  async function runHeaderQuickYouTubePlay() {
    const q = headerYtSearchInput ? headerYtSearchInput.value.trim() : "";
    if (!q) {
      showToast("Enter any song name, language, or YouTube URL to play.", "info");
      return;
    }
    if (headerYtSearchBtn) {
      headerYtSearchBtn.disabled = true;
      headerYtSearchBtn.textContent = "...";
    }
    try {
      const res = await fetch(`/api/songs/search?q=${encodeURIComponent(q)}&limit=16`);
      const data = await res.json();
      const tracks = data.results || [];
      if (tracks.length > 0) {
        currentEmotionResults = tracks;
        playFullSong(tracks[0]);
        showToast(`Playing YouTube match: "${tracks[0].title}"`, "success");
      } else {
        showToast(`No playable YouTube match found for "${q}".`, "error");
      }
    } catch (e) {
      showToast(e.message, "error");
    } finally {
      if (headerYtSearchBtn) {
        headerYtSearchBtn.disabled = false;
        headerYtSearchBtn.textContent = "Play YT";
      }
    }
  }

  if (headerYtSearchBtn) headerYtSearchBtn.addEventListener("click", runHeaderQuickYouTubePlay);
  if (headerYtSearchInput) {
    headerYtSearchInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") runHeaderQuickYouTubePlay();
    });
  }
  if (globalSearchLangSelect) {
    globalSearchLangSelect.addEventListener("change", () => runGlobalSongSearch(true, false));
  }

  if (emotionLoadMoreBtn) {
    emotionLoadMoreBtn.addEventListener("click", () => {
      browseSongLimit = Math.min(120, browseSongLimit + 48);
      runGlobalSongSearch(false);
    });
  }

  function initEmotionDjShowcase() {
    checkLoudlyStatus();
    if (emotionDjInitialized) return;
    emotionDjInitialized = true;
    runGlobalSongSearch(true);
  }

  if (emotionChatSendBtn) emotionChatSendBtn.addEventListener("click", () => sendEmotionChat(null));
  if (emotionChatInput) {
    emotionChatInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") sendEmotionChat(null);
    });
  }
  document.querySelectorAll("#emotion-quick-chips .emotion-quick-chip").forEach((chip) => {
    chip.addEventListener("click", () => sendEmotionChat(chip.dataset.prompt || ""));
  });
  if (globalSearchBtn) globalSearchBtn.addEventListener("click", () => runGlobalSongSearch(true, true));
  if (globalSearchInput) {
    let searchTimer = null;
    globalSearchInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { clearTimeout(searchTimer); runGlobalSongSearch(true, true); }
    });
    globalSearchInput.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        if (globalSearchInput.value.trim().length >= 2 || globalSearchInput.value.trim().length === 0) {
          runGlobalSongSearch(true, false);
        }
      }, 420);
    });
  }

  // Initial setup & Unified Motion Activation
  if (motion) {
    motion.observeScrollReveals(document);
    motion.bindHeroPointerParallax();
    motion.bindHeaderScrollShadow();
    const initialActiveNav = document.querySelector(".nav-link.active");
    if (initialActiveNav) motion.updateNavIndicator(initialActiveNav);
  }
  checkHealth();
  loadGenres();
  loadHistory();
});
