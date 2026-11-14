export type TokenPair = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
};

const apiUrl =
  process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1';

export function hasAccessToken(): boolean {
  return typeof window !== 'undefined' && Boolean(sessionStorage.getItem('localmate.access'));
}

export function clearAuth(): void {
  sessionStorage.removeItem('localmate.access');
  localStorage.removeItem('localmate.refresh');
}

export function saveAuth(tokens: TokenPair): void {
  sessionStorage.setItem('localmate.access', tokens.access_token);
  localStorage.setItem('localmate.refresh', tokens.refresh_token);
}

export async function login(
  email: string,
  password: string,
): Promise<TokenPair> {
  const response = await fetch(`${apiUrl}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, device_name: 'LocalMate web' }),
  });
  if (!response.ok) throw new Error(await errorMessage(response));
  return (await response.json()) as TokenPair;
}

export async function register(
  email: string,
  password: string,
  displayName: string,
): Promise<void> {
  const response = await fetch(`${apiUrl}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email,
      password,
      display_name: displayName,
      device_name: 'LocalMate web',
    }),
  });
  if (!response.ok) throw new Error(await errorMessage(response));
}

async function errorMessage(response: Response): Promise<string> {
  const value = (await response.json().catch(() => null)) as {
    detail?: string;
  } | null;
  return value?.detail ?? 'Unable to complete the request';
}
