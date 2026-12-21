/**
 * EMOTUNE — Voice Emotion Recognition, Context Preferences, Embedded YouTube Player & Queue
 * Preserves and integrates cleanly with AcousticAI Lab's persistent Apple Music player bar.
 */
(function () {
  function escapeHtml(txt) {
    return String(txt || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatSec(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${m}:${rem < 10 ? "0" : ""}${rem}`;
  }

  function notify(msg, type = "info") {
    if (typeof window.AcousticToast === "function") {
      window.AcousticToast(msg, type);
    }
  }

  // Encode Float32 mono samples into standard RIFF PCM 16-bit WAV Blob (zero ffmpeg needed)
  function encodeWavBlob(floatSamples, sampleRate) {
    const numSamples = floatSamples.length;
    const buffer = new ArrayBuffer(44 + numSamples * 2);
    const view = new DataView(buffer);
    const writeStr = (off, str) => {
      for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + numSamples * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, numSamples * 2, true);
    let offset = 44;
    for (let i = 0; i < numSamples; i++, offset += 2) {
      const clamped = Math.max(-1, Math.min(1, floatSamples[i]));
      view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  document.addEventListener("DOMContentLoaded", () => {
    const startBtn = document.getElementById("emotune-rec-start-btn");
    const stopBtn = document.getElementById("emotune-rec-stop-btn");
    const retryBtn = document.getElementById("emotune-rec-retry-btn");
    const analyzeVoiceBtn = document.getElementById("emotune-analyze-voice-btn");
    const previewAudio = document.getElementById("emotune-preview-audio");
    const recBadge = document.getElementById("emotune-rec-badge");
    const recTimer = document.getElementById("emotune-rec-timer");
    const waveCanvas = document.getElementById("emotune-waveform-canvas");
    const manualInput = document.getElementById("emotune-manual-speech-input");
    const analyzeTextBtn = document.getElementById("emotune-analyze-text-btn");
    const transcriptBox = document.getElementById("emotune-transcript-box");

    const prefLang = document.getElementById("pref-language");
    const prefEmotion = document.getElementById("pref-emotion-state");
    const prefExp = document.getElementById("pref-experience");
    const prefOutcome = document.getElementById("pref-outcome");
    const autoplayCheckbox = document.getElementById("pref-autoplay-checkbox");
    const consentCheckbox = document.getElementById("pref-consent-checkbox");
    const generateBtn = document.getElementById("emotune-generate-reco-btn");
    const clearPrivacyBtn = document.getElementById("emotune-privacy-clear-btn");

    const recoGrid = document.getElementById("emotune-reco-grid");
    const recoCount = document.getElementById("emotune-reco-count");
    const recoHeading = document.getElementById("emotune-reco-heading");
    const recoSub = document.getElementById("emotune-reco-sub");

    const stageTitle = document.getElementById("emotune-stage-title");
    const stageArtist = document.getElementById("emotune-stage-artist");
    const stageExplain = document.getElementById("emotune-stage-explanation");
    const stageArtFallback = document.getElementById("emotune-audio-art-fallback");
    const stageArt = document.getElementById("emotune-stage-art");
    const stagePlayBtn = document.getElementById("emotune-stage-play-btn");
    const stagePrevBtn = document.getElementById("emotune-stage-prev-btn");
    const stageNextBtn = document.getElementById("emotune-stage-next-btn");

    const queuePane = document.getElementById("emotune-queue-pane");
    const playlistsPane = document.getElementById("emotune-playlists-pane");
    const queueCountEl = document.getElementById("emotune-queue-count");
    const plCountEl = document.getElementById("emotune-pl-count");
    const activePlSelect = document.getElementById("emotune-active-pl-select");
    const newPlInput = document.getElementById("emotune-new-pl-input");
    const createPlBtn = document.getElementById("emotune-create-pl-btn");
    const plTracksList = document.getElementById("emotune-pl-tracks-list");

    if (!startBtn) return;

    let audioCtx = null;
    let mediaStream = null;
    let analyser = null;
    let scriptNode = null;
    let sourceNode = null;
    let recordedChunks = [];
    let recordedSampleRate = 16000;
    let recordedBlob = null;
    let previewUrl = "";
    let recStartTime = 0;
    let recTimerHandle = null;
    let waveRaf = null;
    let lastVoiceAnalysis = null;
    let lastRecommendations = [];

    // -----------------------------------------------------------------------
    // Queue, Playlists & Embedded YouTube IFrame Player State
    // -----------------------------------------------------------------------
    let playQueue = [];
    let queueIdx = -1;
    let playlists = [];
    let ytPlayer = null;
    let playerMode = "audio"; // "audio" | "youtube"
    let ytProgressTimer = null;
    let ytCandidateList = [];
    let ytCandidateIdx = 0;
    let ytFallbackFetched = false;
    let ytPendingLoad = null;
    let activeYtSong = null;
    let ytWatchdogTimer = null;
    let consecutiveSkipCount = 0;

    const unavailableVideoIds = new Set(
      (() => {
        try {
          return JSON.parse(localStorage.getItem("emotune_unavail_vids") || "[]");
        } catch (_) {
          return [];
        }
      })()
    );

    function markVideoUnavailableLocally(vid) {
      if (!vid) return;
      unavailableVideoIds.add(vid);
      try {
        localStorage.setItem("emotune_unavail_vids", JSON.stringify(Array.from(unavailableVideoIds).slice(-250)));
      } catch (_) { }
    }

    function dropTrackFromLists(songItem) {
      if (!songItem) return;
      const badVid = songItem.youtube_id || "";
      const badTitle = songItem.title || "";
      playQueue = playQueue.filter(
        (x) => !((badVid && x.youtube_id === badVid) || (x.title === badTitle && x.artist === songItem.artist))
      );
      lastRecommendations = lastRecommendations.filter(
        (x) => !((badVid && x.youtube_id === badVid) || (x.title === badTitle && x.artist === songItem.artist))
      );
      if (queueIdx >= playQueue.length) queueIdx = playQueue.length - 1;
      renderQueue();
      if (recoGrid && lastRecommendations.length >= 0) {
        renderRecommendations(lastRecommendations, null);
      }
    }

    function drawIdleWave(message = "Tap Start Voice Recording to capture your voice") {
      if (!waveCanvas) return;
      const ctx = waveCanvas.getContext("2d");
      const w = waveCanvas.width;
      const h = waveCanvas.height;
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = "rgba(0,0,0,0.2)";
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = "rgba(250, 45, 72, 0.35)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(0, h / 2);
      for (let x = 0; x < w; x += 10) {
        ctx.lineTo(x, h / 2 + Math.sin(x * 0.04) * 5);
      }
      ctx.stroke();
      ctx.fillStyle = "#8e8e93";
      ctx.font = "12px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(message, w / 2, h / 2 + 22);
    }

    function drawLiveWave() {
      if (!waveCanvas || !analyser) return;
      const ctx = waveCanvas.getContext("2d");
      const w = waveCanvas.width;
      const h = waveCanvas.height;
      const data = new Uint8Array(analyser.frequencyBinCount);

      const renderFrame = () => {
        if (!analyser) return;
        analyser.getByteTimeDomainData(data);
        ctx.clearRect(0, 0, w, h);
        const grad = ctx.createLinearGradient(0, 0, w, 0);
        grad.addColorStop(0, "#fa2d48");
        grad.addColorStop(0.5, "#bf5af2");
        grad.addColorStop(1, "#0a84ff");
        ctx.strokeStyle = grad;
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        const slice = w / data.length;
        let x = 0;
        for (let i = 0; i < data.length; i++) {
          const v = data[i] / 128.0;
          const y = (v * h) / 2;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
          x += slice;
        }
        ctx.stroke();
        waveRaf = requestAnimationFrame(renderFrame);
      };
      waveRaf = requestAnimationFrame(renderFrame);
    }

    function stopMicHardware() {
      if (waveRaf) {
        cancelAnimationFrame(waveRaf);
        waveRaf = null;
      }
      if (recTimerHandle) {
        clearInterval(recTimerHandle);
        recTimerHandle = null;
      }
      if (scriptNode) {
        try { scriptNode.disconnect(); } catch (_) { }
        scriptNode = null;
      }
      if (sourceNode) {
        try { sourceNode.disconnect(); } catch (_) { }
        sourceNode = null;
      }
      analyser = null;
      if (mediaStream) {
        mediaStream.getTracks().forEach((tr) => tr.stop());
        mediaStream = null;
      }
      if (audioCtx) {
        try { audioCtx.close(); } catch (_) { }
        audioCtx = null;
      }
    }

    async function startRecording() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        notify("Microphone recording requires HTTPS or localhost in this browser.", "error");
        return;
      }
      try {
        stopMicHardware();
        recordedChunks = [];
        recordedBlob = null;
        if (previewUrl) {
          URL.revokeObjectURL(previewUrl);
          previewUrl = "";
        }
        if (previewAudio) previewAudio.style.display = "none";

        mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const Ctx = window.AudioContext || window.webkitAudioContext;
        audioCtx = new Ctx();
        recordedSampleRate = audioCtx.sampleRate || 44100;
        sourceNode = audioCtx.createMediaStreamSource(mediaStream);
        analyser = audioCtx.createAnalyser();
        analyser.fftSize = 1024;
        scriptNode = audioCtx.createScriptProcessor(4096, 1, 1);

        scriptNode.onaudioprocess = (ev) => {
          const inp = ev.inputBuffer.getChannelData(0);
          recordedChunks.push(new Float32Array(inp));
        };

        sourceNode.connect(analyser);
        analyser.connect(scriptNode);
        scriptNode.connect(audioCtx.destination);

        recStartTime = Date.now();
        if (recBadge) {
          recBadge.textContent = "LIVE RECORDING ACTIVE";
          recBadge.classList.add("recording");
        }
        if (recTimer) recTimer.textContent = "0:00";
        recTimerHandle = setInterval(() => {
          const sec = (Date.now() - recStartTime) / 1000;
          if (recTimer) recTimer.textContent = formatSec(sec);
          if (sec >= 40) stopRecording();
        }, 250);

        startBtn.disabled = true;
        stopBtn.disabled = false;
        retryBtn.style.display = "none";
        analyzeVoiceBtn.style.display = "none";
        drawLiveWave();
        notify("Microphone recording started. Speak naturally.", "info");
      } catch (err) {
        stopMicHardware();
        notify(`Microphone permission denied or unavailable: ${err.message}`, "error");
      }
    }

    function stopRecording() {
      const totalLen = recordedChunks.reduce((acc, ch) => acc + ch.length, 0);
      const sr = recordedSampleRate || 44100;
      stopMicHardware();

      startBtn.disabled = false;
      stopBtn.disabled = true;
      if (recBadge) {
        recBadge.textContent = "Recording Ready • Listen or Submit";
        recBadge.classList.remove("recording");
      }

      if (totalLen < sr * 0.4) {
        drawIdleWave("Recording was too short. Please try again.");
        notify("Please record for at least 1 second.", "error");
        return;
      }

      const merged = new Float32Array(totalLen);
      let off = 0;
      for (const ch of recordedChunks) {
        merged.set(ch, off);
        off += ch.length;
      }
      recordedBlob = encodeWavBlob(merged, sr);
      previewUrl = URL.createObjectURL(recordedBlob);
      if (previewAudio) {
        previewAudio.src = previewUrl;
        previewAudio.style.display = "inline-block";
      }
      retryBtn.style.display = "inline-flex";
      analyzeVoiceBtn.style.display = "inline-flex";
      drawIdleWave("Voice captured cleanly — listen back or click Analyze Voice & Context");
    }

    startBtn.addEventListener("click", () => void startRecording());
    stopBtn.addEventListener("click", stopRecording);
    retryBtn.addEventListener("click", () => void startRecording());

    // -----------------------------------------------------------------------
    // Render AI Analysis Dashboard & Sync Editable Preferences
    // -----------------------------------------------------------------------
    function setSelectValueSafe(sel, val) {
      if (!sel || !val) return;
      const target = String(val).toLowerCase();
      for (const opt of sel.options) {
        if (opt.value.toLowerCase() === target || opt.textContent.toLowerCase() === target) {
          sel.value = opt.value;
          return;
        }
      }
    }

    function renderAiDashboard(data) {
      lastVoiceAnalysis = data;
      const srcTag = document.getElementById("emotune-ai-source-tag");
      const vEmo = document.getElementById("emotune-vocal-emotion");
      const vConf = document.getElementById("emotune-vocal-conf");
      const dLang = document.getElementById("emotune-detected-lang");
      const sttTag = document.getElementById("emotune-stt-tag");
      const tSent = document.getElementById("emotune-text-sentiment");
      const tScore = document.getElementById("emotune-text-score");
      const dCtx = document.getElementById("emotune-detected-context");
      const dDir = document.getElementById("emotune-emotional-direction");
      const uncBanner = document.getElementById("emotune-uncertainty-banner");
      const probBars = document.getElementById("emotune-emotion-bars");

      if (srcTag) srcTag.textContent = data.ser_backend || data.nlp_backend || "Analyzed";
      if (vEmo) vEmo.textContent = data.vocal_emotion || "From Text";
      if (vConf) {
        vConf.textContent = data.vocal_confidence != null
          ? `Confidence: ${data.vocal_confidence}%${data.vocal_is_uncertain ? " (Uncertain)" : ""}`
          : "User text input";
      }
      if (dLang) dLang.textContent = data.detected_language || "English";
      if (sttTag) sttTag.textContent = data.stt_backend || "Text Context";

      const sent = data.textual_sentiment || {};
      if (tSent) tSent.textContent = sent.label || "Neutral";
      if (tScore) tScore.textContent = `Polarity: ${sent.score ?? 0}`;
      if (dCtx) dCtx.textContent = data.identified_context || "General relaxation";
      if (dDir) dDir.textContent = `Goal: ${data.emotional_direction || "Comfort"}`;

      if (transcriptBox && data.transcript !== undefined) {
        transcriptBox.value = data.transcript;
      }

      if (uncBanner) {
        if (data.vocal_is_uncertain && data.vocal_uncertainty_reason) {
          uncBanner.textContent = `Low Vocal Certainty: ${data.vocal_uncertainty_reason}`;
          uncBanner.style.display = "block";
        } else if (data.stt_error) {
          uncBanner.textContent = `Speech Notice: ${data.stt_error}`;
          uncBanner.style.display = "block";
        } else {
          uncBanner.style.display = "none";
        }
      }

      if (probBars && data.vocal_probabilities) {
        const sorted = Object.entries(data.vocal_probabilities).sort((a, b) => b[1] - a[1]);
        probBars.innerHTML = sorted
          .map(([emo, pct]) => `
            <div class="emotune-prob-row">
              <span>${escapeHtml(emo)}</span>
              <div class="emotune-prob-track"><div class="emotune-prob-fill" style="width:${Math.min(100, pct)}%"></div></div>
              <span style="text-align:right; color:#c7c7cc;">${pct}%</span>
            </div>`)
          .join("");
      }

      if (data.suggested_preferences) {
        const spokenText = String(data.transcript || "").toLowerCase();
        const explicitNamedLang = ["kannada", "english", "hindi", "tamil", "telugu", "malayalam"].some(
          (l) => new RegExp(`\\b${l}\\b`).test(spokenText)
        );
        const curUserLang = prefLang ? prefLang.value : "English";
        const aiLang = data.suggested_preferences.preferred_language || "English";
        // Respect user's already-picked regional music language unless Whisper/speech explicitly indicated another language
        if (explicitNamedLang || (aiLang !== "English") || curUserLang === "English") {
          setSelectValueSafe(prefLang, aiLang);
        }
        setSelectValueSafe(prefEmotion, data.suggested_preferences.emotional_state);
        setSelectValueSafe(prefExp, data.suggested_preferences.experience);
        setSelectValueSafe(prefOutcome, data.suggested_preferences.desired_outcome);
      }
    }

    async function submitVoiceAnalysis() {
      if (!recordedBlob) {
        notify("Please record your voice first.", "error");
        return;
      }
      analyzeVoiceBtn.disabled = true;
      analyzeVoiceBtn.textContent = "Analyzing Voice...";
      try {
        const fd = new FormData();
        fd.append("audio", recordedBlob, "voice.wav");
        const res = await fetch("/api/emotune/analyze-voice", { method: "POST", body: fd });
        const data = await res.json();
        if (!data.success) throw new Error(data.error || "Voice analysis failed.");
        renderAiDashboard(data);
        const shouldAutoPlay = !autoplayCheckbox || autoplayCheckbox.checked;
        await generateEmotuneRecommendations(shouldAutoPlay);
      } catch (e) {
        notify(e.message, "error");
      } finally {
        analyzeVoiceBtn.disabled = false;
        analyzeVoiceBtn.textContent = "Analyze Voice & Context";
      }
    }

    async function submitTextAnalysis() {
      const textVal = (manualInput && manualInput.value.trim()) || (transcriptBox && transcriptBox.value.trim()) || "";
      if (!textVal) {
        notify("Please enter or record how you feel first.", "error");
        return;
      }
      analyzeTextBtn.disabled = true;
      analyzeTextBtn.textContent = "Analyzing...";
      try {
        const res = await fetch("/api/emotune/analyze-text", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            transcript: textVal,
            vocal_emotion: lastVoiceAnalysis?.vocal_emotion || "Neutral",
            language: prefLang ? prefLang.value : "English",
          }),
        });
        const data = await res.json();
        if (!data.success) throw new Error(data.error || "Text analysis failed.");
        renderAiDashboard(data);
        const shouldAutoPlay = !autoplayCheckbox || autoplayCheckbox.checked;
        await generateEmotuneRecommendations(shouldAutoPlay);
      } catch (e) {
        notify(e.message, "error");
      } finally {
        analyzeTextBtn.disabled = false;
        analyzeTextBtn.textContent = "Analyze Text & Context";
      }
    }

    analyzeVoiceBtn.addEventListener("click", () => void submitVoiceAnalysis());
    analyzeTextBtn.addEventListener("click", () => void submitTextAnalysis());

    // -----------------------------------------------------------------------
    // Recommendations & Consent Feedback
    // -----------------------------------------------------------------------
    async function sendFeedback(track, feedbackType) {
      const consent = Boolean(consentCheckbox && consentCheckbox.checked);
      try {
        const res = await fetch("/api/emotune/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            consent_given: consent,
            feedback_type: feedbackType,
            title: track.title,
            artist: track.artist,
            youtube_id: track.youtube_id || "",
            genre: track.genre || "",
            language: track.language || (prefLang ? prefLang.value : "Global"),
            emotion_state: prefEmotion ? prefEmotion.value : "",
            desired_outcome: prefOutcome ? prefOutcome.value : "",
          }),
        });
        const d = await res.json();
        if (d.saved) {
          notify(`Saved "${track.title}" (${feedbackType}) to improve recommendations.`, "success");
        } else {
          notify(d.message || "Feedback noted for this session.", "info");
        }
      } catch (_) { }
    }

    function renderRecommendations(items, targetProfile) {
      lastRecommendations = items || [];
      if (recoCount) recoCount.textContent = `${lastRecommendations.length} Tracks`;
      if (targetProfile && recoHeading && recoSub) {
        recoHeading.textContent = `EMOTUNE Mix: ${targetProfile.mood_label}`;
        recoSub.textContent = `Language: ${targetProfile.preferred_language} • Emotion: ${targetProfile.emotional_state} • Target ${targetProfile.target_bpm} BPM • Outcome: ${targetProfile.desired_outcome}`;
      }
      if (!recoGrid) return;
      if (lastRecommendations.length === 0) {
        recoGrid.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:26px; color:#9ca3af;">No playable songs returned yet. Try adjusting language/preferences and clicking Generate.</div>`;
        return;
      }

      recoGrid.innerHTML = lastRecommendations
        .map((s, idx) => {
          const artHtml = s.artwork_url
            ? `<img src="${escapeHtml(s.artwork_url)}" alt="Cover" style="width:100%;height:100%;object-fit:cover;" onerror="this.style.display='none'">`
            : `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 18V5l12-2v13"></path><circle cx="6" cy="18" r="3"></circle><circle cx="18" cy="16" r="3"></circle></svg>`;
          return `
            <div class="song-reco-card">
              <div class="song-reco-top">
                <div class="song-reco-art">${artHtml}</div>
                <div class="song-reco-meta">
                  <div class="song-reco-title" title="${escapeHtml(s.title)}">${escapeHtml(s.title)}</div>
                  <div class="song-reco-artist" title="${escapeHtml(s.artist)}">${escapeHtml(s.artist)}</div>
                </div>
              </div>
              <div class="song-reco-badges">
                <span class="song-reco-pill fit">${s.relevance_score || 90}% Match</span>
                <span class="song-reco-pill">${escapeHtml(s.language || "Global")}</span>
                <span class="song-reco-pill">${s.estimated_bpm ? `${s.estimated_bpm} BPM` : "Matched"}</span>
                <span class="song-reco-pill">${escapeHtml(s.source_platform || "YouTube")}</span>
              </div>
              <div style="font-size:11px; color:#a1a1aa; line-height:1.4;">${escapeHtml(s.explanation || s.reason || "")}</div>
              <div class="song-reco-actions">
                <button type="button" class="action-pill-btn primary emt-play-btn" data-idx="${idx}" style="flex:1; justify-content:center; padding:6px 10px; font-size:11px;">&#9654; Play</button>
                <button type="button" class="action-pill-btn emt-q-btn" data-idx="${idx}" title="Add to Queue" style="padding:6px 8px; font-size:11px;">+Queue</button>
                <button type="button" class="action-pill-btn emt-pl-btn" data-idx="${idx}" title="Save to Active Playlist" style="padding:6px 8px; font-size:11px;">+List</button>
                <button type="button" class="action-pill-btn emt-like-btn" data-idx="${idx}" title="Like" style="padding:6px 8px; font-size:11px;">+</button>
                <button type="button" class="action-pill-btn emt-dislike-btn" data-idx="${idx}" title="Dislike" style="padding:6px 8px; font-size:11px;">-</button>
              </div>
            </div>
          `;
        })
        .join("");

      recoGrid.querySelectorAll(".emt-play-btn").forEach((b) =>
        b.addEventListener("click", () => {
          const item = lastRecommendations[Number(b.dataset.idx)];
          if (item) playSong(item, lastRecommendations);
        })
      );
      recoGrid.querySelectorAll(".emt-q-btn").forEach((b) =>
        b.addEventListener("click", () => {
          const item = lastRecommendations[Number(b.dataset.idx)];
          if (item) {
            playQueue.push(item);
            renderQueue();
            notify(`Added "${item.title}" to queue.`, "success");
          }
        })
      );
      recoGrid.querySelectorAll(".emt-pl-btn").forEach((b) =>
        b.addEventListener("click", () => {
          const item = lastRecommendations[Number(b.dataset.idx)];
          if (item) void saveTrackToActivePlaylist(item);
        })
      );
      recoGrid.querySelectorAll(".emt-like-btn").forEach((b) =>
        b.addEventListener("click", () => {
          const item = lastRecommendations[Number(b.dataset.idx)];
          if (item) void sendFeedback(item, "like");
        })
      );
      recoGrid.querySelectorAll(".emt-dislike-btn").forEach((b) =>
        b.addEventListener("click", () => {
          const item = lastRecommendations[Number(b.dataset.idx)];
          if (item) void sendFeedback(item, "dislike");
        })
      );
    }

    async function generateEmotuneRecommendations(autoPlayRandomYt = false) {
      if (generateBtn) {
        generateBtn.disabled = true;
        generateBtn.textContent = "Searching Millions of YouTube Songs...";
      }
      if (recoGrid && window.AcousticMotion) {
        window.AcousticMotion.renderSkeletonCards(recoGrid, 6, 3);
      }
      try {
        const curYtId = (playQueue[queueIdx] && playQueue[queueIdx].youtube_id) || "";
        const res = await fetch("/api/emotune/recommend", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            preferences: {
              preferred_language: prefLang ? prefLang.value : "English",
              emotional_state: prefEmotion ? prefEmotion.value : "Calm",
              experience: prefExp ? prefExp.value : "General relaxation",
              desired_outcome: prefOutcome ? prefOutcome.value : "Relax",
            },
            voice_analysis: lastVoiceAnalysis,
            exclude_video_id: curYtId,
            limit: 12,
          }),
        });
        const d = await res.json();
        if (!d.success) throw new Error(d.error || "Recommendation failed.");
        const recs = d.recommendations || [];
        renderRecommendations(recs, d.target_profile);
        if (recs.length > 0) {
          playQueue = [...recs];
          const ytItems = recs.filter((x) => Boolean(x.youtube_id));
          let picked = d.auto_pick && d.auto_pick.youtube_id ? d.auto_pick : null;
          if (!picked && ytItems.length > 0) {
            const topPool = ytItems.slice(0, Math.min(5, ytItems.length));
            picked = topPool[Math.floor(Math.random() * topPool.length)];
          }
          if (!picked) picked = recs[0];

          const pickedIdx = Math.max(0, playQueue.findIndex(
            (x) => x.title === picked.title && (x.youtube_id || "") === (picked.youtube_id || "")
          ));
          queueIdx = pickedIdx;
          renderQueue();

          if (autoPlayRandomYt) {
            const stageEl = document.getElementById("emotune-player-stage");
            if (stageEl) stageEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
            playSong(picked, playQueue);
            notify(`Playing sentiment-matched YouTube song: "${picked.title}"`, "success");
          } else {
            notify(`Curated ${recs.length} personalized YouTube & library tracks!`, "success");
          }
        } else {
          notify("No matching playable tracks returned for this query.", "info");
        }
      } catch (e) {
        notify(e.message, "error");
      } finally {
        if (generateBtn) {
          generateBtn.disabled = false;
          generateBtn.textContent = "Generate Personalized EMOTUNE Recommendations";
        }
      }
    }

    if (generateBtn) {
      generateBtn.addEventListener("click", () => {
        const shouldAuto = !autoplayCheckbox || autoplayCheckbox.checked;
        void generateEmotuneRecommendations(shouldAuto);
      });
    }

    if (clearPrivacyBtn) {
      clearPrivacyBtn.addEventListener("click", async () => {
        try {
          await fetch("/api/emotune/privacy/clear", { method: "POST" });
          await loadCapabilitiesAndPlaylists();
          notify("Cleared all saved feedback and playlist history.", "info");
        } catch (e) {
          notify(e.message, "error");
        }
      });
    }

    // -----------------------------------------------------------------------
    // Queue & Playlists UI + Official YouTube IFrame Player API
    // -----------------------------------------------------------------------
    function renderQueue() {
      if (queueCountEl) queueCountEl.textContent = String(playQueue.length);
      if (!queuePane) return;
      if (playQueue.length === 0) {
        queuePane.innerHTML = `<div style="padding:18px; text-align:center; font-size:12px; color:#8e8e93;">Queue is empty. Click Play or +Queue on any song.</div>`;
        return;
      }
      queuePane.innerHTML = playQueue
        .map((s, idx) => `
          <div class="emotune-q-item ${idx === queueIdx ? "playing" : ""}">
            <div style="min-width:0; flex:1; cursor:pointer;" class="emt-q-jump" data-idx="${idx}">
              <div style="font-size:12.5px; font-weight:600; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(s.title)}</div>
              <div style="font-size:11px; color:#a1a1aa; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(s.artist || "Artist")}</div>
            </div>
            <div style="display:flex; gap:4px;">
              <button type="button" class="action-pill-btn emt-q-up" data-idx="${idx}" title="Move up" style="padding:3px 7px; font-size:10px;">&uarr;</button>
              <button type="button" class="action-pill-btn emt-q-rm" data-idx="${idx}" title="Remove" style="padding:3px 7px; font-size:10px;">&times;</button>
            </div>
          </div>`)
        .join("");

      queuePane.querySelectorAll(".emt-q-jump").forEach((el) =>
        el.addEventListener("click", () => {
          const i = Number(el.dataset.idx);
          if (playQueue[i]) playSongAtQueueIndex(i);
        })
      );
      queuePane.querySelectorAll(".emt-q-up").forEach((el) =>
        el.addEventListener("click", () => {
          const i = Number(el.dataset.idx);
          if (i > 0) {
            const tmp = playQueue[i - 1];
            playQueue[i - 1] = playQueue[i];
            playQueue[i] = tmp;
            if (queueIdx === i) queueIdx = i - 1;
            else if (queueIdx === i - 1) queueIdx = i;
            renderQueue();
          }
        })
      );
      queuePane.querySelectorAll(".emt-q-rm").forEach((el) =>
        el.addEventListener("click", () => {
          const i = Number(el.dataset.idx);
          playQueue.splice(i, 1);
          if (queueIdx >= playQueue.length) queueIdx = playQueue.length - 1;
          renderQueue();
        })
      );
    }

    function renderPlaylists() {
      if (plCountEl) plCountEl.textContent = String(playlists.length);
      if (activePlSelect) {
        const prev = activePlSelect.value;
        activePlSelect.innerHTML = playlists
          .map((p) => `<option value="${p.id}">${escapeHtml(p.name)} (${(p.tracks || []).length})</option>`)
          .join("");
        if (prev && playlists.some((p) => String(p.id) === prev)) {
          activePlSelect.value = prev;
        }
      }
      if (!plTracksList) return;
      const curId = Number(activePlSelect?.value || (playlists[0]?.id || 1));
      const pl = playlists.find((p) => p.id === curId) || playlists[0];
      const tracks = pl ? pl.tracks || [] : [];
      if (tracks.length === 0) {
        plTracksList.innerHTML = `<div style="padding:14px; text-align:center; font-size:12px; color:#8e8e93;">No songs saved in this playlist yet.</div>`;
        return;
      }
      plTracksList.innerHTML = tracks
        .map((t, i) => `
          <div class="emotune-q-item">
            <div style="min-width:0; flex:1; cursor:pointer;" class="emt-pl-play" data-idx="${i}">
              <div style="font-size:12.5px; font-weight:600; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(t.title)}</div>
              <div style="font-size:11px; color:#a1a1aa;">${escapeHtml(t.artist)}</div>
            </div>
            <button type="button" class="action-pill-btn emt-pl-del" data-itemid="${t.id}" data-plid="${curId}" style="padding:3px 7px; font-size:10px;">&times;</button>
          </div>`)
        .join("");

      plTracksList.querySelectorAll(".emt-pl-play").forEach((el) =>
        el.addEventListener("click", () => {
          const item = tracks[Number(el.dataset.idx)];
          if (item) playSong(item, tracks);
        })
      );
      plTracksList.querySelectorAll(".emt-pl-del").forEach((el) =>
        el.addEventListener("click", async () => {
          const res = await fetch("/api/emotune/playlists/items", {
            method: "DELETE",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ playlist_id: Number(el.dataset.plid), item_id: Number(el.dataset.itemid) }),
          });
          const d = await res.json();
          if (d.playlists) {
            playlists = d.playlists;
            renderPlaylists();
          }
        })
      );
    }

    async function saveTrackToActivePlaylist(track) {
      const pid = Number(activePlSelect?.value || (playlists[0]?.id || 1));
      try {
        const res = await fetch("/api/emotune/playlists/items", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ playlist_id: pid, track }),
        });
        const d = await res.json();
        if (d.playlists) {
          playlists = d.playlists;
          renderPlaylists();
          notify(`Saved "${track.title}" to playlist.`, "success");
        }
      } catch (e) {
        notify(e.message, "error");
      }
    }

    document.querySelectorAll(".emotune-qtab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".emotune-qtab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        const mode = tab.dataset.qtab;
        if (queuePane) queuePane.style.display = mode === "queue" ? "flex" : "none";
        if (playlistsPane) playlistsPane.style.display = mode === "playlists" ? "flex" : "none";
      });
    });

    if (activePlSelect) activePlSelect.addEventListener("change", renderPlaylists);
    if (createPlBtn) {
      createPlBtn.addEventListener("click", async () => {
        const nm = newPlInput ? newPlInput.value.trim() : "";
        if (!nm) return;
        const res = await fetch("/api/emotune/playlists", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: nm }),
        });
        const d = await res.json();
        if (d.playlists) {
          playlists = d.playlists;
          if (newPlInput) newPlInput.value = "";
          renderPlaylists();
          notify(`Playlist "${nm}" created.`, "success");
        }
      });
    }

    function syncBottomBarLabels(title, subtitle, artworkUrl, isPlaying) {
      const pTitle = document.getElementById("player-track-title");
      const pSub = document.getElementById("player-track-subtitle");
      const pArt = document.getElementById("player-art-box");
      const pIcon = document.getElementById("player-play-icon");
      const bar = document.querySelector(".music-player-bar");
      if (pTitle) pTitle.textContent = title || "Unknown Track";
      if (pSub) pSub.textContent = subtitle || "EMOTUNE Audio";
      if (pArt) {
        if (artworkUrl) {
          pArt.innerHTML = `<img src="${escapeHtml(artworkUrl)}" alt="Art" style="width:100%;height:100%;object-fit:cover;">`;
        } else {
          pArt.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 18V5l12-2v13"></path><circle cx="6" cy="18" r="3"></circle><circle cx="18" cy="16" r="3"></circle></svg>';
        }
      }
      if (bar) bar.classList.toggle("is-playing", Boolean(isPlaying));
      if (pIcon) {
        pIcon.innerHTML = isPlaying
          ? '<rect x="6" y="4" width="4" height="16"></rect><rect x="14" y="4" width="4" height="16"></rect>'
          : '<polygon points="5 3 19 12 5 21 5 3"></polygon>';
      }
    }

    function stopYtTimer() {
      if (ytProgressTimer) {
        clearInterval(ytProgressTimer);
        ytProgressTimer = null;
      }
      if (ytWatchdogTimer) {
        clearTimeout(ytWatchdogTimer);
        ytWatchdogTimer = null;
      }
    }

    function startYtTimer() {
      stopYtTimer();
      ytProgressTimer = setInterval(() => {
        if (playerMode !== "youtube" || !ytPlayer || typeof ytPlayer.getDuration !== "function") return;
        const dur = ytPlayer.getDuration() || 0;
        const cur = ytPlayer.getCurrentTime() || 0;
        const slider = document.getElementById("player-scrub-slider");
        const curEl = document.getElementById("player-current-time");
        const totEl = document.getElementById("player-total-time");
        if (dur > 0) {
          const pct = Math.min(100, Math.max(0, (cur / dur) * 100));
          if (slider) {
            slider.value = pct;
            slider.style.background = `linear-gradient(90deg, #fa2d48 ${pct}%, rgba(255,255,255,0.16) ${pct}%)`;
          }
          if (curEl) curEl.textContent = formatSec(cur);
          if (totEl) totEl.textContent = formatSec(dur);
        }
      }, 500);
    }

        async function tryFallbackCandidate(activeSong, errCode = null) {
          if (ytWatchdogTimer) {
            clearTimeout(ytWatchdogTimer);
            ytWatchdogTimer = null;
          }
          const songRef = activeSong || activeYtSong;
          const failedVid = (ytCandidateList[ytCandidateIdx] && ytCandidateList[ytCandidateIdx].video_id) || songRef?.youtube_id || "";
          if (failedVid) markVideoUnavailableLocally(failedVid);

          if (stageArtFallback) stageArtFallback.style.display = "flex";
          if (stageExplain && songRef) {
            stageExplain.textContent = `Video unavailable (${errCode ?? "restricted"}) for "${songRef.title}" — finding playable version...`;
          }

          while (ytCandidateIdx + 1 < ytCandidateList.length) {
            ytCandidateIdx += 1;
            const candVid = ytCandidateList[ytCandidateIdx].video_id;
            if (candVid && !unavailableVideoIds.has(candVid)) {
              loadYouTubeVideo(candVid, songRef);
              return;
            }
          }

            if (!ytFallbackFetched && songRef) {
              ytFallbackFetched = true;
              try {
                  const res = await fetch("/api/emotune/unavailable", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                      youtube_id: failedVid,
                      title: songRef.title || "",
                      artist: songRef.artist || "",
                      language: songRef.language || "",
                      reason: `yt_err_${errCode ?? "unavailable"}`,
                    }),
                  });
                  const d = await res.json();
                  const extra = (d.alternatives || []).filter(
                    (c) => c.video_id && !unavailableVideoIds.has(c.video_id) && !ytCandidateList.some((x) => x.video_id === c.video_id)
                  );
                  if(extra.length > 0) {
                    ytCandidateList = ytCandidateList.concat(extra);
                ytCandidateIdx += 1;
                const nextVid = ytCandidateList[ytCandidateIdx].video_id;
                songRef.youtube_id = nextVid;
                loadYouTubeVideo(nextVid, songRef);
                return;
              }
        } catch (_) { }
          }

            // If no alternate embeddable version of this track works, remove it cleanly and play next available song!
            dropTrackFromLists(songRef);
            if (playQueue.length > 0 && consecutiveSkipCount < Math.min(6, playQueue.length)) {
              consecutiveSkipCount += 1;
              const nextIdx = Math.min(Math.max(0, queueIdx), playQueue.length - 1);
              notify(`Removed unavailable song "${songRef?.title || "Track"}" — playing next available song.`, "info");
              playSongAtQueueIndex(nextIdx);
              return;
            }

            consecutiveSkipCount = 0;
            notify("No embeddable YouTube tracks left in queue. Try another preference or search!", "error");
            if (stageExplain) {
              stageExplain.textContent = "All attempted songs in this batch were embed-restricted on YouTube. Click Generate Recommendations for fresh tracks.";
            }
          }

          function armYtWatchdog(songRef) {
            if (ytWatchdogTimer) clearTimeout(ytWatchdogTimer);
            ytWatchdogTimer = setTimeout(() => {
              if (playerMode !== "youtube" || !ytPlayer || typeof ytPlayer.getPlayerState !== "function") return;
              const st = ytPlayer.getPlayerState();
              const dur = typeof ytPlayer.getDuration === "function" ? ytPlayer.getDuration() : 0;
              // Error/unavailable embeds stay stuck at UNSTARTED (-1) with duration 0
              if (st === -1 && (!dur || dur <= 0)) {
                void tryFallbackCandidate(songRef, "unstarted_timeout");
              }
            }, 5000);
          }

          function loadYouTubeVideo(videoId, songItem) {
            if (!videoId) return;
            activeYtSong = songItem;
            if (unavailableVideoIds.has(videoId)) {
              void tryFallbackCandidate(songItem, "cached_unavailable");
              return;
            }
            if (stageArtFallback) {
              stageArtFallback.style.display = "flex";
              if (stageArt) {
                stageArt.innerHTML = songItem?.artwork_url
                  ? `<img src="${escapeHtml(songItem.artwork_url)}" alt="Cover">`
                  : '<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M9 18V5l12-2v13"></path><circle cx="6" cy="18" r="3"></circle><circle cx="18" cy="16" r="3"></circle></svg>';
              }
            }
            const theaterEl = document.getElementById("yt-universal-theater");
            const theaterTitle = document.getElementById("yt-theater-title");
            const theaterSub = document.getElementById("yt-theater-sub");
            if (theaterEl) {
              theaterEl.classList.remove("hidden", "minimized");
              const sizeBtn = document.getElementById("yt-theater-size-btn");
              if (sizeBtn) sizeBtn.textContent = "Mini";
            }
            if (theaterTitle) theaterTitle.textContent = songItem?.title || "YouTube Live Stream";
            if (theaterSub) theaterSub.textContent = `${songItem?.artist || "YouTube"} • ${songItem?.source_platform || "100M+ Catalog"}`;
            if (stageTitle) stageTitle.textContent = songItem?.title || "Track";
            if (stageArtist) stageArtist.textContent = `${songItem?.artist || "Artist"} • ${songItem?.source_platform || "YouTube"}`;
            if (stageExplain) {
              stageExplain.textContent = songItem?.explanation || songItem?.reason || "Matched to your current emotional & language preferences.";
            }

            if (window.YT && window.YT.Player) {
              if (ytPlayer && typeof ytPlayer.loadVideoById === "function") {
                ytPlayer.loadVideoById(videoId);
                startYtTimer();
                armYtWatchdog(songItem);
                syncBottomBarLabels(songItem.title, `${songItem.artist || "YouTube Music"} • Embedded YouTube`, songItem.artwork_url, true);
                return;
              }
              ytPlayer = new window.YT.Player("yt-player-host", {
                width: "100%",
                height: "100%",
                videoId,
                playerVars: {
                  autoplay: 1,
                  controls: 1,
                  rel: 0,
                  playsinline: 1,
                  enablejsapi: 1,
                  origin: window.location.origin,
                  widget_referrer: window.location.href,
                },
                events: {
                  onReady: (ev) => {
                    const volSlider = document.getElementById("player-volume-slider");
                    const gAudio = document.getElementById("global-audio-element");
                    try {
                      ev.target.setVolume(Math.round(parseFloat(volSlider?.value || "0.8") * 100));
                      if (gAudio && gAudio.muted) ev.target.mute();
                      ev.target.playVideo();
                    } catch (_) { }
                    startYtTimer();
                    armYtWatchdog(activeYtSong || songItem);
                  },
                  onStateChange: (ev) => {
                    if (playerMode !== "youtube") return;
                    const curSong = activeYtSong || songItem;
                    if (ev.data === window.YT.PlayerState.PLAYING) {
                      consecutiveSkipCount = 0;
                      if (ytWatchdogTimer) { clearTimeout(ytWatchdogTimer); ytWatchdogTimer = null; }
                      if (stageArtFallback) stageArtFallback.style.display = "flex";
                      syncBottomBarLabels(curSong.title, `${curSong.artist || "YouTube Music"} • Playing`, curSong.artwork_url, true);
                      startYtTimer();
                    } else if (ev.data === window.YT.PlayerState.BUFFERING || ev.data === window.YT.PlayerState.CUED) {
                      if (ytWatchdogTimer) { clearTimeout(ytWatchdogTimer); ytWatchdogTimer = null; }
                    } else if (ev.data === window.YT.PlayerState.PAUSED) {
                      syncBottomBarLabels(curSong.title, `${curSong.artist || "YouTube Music"} • Paused`, curSong.artwork_url, false);
                    } else if (ev.data === window.YT.PlayerState.ENDED) {
                      syncBottomBarLabels(curSong.title, `${curSong.artist || "YouTube Music"} • Ended`, curSong.artwork_url, false);
                      stopYtTimer();
                      const pPrefs = window.AcousticPlayerPrefs || {};
                      if (pPrefs.repeat === "one") {
                        playSongAtQueueIndex(queueIdx);
                      } else if (pPrefs.shuffle && playQueue.length > 1) {
                        let rIdx = queueIdx;
                        while (rIdx === queueIdx) rIdx = Math.floor(Math.random() * playQueue.length);
                        playSongAtQueueIndex(rIdx);
                      } else if (queueIdx + 1 < playQueue.length) {
                        playSongAtQueueIndex(queueIdx + 1);
                      } else if (pPrefs.repeat === "all" && playQueue.length > 0) {
                        playSongAtQueueIndex(0);
                      }
                    }
                  },
                    onError: (ev) => {
                      void tryFallbackCandidate(activeYtSong || songItem, ev?.data);
                    },
          },
                });
            } else {
              ytPendingLoad = { videoId, songItem };
              notify("Loading YouTube IFrame Player...", "info");
            }
          }

          const prevYtReady = window.onYouTubeIframeAPIReady;
          window.onYouTubeIframeAPIReady = function () {
            if (typeof prevYtReady === "function") prevYtReady();
            if (ytPendingLoad && playerMode === "youtube") {
              const pending = ytPendingLoad;
              ytPendingLoad = null;
              loadYouTubeVideo(pending.videoId, pending.songItem);
            }
          };

          function playSongAtQueueIndex(idx) {
            if (idx < 0 || idx >= playQueue.length) return;
            queueIdx = idx;
            renderQueue();
            const s = playQueue[idx];
            if (stageTitle) stageTitle.textContent = s.title || "Track";
            if (stageArtist) stageArtist.textContent = `${s.artist || "Artist"} • ${s.source_platform || "YouTube"}`;
            if (stageExplain) {
              stageExplain.textContent = s.explanation || s.reason || "Matched to your current emotional & language preferences.";
            }

            const gAudio = document.getElementById("global-audio-element");
            if (s.local_audio_url) {
              playerMode = "audio";
              stopYtTimer();
              if (ytPlayer && typeof ytPlayer.stopVideo === "function") {
                try { ytPlayer.stopVideo(); } catch (_) { }
              }
              if (stageArtFallback) stageArtFallback.style.display = "flex";
              if (stageArt) {
                stageArt.innerHTML = s.artwork_url
                  ? `<img src="${escapeHtml(s.artwork_url)}" alt="Cover">`
                  : '<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M9 18V5l12-2v13"></path><circle cx="6" cy="18" r="3"></circle><circle cx="18" cy="16" r="3"></circle></svg>';
              }
              if (typeof window.__acousticPlayLocalAudio === "function") {
                window.__acousticPlayLocalAudio({
                  title: s.title,
                  subtitle: `${s.artist || "Artist"} • ${s.source_platform || "Full Audio"}`,
                  url: s.local_audio_url,
                  artwork: s.artwork_url || "",
                });
              } else if (gAudio) {
                gAudio.src = s.local_audio_url;
                gAudio.play().catch(() => { });
              }
              return;
            }

              if (s.youtube_id) {
                if (gAudio && !gAudio.paused) {
                  try { gAudio.pause(); } catch (_) { }
                }
                playerMode = "youtube";
                ytCandidateList = [{ video_id: s.youtube_id, title: s.title }];
                ytCandidateIdx = 0;
                ytFallbackFetched = false;
                loadYouTubeVideo(s.youtube_id, s);
                if (typeof window.__onAcousticTrackStarted === "function") {
                  void window.__onAcousticTrackStarted(s, s.emotion_context || "");
                }
                if (consentCheckbox && consentCheckbox.checked) {
                  void sendFeedback(s, "play");
                }
                return;
              }

            notify("No playable stream ID available for this track.", "error");
          }

          function playSong(songItem, listOpt = null) {
            if (!songItem) return;
            if (Array.isArray(listOpt) && listOpt.length > 0) {
              playQueue = [...listOpt];
            } else if (!playQueue.some((x) => x.title === songItem.title && (x.youtube_id || "") === (songItem.youtube_id || ""))) {
              playQueue.unshift(songItem);
            }
            const foundIdx = playQueue.findIndex(
              (x) => x.title === songItem.title && (x.youtube_id || "") === (songItem.youtube_id || "")
            );
            playSongAtQueueIndex(foundIdx >= 0 ? foundIdx : 0);
          }

          if (stagePlayBtn) {
            stagePlayBtn.addEventListener("click", () => {
              window.EmotunePlayer.togglePlay();
            });
          }
          if (stagePrevBtn) stagePrevBtn.addEventListener("click", () => window.EmotunePlayer.prev());
          if (stageNextBtn) stageNextBtn.addEventListener("click", () => window.EmotunePlayer.next());

          // Expose clean bridge to app.js persistent bottom player bar
          window.EmotunePlayer = {
            isYoutubeActive: () => playerMode === "youtube",
            playSong,
            onLocalAudioActivated: () => {
              playerMode = "audio";
              stopYtTimer();
              if (ytPlayer && typeof ytPlayer.stopVideo === "function") {
                try { ytPlayer.stopVideo(); } catch (_) { }
              }
              if (stageArtFallback) stageArtFallback.style.display = "flex";
              const theaterEl = document.getElementById("yt-universal-theater");
              if (theaterEl) theaterEl.classList.add("hidden");
            },
            togglePlay: () => {
              if (playerMode === "youtube" && ytPlayer && typeof ytPlayer.getPlayerState === "function") {
                const st = ytPlayer.getPlayerState();
                const cur = playQueue[queueIdx] || { title: stageTitle?.textContent, artist: stageArtist?.textContent };
                if (st === window.YT?.PlayerState?.PLAYING) {
                  ytPlayer.pauseVideo();
                  syncBottomBarLabels(cur.title, cur.artist, cur.artwork_url, false);
                } else {
                  ytPlayer.playVideo();
                  syncBottomBarLabels(cur.title, cur.artist, cur.artwork_url, true);
                }
                return true;
              }
              const gAudio = document.getElementById("global-audio-element");
              if (gAudio && gAudio.src) {
                if (gAudio.paused) gAudio.play().catch(() => { });
                else gAudio.pause();
                return true;
              }
              return false;
            },
            prev: () => {
              if (playQueue.length > 0) {
                const target = queueIdx > 0 ? queueIdx - 1 : playQueue.length - 1;
                playSongAtQueueIndex(target);
                return true;
              }
              return false;
            },
            next: () => {
              if (playQueue.length > 0) {
                const pPrefs = window.AcousticPlayerPrefs || {};
                let target = (queueIdx + 1) % playQueue.length;
                if (pPrefs.repeat === "one") {
                  target = Math.max(0, queueIdx);
                } else if (pPrefs.shuffle && playQueue.length > 1) {
                  target = queueIdx;
                  while (target === queueIdx) target = Math.floor(Math.random() * playQueue.length);
                }
                playSongAtQueueIndex(target);
                return true;
              }
              return false;
            },
            seekPct: (pct) => {
              if (playerMode === "youtube" && ytPlayer && typeof ytPlayer.getDuration === "function") {
                const dur = ytPlayer.getDuration() || 0;
                if (dur > 0) ytPlayer.seekTo((pct / 100) * dur, true);
                return true;
              }
              return false;
            },
            setVolume: (vol, muted) => {
              if (ytPlayer && typeof ytPlayer.setVolume === "function") {
                try {
                  if (muted) ytPlayer.mute();
                  else ytPlayer.unMute();
                  ytPlayer.setVolume(Math.round(vol * 100));
                } catch (_) { }
              }
            },
          };

          async function loadCapabilitiesAndPlaylists() {
            try {
              const res = await fetch("/api/emotune/status");
              const d = await res.json();
              if (!d.success) return;
              const sttPill = document.getElementById("cap-stt-pill");
              const serPill = document.getElementById("cap-ser-pill");
              const ytPill = document.getElementById("cap-yt-pill");
              if (sttPill) {
                sttPill.textContent = d.voice.stt_configured ? "Whisper STT: Ready" : "Whisper STT: Key Unset";
                sttPill.classList.toggle("ready", Boolean(d.voice.stt_configured));
              }
              if (serPill) {
                serPill.textContent = d.voice.ser_neural_ready ? "Voice SER: Neural + Prosody" : "Voice SER: Acoustic Prosody";
                serPill.classList.add("ready");
              }
              if (ytPill) {
                ytPill.textContent = d.youtube.youtube_data_api_configured ? "YouTube Data API v3: Active" : "YouTube IFrame + OEmbed Ready";
                ytPill.classList.add("ready");
              }
              if (Array.isArray(d.playlists)) {
                playlists = d.playlists;
                renderPlaylists();
              }
            } catch (_) { }
          }

          drawIdleWave();
          void loadCapabilitiesAndPlaylists();

          const thSizeBtn = document.getElementById("yt-theater-size-btn");
          const thHideBtn = document.getElementById("yt-theater-hide-btn");
          const thEl = document.getElementById("yt-universal-theater");
          if (thSizeBtn && thEl) {
            thSizeBtn.addEventListener("click", () => {
              const isMin = thEl.classList.toggle("minimized");
              thSizeBtn.textContent = isMin ? "Expand" : "Mini";
            });
          }
          if (thHideBtn && thEl) {
            thHideBtn.addEventListener("click", () => {
              thEl.classList.add("hidden");
              if (ytPlayer && typeof ytPlayer.pauseVideo === "function") {
                try { ytPlayer.pauseVideo(); } catch (_) { }
              }
            });
          }
        });
})();
