import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  FadeIn,
  Notice,
  Screen,
  ScreenHeader,
  StateView,
} from '../components/ui';
import { apiFetch } from '../lib/auth';
import { colors, radius, spacing, type } from '../theme';

type Item = {
  guide_id: string;
  state: string;
  bio: string;
  document_count: number;
};

type Loaded = { items: Item[] } | { error: string };

async function fetchQueue(): Promise<Loaded> {
  try {
    return {
      items: (await (
        await apiFetch('/admin/guide-verifications')
      ).json()) as Item[],
    };
  } catch (e) {
    return { error: e instanceof Error ? e.message : 'Unable to load' };
  }
}

export default function Page() {
  const [items, setItems] = useState<Item[]>([]);
  const [error, setError] = useState('');
  const [phase, setPhase] = useState<'loading' | 'ready'>('loading');
  const [deciding, setDeciding] = useState<string | null>(null);

  const apply = useCallback((result: Loaded) => {
    if ('error' in result) setError(result.error);
    else {
      setItems(result.items);
      setError('');
    }
    setPhase('ready');
  }, []);

  useEffect(() => {
    let mounted = true;
    void fetchQueue().then((result) => {
      if (mounted) apply(result);
    });
    return () => {
      mounted = false;
    };
  }, [apply]);

  async function decide(id: string, decision: 'approved' | 'rejected') {
    setDeciding(`${id}:${decision}`);
    try {
      await apiFetch(`/admin/guide-verifications/${id}/decision`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision,
          rejection_reason:
            decision === 'rejected' ? 'Documents require correction' : null,
        }),
      });
      apply(await fetchQueue());
    } catch (e) {
      setError(
        e instanceof Error ? e.message : 'Unable to record the decision',
      );
    } finally {
      setDeciding(null);
    }
  }

  return (
    <Screen>
      <ScreenHeader back eyebrow="Trust & safety" title="Verification queue" />
      {error ? <Notice kind="danger" message={error} /> : null}
      {phase === 'loading' ? (
        <StateView kind="loading" title="Loading applications" />
      ) : items.length === 0 && !error ? (
        <StateView
          kind="empty"
          icon="shield-checkmark-outline"
          title="Queue is clear"
          message="New guide applications will appear here."
        />
      ) : (
        items.map((item, index) => (
          <FadeIn key={item.guide_id} delay={Math.min(index, 6) * 50}>
            <Card>
              <View style={styles.row}>
                <View style={styles.state}>
                  <Text style={styles.stateText}>
                    {item.state.replaceAll('_', ' ')}
                  </Text>
                </View>
                <Text style={[type.caption, { color: colors.inkMuted }]}>
                  {item.document_count}{' '}
                  {item.document_count === 1 ? 'document' : 'documents'}
                </Text>
              </View>
              <Text
                numberOfLines={5}
                style={[type.body, { color: colors.ink }]}
              >
                {item.bio}
              </Text>
              <View style={styles.actions}>
                <Button
                  label="Reject"
                  variant="secondary"
                  icon="close"
                  loading={deciding === `${item.guide_id}:rejected`}
                  disabled={deciding !== null}
                  onPress={() => void decide(item.guide_id, 'rejected')}
                  style={styles.flex}
                />
                <Button
                  label="Approve"
                  icon="checkmark"
                  loading={deciding === `${item.guide_id}:approved`}
                  disabled={deciding !== null}
                  onPress={() => void decide(item.guide_id, 'approved')}
                  style={styles.flex}
                />
              </View>
            </Card>
          </FadeIn>
        ))
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  state: {
    backgroundColor: colors.warningSoft,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  stateText: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.warning,
    textTransform: 'capitalize',
  },
  actions: { flexDirection: 'row', gap: spacing.md, marginTop: spacing.sm },
});
