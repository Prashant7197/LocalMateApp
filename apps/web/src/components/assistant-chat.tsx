'use client';

import { FormEvent, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { Protected } from './protected';

type Message = { role: 'user' | 'assistant'; content: string };
type AssistantResponse = {
  conversation_id: string; message: string; follow_up_questions: string[];
  recommendations: { id: string; title: string; kind: string; explanation: string; price_minor?: number; currency?: string; availability: string }[];
  sources: { source_id: string; title: string; provider: string; real_time: boolean }[];
  budget?: { total_minor?: number; currency: string; assumptions: string[]; unavailable_components: string[] };
  itinerary?: { title: string; summary: string; days: { day_index: number; theme: string; items: { title: string; start_time: string; recommendation_reason: string }[] }[] };
  disclaimers: string[]; unavailable_real_time_information: string[];
};

function money(value: number | undefined, currency: string | undefined) {
  return value == null || !currency ? null : new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(value / 100);
}

export function AssistantChat() {
  const [messages, setMessages] = useState<Message[]>([{ role: 'assistant', content: 'Tell me where you want to go and what kind of trip you have in mind.' }]);
  const [response, setResponse] = useState<AssistantResponse | null>(null);
  const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const [conversationId, setConversationId] = useState<string | null>(null);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget); const content = String(form.get('message') ?? '').trim();
    const context = { destination: form.get('destination') || undefined, start_date: form.get('start_date') || undefined, end_date: form.get('end_date') || undefined, currency: form.get('currency') || undefined, travellers: { adults: Number(form.get('adults') || 1), children: 0, infants: 0, seniors: 0 } };
    if (!content) return; setMessages((old) => [...old, { role: 'user', content }]); setBusy(true); setError(''); event.currentTarget.reset();
    try {
      const path = conversationId ? `/ai/assistant/conversations/${conversationId}/messages` : '/ai/assistant/messages';
      const result = await apiFetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: content, context }) });
      const data = await result.json() as AssistantResponse; setConversationId(data.conversation_id); setResponse(data); setMessages((old) => [...old, { role: 'assistant', content: data.message }]);
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'The assistant is unavailable.'); } finally { setBusy(false); }
  }

  function resetConversation() { setConversationId(null); setResponse(null); setError(''); setMessages([{ role: 'assistant', content: 'Tell me where you want to go and what kind of trip you have in mind.' }]); }
  return <Protected><main className="assistant-page"><header><p className="eyebrow">LOCALMATE AI ASSISTANT</p><h1>Turn a good idea into a considered trip.</h1><p>It only uses retrieved LocalMate information and asks when essential trip details are missing.</p><button className="secondary" onClick={resetConversation}>Start a new conversation</button></header><div className="assistant-layout"><section className="chat-panel" aria-label="Travel assistant conversation"><div className="messages">{messages.map((item, index) => <p className={item.role} key={`${item.role}-${index}`}>{item.content}</p>)}</div><form onSubmit={send}><div className="assistant-context"><input name="destination" placeholder="Destination (optional)" /><input name="start_date" type="date" aria-label="Trip start date" /><input name="end_date" type="date" aria-label="Trip end date" /><input name="adults" type="number" min="1" defaultValue="1" aria-label="Adults" /><input name="currency" placeholder="Currency e.g. INR" maxLength={3} /></div><textarea name="message" placeholder="Ask about a destination, stay, itinerary, budget or local experience…" required /><button disabled={busy}>{busy ? 'Thinking…' : 'Send message'}</button></form>{error && <p className="error">{error}</p>}</section><aside className="assistant-results">{response ? <><h2>Trip notes</h2>{response.follow_up_questions.length > 0 && <section><strong>A few details first</strong>{response.follow_up_questions.map((question) => <p key={question}>{question}</p>)}</section>}{response.recommendations.length > 0 && <section><strong>Retrieved recommendations</strong>{response.recommendations.map((item) => <article key={item.id}><small>{item.kind} · {item.availability.replace('_', ' ')}</small><h3>{item.title}</h3><p>{item.explanation}</p><b>{money(item.price_minor, item.currency)}</b></article>)}</section>}{response.budget && <section><strong>Estimated cost</strong><p>{money(response.budget.total_minor, response.budget.currency) ?? 'Not enough retrieved pricing'}</p><small>{response.budget.assumptions.join(' · ')}</small></section>}{response.itinerary && <section><strong>{response.itinerary.title}</strong>{response.itinerary.days.map((day) => <p key={day.day_index}>Day {day.day_index}: {day.theme}</p>)}</section>}{response.unavailable_real_time_information.map((note) => <p className="notice" key={note}>{note}</p>)}<footer>{response.sources.map((source) => <small key={source.source_id}>{source.title} · {source.provider}</small>)}</footer></> : <p className="empty-state">Recommendations, sources and estimates will appear here after your first message.</p>}</aside></div></main></Protected>;
}
