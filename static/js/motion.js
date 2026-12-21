/**
 * ACOUSTICAI LAB — EPIC.NET-INSPIRED MOTION CONTROLLER
 * Modular, accessible, performance-first motion primitives for Vanilla JS + Chart.js.
 */
(function (window, document) {
  "use strict";

  const REDUCED_QUERY = window.matchMedia
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : { matches: false };

  function prefersReduced() {
    return Boolean(REDUCED_QUERY && REDUCED_QUERY.matches);
  }

  // Flag document early so progressive scroll reveals can operate cleanly
  if (!prefersReduced()) {
    document.documentElement.classList.add("motion-ready");
  }

  // Pause non-essential CSS animations automatically when browser tab is hidden
  document.addEventListener("visibilitychange", () => {
    document.body.classList.toggle("app-tab-hidden", document.hidden);
  });

  // 1. Epic Split-Text Clipped Word Reveal (Accessible & Selectable)
  function splitWordsReveal(el, staggerMs = 34) {
    if (!el || el.classList.contains("split-applied")) return el;
    const rawText = (el.textContent || "").trim();
    if (!rawText) return el;

    if (!el.getAttribute("aria-label")) {
      el.setAttribute("aria-label", rawText);
    }

    if (prefersReduced()) {
      el.classList.add("split-applied", "is-revealed");
      return el;
    }

    const words = rawText.split(/\s+/);
    el.textContent = "";
    words.forEach((word, idx) => {
      const clip = document.createElement("span");
      clip.className = "epic-word-clip";
      clip.setAttribute("aria-hidden", "true");

      const inner = document.createElement("span");
      inner.className = "epic-word-inner";
      inner.style.transitionDelay = `${Math.min(idx * staggerMs, 420)}ms`;
      inner.textContent = word;

      clip.appendChild(inner);
      el.appendChild(clip);
      if (idx < words.length - 1) {
        el.appendChild(document.createTextNode(" "));
      }
    });

    el.classList.add("split-applied");
    return el;
  }

  function revealNow(el) {
    if (!el) return;
    requestAnimationFrame(() => {
      el.classList.add("is-revealed");
    });
  }

  // 2. Single Shared IntersectionObserver for Scroll Reveals (Play Once)
  let sharedObserver = null;
  function getObserver() {
    if (sharedObserver || typeof IntersectionObserver === "undefined") return sharedObserver;
    sharedObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-revealed");
            sharedObserver.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08, rootMargin: "0px 0px -24px 0px" }
    );
    return sharedObserver;
  }

  function observeScrollReveals(scopeEl = document) {
    const targets = scopeEl.querySelectorAll(".scroll-reveal, .epic-reveal");
    if (!targets.length) return;

    targets.forEach((el) => {
      if (el.classList.contains("epic-reveal")) {
        splitWordsReveal(el);
      }
      if (prefersReduced() || typeof IntersectionObserver === "undefined") {
        el.classList.add("is-revealed");
      } else {
        getObserver().observe(el);
      }
    });
  }

  // 3. Sliding Sidebar Navigation Indicator
  function updateNavIndicator(activeLink) {
    const indicator = document.getElementById("nav-active-indicator");
    const navContainer = document.querySelector(".nav-menu");
    if (!indicator || !navContainer || !activeLink) return;

    const topOffset = activeLink.offsetTop + Math.max(0, (activeLink.offsetHeight - 22) / 2);
    indicator.style.height = "22px";
    indicator.style.transform = `translate3d(0, ${Math.round(topOffset)}px, 0)`;
    indicator.style.opacity = "1";
  }

  // 4. Restrained Desktop Hero Pointer Parallax
  function bindHeroPointerParallax() {
    const hero = document.querySelector(".hero-banner");
    if (!hero || prefersReduced()) return;
    const finePointer = window.matchMedia && window.matchMedia("(pointer: fine)").matches;
    if (!finePointer) return;

    let rafId = null;
    let targetX = 0;
    let targetY = 0;

    hero.addEventListener("mousemove", (e) => {
      const rect = hero.getBoundingClientRect();
      const nx = (e.clientX - rect.left) / Math.max(1, rect.width) - 0.5;
      const ny = (e.clientY - rect.top) / Math.max(1, rect.height) - 0.5;
      targetX = Math.max(-8, Math.min(8, nx * 16));
      targetY = Math.max(-6, Math.min(6, ny * 12));

      if (!rafId) {
        rafId = requestAnimationFrame(() => {
          hero.style.setProperty("--hero-px", `${targetX.toFixed(1)}px`);
          hero.style.setProperty("--hero-py", `${targetY.toFixed(1)}px`);
          rafId = null;
        });
      }
    });

    hero.addEventListener("mouseleave", () => {
      hero.style.setProperty("--hero-px", "0px");
      hero.style.setProperty("--hero-py", "0px");
    });
  }

  // 5. Header Scroll Elevation (rAF-throttled)
  function bindHeaderScrollShadow() {
    const scroller = document.querySelector(".content-body");
    const header = document.querySelector(".top-header");
    if (!scroller || !header) return;
    let ticking = false;
    scroller.addEventListener(
      "scroll",
      () => {
        if (ticking) return;
        ticking = true;
        requestAnimationFrame(() => {
          header.classList.toggle("is-scrolled", scroller.scrollTop > 12);
          ticking = false;
        });
      },
      { passive: true }
    );
  }

  // 6. Chart.js Motion Presets (Respects reduced-motion & avoids blocking renders)
  function applyChartPreset(config) {
    if (!config || typeof config !== "object") return config;
    config.options = config.options || {};

    if (prefersReduced()) {
      config.options.animation = false;
      return config;
    }

    if (config.options.animation === false) {
      return config;
    }

    const baseAnim = typeof config.options.animation === "object" ? config.options.animation : {};
    config.options.animation = {
      duration: baseAnim.duration || 560,
      easing: baseAnim.easing || "easeOutQuart",
      ...baseAnim
    };
    return config;
  }

  // 7. Masked Spectrogram Wipe Reveal Helper
  function revealMaskedImage(imgEl) {
    if (!imgEl) return;
    imgEl.classList.add("spec-wipe-reveal");
    if (imgEl.complete && imgEl.naturalWidth > 0) {
      requestAnimationFrame(() => imgEl.classList.add("is-loaded"));
    } else {
      imgEl.classList.remove("is-loaded");
      imgEl.addEventListener(
        "load",
        () => requestAnimationFrame(() => imgEl.classList.add("is-loaded")),
        { once: true }
      );
    }
  }

  // 8. Skeleton Card Builder
  function renderSkeletonCards(container, count = 6, lineCount = 3) {
    if (!container) return;
    const lines = Array.from({ length: lineCount }, (_, idx) => {
      const w = idx === 0 ? "58%" : idx === 1 ? "88%" : "68%";
      const h = idx === 0 ? "12px" : "10px";
      return `<div class="skeleton-line" style="width:${w};height:${h};"></div>`;
    }).join("");

    container.innerHTML = `<div class="skeleton-card-grid" aria-busy="true" aria-label="Loading content">${Array.from(
      { length: count },
      () => `<div class="skeleton-card-item">${lines}</div>`
    ).join("")}</div>`;
  }

  // 9. Genuine 9-Stage Analysis Progress Matrix Sync
  const ORDERED_STAGES = [
    { key: "preparing", label: "Preparing audio" },
    { key: "features", label: "Extracting audio features" },
    { key: "notes", label: "Estimating notes and pitches" },
    { key: "patterns", label: "Analysing musical patterns" },
    { key: "genres", label: "Predicting genres" },
    { key: "metadata", label: "Identifying song metadata" },
    { key: "instruments", label: "Analysing instruments" },
    { key: "visuals", label: "Generating visualisations" },
    { key: "finalizing", label: "Preparing final results" }
  ];

  function resetAnalysisStages() {
    const container = document.getElementById("analysis-stage-matrix");
    const headline = document.getElementById("loading-stage-headline");
    const detailEl = document.getElementById("loading-stage-text");
    if (headline) headline.textContent = "Preparing audio";
    if (detailEl) detailEl.textContent = "Uploading waveform stream and initializing backend pipeline...";
    if (!container) return;
    container.innerHTML = ORDERED_STAGES.map(
      (s, i) => `
      <div class="stage-step-pill ${i === 0 ? "is-active" : ""}" data-stage-key="${s.key}">
        <span class="stage-step-dot"></span>
        <span>${i + 1}. ${s.label}</span>
      </div>`
    ).join("");
  }

  function updateAnalysisStage(progressPayload) {
    if (!progressPayload) return;
    const currentKey = progressPayload.current_stage || "preparing";
    const completed = Array.isArray(progressPayload.completed_stages) ? progressPayload.completed_stages : [];
    const headline = document.getElementById("loading-stage-headline");
    const detailEl = document.getElementById("loading-stage-text");

    if (headline && progressPayload.stage_label) {
      headline.textContent = progressPayload.stage_label;
    }
    if (detailEl && progressPayload.detail) {
      detailEl.textContent = progressPayload.detail;
    }

    const pills = document.querySelectorAll("#analysis-stage-matrix .stage-step-pill");
    const activeIdx = ORDERED_STAGES.findIndex((s) => s.key === currentKey);

    pills.forEach((pill, idx) => {
      const key = pill.getAttribute("data-stage-key");
      const isDone = completed.includes(key) || (activeIdx > 0 && idx < activeIdx && progressPayload.status === "running");
      const isActive = key === currentKey && progressPayload.status !== "done";
      pill.classList.toggle("is-done", Boolean(isDone) || progressPayload.status === "done");
      pill.classList.toggle("is-active", Boolean(isActive));
    });
  }

  window.AcousticMotion = {
    prefersReduced,
    splitWordsReveal,
    revealNow,
    observeScrollReveals,
    updateNavIndicator,
    bindHeroPointerParallax,
    bindHeaderScrollShadow,
    applyChartPreset,
    revealMaskedImage,
    renderSkeletonCards,
    resetAnalysisStages,
    updateAnalysisStage
  };
})(window, document);
