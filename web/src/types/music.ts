export type ThemeMode = "dark" | "light" | "system";
export type AudioQuality = "standard" | "high" | "lossless";
export type RepeatMode = "off" | "all" | "one";
export type PlaybackStatus = "idle" | "loading" | "playing" | "paused" | "error";

export type AvailabilityStatus =
  | "streamable"
  | "preview_only"
  | "external_only"
  | "unavailable";

export type ProviderType =
  | "local_upload"
  | "cdn_mp3"
  | "hls"
  | "loudly_api"
  | "itunes_preview"
  | "external_link";

export interface User {
  id: string;
  email: string;
  username: string;
  displayName: string;
  avatarUrl: string;
  role: "listener" | "creator" | "admin";
  createdAt: string;
}

export interface UserPreferences {
  userId: string;
  theme: ThemeMode;
  audioQuality: AudioQuality;
  autoplayNext: boolean;
  crossfadeSeconds: number;
  reducedMotion: boolean;
}

export interface Genre {
  id: string;
  name: string;
  slug: string;
  description: string;
  accentHex: string;
  trackCount?: number;
}

export interface ArtistContributor {
  id: string;
  name: string;
  slug: string;
  role: "primary" | "featured" | "composer" | "producer";
  imageUrl?: string;
}

export interface Artist {
  id: string;
  name: string;
  slug: string;
  bio: string;
  country: string;
  imageUrl: string;
  monthlyPlays: number;
  verified: boolean;
}

export interface Album {
  id: string;
  title: string;
  primaryArtistId: string;
  primaryArtistName: string;
  genreId: string | null;
  genreName: string;
  releaseDate: string;
  artworkUrl: string;
  albumType: "album" | "single" | "ep" | "compilation";
  trackCount?: number;
}

export interface AudioSource {
  id: string;
  trackId: string;
  providerType: ProviderType;
  streamUrl: string;
  externalUrl: string;
  mimeType: string;
  bitrateKbps: number;
  isFullTrack: boolean;
  isPrimary: boolean;
}

export interface Track {
  id: string;
  title: string;
  albumId: string;
  albumTitle: string;
  genreId: string | null;
  genreName: string;
  durationSeconds: number;
  trackNumber: number;
  releaseDate: string;
  artworkUrl: string;
  lyricsText: string;
  bpm: number | null;
  explicitContent: boolean;
  availabilityStatus: AvailabilityStatus;
  licenseType: string;
  playCount: number;
  artists: ArtistContributor[];
  audioSources: AudioSource[];
  isFavorite?: boolean;
}

export interface Playlist {
  id: string;
  ownerId: string;
  ownerName?: string;
  title: string;
  description: string;
  artworkUrl: string;
  isPublic: boolean;
  trackCount: number;
  createdAt: string;
  updatedAt: string;
}

export interface PlaylistDetail extends Playlist {
  tracks: Track[];
}

export interface ListeningHistoryEntry {
  id: string;
  trackId: string;
  playedAt: string;
  progressSeconds: number;
  completed: boolean;
  track: Track;
}

export interface SearchResultsPayload {
  query: string;
  tracks: Track[];
  artists: Artist[];
  albums: Album[];
  genres: Genre[];
  playlists: Playlist[];
}

export interface PlaybackState {
  status: PlaybackStatus;
  currentTime: number;
  duration: number;
  bufferedPercent: number;
  volume: number;
  muted: boolean;
  errorMessage: string | null;
}

export interface AudioProvider {
  loadTrack(track: Track, startTime?: number): Promise<void>;
  play(): Promise<void>;
  pause(): void;
  seek(seconds: number): void;
  setVolume(volume: number, muted?: boolean): void;
  getPlaybackState(): PlaybackState;
  dispose(): void;
}
