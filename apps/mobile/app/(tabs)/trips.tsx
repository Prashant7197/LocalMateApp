import Ionicons from '@expo/vector-icons/Ionicons';
import { useCallback, useEffect, useState } from 'react';
import {
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import {
  Button,
  Card,
  Chip,
  FadeIn,
  Notice,
  Screen,
  ScreenHeader,
  StateView,
  TextField,
} from '../../components/ui';
import {
  cachedTrip,
  createTrip,
  formatMinor,
  listTrips,
  type Trip,
} from '../../lib/trips';
import { colors, radius, spacing, type } from '../../theme';

type Loaded =
  | { kind: 'online'; trips: Trip[] }
  | { kind: 'offline'; trip: Trip }
  | { kind: 'error' };

/** Trips from the API, falling back to the cached offline itinerary (unchanged behaviour). */
async function loadTrips(): Promise<Loaded> {
  try {
    return { kind: 'online', trips: await listTrips() };
  } catch {
    const cached = await cachedTrip();
    return cached ? { kind: 'offline', trip: cached } : { kind: 'error' };
  }
}

export default function Trips() {
  const [trips, setTrips] = useState<Trip[]>([]);
  const [active, setActive] = useState<Trip | null>(null);
  const [title, setTitle] = useState('');
  const [titleError, setTitleError] = useState('');
  const [status, setStatus] = useState('');
  const [phase, setPhase] = useState<'loading' | 'ready' | 'error'>('loading');
  const [creating, setCreating] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const apply = useCallback((result: Loaded) => {
    if (result.kind === 'online') {
      setTrips(result.trips);
      setActive(
        (current) =>
          result.trips.find((trip) => trip.id === current?.id) ??
          result.trips[0] ??
          null,
      );
      setStatus('');
      setPhase('ready');
    } else if (result.kind === 'offline') {
      setActive(result.trip);
      setStatus('You appear to be offline. Showing your saved itinerary.');
      setPhase('ready');
    } else setPhase('error');
  }, []);

  useEffect(() => {
    let mounted = true;
    void loadTrips().then((result) => {
      if (mounted) apply(result);
    });
    return () => {
      mounted = false;
    };
  }, [apply]);

  const refresh = useCallback(async () => apply(await loadTrips()), [apply]);

  async function create() {
    if (!title.trim()) {
      setTitleError('Give your trip a name.');
      return;
    }
    setTitleError('');
    setCreating(true);
    try {
      const value = await createTrip(title.trim());
      setTrips((all) => [value, ...all]);
      setActive(value);
      setTitle('');
      setStatus('');
    } catch (reason) {
      setStatus(
        reason instanceof Error ? reason.message : 'Unable to create the trip',
      );
    } finally {
      setCreating(false);
    }
  }

  return (
    <Screen
      edges={['top']}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={async () => {
            setRefreshing(true);
            await refresh();
            setRefreshing(false);
          }}
          tintColor={colors.terracotta}
          colors={[colors.terracotta]}
        />
      }
    >
      <ScreenHeader
        eyebrow="Trips"
        title="Your itinerary"
        subtitle="Plan days, track your budget and keep it offline."
      />

      <Card>
        <Text style={[type.bodyStrong, { color: colors.ink }]}>
          Start a new trip
        </Text>
        <TextField
          icon="flag-outline"
          placeholder="Weekend in Jaipur"
          value={title}
          onChangeText={setTitle}
          error={titleError}
          returnKeyType="done"
          onSubmitEditing={() => void create()}
          accessibilityLabel="Trip name"
        />
        <Button
          label="Create trip"
          icon="add"
          loading={creating}
          onPress={() => void create()}
        />
      </Card>

      {status ? <Notice kind="warning" message={status} /> : null}

      {phase === 'loading' ? (
        <StateView kind="loading" title="Loading your trips" />
      ) : phase === 'error' ? (
        <StateView
          kind="error"
          title="Trips are unavailable"
          message="We couldn't reach your itineraries and no offline copy is saved yet."
          actionLabel="Try again"
          onAction={() => void refresh()}
        />
      ) : !active ? (
        <StateView
          kind="empty"
          icon="map-outline"
          title="No trips yet"
          message="Name your first trip above to start planning."
        />
      ) : (
        <>
          {trips.length > 1 && (
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.tabs}
            >
              {trips.map((trip) => (
                <Chip
                  key={trip.id}
                  label={trip.title}
                  selected={trip.id === active.id}
                  onPress={() => setActive(trip)}
                />
              ))}
            </ScrollView>
          )}

          <FadeIn key={active.id} style={styles.section}>
            <View style={styles.summary}>
              <Text
                numberOfLines={2}
                style={[type.title, { color: colors.onDark }]}
              >
                {active.title}
              </Text>
              <View style={styles.budgetRow}>
                <Budget
                  label="Planned"
                  value={formatMinor(active.currency, active.spent_minor)}
                />
                <Budget
                  label="Remaining"
                  value={formatMinor(active.currency, active.remaining_minor)}
                />
              </View>
              <Text style={[type.caption, { color: colors.onDarkMuted }]}>
                Version {active.current_version}
              </Text>
            </View>

            {active.days.length === 0 ? (
              <StateView
                kind="empty"
                icon="calendar-outline"
                title="No days planned"
                message="Days you add to this trip will appear here."
              />
            ) : (
              active.days.map((day) => {
                const items = active.items.filter(
                  (item) => item.day_id === day.id,
                );
                return (
                  <Card key={day.id}>
                    <View style={styles.dayHead}>
                      <Ionicons
                        name="calendar-outline"
                        size={18}
                        color={colors.terracotta}
                      />
                      <Text style={[type.heading, { color: colors.ink }]}>
                        {day.title ?? day.day_date}
                      </Text>
                    </View>
                    {items.length === 0 ? (
                      <Text style={[type.caption, { color: colors.inkMuted }]}>
                        Nothing scheduled for this day.
                      </Text>
                    ) : (
                      items.map((item, index) => (
                        <View style={styles.item} key={item.id}>
                          <View style={styles.rail}>
                            <View style={styles.node} />
                            {index < items.length - 1 && (
                              <View style={styles.line} />
                            )}
                          </View>
                          <View style={styles.itemBody}>
                            <Text style={[type.caption, styles.time]}>
                              {item.starts_at?.slice(0, 5) ?? 'Any time'}
                            </Text>
                            <Text
                              style={[type.bodyStrong, { color: colors.ink }]}
                            >
                              {item.title}
                            </Text>
                            {item.travel_minutes_from_previous > 0 && (
                              <Text
                                style={[
                                  type.caption,
                                  { color: colors.inkMuted },
                                ]}
                              >
                                {item.travel_minutes_from_previous} min travel
                                from previous stop
                              </Text>
                            )}
                            {item.booking_schedule_mismatch && (
                              <Notice
                                kind="warning"
                                message="The booking time is unchanged and no longer matches this slot."
                              />
                            )}
                          </View>
                        </View>
                      ))
                    )}
                  </Card>
                );
              })
            )}
          </FadeIn>
        </>
      )}
    </Screen>
  );
}

function Budget({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.budget}>
      <Text style={[type.caption, { color: colors.onDarkMuted }]}>{label}</Text>
      <Text style={[type.bodyStrong, { color: colors.amber }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  tabs: { gap: spacing.sm },
  section: { gap: spacing.lg },
  summary: {
    backgroundColor: colors.forest,
    borderRadius: radius.lg,
    padding: spacing.xl,
    gap: spacing.md,
  },
  budgetRow: { flexDirection: 'row', gap: spacing.md },
  budget: {
    flex: 1,
    backgroundColor: colors.forestRaised,
    borderRadius: radius.md,
    padding: spacing.md,
    gap: 2,
  },
  dayHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    marginBottom: spacing.xs,
  },
  item: { flexDirection: 'row', gap: spacing.md },
  rail: { width: 14, alignItems: 'center' },
  node: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: colors.amber,
    marginTop: 4,
  },
  line: { flex: 1, width: 2, backgroundColor: colors.line, marginVertical: 2 },
  itemBody: { flex: 1, gap: 2, paddingBottom: spacing.md },
  time: { color: colors.terracotta, fontWeight: '700' },
});
