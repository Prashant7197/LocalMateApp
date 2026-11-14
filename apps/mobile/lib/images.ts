import Constants from 'expo-constants';

/**
 * Wikimedia (the source of the sample destination photos) rejects generic HTTP
 * client user agents such as Android's default "okhttp/x", returning 403, and asks
 * clients to identify themselves. Remote images therefore send a descriptive one.
 */
export const IMAGE_USER_AGENT = `LocalMate/${Constants.expoConfig?.version ?? '1.0'} (Expo mobile app)`;

export function imageSource(uri: string) {
  return { uri, headers: { 'User-Agent': IMAGE_USER_AGENT } };
}
