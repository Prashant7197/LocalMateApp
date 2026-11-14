'use client';
import { FormEvent, useState } from 'react';
import { apiFetch } from '@/lib/api';
export function PlaceCuration() {
  const [msg, setMsg] = useState(
    'Create a reviewed LocalMate-owned place record.',
  );
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    try {
      await apiFetch('/admin/places', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          destination_id: d.get('destination'),
          category_id: d.get('category'),
          name: d.get('name'),
          slug: d.get('slug'),
          coordinates: {
            latitude: Number(d.get('latitude')),
            longitude: Number(d.get('longitude')),
          },
          description: d.get('description'),
          opening_hours: {},
          hidden_gem: d.get('hidden') === 'on',
          hidden_gem_reason: d.get('reason') || null,
          media: [],
          publish: true,
        }),
      });
      setMsg('Place published.');
    } catch (x) {
      setMsg(x instanceof Error ? x.message : 'Unable to curate place');
    }
  }
  return (
    <section className="onboarding">
      <p className="eyebrow">ADMIN · PLACE CURATION</p>
      <h1>Add a LocalMate place.</h1>
      <p>{msg}</p>
      <form onSubmit={submit}>
        <input name="destination" placeholder="Destination ID" required />
        <input name="category" placeholder="Category ID" required />
        <input name="name" placeholder="Place name" required />
        <input name="slug" placeholder="place-slug" required />
        <div className="row">
          <input
            name="latitude"
            type="number"
            step="any"
            placeholder="Latitude"
            required
          />
          <input
            name="longitude"
            type="number"
            step="any"
            placeholder="Longitude"
            required
          />
        </div>
        <textarea name="description" placeholder="Curated details" />
        <label>
          <input name="hidden" type="checkbox" /> Hidden gem
        </label>
        <textarea name="reason" placeholder="Hidden-gem rationale" />
        <button>Publish place</button>
      </form>
    </section>
  );
}
