'use client';
import { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
type Item = {
  guide_id: string;
  state: string;
  bio: string;
  document_count: number;
};
export function VerificationQueue() {
  const [items, setItems] = useState<Item[]>([]);
  const [error, setError] = useState('');
  async function load() {
    try {
      setItems(
        (await (await apiFetch('/admin/guide-verifications')).json()) as Item[],
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load');
    }
  }
  useEffect(() => {
    void load();
  }, []);
  async function action(id: string, path: string, body?: object) {
    try {
      await apiFetch(`/admin/guide-verifications/${id}/${path}`, {
        method: 'POST',
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Action failed');
    }
  }
  return (
    <section>
      <p className="eyebrow">ADMIN · TRUST & SAFETY</p>
      <h1>Guide verification</h1>
      {error && <p className="error">{error}</p>}
      <div className="queue">
        {items.map((item) => (
          <article key={item.guide_id}>
            <strong>{item.state.replace('_', ' ')}</strong>
            <p>{item.bio}</p>
            <small>{item.document_count} private documents</small>
            <div className="row">
              <button onClick={() => action(item.guide_id, 'begin')}>
                Begin review
              </button>
              <button
                onClick={() =>
                  action(item.guide_id, 'decision', {
                    decision: 'approved',
                    comments: 'Verified',
                  })
                }
              >
                Approve
              </button>
              <button
                onClick={() =>
                  action(item.guide_id, 'decision', {
                    decision: 'rejected',
                    rejection_reason: 'Documents require correction',
                  })
                }
              >
                Reject
              </button>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
