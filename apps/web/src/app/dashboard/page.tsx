import { Protected } from '@/components/protected';
export default function Dashboard() {
  return (
    <Protected>
      <main>
        <p className="eyebrow">YOUR LOCALMATE</p>
        <h1>Where to next?</h1>
        <p>
          Your protected traveller dashboard is ready for marketplace features.
        </p>
        <p>
          <a href="/guide/onboarding">Become a guide</a> ·{' '}
          <a href="/admin/verifications">Verification admin</a>
        </p>
      </main>
    </Protected>
  );
}
