'use client';
import { FormEvent, useEffect, useState } from 'react';
import Link from 'next/link';

type Result = { id: string; source: string; kind: string; category: string; name: string; coordinates?: { latitude: number; longitude: number }; address?: string; summary?: string; price?: number; currency?: string; rating?: number; distance_meters?: number; attribution: string; source_url?: string };
type Search = { results: Result[]; categories: Record<string, number>; total: number; has_more: boolean; attributions: string[]; provider_status: { provider: string; available: boolean }[] };
const api = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1';
const labels: Record<string, string> = { tourist_attraction: 'Attractions', hidden_place: 'Hidden places', hotel: 'Hotels', hostel: 'Hostels', homestay: 'Homestays', guest_house: 'Guest houses', resort: 'Resorts', apartment: 'Apartments', campsite_glamping: 'Camping & glamping', restaurant_cafe: 'Food & cafés', local_guide: 'Local guides', tour_experience: 'Tours & experiences' };

export function PlaceDiscovery() {
  const [data, setData] = useState<Search>({ results: [], categories: {}, total: 0, has_more: false, attributions: [], provider_status: [] });
  const [status, setStatus] = useState('Explore a destination or use your location.');
  const [view, setView] = useState<'split' | 'list' | 'map'>('split');
  const [location, setLocation] = useState<{ latitude: number; longitude: number } | null>(null);
  const [query, setQuery] = useState(''); const [category, setCategory] = useState(''); const [page, setPage] = useState(1);
  async function search(nextPage = 1) {
    const p = new URLSearchParams({ page: String(nextPage), page_size: '24', sort: location ? 'distance' : 'relevance' });
    if (query) p.set('q', query); if (category) p.append('categories', category);
    if (location) { p.set('latitude', String(location.latitude)); p.set('longitude', String(location.longitude)); p.set('max_distance_meters', '25000'); }
    const filters = document.querySelector<HTMLFormElement>('.discovery-filters');
    if (filters) new FormData(filters).forEach((value, key) => { if (value) p.append(key, String(value)); });
    try { const response = await fetch(`${api}/search?${p}`); if (!response.ok) throw new Error(); setData((await response.json()) as Search); setPage(nextPage); setStatus(location ? 'Showing discovery results near you.' : 'Showing destination matches.'); }
    catch { setStatus('Live providers are unavailable. Curated discovery will return when the service reconnects.'); }
  }
  function locate() { if (!navigator.geolocation) return setStatus('Location is unavailable. Search by destination instead.'); setStatus('Requesting location permission…'); navigator.geolocation.getCurrentPosition(({ coords }) => { setLocation({ latitude: coords.latitude, longitude: coords.longitude }); setStatus('Location enabled. Search to refresh nearby results.'); }, () => setStatus('Location was not shared. Search by destination instead.')); }
  useEffect(() => { void search(); }, []);
  function submit(event: FormEvent) { event.preventDefault(); void search(1); }
  return <section className="discover">
    <header className="discovery-hero"><p className="eyebrow">DISCOVER WITH LOCALMATE</p><h1>One destination. Every way to experience it.</h1><form onSubmit={submit} className="discovery-search"><input aria-label="Destination search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Where do you want to go?" /><button>Search</button></form><div className="discovery-actions"><button type="button" className="secondary" onClick={locate}>◎ Near me</button><div className="view-switch"><button onClick={() => setView('list')}>List</button><button onClick={() => setView('split')}>Split</button><button onClick={() => setView('map')}>Map</button></div></div><p aria-live="polite">{status}</p></header>
    <nav className="category-scroll" aria-label="Categories"><button className={!category ? 'active' : ''} onClick={() => setCategory('')}>All</button>{Object.entries(labels).map(([key, label]) => <button className={category === key ? 'active' : ''} onClick={() => setCategory(key)} key={key}>{label}{data.categories[key] ? ` · ${data.categories[key]}` : ''}</button>)}</nav>
    <form className="discovery-filters" onChange={() => void search(1)}><label>Min price<input name="min_price" type="number" min="0" /></label><label>Rating<select name="min_rating"><option value="">Any</option><option value="4">4+</option><option value="4.5">4.5+</option></select></label><label>Check in<input name="check_in" type="date" /></label><label>Check out<input name="check_out" type="date" /></label><label>Guests<input name="guests" type="number" min="1" defaultValue="1" /></label><label>Rooms<input name="rooms" type="number" min="1" defaultValue="1" /></label></form>
    <div className={`discovery-results ${view}`}><div className="place-list" aria-label={`${data.total} results`}>{data.results.map((place) => <article key={`${place.source}:${place.id}`}><div><small>{labels[place.category] ?? place.category}</small><h2>{place.name}</h2><p>{place.summary ?? place.address}</p>{place.rating != null && <p>★ {place.rating.toFixed(1)}</p>}{place.price != null && <strong>{place.currency} {place.price}</strong>}{place.distance_meters != null && <p>{(place.distance_meters / 1000).toFixed(1)} km away</p>}</div><footer>{place.source === 'localmate' ? <Link href={`/places/${place.id}`}>View details</Link> : place.source_url ? <a href={place.source_url}>View source</a> : <span>Provider details unavailable</span>}<span>{place.attribution}</span></footer></article>)}</div><div className="map-shell"><div className="map-grid" />{data.results.filter((item) => item.coordinates).map((place, i) => <button className="pin" key={`${place.source}:${place.id}`} style={{ left: `${12 + ((i * 23) % 76)}%`, top: `${18 + ((i * 31) % 65)}%` }} title={place.name}>{place.category === 'hidden_place' ? '✦' : '●'}</button>)}<span className="map-label">Provider-neutral map · {data.attributions.join(' · ')}</span></div></div>
    <footer className="search-pagination"><button disabled={page === 1} onClick={() => void search(page - 1)}>Previous</button><span>Page {page}</span><button disabled={!data.has_more} onClick={() => void search(page + 1)}>Next</button></footer>{data.provider_status.some((item) => !item.available) && <aside className="provider-notice">Some live providers are temporarily unavailable; curated results are still shown.</aside>}
  </section>;
}
