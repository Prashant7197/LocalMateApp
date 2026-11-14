'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';
import { Protected } from './protected';

type Case = {
  id: string;
  kind: string;
  subject: string;
  description: string;
  status: string;
  escalation_level: string;
  sensitive: boolean;
  evidence_count: number;
  note_count: number;
  refund_recommendation: string | null;
  created_at: string;
};

export function SafetyDashboard() {
  const [items, setItems] = useState<Case[]>([]);
  const [message, setMessage] = useState('');
  async function load() {
    const response = await apiFetch('/admin/safety/dashboard');
    setItems((await response.json()) as Case[]);
  }
  useEffect(() => {
    void load().catch((error: Error) => setMessage(error.message));
  }, []);
  async function escalate(id: string, level: string) {
    await apiFetch(`/admin/safety/cases/${id}/escalate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        level,
        reason: 'Escalated by safety dashboard agent',
      }),
    });
    await load();
  }
  return (
    <Protected>
      <main className="queue">
        <header>
          <p className="eyebrow">RESTRICTED SAFETY OPERATIONS</p>
          <h1>Safety-agent dashboard</h1>
          <p>
            LocalMate AI is not an emergency-response provider and cannot
            dispatch police or medical services. For immediate danger, direct
            users to official local emergency services.
          </p>
        </header>
        {items.map((item) => (
          <article key={item.id}>
            <p>
              {item.escalation_level} · {item.kind} · {item.status}
            </p>
            <h2>{item.subject}</h2>
            <p>{item.description}</p>
            <footer>
              {item.evidence_count} evidence files · {item.note_count} internal
              notes {item.sensitive && '· Sensitive'}
            </footer>
            <div className="row">
              {['level_2', 'level_3', 'level_4'].map((level) => (
                <button
                  key={level}
                  onClick={() => void escalate(item.id, level)}
                >
                  Set {level.replace('_', ' ')}
                </button>
              ))}
            </div>
          </article>
        ))}
        <p>{message}</p>
      </main>
    </Protected>
  );
}
