'use client';
import { FormEvent, useState } from 'react';
import { apiFetch } from '@/lib/api';

type Property = { id: string; name: string; category: string; locality: string; region: string; amenities: string[]; rating: number; from_price?: string; currency?: string };
const api = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1';

export function PropertyMarketplace() {
  const [items, setItems] = useState<Property[]>([]); const [compare, setCompare] = useState<string[]>([]); const [comparison, setComparison] = useState<Property[]>([]); const [status, setStatus] = useState('Search verified LocalMate stays.');
  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const params = new URLSearchParams(); new FormData(event.currentTarget).forEach((v, k) => { if (v) params.append(k, String(v)); });
    try { const response = await fetch(`${api}/properties/search?${params}`); if (!response.ok) throw new Error(); const data = await response.json() as { results: Property[] }; setItems(data.results); setStatus(`${data.results.length} properties found.`); } catch { setStatus('Property search is temporarily unavailable.'); }
  }
  async function compareSelected() { try { const params = new URLSearchParams(); compare.forEach((id) => params.append('ids', id)); const response = await fetch(`${api}/properties/compare?${params}`); if (!response.ok) throw new Error(); const data = await response.json() as { properties: Property[] }; setComparison(data.properties); } catch { setStatus('Comparison is temporarily unavailable.'); } }
  async function save(propertyId: string) { try { await apiFetch(`/properties/${propertyId}/save`, { method: 'POST' }); setStatus('Property saved to your account.'); } catch (error) { setStatus(error instanceof Error ? error.message : 'Sign in to save properties.'); } }
  return <section className="marketplace"><header><p className="eyebrow">LOCALMATE STAYS</p><h1>Stay somewhere worth remembering.</h1><p aria-live="polite">{status}</p></header>
    <form className="property-search" onSubmit={search}><input name="q" placeholder="Destination or property" /><input name="check_in" type="date" aria-label="Check in" /><input name="check_out" type="date" aria-label="Check out" /><input name="adults" type="number" min="1" defaultValue="2" aria-label="Adults" /><select name="categories" aria-label="Property type"><option value="">Any stay</option>{['hotel','hostel','homestay','guest-house','resort','apartment','villa','farm-stay','campsite','glamping','tree-house','houseboat'].map(x => <option key={x}>{x}</option>)}</select><button>Search</button></form>
    {compare.length >= 2 && <aside className="compare-bar">{comparison.length ? <div className="comparison-table">{comparison.map((item) => <div key={item.id}><strong>{item.name}</strong><span>★ {item.rating}</span><span>{item.amenities.join(' · ')}</span><span>{item.from_price ? `${item.currency} ${item.from_price} / night` : 'Price unavailable'}</span></div>)}</div> : <><span>{compare.length} stays selected.</span><button onClick={() => void compareSelected()}>Compare selected</button></>}</aside>}
    <div className="property-grid">{items.map(item => <article key={item.id}><div className="property-photo">{item.category}</div><small>{item.locality}, {item.region}</small><h2>{item.name}</h2><p>★ {item.rating} · {item.amenities.slice(0, 3).join(' · ')}</p><strong>{item.from_price ? `${item.currency} ${item.from_price} / night` : 'Check availability'}</strong><div className="row"><label><input type="checkbox" checked={compare.includes(item.id)} disabled={!compare.includes(item.id) && compare.length === 5} onChange={() => { setComparison([]); setCompare(old => old.includes(item.id) ? old.filter(id => id !== item.id) : [...old, item.id]); }} /> Compare</label><button className="secondary" onClick={() => void save(item.id)}>Save</button></div></article>)}</div>
  </section>;
}
