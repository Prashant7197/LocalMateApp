import { useCallback, useEffect, useState } from 'react';
import {
  getMe,
  getProfile,
  type CurrentUser,
  type TravellerProfile,
} from '../lib/auth';

type Account = {
  user: CurrentUser | null;
  profile: TravellerProfile | null;
  loading: boolean;
  error: string;
  reload: () => Promise<void>;
};

type Loaded =
  | { user: CurrentUser; profile: TravellerProfile | null }
  | { error: string };

/** Pure fetch: /auth/me and /profiles/me together. A missing profile is not an error. */
async function fetchAccount(): Promise<Loaded> {
  try {
    const [user, profile] = await Promise.all([
      getMe(),
      getProfile().catch(() => null),
    ]);
    return { user, profile };
  } catch (reason) {
    return {
      error:
        reason instanceof Error
          ? reason.message
          : 'Unable to load your account',
    };
  }
}

/** Loads the signed-in user and traveller profile. */
export function useAccount(): Account {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [profile, setProfile] = useState<TravellerProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const apply = useCallback((result: Loaded) => {
    if ('error' in result) setError(result.error);
    else {
      setUser(result.user);
      setProfile(result.profile);
      setError('');
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    let active = true;
    void fetchAccount().then((result) => {
      if (active) apply(result);
    });
    return () => {
      active = false;
    };
  }, [apply]);

  const reload = useCallback(async () => {
    setLoading(true);
    apply(await fetchAccount());
  }, [apply]);

  return { user, profile, loading, error, reload };
}

/** Name to greet the user by: profile display name, else the email's local part. */
export function displayName(
  user: CurrentUser | null,
  profile: TravellerProfile | null,
): string | null {
  if (profile?.display_name) return profile.display_name;
  if (user?.email) return user.email.split('@')[0];
  return null;
}
