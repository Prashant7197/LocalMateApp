'use client';

import { DragEvent, FormEvent, useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';
import { Protected } from './protected';

type Day = {
  id: string;
  day_date: string;
  title: string | null;
  notes: string;
  sort_order: number;
};
type Item = {
  id: string;
  day_id: string;
  title: string;
  notes: string;
  starts_at: string | null;
  ends_at: string | null;
  sort_order: number;
  travel_minutes_from_previous: number;
  estimated_cost_minor: number;
  booking_id: string | null;
  booking_schedule_mismatch: boolean;
};
type Trip = {
  id: string;
  title: string;
  start_date: string;
  end_date: string;
  timezone: string;
  budget_minor: number;
  spent_minor: number;
  remaining_minor: number;
  currency: string;
  traveller_notes: string;
  current_version: number;
  days: Day[];
  items: Item[];
  saved_place_ids: string[];
};

function money(value: number, currency: string) {
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency,
  }).format(value / 100);
}

export function TripPlanner() {
  const [trips, setTrips] = useState<Trip[]>([]);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [message, setMessage] = useState('');

  async function load() {
    try {
      const response = await apiFetch('/trips');
      const value = (await response.json()) as Trip[];
      setTrips(value);
      if (value[0]) select(value[0]);
    } catch {
      const cached = localStorage.getItem('localmate.offline-trip');
      if (cached) {
        const value = JSON.parse(cached) as Trip;
        setTrip(value);
        setMessage('Offline copy — reconnect to edit.');
      }
    }
  }

  function select(value: Trip) {
    setTrip(value);
    localStorage.setItem('localmate.offline-trip', JSON.stringify(value));
  }

  useEffect(() => {
    void load();
  }, []);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const response = await apiFetch('/trips', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title: data.get('title'),
        start_date: data.get('start'),
        end_date: data.get('end'),
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        budget_minor: Math.round(Number(data.get('budget')) * 100),
        currency: data.get('currency'),
        traveller_notes: '',
      }),
    });
    const value = (await response.json()) as Trip;
    setTrips((current) => [value, ...current]);
    select(value);
  }

  async function addItem(event: FormEvent<HTMLFormElement>, dayId: string) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    if (!trip) return;
    const response = await apiFetch(`/trips/${trip.id}/items`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        expected_version: trip.current_version,
        day_id: dayId,
        kind: 'custom',
        title: data.get('title'),
        notes: '',
        starts_at: data.get('time') || null,
        ends_at: null,
        sort_order: trip.items.filter((item) => item.day_id === dayId).length,
        travel_minutes_from_previous: Number(data.get('travel')),
        estimated_cost_minor: Math.round(Number(data.get('cost')) * 100),
      }),
    });
    select((await response.json()) as Trip);
    event.currentTarget.reset();
  }

  async function drop(event: DragEvent, dayId: string) {
    event.preventDefault();
    if (!trip) return;
    const itemId = event.dataTransfer.getData('text/item-id');
    const response = await apiFetch(
      `/trips/${trip.id}/items/${itemId}/schedule`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          expected_version: trip.current_version,
          day_id: dayId,
          starts_at: null,
          ends_at: null,
          sort_order: trip.items.filter((item) => item.day_id === dayId).length,
          travel_minutes_from_previous: 0,
        }),
      },
    );
    select((await response.json()) as Trip);
    setMessage('Itinerary moved. Linked booking times were not changed.');
  }

  async function share() {
    if (!trip) return;
    const response = await apiFetch(`/trips/${trip.id}/share-links`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ expires_in_days: 7 }),
    });
    const value = (await response.json()) as { url: string };
    setMessage(
      `Read-only link: ${location.origin.replace(':3000', ':18000')}${value.url}`,
    );
  }

  async function download(path: string, filename: string) {
    const response = await apiFetch(path);
    const url = URL.createObjectURL(await response.blob());
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <Protected>
      <main className="trip-shell">
        <header>
          <p className="eyebrow">Collaborative journeys</p>
          <h1>Trip planner</h1>
          <p>Plan freely without changing a confirmed booking.</p>
        </header>
        <form className="trip-create" onSubmit={create}>
          <input name="title" placeholder="Trip name" required />
          <input name="start" type="date" required />
          <input name="end" type="date" required />
          <input
            name="budget"
            type="number"
            min="0"
            placeholder="Budget"
            required
          />
          <input
            name="currency"
            defaultValue="INR"
            pattern="[A-Z]{3}"
            required
          />
          <button>Create trip</button>
        </form>
        <nav className="trip-tabs">
          {trips.map((value) => (
            <button
              className="secondary"
              key={value.id}
              onClick={() => select(value)}
            >
              {value.title}
            </button>
          ))}
        </nav>
        {trip && (
          <>
            <section className="budget-strip">
              <strong>{money(trip.spent_minor, trip.currency)} planned</strong>
              <span>
                {money(trip.remaining_minor, trip.currency)} remaining
              </span>
              <span>Version {trip.current_version}</span>
              <button onClick={share}>Share</button>
              <button
                className="secondary"
                onClick={() =>
                  void download(
                    `/trips/${trip.id}/calendar.ics`,
                    `${trip.title}.ics`,
                  )
                }
              >
                Calendar
              </button>
              <button
                className="secondary"
                onClick={() =>
                  void download(
                    `/trips/${trip.id}/itinerary.pdf`,
                    `${trip.title}.pdf`,
                  )
                }
              >
                PDF
              </button>
            </section>
            <div className="trip-days">
              {trip.days.map((day) => (
                <section
                  className="trip-day"
                  key={day.id}
                  onDragOver={(event) => event.preventDefault()}
                  onDrop={(event) => void drop(event, day.id)}
                >
                  <h2>
                    {day.title ??
                      new Date(`${day.day_date}T12:00:00`).toLocaleDateString(
                        undefined,
                        { weekday: 'long', month: 'short', day: 'numeric' },
                      )}
                  </h2>
                  {trip.items
                    .filter((item) => item.day_id === day.id)
                    .sort((a, b) => a.sort_order - b.sort_order)
                    .map((item) => (
                      <article
                        draggable
                        onDragStart={(event) =>
                          event.dataTransfer.setData('text/item-id', item.id)
                        }
                        key={item.id}
                      >
                        <time>{item.starts_at?.slice(0, 5) ?? 'Flexible'}</time>
                        <div>
                          <strong>{item.title}</strong>
                          <small>
                            {item.travel_minutes_from_previous} min travel ·{' '}
                            {money(item.estimated_cost_minor, trip.currency)}
                          </small>
                          {item.booking_schedule_mismatch && (
                            <em>Booking remains at its confirmed time</em>
                          )}
                        </div>
                        <span>⋮⋮</span>
                      </article>
                    ))}
                  <form
                    className="quick-add"
                    onSubmit={(event) => void addItem(event, day.id)}
                  >
                    <input
                      name="title"
                      placeholder="Add an activity"
                      required
                    />
                    <input name="time" type="time" />
                    <input
                      name="travel"
                      type="number"
                      min="0"
                      defaultValue="0"
                      aria-label="Travel minutes"
                    />
                    <input
                      name="cost"
                      type="number"
                      min="0"
                      defaultValue="0"
                      aria-label="Cost"
                    />
                    <button>+</button>
                  </form>
                </section>
              ))}
            </div>
          </>
        )}
        <p aria-live="polite">{message}</p>
      </main>
    </Protected>
  );
}
