import Ionicons from '@expo/vector-icons/Ionicons';
import { router, type Href } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import {
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { PlaceCard } from '../../components/cards/PlaceCard';
import { DestinationCard } from '../../components/cards/TravelCards';
import {
  Card,
  FadeIn,
  IconBadge,
  PressableScale,
  SectionHeader,
  StateView,
  TextField,
  useStatusBar,
  type IconName,
} from '../../components/ui';
import { displayName, useAccount } from '../../hooks/useAccount';
import {
  listDestinations,
  type DestinationSummary,
} from '../../lib/destinations';
import { FEATURES } from '../../lib/features';
import { placeKey, searchPlaces, type Place } from '../../lib/places';
import { formatMinor, listTrips, type Trip } from '../../lib/trips';
import { colors, radius, spacing, type } from '../../theme';

/** Shortcuts to existing traveller screens only. */
const QUICK_ACTIONS: {
  label: string;
  hint: string;
  icon: IconName;
  href: Href;
}[] = [
  {
    label: 'Experiences',
    hint: 'Tours with local guides',
    icon: 'sparkles-outline',
    href: '/experiences',
  },
  {
    label: 'Stays',
    hint: 'Verified places to stay',
    icon: 'bed-outline',
    href: '/stays',
  },
  {
    label: 'Talk to a local',
    hint: 'Live consultations',
    icon: 'chatbubbles-outline',
    href: '/consultations',
  },
  {
    label: 'Live tour',
    hint: 'Meet your guide',
    icon: 'navigate-circle-outline',
    href: '/live-tour',
  },
];

function greeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

export default function Dashboard() {
  useStatusBar('dark');
  const account = useAccount();
  const name = displayName(account.user, account.profile);
  const [query, setQuery] = useState('');
  const [trip, setTrip] = useState<Trip | null>(null);
  const [tripState, setTripState] = useState<'loading' | 'ready' | 'error'>(
    'loading',
  );
  const [places, setPlaces] = useState<Place[]>([]);
  const [placesState, setPlacesState] = useState<'loading' | 'ready' | 'error'>(
    'loading',
  );
  const [destinations, setDestinations] = useState<DestinationSummary[]>([]);
  const [destinationsState, setDestinationsState] = useState<
    'loading' | 'ready' | 'error'
  >('loading');
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    await Promise.all([
      listDestinations()
        .then((value) => {
          setDestinations(value);
          setDestinationsState('ready');
        })
        .catch(() => setDestinationsState('error')),
      listTrips()
        .then((trips) => {
          setTrip(trips[0] ?? null);
          setTripState('ready');
        })
        .catch(() => setTripState('error')),
      searchPlaces({ limit: 6 })
        .then((value) => {
          setPlaces(value.results);
          setPlacesState('ready');
        })
        .catch(() => setPlacesState('error')),
    ]);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function refresh() {
    setRefreshing(true);
    await Promise.all([load(), account.reload()]);
    setRefreshing(false);
  }

  function search() {
    router.navigate({
      pathname: '/discover',
      params: query.trim() ? { q: query.trim() } : {},
    });
  }

  return (
    <SafeAreaView edges={['top']} style={styles.root}>
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void refresh()}
            tintColor={colors.amber}
            colors={[colors.terracotta]}
          />
        }
      >
        {/* Hero */}
        <View style={styles.hero}>
          <FadeIn style={styles.heroTop}>
            <View style={styles.flex}>
              <Text style={[type.caption, { color: colors.amber }]}>
                {greeting()}
              </Text>
              <Text numberOfLines={1} style={[type.title, styles.heroName]}>
                {name ? name : 'Traveller'}
              </Text>
            </View>
            <PressableScale
              accessibilityRole="button"
              accessibilityLabel="Open your profile"
              onPress={() => router.navigate('/profile')}
              style={styles.avatar}
            >
              <Text style={styles.avatarText}>
                {(name ?? 'L').charAt(0).toUpperCase()}
              </Text>
            </PressableScale>
          </FadeIn>
          <FadeIn delay={80}>
            <Text style={[type.display, styles.heroTitle]}>Where to next?</Text>
          </FadeIn>
          <FadeIn delay={140}>
            <TextField
              tone="dark"
              icon="search"
              placeholder="Markets, cafés, viewpoints…"
              value={query}
              onChangeText={setQuery}
              returnKeyType="search"
              onSubmitEditing={search}
              accessibilityLabel="Search places"
            />
          </FadeIn>
        </View>

        {/* Light sheet */}
        <View style={styles.sheet}>
          <FadeIn delay={160} style={styles.section}>
            <SectionHeader title="Destinations" />
            {destinationsState === 'loading' ? (
              <StateView kind="loading" title="Loading destinations" />
            ) : destinationsState === 'error' ? (
              <StateView
                kind="error"
                title="Destinations are unavailable"
                message="Check your connection and try again."
                actionLabel="Retry"
                onAction={() => void load()}
              />
            ) : destinations.length === 0 ? (
              <StateView
                kind="empty"
                icon="earth-outline"
                title="No destinations yet"
                message="Destination guides appear here once they are published."
              />
            ) : (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.carousel}
              >
                {destinations.map((destination) => (
                  <DestinationCard
                    key={destination.id}
                    destination={destination}
                  />
                ))}
              </ScrollView>
            )}
            {FEATURES.assistant && (
              <PressableScale
                accessibilityRole="button"
                accessibilityLabel="Ask the travel assistant"
                onPress={() => router.navigate('/assistant')}
                style={styles.assistant}
              >
                <IconBadge
                  name="chatbubble-ellipses-outline"
                  tint={colors.onAmber}
                  background={colors.amber}
                />
                <View style={styles.flex}>
                  <Text style={[type.bodyStrong, { color: colors.onDark }]}>
                    Ask the travel assistant
                  </Text>
                  <Text style={[type.caption, { color: colors.onDarkMuted }]}>
                    Places, guides and stays from LocalMate records
                  </Text>
                </View>
                <Ionicons
                  name="chevron-forward"
                  size={20}
                  color={colors.onDarkMuted}
                />
              </PressableScale>
            )}
          </FadeIn>

          <FadeIn delay={200}>
            <SectionHeader title="Plan with a local" />
            <View style={styles.grid}>
              {QUICK_ACTIONS.map((action) => (
                <PressableScale
                  key={action.label}
                  accessibilityRole="button"
                  accessibilityLabel={`${action.label}. ${action.hint}`}
                  onPress={() => router.push(action.href)}
                  style={styles.action}
                >
                  <IconBadge name={action.icon} tint={colors.terracotta} />
                  <Text style={[type.bodyStrong, { color: colors.ink }]}>
                    {action.label}
                  </Text>
                  <Text style={[type.caption, { color: colors.inkMuted }]}>
                    {action.hint}
                  </Text>
                </PressableScale>
              ))}
            </View>
          </FadeIn>

          <FadeIn delay={240} style={styles.section}>
            <SectionHeader
              title="Your trip"
              action={
                trip ? (
                  <Text
                    onPress={() => router.navigate('/trips')}
                    style={styles.more}
                    accessibilityRole="link"
                  >
                    All trips
                  </Text>
                ) : undefined
              }
            />
            {tripState === 'loading' ? (
              <StateView kind="loading" title="Loading your trips" />
            ) : tripState === 'error' ? (
              <StateView
                kind="error"
                title="Trips are unavailable"
                message="We couldn't reach your itineraries."
                actionLabel="Try again"
                onAction={() => void load()}
              />
            ) : trip ? (
              <Card
                onPress={() => router.navigate('/trips')}
                accessibilityLabel={`Open trip ${trip.title}`}
                style={styles.tripCard}
              >
                <View style={styles.tripRow}>
                  <IconBadge
                    name="map"
                    tint={colors.onAmber}
                    background={colors.amber}
                  />
                  <View style={styles.flex}>
                    <Text
                      numberOfLines={1}
                      style={[type.heading, { color: colors.onDark }]}
                    >
                      {trip.title}
                    </Text>
                    <Text style={[type.caption, { color: colors.onDarkMuted }]}>
                      {trip.days.length}{' '}
                      {trip.days.length === 1 ? 'day' : 'days'} ·{' '}
                      {trip.items.length}{' '}
                      {trip.items.length === 1 ? 'stop' : 'stops'}
                    </Text>
                  </View>
                  <Ionicons
                    name="chevron-forward"
                    size={20}
                    color={colors.onDarkMuted}
                  />
                </View>
                <View style={styles.tripBudget}>
                  <Text style={[type.caption, { color: colors.onDarkMuted }]}>
                    Planned
                  </Text>
                  <Text style={[type.bodyStrong, { color: colors.amber }]}>
                    {formatMinor(trip.currency, trip.spent_minor)}
                  </Text>
                </View>
              </Card>
            ) : (
              <StateView
                kind="empty"
                icon="map-outline"
                title="No trips yet"
                message="Start an itinerary and add places as you discover them."
                actionLabel="Plan a trip"
                onAction={() => router.navigate('/trips')}
              />
            )}
          </FadeIn>

          <FadeIn delay={300} style={styles.section}>
            <SectionHeader
              title="Local highlights"
              action={
                <Text
                  onPress={() => router.navigate('/discover')}
                  style={styles.more}
                  accessibilityRole="link"
                >
                  Explore
                </Text>
              }
            />
            {placesState === 'loading' ? (
              <StateView kind="loading" title="Finding places" />
            ) : placesState === 'error' ? (
              <StateView
                kind="error"
                title="Discovery is unavailable"
                message="Check your connection and try again."
                actionLabel="Retry"
                onAction={() => void load()}
              />
            ) : places.length === 0 ? (
              <StateView
                kind="empty"
                title="No highlights yet"
                message="Curated places will appear here once they are published."
              />
            ) : (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.carousel}
              >
                {places.map((place) => (
                  <PlaceCard key={placeKey(place)} place={place} compact />
                ))}
              </ScrollView>
            )}
          </FadeIn>

          <FadeIn delay={360}>
            <Card
              onPress={() => router.push('/safety')}
              accessibilityLabel="Safety and support"
              style={styles.safety}
            >
              <View style={styles.tripRow}>
                <IconBadge
                  name="shield-checkmark-outline"
                  tint={colors.danger}
                  background={colors.dangerSoft}
                />
                <View style={styles.flex}>
                  <Text style={[type.bodyStrong, { color: colors.ink }]}>
                    Safety & support
                  </Text>
                  <Text style={[type.caption, { color: colors.inkMuted }]}>
                    Emergency numbers and urgent help during a trip
                  </Text>
                </View>
                <Ionicons
                  name="chevron-forward"
                  size={20}
                  color={colors.inkSubtle}
                />
              </View>
            </Card>
          </FadeIn>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.forest },
  scroll: { backgroundColor: colors.forest },
  scrollContent: { flexGrow: 1 },
  flex: { flex: 1 },
  hero: { padding: spacing.xl, paddingBottom: spacing.xxl, gap: spacing.lg },
  heroTop: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  heroName: { color: colors.onDark },
  heroTitle: { color: colors.onDark },
  avatar: {
    width: 46,
    height: 46,
    borderRadius: 23,
    backgroundColor: colors.amber,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: { fontSize: 18, fontWeight: '800', color: colors.onAmber },
  sheet: {
    flexGrow: 1,
    backgroundColor: colors.canvas,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    padding: spacing.xl,
    paddingBottom: spacing.xxxl,
    gap: spacing.xl,
  },
  section: { gap: spacing.md },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
    marginTop: spacing.md,
  },
  action: {
    flexBasis: '47%',
    flexGrow: 1,
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    padding: spacing.lg,
    gap: 6,
    minHeight: 128,
  },
  more: {
    ...type.bodyStrong,
    color: colors.terracotta,
    paddingVertical: spacing.xs,
  },
  tripCard: {
    backgroundColor: colors.forest,
    borderColor: colors.forest,
    gap: spacing.md,
  },
  tripRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  tripBudget: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: colors.forestLine,
    paddingTop: spacing.md,
  },
  carousel: {
    gap: spacing.md,
    paddingRight: spacing.xl,
    paddingVertical: spacing.xs,
  },
  safety: { marginTop: spacing.xs },
  assistant: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.forest,
    borderRadius: radius.lg,
    padding: spacing.lg,
  },
});
