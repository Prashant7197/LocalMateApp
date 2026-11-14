'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';
import { Protected } from './protected';

type Summary = {
  generated_at: string;
  metrics: Record<string, number>;
  rates: Record<string, number>;
  revenue_minor_by_currency: Record<string, number>;
  commission_minor_by_currency: Record<string, number>;
};
const resources = [
  'users',
  'guides',
  'guide-verifications',
  'experiences',
  'places',
  'bookings',
  'consultations',
  'payments',
  'refunds',
  'payouts',
  'moderation',
  'safety',
  'support',
  'destinations',
  'feature-flags',
];

export function PlatformAdminDashboard() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [resource, setResource] = useState('users');
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [message, setMessage] = useState('');
  async function loadSummary() {
    const response = await apiFetch('/admin/dashboard');
    setSummary((await response.json()) as Summary);
  }
  async function loadItems(nextPage = page) {
    const response = await apiFetch(
      `/admin/resources/${resource}?page=${nextPage}&page_size=20`,
    );
    const data = (await response.json()) as {
      items: Record<string, unknown>[];
      total: number;
    };
    setItems(data.items);
    setTotal(data.total);
  }
  useEffect(() => {
    void loadSummary().catch((error: Error) => setMessage(error.message));
  }, []);
  useEffect(() => {
    setPage(1);
    void loadItems(1).catch((error: Error) => setMessage(error.message));
  }, [resource]);
  return (
    <Protected>
      <main className="queue">
        <header>
          <p className="eyebrow">LEAST-PRIVILEGE OPERATIONS</p>
          <h1>Platform administration</h1>
          <p>
            Views expose operational fields only. Sensitive mutations and
            exports require recent step-up authentication and an audit reason.
          </p>
        </header>
        {summary && (
          <section>
            <h2>Operational metrics</h2>
            <div className="cards">
              {Object.entries(summary.metrics).map(([key, value]) => (
                <article key={key}>
                  <strong>{value}</strong>
                  <p>{key.replaceAll('_', ' ')}</p>
                </article>
              ))}
            </div>
            <h3>Conversion and quality</h3>
            <div className="row">
              {Object.entries(summary.rates).map(([key, value]) => (
                <span key={key}>
                  {key.replaceAll('_', ' ')}: {(value * 100).toFixed(1)}%
                </span>
              ))}
            </div>
            <h3>Net captured revenue</h3>
            <p>
              {Object.entries(summary.revenue_minor_by_currency)
                .map(
                  ([currency, value]) =>
                    `${currency} ${(value / 100).toFixed(2)}`,
                )
                .join(' · ') || 'No captured revenue'}
            </p>
            <h3>Platform commissions</h3>
            <p>
              {Object.entries(summary.commission_minor_by_currency)
                .map(
                  ([currency, value]) =>
                    `${currency} ${(value / 100).toFixed(2)}`,
                )
                .join(' · ') || 'No commission recorded'}
            </p>
          </section>
        )}
        <section>
          <h2>Domain dashboards</h2>
          <select
            value={resource}
            onChange={(event) => setResource(event.target.value)}
          >
            {resources.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
          <p>{total} records</p>
          {items.map((item, index) => (
            <article key={String(item.id ?? index)}>
              <pre>{JSON.stringify(item, null, 2)}</pre>
            </article>
          ))}
          <div className="row">
            <button
              disabled={page === 1}
              onClick={() => {
                const next = page - 1;
                setPage(next);
                void loadItems(next);
              }}
            >
              Previous
            </button>
            <button
              disabled={page * 20 >= total}
              onClick={() => {
                const next = page + 1;
                setPage(next);
                void loadItems(next);
              }}
            >
              Next
            </button>
          </div>
        </section>
        <p>{message}</p>
      </main>
    </Protected>
  );
}
