'use client';

import { FormEvent, useState } from 'react';
import { useRouter } from 'next/navigation';
import { login, register, saveAuth } from '@/lib/auth';

export function AuthForm({ mode }: { mode: 'login' | 'register' }) {
  const router = useRouter();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    const data = new FormData(event.currentTarget);
    try {
      if (mode === 'register') {
        if (data.get('password') !== data.get('confirmPassword')) {
          throw new Error('Passwords do not match');
        }
        await register(
          String(data.get('email')),
          String(data.get('password')),
          String(data.get('displayName')),
        );
        router.push('/login?registered=1');
      } else {
        const tokens = await login(
          String(data.get('email')),
          String(data.get('password')),
        );
        saveAuth(tokens);
        router.replace('/dashboard');
      }
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : 'Something went wrong',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-card" onSubmit={submit}>
      <p className="eyebrow">LOCALMATE AI</p>
      <h1>{mode === 'login' ? 'Welcome back.' : 'Travel starts here.'}</h1>
      {mode === 'register' && (
        <input name="displayName" placeholder="Display name" required />
      )}
      <input
        name="email"
        type="email"
        autoComplete="email"
        placeholder="Email"
        required
      />
      <label className="password-field">Password
        <span>
          <input name="password" type={showPassword ? 'text' : 'password'} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} placeholder="Password" minLength={12} required />
          <button type="button" className="toggle-password" onClick={() => setShowPassword((value) => !value)}>{showPassword ? 'Hide' : 'Show'}</button>
        </span>
      </label>
      {mode === 'register' && <label className="password-field">Confirm password<input name="confirmPassword" type={showPassword ? 'text' : 'password'} autoComplete="new-password" placeholder="Confirm password" minLength={12} required /></label>}
      {mode === 'register' && <p className="form-hint">Use at least 12 characters. We’ll send a verification email before you can sign in.</p>}
      {error && <p className="error">{error}</p>}
      <button disabled={busy}>
        {busy
          ? 'Please wait…'
          : mode === 'login'
            ? 'Sign in'
            : 'Create account'}
      </button>
      <a href={mode === 'login' ? '/register' : '/login'}>
        {mode === 'login' ? 'Create an account' : 'I already have an account'}
      </a>
    </form>
  );
}
