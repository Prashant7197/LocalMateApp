import { publicFetch } from './auth';

export type Place = {
  id: string;
  source: string;
  name: string;
  coordinates?: { latitude: number; longitude: number };
  category?: string | null;
  address?: string | null;
  description?: string | null;
  distance_meters?: number | null;
  hidden_gem: boolean;
  media?: { url: string; attribution?: string | null }[];
  attribution: string;
  source_url?: string | null;
  /** Development sample record (seeded demo data). */
  is_demo?: boolean;
};

export type PlaceSearch = {
  results: Place[];
  attributions: string[];
  location_used?: boolean;
};

export type PlaceQuery = {
  q?: string;
  latitude?: number;
  longitude?: number;
  hiddenGems?: boolean;
  limit?: number;
};

/** GET /places/search — public discovery endpoint (curated + provider results). */
export async function searchPlaces(
  query: PlaceQuery,
  signal?: AbortSignal,
): Promise<PlaceSearch> {
  const params = new URLSearchParams();
  if (query.q?.trim()) params.set('q', query.q.trim());
  if (query.latitude != null && query.longitude != null) {
    params.set('latitude', String(query.latitude));
    params.set('longitude', String(query.longitude));
  }
  if (query.hiddenGems) params.set('hidden_gems', 'true');
  if (query.limit) params.set('limit', String(query.limit));
  const response = await publicFetch(`/places/search?${params}`, { signal });
  return (await response.json()) as PlaceSearch;
}

export function formatDistance(meters: number): string {
  return meters < 1000
    ? `${Math.round(meters)} m away`
    : `${(meters / 1000).toFixed(1)} km away`;
}

export function placeKey(place: Place): string {
  return `${place.source}:${place.id}`;
}
