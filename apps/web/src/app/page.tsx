import Link from 'next/link';
import { FEATURES } from '@/lib/features';

const features = [
  ['Discover with context', 'Search curated local places, stays, guides and experiences in one destination view.'],
  ['Plan with confidence', 'Build a flexible itinerary, keep your bookings separate, and see where your budget is going.'],
  ['Ask a grounded assistant', 'Recommendations cite LocalMate sources and clearly label unavailable real-time information.'],
].filter(([title]) => FEATURES.assistant || title !== 'Ask a grounded assistant');

export default function Home() {
  return (
    <main className="home">
      <section className="hero">
        <div><p className="eyebrow">LOCAL KNOWLEDGE, THOUGHTFULLY CONNECTED</p><h1>Travel beyond the obvious.</h1><p className="lede">LocalMate AI connects destinations, stays, experiences and practical trip planning—so every choice feels more considered.</p><div className="hero-actions"><Link className="button-link" href="/discover">Explore destinations</Link>{FEATURES.assistant && <Link className="text-link" href="/assistant">Plan with AI →</Link>}</div></div>
        <aside className="hero-card"><span>YOUR NEXT TRIP</span><h2>Start with a place. Let the details find their way in.</h2><p>Search places, compare stays, then turn the shortlist into a day-by-day plan.</p><Link href="/stays">Browse stays</Link></aside>
      </section>
      <section className="feature-section"><p className="eyebrow">ONE PLACE, MANY POSSIBILITIES</p><h2>Everything you need to shape a journey that feels like yours.</h2><div className="feature-grid">{features.map(([title, text], index) => <article key={title}><span>0{index + 1}</span><h3>{title}</h3><p>{text}</p></article>)}</div></section>
      <section className="home-cta"><div><p className="eyebrow">READY WHEN YOU ARE</p><h2>Find the places you’ll remember.</h2></div><Link className="button-link" href="/register">Create your travel space</Link></section>
    </main>
  );
}
