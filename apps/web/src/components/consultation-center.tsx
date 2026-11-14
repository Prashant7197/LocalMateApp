'use client';

import { FormEvent, useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';

type Consultation = {
  id: string;
  status: string;
  currency: string;
  billed_minor: number;
  refund_minor: number;
  seconds_remaining: number;
  scheduled_start?: string;
};

export function ConsultationCenter() {
  const [history, setHistory] = useState<Consultation[]>([]);
  const [active, setActive] = useState<Consultation | null>(null);
  const [remaining, setRemaining] = useState(0);
  const [message, setMessage] = useState(
    'Request an instant or scheduled local consultation.',
  );

  async function loadHistory() {
    const response = await apiFetch('/consultations/history');
    setHistory((await response.json()) as Consultation[]);
  }

  useEffect(() => {
    void loadHistory().catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!active) return;
    setRemaining(active.seconds_remaining);
    const timer = window.setInterval(
      () => setRemaining((value) => Math.max(0, value - 1)),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [active]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const kind = String(data.get('kind'));
    const scheduled = String(data.get('scheduled_start') || '');
    const response = await apiFetch('/consultations/requests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        kind,
        speciality: data.get('speciality'),
        scheduled_start:
          kind === 'scheduled' ? new Date(scheduled).toISOString() : null,
        billing_kind: data.get('billing_kind'),
        fixed_minutes: Number(data.get('fixed_minutes')),
      }),
    });
    const value = (await response.json()) as {
      id: string;
      matched_guide_ids: string[];
    };
    setMessage(
      `Request ${value.id} sent to ${value.matched_guide_ids.length} matching guides.`,
    );
  }

  async function join(item: Consultation) {
    const response = await apiFetch(`/consultations/${item.id}/join`, {
      method: 'POST',
    });
    const value = (await response.json()) as {
      room_url: string;
      room_token: string;
      seconds_remaining: number;
    };
    setActive({ ...item, seconds_remaining: value.seconds_remaining });
    // Provider SDK adapters consume both values. The fake provider page is opened in development.
    window.open(value.room_url, '_blank', 'noopener,noreferrer');
  }

  async function connectionFailure() {
    if (!active) return;
    await apiFetch(`/consultations/${active.id}/connection-failure`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason: 'participant_connection_failed' }),
    });
    setMessage(
      'Connection failure reported. Applicable refund processing was queued.',
    );
    setActive(null);
    await loadHistory();
  }

  return (
    <main className="studio-shell">
      <header>
        <p className="eyebrow">LocalMate Live</p>
        <h1>Talk to a local, now or later</h1>
        <p>Calls are private and are not recorded.</p>
      </header>
      <form className="filter-bar" onSubmit={submit}>
        <select name="kind" defaultValue="instant">
          <option value="instant">Instant</option>
          <option value="scheduled">Scheduled</option>
        </select>
        <input name="speciality" required placeholder="Speciality" />
        <input name="scheduled_start" type="datetime-local" />
        <select name="billing_kind" defaultValue="per_minute">
          <option value="per_minute">Per minute</option>
          <option value="fixed">Fixed duration</option>
        </select>
        <input
          name="fixed_minutes"
          type="number"
          min="5"
          max="180"
          defaultValue="30"
        />
        <button className="primary">Find a guide</button>
      </form>
      <p role="status">{message}</p>
      {active && (
        <section className="experience-card" aria-live="polite">
          <h2>Consultation in progress</h2>
          <strong>
            {Math.floor(remaining / 60)}:
            {String(remaining % 60).padStart(2, '0')}
          </strong>
          <p>The room closes automatically when the countdown reaches zero.</p>
          <button onClick={connectionFailure}>Report connection failure</button>
        </section>
      )}
      <section className="experience-grid">
        {history.map((item) => (
          <article className="experience-card" key={item.id}>
            <h2>{item.status}</h2>
            <p>
              {item.scheduled_start
                ? new Date(item.scheduled_start).toLocaleString()
                : 'Instant'}
            </p>
            <p>
              Billed {item.currency} {(item.billed_minor / 100).toFixed(2)}
            </p>
            {['ready', 'scheduled', 'active'].includes(item.status) && (
              <button className="primary" onClick={() => void join(item)}>
                Join securely
              </button>
            )}
          </article>
        ))}
      </section>
    </main>
  );
}
