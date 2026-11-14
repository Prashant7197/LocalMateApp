'use client';
import { FormEvent, useState } from 'react';
import { apiFetch } from '../lib/api';

type Experience = {
  id: string;
  title: string;
  summary: string;
  type: string;
  duration_minutes: number;
  capacity: number;
  languages: string[];
  specialities: string[];
  base_price: string;
  currency: string;
  rating: string;
  available_on?: string;
};

export function ExperienceDiscovery() {
  const [items, setItems] = useState<Experience[]>([]);
  const [message, setMessage] = useState(
    'Choose filters to find a local experience.',
  );
  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const params = new URLSearchParams();
    for (const name of [
      'destination_id',
      'date',
      'language',
      'speciality',
      'min_price',
      'max_price',
      'min_rating',
    ]) {
      const value = data.get(name);
      if (value) params.set(name, String(value));
    }
    if (data.get('available')) params.set('available', 'true');
    setMessage('Searching…');
    try {
      const response = await apiFetch(`/experiences?${params}`);
      const result = (await response.json()) as {
        results: Experience[];
        total: number;
      };
      setItems(result.results);
      setMessage(`${result.total} experiences found`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Search unavailable');
    }
  }
  return (
    <main className="studio-shell">
      <header>
        <p className="eyebrow">Traveller discovery</p>
        <h1>Meet the city through a local</h1>
        <p>
          Filter curated guide experiences by the things that matter to your
          trip.
        </p>
      </header>
      <form className="filter-bar" onSubmit={search}>
        <input name="destination_id" placeholder="Destination ID" />
        <input name="date" type="date" aria-label="Date" />
        <input name="language" placeholder="Language" />
        <input name="speciality" placeholder="Speciality" />
        <input name="min_price" type="number" min="0" placeholder="Min price" />
        <input name="max_price" type="number" min="0" placeholder="Max price" />
        <input
          name="min_rating"
          type="number"
          min="0"
          max="5"
          step="0.5"
          placeholder="Rating"
        />
        <label className="check">
          <input name="available" type="checkbox" /> Available
        </label>
        <button className="primary">Search</button>
      </form>
      <p role="status">{message}</p>
      <section className="experience-grid">
        {items.map((item) => (
          <article className="experience-card" key={item.id}>
            <span className="type-pill">{item.type.replaceAll('_', ' ')}</span>
            <h2>{item.title}</h2>
            <p>{item.summary}</p>
            <p>
              {item.duration_minutes} min · up to {item.capacity} · ★{' '}
              {item.rating}
            </p>
            <p>{item.languages.join(' · ')}</p>
            <strong>
              {item.currency} {item.base_price}
            </strong>
          </article>
        ))}
      </section>
    </main>
  );
}
