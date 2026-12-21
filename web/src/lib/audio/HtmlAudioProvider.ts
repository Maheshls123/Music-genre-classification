import type { AudioProvider, AudioSource, PlaybackState, Track } from "@/types/music";

export type PlaybackListener = (state: PlaybackState) => void;
export type EndedListener = () => void;
export type MediaCommandHandlers = {
  onNext?: () => void;
  onPrevious?: () => void;
};

export function selectAuthorizedSource(track: Track): AudioSource | null {
  const playable = (track.audioSources || []).filter(
    (s) => s.providerType !== "external_link" && Boolean(s.streamUrl)
  );
  return playable.find((s) => s.isPrimary) || playable[0] || null;
}

export class HtmlAudioProvider implements AudioProvider {
  private audio: HTMLAudioElement | null = null;
  private state: PlaybackState = {
    status: "idle",
    currentTime: 0,
    duration: 0,
    bufferedPercent: 0,
    volume: 0.85,
    muted: false,
    errorMessage: null,
  };
  private currentTrack: Track | null = null;
  private retryCount = 0;
  private readonly maxRetries = 2;
  private onStateChange?: PlaybackListener;
  private onEnded?: EndedListener;
  private mediaHandlers?: MediaCommandHandlers;
  private boundCleanup: Array<() => void> = [];

  constructor(opts?: {
    onStateChange?: PlaybackListener;
    onEnded?: EndedListener;
    mediaHandlers?: MediaCommandHandlers;
    initialAudio?: HTMLAudioElement;
  }) {
    this.onStateChange = opts?.onStateChange;
    this.onEnded = opts?.onEnded;
    this.mediaHandlers = opts?.mediaHandlers;

    if (typeof window !== "undefined") {
      this.audio = opts?.initialAudio || new Audio();
      this.audio.preload = "metadata";
      this.audio.volume = this.state.volume;
      this.attachAudioListeners(this.audio);
    }
  }

  private emit() {
    this.onStateChange?.({ ...this.state });
  }

  private updateState(patch: Partial<PlaybackState>) {
    this.state = { ...this.state, ...patch };
    this.emit();
  }

  private attachAudioListeners(el: HTMLAudioElement) {
    const onLoadStart = () => {
      if (this.currentTrack) {
        this.updateState({ status: "loading", errorMessage: null });
      }
    };
    const onLoadedMetadata = () => {
      const dur = Number.isFinite(el.duration) && el.duration > 0 ? el.duration : this.currentTrack?.durationSeconds || 0;
      this.updateState({ duration: dur });
    };
    const onTimeUpdate = () => {
      let buf = 0;
      if (el.buffered && el.buffered.length > 0 && el.duration > 0) {
        buf = Math.min(100, Math.round((el.buffered.end(el.buffered.length - 1) / el.duration) * 100));
      }
      this.updateState({
        currentTime: el.currentTime || 0,
        duration: Number.isFinite(el.duration) && el.duration > 0 ? el.duration : this.state.duration,
        bufferedPercent: buf,
      });
    };
    const onPlaying = () => {
      this.retryCount = 0;
      this.updateState({ status: "playing", errorMessage: null });
      this.syncMediaSessionPlaybackState("playing");
    };
    const onPause = () => {
      if (this.state.status !== "error" && !el.ended) {
        this.updateState({ status: this.currentTrack ? "paused" : "idle" });
        this.syncMediaSessionPlaybackState("paused");
      }
    };
    const onEnded = () => {
      this.updateState({ status: "paused", currentTime: this.state.duration });
      this.onEnded?.();
    };
    const onError = () => {
      const track = this.currentTrack;
      if (track && this.retryCount < this.maxRetries) {
        this.retryCount += 1;
        const src = selectAuthorizedSource(track);
        if (src) {
          el.src = src.streamUrl;
          el.load();
          return;
        }
      }
      const code = el.error?.code;
      const msg =
        code === 4
          ? "Audio source format unsupported or unavailable."
          : "Network interruption prevented audio playback.";
      this.updateState({ status: "error", errorMessage: msg });
    };

    const pairs: Array<[string, EventListener]> = [
      ["loadstart", onLoadStart],
      ["loadedmetadata", onLoadedMetadata],
      ["timeupdate", onTimeUpdate],
      ["playing", onPlaying],
      ["pause", onPause],
      ["ended", onEnded],
      ["error", onError],
    ];
    for (const [evt, fn] of pairs) {
      el.addEventListener(evt, fn);
      this.boundCleanup.push(() => el.removeEventListener(evt, fn));
    }
  }

  private syncMediaSession(track: Track) {
    if (typeof navigator === "undefined" || !("mediaSession" in navigator)) return;
    try {
      const artistLabel = track.artists.map((a) => a.name).join(", ") || "SonicPulse Studio";
      navigator.mediaSession.metadata = new MediaMetadata({
        title: track.title,
        artist: artistLabel,
        album: track.albumTitle,
        artwork: track.artworkUrl ? [{ src: track.artworkUrl, sizes: "512x512", type: "image/jpeg" }] : [],
      });
      navigator.mediaSession.setActionHandler("play", () => void this.play());
      navigator.mediaSession.setActionHandler("pause", () => this.pause());
      if (this.mediaHandlers?.onNext) {
        navigator.mediaSession.setActionHandler("nexttrack", this.mediaHandlers.onNext);
      }
      if (this.mediaHandlers?.onPrevious) {
        navigator.mediaSession.setActionHandler("previoustrack", this.mediaHandlers.onPrevious);
      }
    } catch {
      // Unsupported browser feature
    }
  }

  private syncMediaSessionPlaybackState(stateName: "playing" | "paused") {
    if (typeof navigator === "undefined" || !("mediaSession" in navigator)) return;
    try {
      navigator.mediaSession.playbackState = stateName;
    } catch {
      // Ignore
    }
  }

  async loadTrack(track: Track, startTime = 0): Promise<void> {
    this.currentTrack = track;
    this.retryCount = 0;

    if (track.availabilityStatus === "external_only" || track.availabilityStatus === "unavailable") {
      this.updateState({
        status: "error",
        currentTime: 0,
        duration: track.durationSeconds || 0,
        errorMessage: "Direct streaming is not licensed for this item; open external provider link.",
      });
      return;
    }

    const source = selectAuthorizedSource(track);
    if (!source) {
      this.updateState({
        status: "error",
        currentTime: 0,
        duration: track.durationSeconds || 0,
        errorMessage: "No authorized stream URL available for this track.",
      });
      return;
    }

    this.updateState({
      status: "loading",
      currentTime: startTime,
      duration: track.durationSeconds || 0,
      bufferedPercent: 0,
      errorMessage: null,
    });

    if (this.audio) {
      this.audio.src = source.streamUrl;
      if (startTime > 0) this.audio.currentTime = startTime;
      this.audio.load();
    }
    this.syncMediaSession(track);
  }

  async play(): Promise<void> {
    if (!this.audio) return;
    if (this.state.status === "error") return;
    try {
      await this.audio.play();
      this.updateState({ status: "playing", errorMessage: null });
    } catch (err) {
      const name = err instanceof Error ? err.name : "";
      const message =
        name === "NotAllowedError"
          ? "Browser blocked autoplay — press Play to start audio."
          : "Playback failed to start. Check connection and try again.";
      this.updateState({ status: "paused", errorMessage: message });
    }
  }

  pause(): void {
    if (!this.audio) return;
    this.audio.pause();
    if (this.state.status === "playing" || this.state.status === "loading") {
      this.updateState({ status: "paused" });
    }
  }

  seek(seconds: number): void {
    if (!this.audio) return;
    const clamped = Math.max(0, Math.min(this.state.duration || 0, seconds));
    this.audio.currentTime = clamped;
    this.updateState({ currentTime: clamped });
  }

  setVolume(volume: number, muted?: boolean): void {
    const v = Math.max(0, Math.min(1, volume));
    const isMuted = typeof muted === "boolean" ? muted : this.state.muted;
    if (this.audio) {
      this.audio.volume = v;
      this.audio.muted = isMuted;
    }
    this.updateState({ volume: v, muted: isMuted });
  }

  getPlaybackState(): PlaybackState {
    return { ...this.state };
  }

  dispose(): void {
    for (const fn of this.boundCleanup) fn();
    this.boundCleanup = [];
    if (this.audio) {
      this.audio.pause();
      this.audio.removeAttribute("src");
      this.audio.load();
    }
    this.currentTrack = null;
    this.updateState({ status: "idle", currentTime: 0, duration: 0, errorMessage: null });
  }
}
