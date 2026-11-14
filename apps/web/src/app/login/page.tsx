import { AuthForm } from '@/components/auth-form';
export default async function LoginPage({ searchParams }: { searchParams: Promise<{ registered?: string; expired?: string }> }) {
  const query = await searchParams;
  return (
    <main>
      {query.registered && <p className="notice">Account created. Verify your email, then sign in.</p>}
      {query.expired && <p className="notice">Your session expired. Please sign in again.</p>}
      <AuthForm mode="login" />
    </main>
  );
}
