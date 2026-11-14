import { apiFetch } from './auth';
import type { Image } from './destinations';

export type RecommendationKind =
  | 'destination'
  | 'place'
  | 'stay'
  | 'guide'
  | 'experience';

export type Recommendation = {
  kind: RecommendationKind;
  id: string;
  title: string;
  explanation: string;
  price_minor: number | null;
  currency: string | null;
  rating: string | null;
  availability: 'available' | 'unavailable' | 'not_checked';
  subtitle?: string | null;
  description?: string | null;
  category?: string | null;
  image?: Image | null;
  languages?: string[];
  specialities?: string[];
  destination_slug?: string | null;
  is_demo?: boolean;
};

export type AssistantDestination = {
  id: string;
  slug: string;
  name: string;
  country: string;
  summary: string | null;
  area: string | null;
  image: Image | null;
  is_demo: boolean;
};

export type TravelTip = {
  topic: string;
  title: string;
  content: string;
  verification_status: string;
  sources: { title: string; url: string }[];
};

/** Subset of the API's AssistantResponse that the mobile app renders. */
export type AssistantReply = {
  conversation_id: string;
  intent: string;
  message: string;
  follow_up_questions: string[];
  recommendations: Recommendation[];
  unavailable_real_time_information: string[];
  disclaimers: string[];
  // Newer optional fields; older API versions omit them.
  destination?: AssistantDestination | null;
  travel_tips?: TravelTip[];
  suggested_questions?: string[];
};

/** POST /ai/assistant/messages, or continue an existing conversation. */
export async function askAssistant(
  message: string,
  conversationId?: string | null,
): Promise<AssistantReply> {
  const path = conversationId
    ? `/ai/assistant/conversations/${encodeURIComponent(conversationId)}/messages`
    : '/ai/assistant/messages';
  const response = await apiFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message }),
  });
  return (await response.json()) as AssistantReply;
}

export function formatMinor(
  minor: number | null,
  currency: string | null,
): string | null {
  if (minor == null || !currency) return null;
  const value = minor / 100;
  return `${currency} ${Number.isInteger(value) ? value : value.toFixed(2)}`;
}
