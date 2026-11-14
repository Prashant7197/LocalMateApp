'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';

export function Protected({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!sessionStorage.getItem('localmate.access')) router.replace('/login');
    else setReady(true);
  }, [router]);
  return ready ? children : <main>Checking your session…</main>;
}
