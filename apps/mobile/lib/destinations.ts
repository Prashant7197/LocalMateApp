import { publicFetch } from './auth';

export type Image = {
  url: string;
  alt: string;
  attribution?: string | null;
  attribution_url?: string | null;
};
export type VideoSource = {
  url: string;
  /** MIME type of this transcode, e.g. video/webm or video/quicktime. */
  type: string;
  height: number | null;
};
export type Video = {
  title: string;
  sources: VideoSource[];
  poster_url: string | null;
  duration_seconds: number | null;
  attribution: string | null;
  attribution_url: string | null;
  place_name: string | null;
};
export type DestinationRef = { id: string; slug: string; name: string };
export type KnowledgeItem = {
  topic: string;
  title: string;
  content: string;
  sources: { title: string; url: string }[];
  verification_status: string;
  updated_at: string;
  is_demo: boolean;
};
export type DestinationSummary = {
  id: string;
  slug: string;
  name: string;
  country_code: string;
  country: string;
  summary: string | null;
  cover: Image | null;
  attraction_count: number;
  guide_count: number;
  stay_count: number;
  is_demo: boolean;
};
export type Attraction = {
  id: string;
  name: string;
  category: string;
  category_slug: string;
  area: string | null;
  address: string | null;
  description: string | null;
  latitude: number;
  longitude: number;
  image: Image | null;
  // Optional: older API versions omit them.
  gallery?: Image[];
  videos?: Video[];
  hidden_gem: boolean;
  hidden_gem_reason: string | null;
  source_url: string | null;
  destination: DestinationRef;
  is_demo: boolean;
};
export type Guide = {
  id: string;
  name: string;
  bio: string;
  languages: string[];
  specialities: string[];
  experience_years: number;
  hourly_price: string | null;
  currency: string | null;
  cities: string[];
  destinations: DestinationRef[];
  profile_photo_url: string | null;
  rating: string | null;
  review_count: number;
  verification_state: string;
  is_demo: boolean;
};
export type Experience = {
  id: string;
  title: string;
  summary: string;
  type: string;
  duration_minutes: number;
  languages: string[];
  base_price: string;
  currency: string;
  guide_id: string;
  guide_name: string | null;
  destination: DestinationRef | null;
  is_demo: boolean;
};
export type Stay = {
  id: string;
  name: string;
  category: string;
  locality: string;
  region: string;
  country_code: string;
  description: string;
  amenities: string[];
  rating: string | null;
  image: Image | null;
  bookable: boolean;
  destination: DestinationRef;
  is_demo: boolean;
};
export type DestinationDetail = DestinationSummary & {
  images: Image[];
  videos?: Video[];
  areas: string[];
  knowledge: KnowledgeItem[];
  attractions: Attraction[];
  guides: Guide[];
  stays: Stay[];
  experiences: Experience[];
};
export type GuideDetail = Guide & { experiences: Experience[] };
export type StayDetail = Stay & {
  images: Image[];
  policies: string;
  house_rules: string;
  cancellation_policy: string;
  check_in_from: string;
  check_out_until: string;
};

async function json<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await (await publicFetch(path, { signal })).json()) as T;
}

export const listDestinations = (signal?: AbortSignal) =>
  json<DestinationSummary[]>('/destinations', signal);
export const getDestination = (slug: string) =>
  json<DestinationDetail>(`/destinations/${encodeURIComponent(slug)}`);
export const getGuide = (id: string) =>
  json<GuideDetail>(`/local-guides/${encodeURIComponent(id)}`);
export const getStay = (id: string) =>
  json<StayDetail>(`/properties/${encodeURIComponent(id)}`);

export function formatPrice(
  amount: string | null,
  currency: string | null,
  suffix = '',
): string | null {
  if (!amount || !currency) return null;
  const value = Number(amount);
  return `${currency} ${Number.isInteger(value) ? value : value.toFixed(2)}${suffix}`;
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('');
}
