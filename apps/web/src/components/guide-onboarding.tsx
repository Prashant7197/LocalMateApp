'use client';
import { FormEvent, useState } from 'react';
import { apiFetch } from '@/lib/api';
export function GuideOnboarding() {
  const [message, setMessage] = useState(
    'Save details, then upload a photo and ID.',
  );
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const d = new FormData(event.currentTarget);
    try {
      await apiFetch('/guides/onboarding/me', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          bio: d.get('bio'),
          languages: String(d.get('languages'))
            .split(',')
            .map((v) => v.trim()),
          specialities: String(d.get('specialities'))
            .split(',')
            .map((v) => v.trim()),
          experience_years: Number(d.get('experience')),
          city_ids: [d.get('cityId')],
          hourly_price: Number(d.get('price')),
          currency: d.get('currency'),
          service_areas: [
            {
              label: 'Primary service area',
              coordinates: [
                [
                  [72.8, 18.9],
                  [72.9, 18.9],
                  [72.9, 19],
                  [72.8, 18.9],
                ],
              ],
            },
          ],
        }),
      });
      setMessage('Profile saved.');
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Unable to save');
    }
  }
  async function upload(
    event: FormEvent<HTMLFormElement>,
    path: string,
    document = false,
  ) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (document) form.set('document_type', 'government_id');
    try {
      await apiFetch(path, { method: 'POST', body: form });
      setMessage('Upload complete.');
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Upload failed');
    }
  }
  async function submit() {
    try {
      await apiFetch('/guides/onboarding/submit', { method: 'POST' });
      setMessage('Submitted for verification.');
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Unable to submit');
    }
  }
  return (
    <section className="onboarding">
      <h1>Become a LocalMate.</h1>
      <p>{message}</p>
      <form onSubmit={save}>
        <textarea
          name="bio"
          minLength={80}
          placeholder="Your local experience"
          required
        />
        <input
          name="languages"
          placeholder="Languages, comma separated"
          required
        />
        <input name="specialities" placeholder="Specialities" required />
        <input
          name="experience"
          type="number"
          min="0"
          placeholder="Years of experience"
          required
        />
        <input name="cityId" placeholder="City ID" required />
        <div className="row">
          <input
            name="price"
            type="number"
            min="1"
            step="0.01"
            placeholder="Hourly price"
            required
          />
          <select name="currency">
            <option>INR</option>
            <option>USD</option>
            <option>EUR</option>
            <option>GBP</option>
          </select>
        </div>
        <button>Save profile</button>
      </form>
      <form onSubmit={(e) => upload(e, '/guides/onboarding/photo')}>
        <input
          name="photo"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          required
        />
        <button>Upload photo</button>
      </form>
      <form onSubmit={(e) => upload(e, '/guides/onboarding/documents', true)}>
        <input
          name="document"
          type="file"
          accept="application/pdf,image/jpeg,image/png"
          required
        />
        <button>Upload private ID</button>
      </form>
      <button onClick={submit}>Submit for review</button>
    </section>
  );
}
