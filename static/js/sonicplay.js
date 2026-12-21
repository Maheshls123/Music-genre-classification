/**
 * SONICPLAY — Voice-Activated Music Analysis ("HEY SONICPLAY")
 * Implements the 6-state hands-free voice-activated audio analysis pipeline:
 *   IDLE ("Say HEY SONICPLAY to begin.")
 *   -> WAKE_DETECTED ("Hey! I'm listening.")
 *   -> RECORDING ("Listening..." + live waveform + duration)
 *   -> SILENCE_DETECTED ("Looks like you're finished..." + configurable 2-3s countdown)
 *   -> ANALYZING ("Analyzing your audio...")
 *   -> RESULTS (Genre, Mood, BPM, Instruments, Vocals/Language, Honest Speech Handling)
 *
 * Wake-word monitoring and audio recording run in strictly separate states.
 * Audio hardware is released immediately when stopped, muted, or tab-hidden.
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
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }

  function encodeWavBlob(floatSamples, sampleRate) {
    const n = floatSamples.length;
    const buffer = new ArrayBuffer(44 + n * 2);
    const v = new DataView(buffer);
    const ws = (off, str) => {
      for (let i = 0; i < str.length; i++) v.setUint8(off + i, str.charCodeAt(i));
    };
    ws(0, "RIFF");
    v.setUint32(4, 36 + n * 2, true);
    ws(8, "WAVE");
    ws(12, "fmt ");
    v.setUint32(16, 16, true);
    v.setUint16(20, 1, true);
    v.setUint16(22, 1, true);
    v.setUint32(24, sampleRate, true);
    v.setUint32(28, sampleRate * 2, true);
    v.setUint16(32, 2, true);
    v.setUint16(34, 16, true);
    ws(36, "data");
    v.setUint32(40, n * 2, true);
    let offset = 44;
    for (let i = 0; i < n; i++, offset += 2) {
      const s = Math.max(-1, Math.min(1, floatSamples[i]));
      v.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  function toast(msg, type = "info") {
    if (typeof window.AcousticToast === "function") window.AcousticToast(msg, type);
  }

  const WAKE_REGEX = /\b(hey\s+sonic\s*play|a\s+sonic\s*play|sonic\s*play|hey\s+sony\s*play)\b/i;

  document.addEventListener("DOMContentLoaded", () => {
    const stageCard = document.getElementById("sonicplay-stage-card");
    if (!stageCard) return;

    const headerPill = document.getElementById("sonicplay-header-pill");
    const headerPillText = document.getElementById("sonicplay-header-pill-text");
    const wakeToggleBtn = document.getElementById("sp-wake-toggle-btn");
    const manualRecordBtn = document.getElementById("sp-manual-rec-btn");
    const stopBtn = document.getElementById("sp-stop-btn");
    const silenceSelect = document.getElementById("sp-silence-select");

    const statePill = document.getElementById("sp-state-pill");
    const headlineEl = document.getElementById("sp-state-headline");
    const sublineEl = document.getElementById("sp-state-subline");
    const timerEl = document.getElementById("sp-rec-timer");
    const countdownBarWrap = document.getElementById("sp-countdown-wrap");
    const countdownBar = document.getElementById("sp-countdown-bar");
    const countdownLabel = document.getElementById("sp-countdown-label");
    const vadMeterFill = document.getElementById("sp-vad-fill");
    const waveCanvas = document.getElementById("sp-waveform-canvas");
    const micOrbitEl = document.getElementById("sp-mic-orbit");
    const analyzingOrbitEl = document.getElementById("sp-analyzing-orbit");
    const capsBadge = document.getElementById("sp-caps-badge");
    const noticeBanner = document.getElementById("sp-notice-banner");
    const resultsPanel = document.getElementById("sp-results-panel");

    let uiState = "IDLE"; // IDLE | WAKE_DETECTED | RECORDING | SILENCE_DETECTED | ANALYZING | RESULTS
    let wakeEnabled = false;
    let recognition = null;
    let speechRecRestartTimer = null;
    let wakeLockCooldown = false;

    let audioCtx = null;
    let mediaStream = null;
    let sourceNode = null;
    let analyserNode = null;
    let processorNode = null;
    let waveRaf = null;
    let recordedChunks = [];
    let recordedSampleRate = 16000;
    let isSessionActive = false;

    let recStartMs = 0;
    let vadLoopHandle = null;
    let noiseSamplesDb = [];
    let noiseFloorDb = -52;
    let hasHeardSpeech = false;
    let lastSoundMs = 0;
    let silenceStartMs = 0;
    let lastAudioRmsDb = -60;
    let lastAnalysisResult = null;

    const SpeechRecCtor = window.SpeechRecognition || window.webkitSpeechRecognition || null;

    function getSilenceLimitMs() {
      const val = Number(silenceSelect ? silenceSelect.value : 2500);
      return Math.max(1500, Math.min(5000, isNaN(val) ? 2500 : val));
    }

    function showNotice(msg, isError = false) {
      if (!noticeBanner) return;
      if (!msg) {
        noticeBanner.style.display = "none";
        noticeBanner.textContent = "";
        return;
      }
      noticeBanner.textContent = msg;
      noticeBanner.classList.toggle("error", Boolean(isError));
      noticeBanner.style.display = "block";
    }

    function setVisualState(nextState, detailText = "") {
      uiState = nextState;
      stageCard.dataset.spState = nextState;

      if (statePill) statePill.textContent = nextState.replace(/_/g, " ");
      if (micOrbitEl) micOrbitEl.style.display = nextState === "ANALYZING" ? "none" : "flex";
      if (analyzingOrbitEl) analyzingOrbitEl.style.display = nextState === "ANALYZING" ? "flex" : "none";
      if (countdownBarWrap) countdownBarWrap.style.display = nextState === "SILENCE_DETECTED" ? "block" : "none";

      if (headerPillText) {
        headerPillText.textContent = wakeEnabled
          ? (nextState === "RECORDING" ? "SonicPlay: Listening..." : 'Say "HEY SONICPLAY"')
          : "SonicPlay Voice";
      }
      if (headerPill) {
        headerPill.classList.toggle("active", wakeEnabled || nextState === "RECORDING" || nextState === "WAKE_DETECTED");
      }

      if (nextState === "IDLE") {
        if (headlineEl) headlineEl.textContent = 'Say "HEY SONICPLAY" to begin.';
        if (sublineEl) {
          sublineEl.textContent = detailText || (
            wakeEnabled
              ? "Wake-word monitor active in this foreground tab. Waiting cleanly without recording audio."
              : 'Enable "HEY SONICPLAY" hands-free monitoring or click Capture Now.'
          );
        }
        if (timerEl) timerEl.textContent = "0:00";
        if (vadMeterFill) vadMeterFill.style.width = "0%";
        drawIdleWave();
      } else if (nextState === "WAKE_DETECTED") {
        if (headlineEl) headlineEl.textContent = "Hey! I'm listening.";
        if (sublineEl) sublineEl.textContent = "Wake phrase detected — opening dedicated audio capture (wake phrase excluded)...";
      } else if (nextState === "RECORDING") {
        if (headlineEl) headlineEl.textContent = "Listening...";
        if (sublineEl) sublineEl.textContent = detailText || "Speak naturally or play music. Auto-stops cleanly after silence.";
      } else if (nextState === "SILENCE_DETECTED") {
        if (headlineEl) headlineEl.textContent = "Looks like you're finished...";
        if (sublineEl) sublineEl.textContent = detailText || "Pause detected — keep speaking to continue, or wait for auto-analysis.";
      } else if (nextState === "ANALYZING") {
        if (headlineEl) headlineEl.textContent = "Analyzing your audio...";
        if (sublineEl) sublineEl.textContent = "Running AudioSet AST, CLAP Mood, Librosa DSP, PyTorch CNN & Speech ID...";
        if (vadMeterFill) vadMeterFill.style.width = "0%";
      } else if (nextState === "RESULTS") {
        if (headlineEl) headlineEl.textContent = detailText || "Analysis Complete";
        if (sublineEl) sublineEl.textContent = 'Review your results below or say "HEY SONICPLAY" for another clip.';
      }
    }

    function drawIdleWave() {
      if (!waveCanvas) return;
      const ctx = waveCanvas.getContext("2d");
      const w = waveCanvas.width;
      const h = waveCanvas.height;
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = "rgba(8, 10, 16, 0.45)";
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = wakeEnabled ? "rgba(100, 210, 255, 0.45)" : "rgba(255, 255, 255, 0.16)";
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      for (let x = 0; x <= w; x += 8) {
        const y = h / 2 + Math.sin(x * 0.035) * (wakeEnabled ? 6 : 3);
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }

    function drawLiveWave() {
      if (!waveCanvas || !analyserNode) return;
      const ctx = waveCanvas.getContext("2d");
      const w = waveCanvas.width;
      const h = waveCanvas.height;
      const data = new Uint8Array(analyserNode.frequencyBinCount);

      const render = () => {
        if (!analyserNode) return;
        analyserNode.getByteTimeDomainData(data);
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = "rgba(8, 10, 16, 0.45)";
        ctx.fillRect(0, 0, w, h);

        const g = ctx.createLinearGradient(0, 0, w, 0);
        g.addColorStop(0, "#64d2ff");
        g.addColorStop(0.5, "#bf5af2");
        g.addColorStop(1, "#fa2d48");
        ctx.strokeStyle = g;
        ctx.lineWidth = 2.6;
        ctx.beginPath();
        const step = w / data.length;
        let x = 0;
        for (let i = 0; i < data.length; i++) {
          const y = ((data[i] / 128.0) * h) / 2;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
          x += step;
        }
        ctx.stroke();
        waveRaf = requestAnimationFrame(render);
      };
      waveRaf = requestAnimationFrame(render);
    }

    function stopWakeListener() {
      if (speechRecRestartTimer) {
        clearTimeout(speechRecRestartTimer);
        speechRecRestartTimer = null;
      }
      if (recognition) {
        try {
          recognition.onresult = null;
          recognition.onerror = null;
          recognition.onend = null;
          recognition.stop();
        } catch (_) { }
        recognition = null;
      }
    }

    function releaseRecordingMic() {
      if (waveRaf) {
        cancelAnimationFrame(waveRaf);
        waveRaf = null;
      }
      if (vadLoopHandle) {
        clearInterval(vadLoopHandle);
        vadLoopHandle = null;
      }
      if (processorNode) {
        try { processorNode.disconnect(); } catch (_) { }
        processorNode = null;
      }
      if (sourceNode) {
        try { sourceNode.disconnect(); } catch (_) { }
        sourceNode = null;
      }
      analyserNode = null;
      if (mediaStream) {
        mediaStream.getTracks().forEach((tr) => tr.stop());
        mediaStream = null;
      }
      if (audioCtx) {
        try { audioCtx.close(); } catch (_) { }
        audioCtx = null;
      }
      isSessionActive = false;
      if (stopBtn) stopBtn.disabled = true;
      if (manualRecordBtn) manualRecordBtn.disabled = false;
    }

    function startWakeListener() {
      if (!wakeEnabled || isSessionActive || document.visibilityState === "hidden") return;
      if (!SpeechRecCtor) {
        showNotice(
          "Continuous browser wake-word detection requires Chrome or Edge Web Speech API. Use 'Capture Now' in this browser for full VAD & AI music analysis.",
          false
        );
        wakeEnabled = false;
        if (wakeToggleBtn) wakeToggleBtn.textContent = 'Enable "HEY SONICPLAY"';
        setVisualState("IDLE");
        return;
      }

      stopWakeListener();
      try {
        recognition = new SpeechRecCtor();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = "en-US";

        recognition.onresult = (event) => {
          if (!wakeEnabled || isSessionActive || wakeLockCooldown) return;
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const phrase = (event.results[i][0]?.transcript || "").trim();
            if (WAKE_REGEX.test(phrase)) {
              wakeLockCooldown = true;
              setTimeout(() => { wakeLockCooldown = false; }, 2200);
              onWakeWordDetected();
              return;
            }
          }
        };

        recognition.onerror = (ev) => {
          if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
            wakeEnabled = false;
            stopWakeListener();
            if (wakeToggleBtn) wakeToggleBtn.textContent = 'Enable "HEY SONICPLAY"';
            showNotice("Microphone permission was denied. Allow mic access in browser settings and retry.", true);
            setVisualState("IDLE", "Microphone permission denied.");
            return;
          }
          if (ev.error === "audio-capture") {
            showNotice("No active microphone device found.", true);
          }
        };

        recognition.onend = () => {
          recognition = null;
          if (wakeEnabled && !isSessionActive && document.visibilityState === "visible" && uiState !== "ANALYZING") {
            speechRecRestartTimer = setTimeout(() => startWakeListener(), 350);
          }
        };

        recognition.start();
        if (uiState !== "RESULTS") setVisualState("IDLE");
      } catch (err) {
        showNotice(`Wake listener unavailable: ${err.message}`, true);
      }
    }

    function onWakeWordDetected() {
      if (isSessionActive || uiState === "WAKE_DETECTED" || uiState === "RECORDING" || uiState === "ANALYZING") {
        return;
      }
      showNotice("");
      // Strictly separate wake listener from recording capture
      stopWakeListener();
      setVisualState("WAKE_DETECTED");
      // Short 450ms guard so "HEY SONICPLAY" finishes and is NOT included in the captured audio
      setTimeout(() => {
        if (uiState === "WAKE_DETECTED") {
          void beginRecordingSession("wake_word");
        }
      }, 450);
    }

    async function beginRecordingSession(triggerSource = "manual") {
      if (isSessionActive) return;
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        showNotice("Microphone capture requires HTTPS or localhost in a supported browser.", true);
        setVisualState("IDLE", "Browser mediaDevices unsupported.");
        return;
      }

      stopWakeListener();
      releaseRecordingMic();
      isSessionActive = true;
      showNotice("");
      recordedChunks = [];
      noiseSamplesDb = [];
      noiseFloorDb = -52;
      hasHeardSpeech = false;
      silenceStartMs = 0;

      try {
        mediaStream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        const Ctx = window.AudioContext || window.webkitAudioContext;
        audioCtx = new Ctx();
        recordedSampleRate = audioCtx.sampleRate || 44100;
        sourceNode = audioCtx.createMediaStreamSource(mediaStream);
        analyserNode = audioCtx.createAnalyser();
        analyserNode.fftSize = 1024;
        processorNode = audioCtx.createScriptProcessor(4096, 1, 1);

        processorNode.onaudioprocess = (ev) => {
          const buf = ev.inputBuffer.getChannelData(0);
          recordedChunks.push(new Float32Array(buf));
          let sumSq = 0;
          for (let i = 0; i < buf.length; i++) sumSq += buf[i] * buf[i];
          const rms = Math.sqrt(sumSq / Math.max(1, buf.length));
          lastAudioRmsDb = 20 * Math.log10(Math.max(rms, 1e-6));
        };

        sourceNode.connect(analyserNode);
        analyserNode.connect(processorNode);
        processorNode.connect(audioCtx.destination);

        recStartMs = Date.now();
        lastSoundMs = recStartMs;
        if (stopBtn) stopBtn.disabled = false;
        if (manualRecordBtn) manualRecordBtn.disabled = true;

        setVisualState("RECORDING");
        drawLiveWave();

        vadLoopHandle = setInterval(() => {
          const now = Date.now();
          const elapsedMs = now - recStartMs;
          if (timerEl) timerEl.textContent = formatSec(elapsedMs / 1000);

          // Calibrate room noise during initial 380ms
          if (elapsedMs <= 380) {
            noiseSamplesDb.push(lastAudioRmsDb);
            if (noiseSamplesDb.length > 0) {
              const avgNoise = noiseSamplesDb.reduce((a, b) => a + b, 0) / noiseSamplesDb.length;
              noiseFloorDb = Math.max(-62, Math.min(-34, avgNoise));
            }
          }

          const vadPct = Math.max(0, Math.min(100, Math.round(((lastAudioRmsDb + 60) / 50) * 100)));
          if (vadMeterFill) vadMeterFill.style.width = `${vadPct}%`;

          const speechThreshDb = Math.max(-44, noiseFloorDb + 8.5);
          const isSpeakingNow = lastAudioRmsDb >= speechThreshDb;

          if (isSpeakingNow) {
            hasHeardSpeech = true;
            lastSoundMs = now;
            if (silenceStartMs !== 0) {
              silenceStartMs = 0;
              setVisualState("RECORDING", "Sound resumed — continuing capture...");
            }
          } else if (hasHeardSpeech) {
            const quietFor = now - lastSoundMs;
            const limitMs = getSilenceLimitMs();
            if (quietFor >= 450) {
              if (silenceStartMs === 0) silenceStartMs = now;
              const countdownMs = now - silenceStartMs;
              const remainingSec = Math.max(0, (limitMs - countdownMs) / 1000);
              const pct = Math.min(100, (countdownMs / limitMs) * 100);
              if (uiState !== "SILENCE_DETECTED") {
                setVisualState("SILENCE_DETECTED");
              }
              if (countdownBar) countdownBar.style.width = `${pct.toFixed(0)}%`;
              if (countdownLabel) countdownLabel.textContent = `Stopping in ${remainingSec.toFixed(1)}s...`;
              if (countdownMs >= limitMs) {
                void finalizeAndAnalyzeRecording(triggerSource);
                return;
              }
            }
          } else if (elapsedMs >= 9500) {
            // Heard no speech at all after 9.5s -> abort cleanly without unnecessary upload
            abortEmptyRecording("No audio detected after activation. Returning to idle.");
            return;
          }

          // Safety upper limit: 35 seconds max capture
          if (elapsedMs >= 35000) {
            void finalizeAndAnalyzeRecording(triggerSource);
          }
        }, 120);
      } catch (err) {
        releaseRecordingMic();
        const denied = err.name === "NotAllowedError" || err.name === "PermissionDeniedError";
        showNotice(
          denied
            ? "Microphone permission denied. Enable microphone access for this site and try again."
            : `Could not open microphone: ${err.message}`,
          true
        );
        setVisualState("IDLE");
        if (wakeEnabled && !denied) startWakeListener();
      }
    }

    function abortEmptyRecording(msg) {
      releaseRecordingMic();
      recordedChunks = [];
      showNotice(msg, false);
      setVisualState("IDLE");
      if (wakeEnabled) startWakeListener();
    }

    async function finalizeAndAnalyzeRecording(triggerSource = "wake_word") {
      const chunksCopy = recordedChunks;
      const sr = recordedSampleRate || 44100;
      const heard = hasHeardSpeech;
      releaseRecordingMic();
      recordedChunks = [];

      const totalSamples = chunksCopy.reduce((acc, c) => acc + c.length, 0);
      if (!heard || totalSamples < sr * 0.5) {
        showNotice("Recording was empty or too short (<0.5s). No audio uploaded.", false);
        setVisualState("IDLE");
        if (wakeEnabled) startWakeListener();
        return;
      }

      const merged = new Float32Array(totalSamples);
      let off = 0;
      for (const ch of chunksCopy) {
        merged.set(ch, off);
        off += ch.length;
      }
      const wavBlob = encodeWavBlob(merged, sr);

      setVisualState("ANALYZING");
      try {
        const fd = new FormData();
        fd.append("audio", wavBlob, "sonicplay_capture.wav");
        fd.append("trigger_source", triggerSource);
        const res = await fetch("/api/sonicplay/analyze", { method: "POST", body: fd });
        const data = await res.json();
        if (!data.success) throw new Error(data.error || "Analysis failed.");
        renderSonicPlayResults(data);
        setVisualState("RESULTS", data.classification_badge || "Analysis Complete");
      } catch (err) {
        showNotice(err.message, true);
        setVisualState("IDLE", "Ready to try again.");
      } finally {
        if (wakeEnabled) startWakeListener();
      }
    }

    function renderSonicPlayResults(d) {
      lastAnalysisResult = d;
      if (!resultsPanel) return;
      resultsPanel.style.display = "block";

      const isSpeech = d.content_type === "speech";
      const g = d.genre || {};
      const m = d.mood || {};
      const t = d.tempo_rhythm || {};
      const v = d.vocals || {};
      const ac = d.audio_characteristics || {};
      const insts = Array.isArray(d.instruments) ? d.instruments : [];

      const instHtml = insts.length
        ? insts
            .map((it) => `<span class="sp-chip">${escapeHtml(it.name)} <strong>${it.confidence}%</strong></span>`)
            .join("")
        : `<span style="font-size:12px; color:#8e8e93;">No prominent distinct instruments detected with high certainty.</span>`;

      const genreBars = (g.top_candidates || [])
        .map((c) => `
          <div class="emotune-prob-row">
            <span>${escapeHtml(c.genre)}</span>
            <div class="emotune-prob-track"><div class="emotune-prob-fill" style="width:${Math.min(100, c.confidence_pct)}%"></div></div>
            <span style="text-align:right; color:#c7c7cc;">${c.confidence_pct}%</span>
          </div>`)
        .join("");

      const moodBars = (m.breakdown || [])
        .map((c) => `
          <div class="emotune-prob-row">
            <span>${escapeHtml(c.mood)}</span>
            <div class="emotune-prob-track"><div class="emotune-prob-fill" style="width:${Math.min(100, c.confidence_pct)}%; background:linear-gradient(90deg,#64d2ff,#bf5af2);"></div></div>
            <span style="text-align:right; color:#c7c7cc;">${c.confidence_pct}%</span>
          </div>`)
        .join("");

      resultsPanel.innerHTML = `
        <div class="sp-results-head">
          <div>
            <span class="sp-content-pill ${isSpeech ? "speech" : "music"}">${escapeHtml(d.classification_badge)}</span>
            <span style="font-size:12px; color:#a1a1aa; margin-left:8px;">Duration ${d.duration_sec}s &bull; ${escapeHtml(d.retention)}</span>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            ${d.recommended_query ? `<button type="button" class="btn-primary" id="sp-play-matched-btn" style="padding:8px 14px; font-size:12px;">Play Matching YouTube Song</button>` : ""}
            <button type="button" class="action-pill-btn" id="sp-capture-again-btn" style="padding:8px 12px; font-size:12px;">Capture Another Clip</button>
          </div>
        </div>
        ${d.honesty_note ? `<div class="emotune-alert-banner" style="display:block; margin-bottom:14px;">${escapeHtml(d.honesty_note)}</div>` : ""}

        <div class="sp-results-grid">
          <div class="emotune-stat-tile">
            <span class="emotune-stat-label">${isSpeech ? "Classification" : "Music Genre & Style"}</span>
            <strong class="emotune-stat-val">${escapeHtml(g.primary || "Undetermined")}</strong>
            <span class="emotune-stat-sub">${escapeHtml(g.category || "")}${g.confidence_pct != null ? ` &bull; ${g.confidence_pct}% confidence` : ""}</span>
          </div>
          <div class="emotune-stat-tile">
            <span class="emotune-stat-label">Emotional Tone &amp; Mood</span>
            <strong class="emotune-stat-val">${escapeHtml(m.primary || "Neutral")}</strong>
            <span class="emotune-stat-sub">${m.confidence_pct != null ? `${m.confidence_pct}% (${escapeHtml(m.model || "")})` : escapeHtml(m.model || "")}</span>
          </div>
          <div class="emotune-stat-tile">
            <span class="emotune-stat-label">${isSpeech ? "Speech Cadence" : "Tempo & Key"}</span>
            <strong class="emotune-stat-val">${t.bpm != null ? `${t.bpm} BPM` : (t.cadence_onsets_per_sec ? `${t.cadence_onsets_per_sec} syll/sec` : "—")}</strong>
            <span class="emotune-stat-sub">${escapeHtml(t.key || t.bpm_note || t.energy_label || "")}</span>
          </div>
          <div class="emotune-stat-tile">
            <span class="emotune-stat-label">Vocals &amp; Language</span>
            <strong class="emotune-stat-val">${escapeHtml(v.language || "Instrumental")}</strong>
            <span class="emotune-stat-sub">${escapeHtml(v.type || "")}${v.pitch_hz ? ` &bull; ~${v.pitch_hz} Hz` : ""}</span>
          </div>
        </div>

        <div class="sp-detail-two-col">
          <div class="emotune-panel">
            <div class="emotune-field-label">Detected Musical Instruments &amp; Vocal Presence</div>
            <div class="sp-chip-row">${instHtml}</div>
            ${v.transcript ? `
              <div style="margin-top:12px;">
                <div class="emotune-field-label">Recognized Words / Lyrics (${escapeHtml(v.stt_backend || "Whisper")})</div>
                <div style="padding:10px 12px; border-radius:10px; background:rgba(255,255,255,0.04); font-size:13px; color:#f5f5f7;">"${escapeHtml(v.transcript)}"</div>
              </div>` : ""}
            <div style="margin-top:12px; font-size:12px; color:#a1a1aa; line-height:1.6;">
              Loudness: <strong style="color:#fff;">${ac.rms_db ?? "—"} dBFS</strong> &bull;
              Spectral Brightness: <strong style="color:#fff;">${ac.spectral_centroid_hz ?? "—"} Hz</strong> (${escapeHtml(ac.brightness_label || "")}) &bull;
              H/P Ratio: <strong style="color:#fff;">${ac.harmonic_percussive_ratio ?? "—"}</strong> &bull;
              AST Music ${ac.music_probability_pct ?? 0}% / Speech ${ac.speech_probability_pct ?? 0}%
            </div>
          </div>
          <div class="emotune-panel">
            <div class="emotune-field-label">${isSpeech ? "Voice Emotion Distribution" : "Genre & Mood Distributions"}</div>
            ${genreBars ? `<div style="margin-bottom:10px;">${genreBars}</div>` : ""}
            <div>${moodBars || '<span style="font-size:12px; color:#8e8e93;">No mood distribution available.</span>'}</div>
          </div>
        </div>
      `;

      const playMatchedBtn = document.getElementById("sp-play-matched-btn");
      if (playMatchedBtn) {
        playMatchedBtn.addEventListener("click", async () => {
          playMatchedBtn.disabled = true;
          playMatchedBtn.textContent = "Searching YouTube...";
          try {
            const prefs = d.suggested_preferences || {
              preferred_language: (v.language_reliable && v.language) ? v.language : "English",
              emotional_state: (m.primary || "Calm").split("&")[0].trim(),
              experience: "General relaxation",
              desired_outcome: "Relax",
            };
            const recRes = await fetch("/api/emotune/recommend", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                preferences: { ...prefs, requested_song: d.recommended_query },
                limit: 8,
              }),
            });
            const rd = await recRes.json();
            const pick = rd.auto_pick || (rd.recommendations && rd.recommendations[0]);
            if (pick && window.EmotunePlayer) {
              window.EmotunePlayer.playSong(pick, rd.recommendations);
              toast(`Playing matched track: "${pick.title}"`, "success");
            } else {
              toast("No matching available track found right now.", "info");
            }
          } catch (e) {
            toast(e.message, "error");
          } finally {
            playMatchedBtn.disabled = false;
            playMatchedBtn.textContent = "Play Matching YouTube Song";
          }
        });
      }

      const capAgainBtn = document.getElementById("sp-capture-again-btn");
      if (capAgainBtn) {
        capAgainBtn.addEventListener("click", () => void beginRecordingSession("manual"));
      }
    }

    if (wakeToggleBtn) {
      wakeToggleBtn.addEventListener("click", () => {
        wakeEnabled = !wakeEnabled;
        if (wakeEnabled) {
          wakeToggleBtn.textContent = 'Disable "HEY SONICPLAY"';
          wakeToggleBtn.classList.add("primary");
          showNotice("");
          startWakeListener();
          setVisualState("IDLE");
          toast('Hands-free monitor active: say "HEY SONICPLAY".', "success");
        } else {
          wakeToggleBtn.textContent = 'Enable "HEY SONICPLAY"';
          wakeToggleBtn.classList.remove("primary");
          stopWakeListener();
          if (isSessionActive) releaseRecordingMic();
          setVisualState("IDLE", "Hands-free wake listener stopped & microphone released.");
        }
      });
    }

    if (headerPill) {
      headerPill.addEventListener("click", () => {
        const spNav = document.querySelector('.nav-link[data-page="sonicplay"]');
        if (spNav) spNav.click();
      });
    }

    if (manualRecordBtn) {
      manualRecordBtn.addEventListener("click", () => void beginRecordingSession("manual"));
    }

    if (stopBtn) {
      stopBtn.addEventListener("click", () => {
        if (isSessionActive) void finalizeAndAnalyzeRecording("manual");
      });
    }

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        stopWakeListener();
        if (isSessionActive) {
          abortEmptyRecording("Tab moved to background — microphone released for privacy.");
        } else if (wakeEnabled) {
          setVisualState("IDLE", "Wake listener paused while browser tab is inactive.");
        }
      } else if (document.visibilityState === "visible" && wakeEnabled && !isSessionActive) {
        startWakeListener();
      }
    });

    async function loadCapabilities() {
      try {
        const res = await fetch("/api/sonicplay/status");
        const d = await res.json();
        if (d.success && d.capabilities && capsBadge) {
          const c = d.capabilities;
          const readyCount = [c.ast_audioset_ready, c.genre_cnn_ready, c.clap_mood_ready, c.stt_ready].filter(Boolean).length;
          capsBadge.textContent = `${readyCount}/4 AI Models Active (AST + CNN + CLAP + Whisper)`;
        }
      } catch (_) { }
    }

    setVisualState("IDLE");
    void loadCapabilities();
  });
})();
