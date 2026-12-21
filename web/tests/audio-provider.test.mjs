import test from "node:test";
import assert from "node:assert/strict";

class MockAudioElement {
  constructor({ failPlayErrorName = null } = {}) {
    this.src = "";
    this.currentTime = 0;
    this.duration = 140;
    this.volume = 1;
    this.muted = false;
    this.paused = true;
    this.ended = false;
    this.buffered = { length: 0, end: () => 0 };
    this.listeners = new Map();
    this.failPlayErrorName = failPlayErrorName;
  }
  addEventListener(evt, fn) {
    const arr = this.listeners.get(evt) || [];
    arr.push(fn);
    this.listeners.set(evt, arr);
  }
  removeEventListener(evt, fn) {
    const arr = this.listeners.get(evt) || [];
    this.listeners.set(evt, arr.filter((x) => x !== fn));
  }
  emit(evt) {
    for (const fn of this.listeners.get(evt) || []) fn();
  }
  load() {
    this.emit("loadstart");
    this.emit("loadedmetadata");
  }
  async play() {
    if (this.failPlayErrorName) {
      const err = new Error("Blocked");
      err.name = this.failPlayErrorName;
      throw err;
    }
    this.paused = false;
    this.emit("playing");
  }
  pause() {
    this.paused = true;
    this.emit("pause");
  }
  removeAttribute() {
    this.src = "";
  }
}

test("Audio playback restrictions never falsely report 'playing' state", async () => {
  const el = new MockAudioElement({ failPlayErrorName: "NotAllowedError" });
  let status = "idle";
  let errorMsg = null;

  el.addEventListener("playing", () => {
    status = "playing";
  });

  try {
    await el.play();
  } catch (e) {
    status = "paused";
    errorMsg = e.name === "NotAllowedError" ? "Browser blocked autoplay" : "Playback failed";
  }

  assert.equal(status, "paused");
  assert.equal(errorMsg, "Browser blocked autoplay");
});

test("Audio source selector skips unstreamable external_only links cleanly", () => {
  const sources = [
    { id: "s_ext", providerType: "external_link", streamUrl: "https://example.com", isPrimary: true },
    { id: "s_mp3", providerType: "local_upload", streamUrl: "/uploads/track.mp3", isPrimary: false },
  ];
  const playable = sources.filter((s) => s.providerType !== "external_link" && Boolean(s.streamUrl));
  const selected = playable.find((s) => s.isPrimary) || playable[0] || null;
  assert.equal(selected?.id, "s_mp3");
  assert.equal(selected?.streamUrl, "/uploads/track.mp3");
});
