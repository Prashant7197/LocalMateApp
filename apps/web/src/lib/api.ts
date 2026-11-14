export const apiUrl =
  process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1';
export async function apiFetch(path: string, init: RequestInit = {}) {
  const token = typeof window === 'undefined' ? null : sessionStorage.getItem('localmate.access');
  const response = await fetch(`${apiUrl}${path}`, {
    ...init,
    headers: { ...init.headers, Authorization: `Bearer ${token}` },
  });
  if (response.status === 401 && typeof window !== 'undefined') {
    sessionStorage.removeItem('localmate.access');
    localStorage.removeItem('localmate.refresh');
    window.location.assign('/login?expired=1');
  }
  if (!response.ok) {
    const value = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new Error(value?.detail ?? 'Request failed');
  }
  return response;
}
