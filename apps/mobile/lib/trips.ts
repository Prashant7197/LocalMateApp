import * as SecureStore from 'expo-secure-store';
import { apiFetch } from './auth';

export type TripItem = {
  id: string;
  day_id: string;
  title: string;
  starts_at: string | null;
  travel_minutes_from_previous: number;
  booking_schedule_mismatch: boolean;
};
export type TripDay = { id: string; day_date: string; title: string | null };
export type Trip = {
  id: string;
  title: string;
  currency: string;
  spent_minor: number;
  remaining_minor: number;
  current_version: number;
  days: TripDay[];
  items: TripItem[];
};

const OFFLINE_KEY = 'localmate.offline-trip';

/** GET /trips. The first trip is cached for offline viewing, as before. */
export async function listTrips(): Promise<Trip[]> {
  const trips = (await (await apiFetch('/trips')).json()) as Trip[];
  if (trips[0])
    await SecureStore.setItemAsync(OFFLINE_KEY, JSON.stringify(trips[0]));
  return trips;
}

export async function cachedTrip(): Promise<Trip | null> {
  const cached = await SecureStore.getItemAsync(OFFLINE_KEY);
  return cached ? (JSON.parse(cached) as Trip) : null;
}

/** POST /trips with the same defaults the screen used previously. */
export async function createTrip(title: string): Promise<Trip> {
  const today = new Date().toISOString().slice(0, 10);
  const response = await apiFetch('/trips', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      title,
      start_date: today,
      end_date: today,
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      budget_minor: 0,
      currency: 'INR',
      traveller_notes: '',
    }),
  });
  return (await response.json()) as Trip;
}

export function formatMinor(currency: string, minor: number): string {
  return `${currency} ${(minor / 100).toFixed(2)}`;
}
