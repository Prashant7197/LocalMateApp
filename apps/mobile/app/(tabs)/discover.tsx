import Ionicons from '@expo/vector-icons/Ionicons';
import * as Location from 'expo-location';
import { useLocalSearchParams } from 'expo-router';
import { useEffect, useMemo, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { PlaceCard } from '../../components/cards/PlaceCard';
import {
  Chip,
  FadeIn,
  Notice,
  Screen,
  ScreenHeader,
  StateView,
  TextField,
} from '../../components/ui';
import { placeKey, searchPlaces, type Place } from '../../lib/places';
import { colors, radius, spacing, type } from '../../theme';

type Coords = { latitude: number; longitude: number };
type Phase = 'loading' | 'ready' | 'error';

const DEBOUNCE_MS = 400;

export default function Discover() {
  const params = useLocalSearchParams<{ q?: string }>();
  const [query, setQuery] = useState(params.q ?? '');
  const [coords, setCoords] = useState<Coords | null>(null);
  const [hiddenGems, setHiddenGems] = useState(false);
  const [locating, setLocating] = useState(false);
  const [places, setPlaces] = useState<Place[]>([]);
  const [attributions, setAttributions] = useState<string[]>([]);
  const [phase, setPhase] = useState<Phase>('loading');
  const [status, setStatus] = useState(
    'Search by destination or share your location.',
  );
  const [nonce, setNonce] = useState(0);
  const firstRun = useRef(true);

  // A search submitted from Home arrives as ?q=… (adjusting state on prop change, per React docs).
  const [seenParam, setSeenParam] = useState(params.q);
  if (params.q !== seenParam) {
    setSeenParam(params.q);
    if (params.q !== undefined) setQuery(params.q);
  }

  // Debounced search; each new request cancels the one before it.
  useEffect(() => {
    const controller = new AbortController();
    const delay = firstRun.current ? 0 : DEBOUNCE_MS;
    firstRun.current = false;
    const timer = setTimeout(() => {
      setPhase('loading');
      searchPlaces(
        {
          q: query,
          latitude: coords?.latitude,
          longitude: coords?.longitude,
          hiddenGems,
        },
        controller.signal,
      )
        .then((value) => {
          setPlaces(value.results);
          setAttributions(value.attributions);
          setPhase('ready');
          setStatus(
            coords
              ? 'Showing places near you.'
              : query.trim()
                ? `Results for “${query.trim()}”.`
                : 'Showing curated highlights.',
          );
        })
        .catch((reason: unknown) => {
          if (controller.signal.aborted) return;
          setPhase('error');
          setStatus(
            reason instanceof Error
              ? reason.message
              : 'Live discovery is unavailable.',
          );
        });
    }, delay);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, coords, hiddenGems, nonce]);

  async function toggleLocation() {
    if (coords) {
      setCoords(null);
      return;
    }
    setLocating(true);
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (permission.status !== 'granted') {
        setStatus('Location was not shared. Search by destination instead.');
        return;
      }
      const position = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Balanced,
      });
      setCoords({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
      });
    } catch {
      setStatus(
        'Your location is temporarily unavailable. Search by destination instead.',
      );
    } finally {
      setLocating(false);
    }
  }

  return (
    <Screen edges={['top']}>
      <ScreenHeader eyebrow="Explore" title="Between the landmarks." />
      <TextField
        icon="search"
        placeholder="Markets, cafés, viewpoints…"
        value={query}
        onChangeText={setQuery}
        returnKeyType="search"
        onSubmitEditing={() => setNonce((value) => value + 1)}
        clearButtonMode="while-editing"
        accessibilityLabel="Search places"
      />
      <View style={styles.chips}>
        <Chip
          label={
            locating ? 'Locating…' : coords ? 'Near me' : 'Use my location'
          }
          icon={coords ? 'navigate' : 'navigate-outline'}
          selected={Boolean(coords)}
          onPress={() => void toggleLocation()}
        />
        <Chip
          label="Hidden gems"
          icon="diamond-outline"
          selected={hiddenGems}
          onPress={() => setHiddenGems((value) => !value)}
        />
      </View>

      {phase === 'error' ? (
        <StateView
          kind="error"
          title="Discovery is unavailable"
          message={status}
          actionLabel="Try again"
          onAction={() => setNonce((value) => value + 1)}
        />
      ) : (
        <>
          <Text
            accessibilityLiveRegion="polite"
            style={[type.caption, { color: colors.inkMuted }]}
          >
            {phase === 'loading'
              ? 'Searching…'
              : `${status} ${places.length} ${places.length === 1 ? 'place' : 'places'}.`}
          </Text>
          {phase === 'loading' && places.length === 0 ? (
            <StateView kind="loading" title="Finding places" />
          ) : phase === 'ready' && places.length === 0 ? (
            <StateView
              kind="empty"
              title="Nothing found"
              message={
                hiddenGems
                  ? 'No hidden gems match yet. Try turning the filter off.'
                  : 'Try a different place, area or category.'
              }
            />
          ) : (
            <View style={[styles.list, phase === 'loading' && styles.dimmed]}>
              <ResultOverview places={places} />
              {places.map((place, index) => (
                <FadeIn key={placeKey(place)} delay={Math.min(index, 6) * 50}>
                  <PlaceCard place={place} />
                </FadeIn>
              ))}
            </View>
          )}
        </>
      )}

      {attributions.length > 0 && (
        <Notice
          message={attributions.join(' · ')}
          icon="information-circle-outline"
        />
      )}
    </Screen>
  );
}

/**
 * Schematic plot of the results' real relative positions. It is deliberately
 * labelled as not-a-map: no licensed map client has been selected yet.
 */
function ResultOverview({ places }: { places: Place[] }) {
  const points = useMemo(() => {
    const located = places.filter((place) => place.coordinates).slice(0, 12);
    if (located.length < 2) return [];
    const lats = located.map((place) => place.coordinates!.latitude);
    const lngs = located.map((place) => place.coordinates!.longitude);
    const [minLat, maxLat, minLng, maxLng] = [
      Math.min(...lats),
      Math.max(...lats),
      Math.min(...lngs),
      Math.max(...lngs),
    ];
    const spanLat = maxLat - minLat || 1;
    const spanLng = maxLng - minLng || 1;
    return located.map((place) => ({
      place,
      x: 0.08 + 0.84 * ((place.coordinates!.longitude - minLng) / spanLng),
      y: 0.12 + 0.76 * (1 - (place.coordinates!.latitude - minLat) / spanLat),
    }));
  }, [places]);
  if (points.length === 0) return null;
  return (
    <View
      style={styles.overview}
      accessibilityLabel={`Schematic of ${points.length} result positions`}
    >
      {points.map(({ place, x, y }) => (
        <View
          key={placeKey(place)}
          style={[
            styles.marker,
            { left: `${x * 100}%`, top: `${y * 100}%` },
            place.hidden_gem && styles.markerGem,
          ]}
        >
          <Ionicons
            name={place.hidden_gem ? 'diamond' : 'location'}
            size={14}
            color={place.hidden_gem ? colors.onAmber : colors.onDark}
          />
        </View>
      ))}
      <View style={styles.overviewLabel}>
        <Text style={[type.caption, { color: colors.inkMuted }]}>
          Relative positions · not a map
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  list: { gap: spacing.lg },
  dimmed: { opacity: 0.55 },
  overview: {
    height: 180,
    borderRadius: radius.lg,
    backgroundColor: '#e6ebdf',
    borderWidth: 1,
    borderColor: colors.line,
    overflow: 'hidden',
  },
  marker: {
    position: 'absolute',
    width: 28,
    height: 28,
    marginLeft: -14,
    marginTop: -14,
    borderRadius: 14,
    backgroundColor: colors.forest,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: colors.surface,
  },
  markerGem: { backgroundColor: colors.amber },
  overviewLabel: {
    position: 'absolute',
    right: spacing.sm,
    bottom: spacing.sm,
    backgroundColor: 'rgba(255,255,255,0.85)',
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
  },
});
