'use client';
import Link from 'next/link';
import { Menu, X } from 'lucide-react';
import { usePathname } from 'next/navigation';
import { useState } from 'react';
export function Logo({light=false}:{light?:boolean}) { return <a href="/" className={'logo '+(light?'logo-light':'')} aria-label="Tixora home"><span className="logo-mark">T<span>.</span></span><span>TIXORA</span></a> }
export function Header(){
  const [open,setOpen]=useState(false);
  const path=usePathname();
  return <header className="site-header"><div className="wrap header-inner"><Logo/><nav aria-label="Main navigation" className={'nav '+(open?'nav-open':'')}>
    <a href="/" aria-current={path==='/'?'page':undefined} onClick={()=>setOpen(false)}>Home</a>
    <Link href="/events" aria-current={path.startsWith('/events')?'page':undefined} onClick={()=>setOpen(false)}>Events</Link>
    <Link href="/account" aria-current={path.startsWith('/account')?'page':undefined} onClick={()=>setOpen(false)}>My account</Link>
  </nav><div className="header-actions"><button className="menu-toggle" aria-label={open?'Close navigation':'Open navigation'} aria-expanded={open} onClick={()=>setOpen(!open)}>{open?<X/>:<Menu/>}</button></div></div>{process.env.NEXT_PUBLIC_PREVIEW_MODE==='true'&&<div className="preview-strip">PREVIEW MODE · SAMPLE INVENTORY · NO REAL PAYMENTS</div>}</header>
}
export function Footer(){return <footer className="footer"><div className="wrap"><div className="footer-top"><div><Logo light/><p>The moments are better<br/>when you’re there.</p></div><div className="footer-links"><div><span>EXPLORE</span><Link href="/events">All events</Link></div><div><span>SUPPORT</span><a href="mailto:hello@tixora.example">Contact us</a></div></div></div><div className="footer-bottom"><span>© {new Date().getFullYear()} Tixora. All rights reserved.</span><span>MADE FOR THE MOMENTS THAT MATTER.</span></div></div></footer>}
