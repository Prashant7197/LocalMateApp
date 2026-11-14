'use client';
import { useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';
type Summary = {
  authorized_minor: number;
  captured_minor: number;
  refunded_minor: number;
  scheduled_payout_minor: number;
  failed_payments: number;
  failed_payouts: number;
};
export function FinanceDashboard() {
  const [value, setValue] = useState<Summary | null>(null);
  const [message, setMessage] = useState('Loading finance controls…');
  async function load() {
    try {
      const response = await apiFetch('/admin/finance/summary');
      setValue(await response.json());
      setMessage('');
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : 'Finance data unavailable',
      );
    }
  }
  useEffect(() => {
    void load();
  }, []);
  async function reconcile() {
    setMessage('Reconciling provider transactions…');
    try {
      const response = await apiFetch('/admin/finance/reconcile', {
        method: 'POST',
      });
      const result = await response.json();
      setMessage(`Checked ${result.checked}; ${result.mismatches} mismatches.`);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : 'Reconciliation failed',
      );
    }
  }
  const money = (minor: number) =>
    new Intl.NumberFormat(undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(minor / 100);
  return (
    <main className="studio-shell">
      <header>
        <p className="eyebrow">Administration</p>
        <h1>Finance operations</h1>
        <p>
          Provider reconciliation, captured funds, refunds and guide payout
          health.
        </p>
      </header>
      <section className="finance-grid">
        {value && (
          <>
            <article className="panel">
              <span>Authorized</span>
              <strong>{money(value.authorized_minor)}</strong>
            </article>
            <article className="panel">
              <span>Captured</span>
              <strong>{money(value.captured_minor)}</strong>
            </article>
            <article className="panel">
              <span>Refunded</span>
              <strong>{money(value.refunded_minor)}</strong>
            </article>
            <article className="panel">
              <span>Scheduled payouts</span>
              <strong>{money(value.scheduled_payout_minor)}</strong>
            </article>
            <article className="panel alert">
              <span>Failed payments</span>
              <strong>{value.failed_payments}</strong>
            </article>
            <article className="panel alert">
              <span>Failed payouts</span>
              <strong>{value.failed_payouts}</strong>
            </article>
          </>
        )}
      </section>
      <button className="primary" onClick={reconcile}>
        Run reconciliation
      </button>
      <p role="status">{message}</p>
    </main>
  );
}
