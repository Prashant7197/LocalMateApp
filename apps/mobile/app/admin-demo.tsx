import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  Notice,
  Screen,
  ScreenHeader,
  StateView,
} from '../components/ui';
import { apiFetch } from '../lib/auth';
import { colors, spacing, type } from '../theme';

type Status = {
  environment: string;
  seeding_allowed: boolean;
  counts: Record<string, number>;
  total: number;
};
type Blocked = { table: string; id: string; reasons: string[] };
type CleanupResult = {
  executed: boolean;
  plan: { deletable: Record<string, number>; blocked: Blocked[] };
  deleted?: Record<string, number>;
  ai_conversations_linked_to_demo_destinations: number;
};

const SHOWN = [
  'destinations',
  'attractions',
  'guides',
  'stays',
  'experiences',
  'knowledge records',
];

async function fetchStatus(): Promise<Status> {
  return (await (await apiFetch('/admin/demo-data')).json()) as Status;
}

/**
 * Admin-only demo data controls. The API enforces the admin role; this screen is
 * only linked from Profile for admins. Deletion always previews a plan first.
 */
export default function DemoDataAdmin() {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState('');
  const [plan, setPlan] = useState<CleanupResult | null>(null);
  const [busy, setBusy] = useState<'seed' | 'plan' | 'delete' | null>(null);
  const [message, setMessage] = useState('');

  const apply = useCallback((value: Status) => {
    setStatus(value);
    setError('');
  }, []);

  useEffect(() => {
    let active = true;
    fetchStatus()
      .then((value) => active && apply(value))
      .catch(
        (reason: unknown) =>
          active &&
          setError(reason instanceof Error ? reason.message : 'Unable to load'),
      );
    return () => {
      active = false;
    };
  }, [apply]);

  async function run(kind: 'seed' | 'plan' | 'delete') {
    setBusy(kind);
    setMessage('');
    try {
      if (kind === 'seed') {
        await apiFetch('/admin/demo-data/seed', { method: 'POST' });
        setMessage(
          'Demo data seeded. Existing demo records were updated, not duplicated.',
        );
        setPlan(null);
      } else {
        const response = await apiFetch(
          `/admin/demo-data/cleanup?execute=${kind === 'delete'}`,
          { method: 'POST' },
        );
        const result = (await response.json()) as CleanupResult;
        setPlan(kind === 'plan' ? result : null);
        if (kind === 'delete') {
          const removed = Object.values(result.deleted ?? {}).reduce(
            (a, b) => a + b,
            0,
          );
          setMessage(
            `Removed ${removed} demo rows.${result.plan.blocked.length ? ` ${result.plan.blocked.length} were kept because real data depends on them.` : ''}`,
          );
        }
      }
      apply(await fetchStatus());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Request failed');
    } finally {
      setBusy(null);
    }
  }

  const deletable = plan
    ? Object.values(plan.plan.deletable).reduce((a, b) => a + b, 0)
    : 0;

  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="Administration"
        title="Demo data"
        subtitle="Development sample travel data. Real records are never modified."
      />
      {error ? <Notice kind="danger" message={error} /> : null}
      {message ? <Notice kind="success" message={message} /> : null}
      {!status && !error ? (
        <StateView kind="loading" title="Loading demo data status" />
      ) : status ? (
        <>
          <Card>
            <Text style={[type.caption, { color: colors.inkMuted }]}>
              Environment: {status.environment}
            </Text>
            {SHOWN.map((label) => (
              <View key={label} style={styles.row}>
                <Text
                  style={[
                    type.body,
                    styles.flex,
                    { color: colors.ink, textTransform: 'capitalize' },
                  ]}
                >
                  {label}
                </Text>
                <Text style={[type.bodyStrong, { color: colors.ink }]}>
                  {status.counts[label] ?? 0}
                </Text>
              </View>
            ))}
            <View style={[styles.row, styles.total]}>
              <Text
                style={[type.bodyStrong, styles.flex, { color: colors.ink }]}
              >
                All demo rows
              </Text>
              <Text style={[type.bodyStrong, { color: colors.ink }]}>
                {status.total}
              </Text>
            </View>
          </Card>
          <Button
            label="Seed or refresh demo data"
            icon="cloud-download-outline"
            loading={busy === 'seed'}
            disabled={!status.seeding_allowed || busy !== null}
            onPress={() => void run('seed')}
          />
          <Button
            label="Preview cleanup"
            variant="secondary"
            icon="search-outline"
            loading={busy === 'plan'}
            disabled={busy !== null || status.total === 0}
            onPress={() => void run('plan')}
          />
          {plan && (
            <Card>
              <Text style={[type.bodyStrong, { color: colors.ink }]}>
                {deletable} demo rows can be removed.
              </Text>
              {plan.plan.blocked
                .filter((b) => !b.reasons[0]?.startsWith('kept with'))
                .map((b) => (
                  <Text
                    key={`${b.table}:${b.id}`}
                    style={[type.caption, { color: colors.warning }]}
                  >
                    Kept {b.table}: {b.reasons.join('; ')}
                  </Text>
                ))}
              {plan.ai_conversations_linked_to_demo_destinations > 0 ? (
                <Text style={[type.caption, { color: colors.inkMuted }]}>
                  {plan.ai_conversations_linked_to_demo_destinations} AI
                  conversations reference demo destinations; those destinations
                  are kept. Use the CLI option --detach-conversations to unlink
                  them while keeping the conversations.
                </Text>
              ) : null}
              <Button
                label={`Delete ${deletable} demo rows`}
                variant="danger"
                icon="trash-outline"
                loading={busy === 'delete'}
                disabled={busy !== null || deletable === 0}
                onPress={() => void run('delete')}
              />
            </Card>
          )}
        </>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 4 },
  total: {
    borderTopWidth: 1,
    borderTopColor: colors.line,
    marginTop: spacing.xs,
    paddingTop: spacing.sm,
  },
});
