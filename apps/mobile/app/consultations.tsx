import { useCallback, useEffect, useState } from 'react';
import { Linking, StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  FadeIn,
  Notice,
  Screen,
  ScreenHeader,
  SectionHeader,
  StateView,
  TextField,
} from '../components/ui';
import { apiFetch } from '../lib/auth';
import { colors, radius, spacing, type } from '../theme';

type Consultation = {
  id: string;
  status: string;
  currency: string;
  billed_minor: number;
  seconds_remaining: number;
};

const JOINABLE = ['ready', 'scheduled', 'active'];

async function fetchHistory(): Promise<Consultation[] | null> {
  try {
    return (await (
      await apiFetch('/consultations/history')
    ).json()) as Consultation[];
  } catch {
    return null;
  }
}

export default function Consultations() {
  const [speciality, setSpeciality] = useState('food');
  const [items, setItems] = useState<Consultation[]>([]);
  const [historyState, setHistoryState] = useState<
    'loading' | 'ready' | 'error'
  >('loading');
  const [remaining, setRemaining] = useState<number | null>(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [requesting, setRequesting] = useState(false);
  const [joining, setJoining] = useState<string | null>(null);

  const apply = useCallback((value: Consultation[] | null) => {
    if (value) {
      setItems(value);
      setHistoryState('ready');
    } else setHistoryState('error');
  }, []);

  useEffect(() => {
    let mounted = true;
    void fetchHistory().then((value) => {
      if (mounted) apply(value);
    });
    return () => {
      mounted = false;
    };
  }, [apply]);

  // Countdown for an active room; the server remains authoritative for the deadline.
  const counting = remaining !== null;
  useEffect(() => {
    if (!counting) return;
    const timer = setInterval(
      () => setRemaining((value) => Math.max(0, (value ?? 0) - 1)),
      1000,
    );
    return () => clearInterval(timer);
  }, [counting]);

  async function requestNow() {
    setRequesting(true);
    setError('');
    try {
      const response = await apiFetch('/consultations/requests', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind: 'instant',
          speciality,
          billing_kind: 'per_minute',
          fixed_minutes: 30,
        }),
      });
      const value = (await response.json()) as { matched_guide_ids: string[] };
      setMessage(
        `Request sent to ${value.matched_guide_ids.length} matching ${value.matched_guide_ids.length === 1 ? 'guide' : 'guides'}.`,
      );
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : 'Unable to send the request',
      );
    } finally {
      setRequesting(false);
    }
  }

  async function join(item: Consultation) {
    setJoining(item.id);
    setError('');
    try {
      const response = await apiFetch(`/consultations/${item.id}/join`, {
        method: 'POST',
      });
      const value = (await response.json()) as {
        seconds_remaining: number;
        room_url: string;
      };
      setRemaining(value.seconds_remaining);
      await Linking.openURL(value.room_url);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : 'Unable to join the call',
      );
    } finally {
      setJoining(null);
    }
  }

  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="LocalMate live"
        title="Talk to a local"
        subtitle="Calls are private and are not recorded."
      />

      <Card>
        <TextField
          label="What do you need help with?"
          icon="sparkles-outline"
          value={speciality}
          onChangeText={setSpeciality}
          placeholder="Speciality, e.g. food"
        />
        <Button
          label="Find a guide now"
          icon="call-outline"
          loading={requesting}
          onPress={() => void requestNow()}
        />
      </Card>
      {message ? <Notice kind="success" message={message} /> : null}
      {error ? <Notice kind="danger" message={error} /> : null}

      {remaining !== null && (
        <FadeIn style={styles.timer}>
          <Text style={[type.caption, { color: colors.onDarkMuted }]}>
            Time remaining
          </Text>
          <Text style={styles.timerText} accessibilityLiveRegion="polite">
            {Math.floor(remaining / 60)}:
            {String(remaining % 60).padStart(2, '0')}
          </Text>
        </FadeIn>
      )}

      <SectionHeader title="Your consultations" />
      {historyState === 'loading' ? (
        <StateView kind="loading" title="Loading history" />
      ) : historyState === 'error' ? (
        <StateView
          kind="error"
          title="History is unavailable"
          message="We couldn't load your consultations."
        />
      ) : items.length === 0 ? (
        <StateView
          kind="empty"
          icon="chatbubbles-outline"
          title="No consultations yet"
          message="Requests you send to guides will appear here."
        />
      ) : (
        items.map((item) => (
          <Card key={item.id}>
            <View style={styles.row}>
              <View
                style={[
                  styles.status,
                  JOINABLE.includes(item.status) && styles.statusLive,
                ]}
              >
                <Text
                  style={[
                    styles.statusText,
                    JOINABLE.includes(item.status) && { color: colors.success },
                  ]}
                >
                  {item.status.replaceAll('_', ' ')}
                </Text>
              </View>
              <Text style={[type.bodyStrong, { color: colors.ink }]}>
                {item.currency} {(item.billed_minor / 100).toFixed(2)}
              </Text>
            </View>
            {JOINABLE.includes(item.status) && (
              <Button
                label="Join securely"
                icon="videocam-outline"
                loading={joining === item.id}
                onPress={() => void join(item)}
              />
            )}
          </Card>
        ))
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  timer: {
    backgroundColor: colors.forest,
    borderRadius: radius.lg,
    padding: spacing.xl,
    alignItems: 'center',
    gap: 4,
  },
  timerText: {
    fontSize: 40,
    fontWeight: '800',
    color: colors.amber,
    fontVariant: ['tabular-nums'],
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  status: {
    backgroundColor: colors.surfaceMuted,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  statusLive: { backgroundColor: colors.successSoft },
  statusText: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.inkMuted,
    textTransform: 'capitalize',
  },
});
