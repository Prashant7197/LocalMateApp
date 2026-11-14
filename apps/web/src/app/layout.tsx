import type { Metadata } from 'next';
import './styles.css';
import { SiteShell } from '@/components/site-shell';
export const metadata: Metadata = {
  title: 'LocalMate AI',
  description: 'Local-guide marketplace',
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body><SiteShell>{children}</SiteShell></body>
    </html>
  );
}
