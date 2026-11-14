import { Platform } from 'react-native';
import type { Video, VideoSource } from './destinations';

// iOS (AVPlayer) cannot play WebM; Android and the web play VP9 WebM natively
// and it is the smaller transcode, so each platform prefers what it plays best.
const PREFERRED_TYPES: string[] =
  Platform.OS === 'ios'
    ? ['video/mp4', 'video/quicktime']
    : ['video/webm', 'video/mp4', 'video/quicktime'];

/** The transcode this device can play, or `null` when none of them fits. */
export function playableSource(video: Video): VideoSource | null {
  for (const type of PREFERRED_TYPES) {
    const match = video.sources.find((source) => source.type === type);
    if (match) return match;
  }
  return null;
}

/** 75 → "1:15". */
export function formatDuration(seconds: number | null): string | null {
  if (seconds == null || seconds <= 0) return null;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(Math.round(seconds % 60)).padStart(2, '0')}`;
}
