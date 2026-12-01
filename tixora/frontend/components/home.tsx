'use client';
import Link from 'next/link';
import { ArrowRight, ArrowUpRight } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api, Event, date } from '@/lib/api';
import { EventCard } from './event-card';

export function Home() {
  const [events, setEvents] = useState<Event[] | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api<Event[]>('/events').then(setEvents).catch(e => setError(e.message)); }, []);
  const featured = events?.[0];
  return <>
    <section className="hero hero-simple">
      <div className="hero-img"/><div className="hero-overlay"/>
      <div className="wrap hero-content">
        <div className="hero-eyebrow"><span className="status-dot"/> FIND YOUR NEXT MOMENT</div>
        <h1>DON’T JUST WATCH.<br/><em>BE THERE.</em></h1>
        <p>Big moments belong in the stands. Find your seat and be part of something unforgettable.</p>
        <div className="hero-buttons">
          <Link className="btn btn-light" href={featured ? `/events/${featured.slug}` : '/events'}>{featured ? "Explore the event" : "Browse events"} <ArrowUpRight size={18}/></Link>
          <Link href="/events" className="hero-text-link">All events <ArrowRight size={16}/></Link>
        </div>
      </div>
      {featured && <div className="hero-bottom"><div className="wrap hero-bottom-inner">
        <div className="hero-event"><span className="hero-date">{date(featured.starts_at,{day:'2-digit'})}<small>{date(featured.starts_at,{month:'short'}).toUpperCase()}<br/>{date(featured.starts_at,{year:'numeric'})}</small></span><div><b>{featured.title}</b><small>{featured.venue} · {featured.city}</small></div></div>
        <div className="hero-bottom-right"><span>FEATURED EVENT</span><Link href={`/events/${featured.slug}`} aria-label="View featured event"><ArrowUpRight size={20}/></Link></div>
      </div></div>}
    </section>
    <section className="events-section" id="events"><div className="wrap">
      <div className="section-heading"><div><div className="eyebrow"><span className="eyebrow-line"/> FIND YOUR NEXT MOMENT</div><h2>Upcoming events<span className="heading-dot">.</span></h2><p>Choose an event and find your seat.</p></div><Link href="/events" className="outline-link">All events <ArrowUpRight size={16}/></Link></div>
      {error ? <div className="loading-box">Events are temporarily unavailable. Please refresh.</div> : !events ? <div className="loading-box">Loading events…</div> : !events.length ? <div className="loading-box">No upcoming events yet. Please check back soon.</div> : <div className="home-event-grid">{events.slice(0,3).map((event,i)=><EventCard key={event.id} event={event} index={i}/>)}</div>}
      <div className="home-categories"><span>EXPLORE BY CATEGORY</span>{['Football','Music','Culture'].map(category=><Link key={category} href={`/events?category=${category}`}>{category} <ArrowUpRight size={14}/></Link>)}</div>
    </div></section>
  </>;
}
