'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { clearAuth, hasAccessToken } from '@/lib/auth';
import { FEATURES } from '@/lib/features';

const links = [
  ['Discover', '/discover'],
  ['Stays', '/stays'],
  ['AI planner', '/assistant'],
  ['Trips', '/trips'],
].filter(([, href]) => FEATURES.assistant || href !== '/assistant');

export function SiteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => setSignedIn(hasAccessToken()), [pathname]);

  function signOut() {
    clearAuth();
    setSignedIn(false);
    router.push('/');
  }

  return (
    <div className="site-shell">
      <header className="site-header">
        <Link className="brand" href="/" aria-label="LocalMate AI home">
          <span className="brand-mark">L</span>
          <span>LocalMate <i>AI</i></span>
        </Link>
        <nav aria-label="Primary navigation">
          {links.map(([label, href]) => (
            <Link className={pathname === href ? 'active' : ''} href={href} key={href}>
              {label}
            </Link>
          ))}
        </nav>
        <div className="header-actions">
          {signedIn ? (
            <>
              <Link className="text-link" href="/account">Account</Link>
              <button className="quiet-button" onClick={signOut}>Sign out</button>
            </>
          ) : (
            <>
              <Link className="text-link" href="/login">Sign in</Link>
              <Link className="button-link" href="/register">Start planning</Link>
            </>
          )}
        </div>
      </header>
      {children}
      <footer className="site-footer">
        <div><strong>LocalMate AI</strong><p>Travel with a better local perspective.</p></div>
        <nav aria-label="Footer navigation"><Link href="/discover">Explore</Link><Link href="/stays">Stays</Link>{FEATURES.assistant && <Link href="/assistant">AI planner</Link>}<Link href="/login">Sign in</Link></nav>
      </footer>
    </div>
  );
}
