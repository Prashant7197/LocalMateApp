import * as SecureStore from 'expo-secure-store';
import Constants from 'expo-constants';
import { router } from 'expo-router';

const configuredApiUrl = process.env.EXPO_PUBLIC_API_URL;
const metroHost = Constants.expoConfig?.hostUri?.split(':')[0];
export const apiUrl =
  __DEV__ && metroHost && !metroHost.endsWith('exp.direct')
    ? `http://${metroHost}:18000/api/v1`
    : (configuredApiUrl ?? 'http://localhost:18000/api/v1');

/** Turns FastAPI error bodies (string or validation-error list) into one readable sentence. */
export function errorDetail(value: unknown, fallback: string): string {
  const detail = (value as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item as { msg?: unknown })?.msg)
      .filter((msg): msg is string => typeof msg === 'string');
    if (messages.length) return messages.join('. ');
  }
  return fallback;
}

async function request(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(`${apiUrl}${path}`, init);
  } catch (reason) {
    const detail =
      reason instanceof Error ? reason.message : 'connection failed';
    throw new Error(`Cannot reach LocalMate API at ${apiUrl} (${detail})`);
  }
}
export async function login(email: string, password: string): Promise<void> {
  const response = await request('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, device_name: 'LocalMate mobile' }),
  });
  const value = (await response.json().catch(() => null)) as {
    access_token?: string;
    refresh_token?: string;
    detail?: unknown;
  } | null;
  if (!response.ok || !value?.access_token || !value.refresh_token)
    throw new Error(errorDetail(value, 'Unable to sign in'));
  await Promise.all([
    SecureStore.setItemAsync('localmate.access', value.access_token),
    SecureStore.setItemAsync('localmate.refresh', value.refresh_token),
  ]);
}
/** Registers an account. Resolves with the API's confirmation message. */
export async function register(
  email: string,
  password: string,
  displayName: string,
): Promise<string> {
  const response = await request('/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email,
      password,
      display_name: displayName,
      device_name: 'LocalMate mobile',
    }),
  });
  const value = (await response.json().catch(() => null)) as {
    message?: string;
  } | null;
  if (!response.ok) throw new Error(errorDetail(value, 'Unable to register'));
  return value?.message ?? 'Check your email to verify your account';
}
export async function hasSession(): Promise<boolean> {
  return Boolean(await SecureStore.getItemAsync('localmate.access'));
}
export async function clearSession(): Promise<void> {
  await Promise.all([
    SecureStore.deleteItemAsync('localmate.access'),
    SecureStore.deleteItemAsync('localmate.refresh'),
  ]);
}
const SESSION_EXPIRED = 'Your session has expired. Please sign in again.';

// One refresh at a time: concurrent 401s share it, because the API rotates
// refresh tokens and treats reuse of an already-rotated token as theft.
let refreshing: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  const refreshToken = await SecureStore.getItemAsync('localmate.refresh');
  if (!refreshToken) return false;
  const response = await request('/auth/refresh', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      refresh_token: refreshToken,
      device_name: 'LocalMate mobile',
    }),
  });
  const value = (await response.json().catch(() => null)) as {
    access_token?: string;
    refresh_token?: string;
  } | null;
  if (!response.ok || !value?.access_token || !value.refresh_token)
    return false;
  await Promise.all([
    SecureStore.setItemAsync('localmate.access', value.access_token),
    SecureStore.setItemAsync('localmate.refresh', value.refresh_token),
  ]);
  return true;
}

function sharedRefresh(): Promise<boolean> {
  refreshing ??= refreshSession()
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

async function authorized(path: string, init: RequestInit): Promise<Response> {
  const token = await SecureStore.getItemAsync('localmate.access');
  return request(path, {
    ...init,
    headers: {
      ...init.headers,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
}

/**
 * Authenticated request. Access tokens are short-lived (15 min), so a 401 is
 * answered by refreshing the session once and retrying; if the refresh token
 * is also rejected the stored session is cleared and the user is sent to sign in.
 */
export async function apiFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  let response = await authorized(path, init);
  if (response.status === 401) {
    if (await sharedRefresh()) {
      response = await authorized(path, init);
    }
    if (response.status === 401) {
      await clearSession();
      router.replace('/login');
      throw new Error(SESSION_EXPIRED);
    }
  }
  if (!response.ok) {
    const value = await response.json().catch(() => null);
    throw new Error(errorDetail(value, 'Request failed'));
  }
  return response;
}

/** Unauthenticated request to a public endpoint, using the same API host as sign-in. */
export async function publicFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const response = await request(path, init);
  if (!response.ok) {
    const value = await response.json().catch(() => null);
    throw new Error(errorDetail(value, 'Request failed'));
  }
  return response;
}

export type CurrentUser = {
  id: string;
  email: string;
  email_verified: boolean;
  status: string;
  roles: string[];
};

export type TravellerProfile = {
  display_name: string;
  bio: string | null;
  home_city: string | null;
  languages: string[];
  interests: string[];
  travel_style: string | null;
  accessibility_needs: string | null;
};

export async function getMe(): Promise<CurrentUser> {
  return (await (await apiFetch('/auth/me')).json()) as CurrentUser;
}

/** The traveller profile, or `null` when the user has not created one yet. */
export async function getProfile(): Promise<TravellerProfile | null> {
  try {
    return (await (await apiFetch('/profiles/me')).json()) as TravellerProfile;
  } catch (reason) {
    if (reason instanceof Error && reason.message === 'Profile not found')
      return null;
    throw reason;
  }
}
