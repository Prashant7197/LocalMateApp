'use client';

import { FormEvent, useState } from 'react';
import { apiFetch } from '../lib/api';

const types = [
  'private_tour',
  'food_tour',
  'heritage_tour',
  'shopping_assistance',
  'photography_tour',
  'religious_tour',
  'nightlife_tour',
  'remote_consultation',
  'custom_service',
];

export function ExperienceStudio() {
  const [message, setMessage] = useState('');
  const [remote, setRemote] = useState(false);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const type = String(data.get('type'));
    setMessage('Saving draft…');
    try {
      await apiFetch('/guide/experiences', {
        method: 'POST',
        body: JSON.stringify({
          type,
          destination_id: remote ? null : data.get('destination_id'),
          title: data.get('title'),
          summary: data.get('summary'),
          description: data.get('description'),
          duration_minutes: Number(data.get('duration')),
          capacity: Number(data.get('capacity')),
          languages: String(data.get('languages'))
            .split(',')
            .map((x) => x.trim()),
          specialities: String(data.get('specialities'))
            .split(',')
            .filter(Boolean)
            .map((x) => x.trim()),
          inclusions: String(data.get('inclusions'))
            .split('\n')
            .filter(Boolean),
          exclusions: String(data.get('exclusions'))
            .split('\n')
            .filter(Boolean),
          meeting_point: remote ? null : data.get('meeting_point'),
          base_price: data.get('price'),
          currency: data.get('currency'),
          cancellation_policy: data.get('cancellation'),
          media: [],
        }),
      });
      setMessage('Draft saved. Configure availability before publishing.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Unable to save');
    }
  }

  async function schedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setMessage('Saving schedule…');
    try {
      await apiFetch('/guide/availability', {
        method: 'PUT',
        body: JSON.stringify({
          settings: {
            timezone: data.get('timezone'),
            buffer_minutes: Number(data.get('buffer')),
            minimum_notice_minutes: Number(data.get('notice')),
            maximum_advance_days: Number(data.get('advance')),
          },
          weekly_rules: [
            {
              weekday: Number(data.get('weekday')),
              start_time: data.get('start'),
              end_time: data.get('end'),
            },
          ],
          exceptions: [],
        }),
      });
      setMessage('Availability saved with daylight-saving-aware local times.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Unable to save');
    }
  }

  return (
    <main className="studio-shell">
      <header>
        <p className="eyebrow">Guide workspace</p>
        <h1>Experience studio</h1>
        <p>
          Create a private service, keep it in draft, then publish when your
          profile and calendar are ready.
        </p>
      </header>
      <div className="studio-grid">
        <form className="panel form-grid" onSubmit={save}>
          <h2>Service details</h2>
          <label>
            Type
            <select
              name="type"
              onChange={(e) =>
                setRemote(e.target.value === 'remote_consultation')
              }
            >
              {types.map((x) => (
                <option key={x} value={x}>
                  {x.replaceAll('_', ' ')}
                </option>
              ))}
            </select>
          </label>
          <label>
            Title
            <input name="title" minLength={5} required />
          </label>
          <label>
            Summary
            <input name="summary" minLength={10} required />
          </label>
          <label className="wide">
            Description
            <textarea name="description" minLength={30} required />
          </label>
          {!remote && (
            <>
              <label>
                Destination ID
                <input name="destination_id" required />
              </label>
              <label>
                Meeting point
                <input name="meeting_point" required />
              </label>
            </>
          )}
          <label>
            Duration (minutes)
            <input
              name="duration"
              type="number"
              defaultValue="180"
              min="15"
              max="1440"
            />
          </label>
          <label>
            Capacity
            <input
              name="capacity"
              type="number"
              defaultValue="6"
              min="1"
              max="100"
            />
          </label>
          <label>
            Languages
            <input name="languages" defaultValue="English" required />
          </label>
          <label>
            Specialities
            <input name="specialities" placeholder="food, history" />
          </label>
          <label>
            Price
            <input name="price" type="number" min="0" step="0.01" required />
          </label>
          <label>
            Currency
            <input name="currency" defaultValue="INR" pattern="[A-Z]{3}" />
          </label>
          <label>
            Inclusions
            <textarea name="inclusions" placeholder="One item per line" />
          </label>
          <label>
            Exclusions
            <textarea name="exclusions" placeholder="One item per line" />
          </label>
          <label className="wide">
            Cancellation policy
            <textarea name="cancellation" minLength={20} required />
          </label>
          <button className="primary" type="submit">
            Save draft
          </button>
        </form>
        <form className="panel form-grid" onSubmit={schedule}>
          <h2>Weekly availability</h2>
          <label>
            Time zone
            <input name="timezone" defaultValue="Asia/Kolkata" required />
          </label>
          <label>
            Day
            <select name="weekday">
              {[
                'Monday',
                'Tuesday',
                'Wednesday',
                'Thursday',
                'Friday',
                'Saturday',
                'Sunday',
              ].map((x, i) => (
                <option value={i} key={x}>
                  {x}
                </option>
              ))}
            </select>
          </label>
          <label>
            Starts
            <input name="start" type="time" defaultValue="09:00" required />
          </label>
          <label>
            Ends
            <input name="end" type="time" defaultValue="17:00" required />
          </label>
          <label>
            Buffer minutes
            <input name="buffer" type="number" defaultValue="30" min="0" />
          </label>
          <label>
            Minimum notice
            <input name="notice" type="number" defaultValue="1440" min="0" />
          </label>
          <label>
            Advance days
            <input
              name="advance"
              type="number"
              defaultValue="180"
              min="1"
              max="730"
            />
          </label>
          <button className="primary" type="submit">
            Save availability
          </button>
        </form>
      </div>
      <p role="status" className="status-line">
        {message}
      </p>
    </main>
  );
}
