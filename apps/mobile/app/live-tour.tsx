import Ionicons from '@expo/vector-icons/Ionicons';
import * as Location from 'expo-location';
import * as TaskManager from 'expo-task-manager';
import { Linking, StyleSheet, Switch, Text, View } from 'react-native';
import { useEffect, useRef, useState } from 'react';
import {
  Button,
  Card,
  Notice,
  Screen,
  ScreenHeader,
  SectionHeader,
  TextField,
} from '../components/ui';
import { apiFetch } from '../lib/auth';
import { colors, radius, spacing, type } from '../theme';

const TASK = 'localmate-active-tour-location';
let activeSessionId: string | null = null;

/** The background task runs outside React, so it reads the session id from module scope. */
function setActiveSession(id: string | null) {
  activeSessionId = id;
}

TaskManager.defineTask(TASK, async ({ data, error }) => {
  if (error || !activeSessionId || !data) return;
  const locations = (data as { locations: Location.LocationObject[] })
    .locations;
  const point = locations.at(-1);
  if (!point) return;
  await apiFetch(`/live-tours/${activeSessionId}/locations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      latitude: point.coords.latitude,
      longitude: point.coords.longitude,
      accuracy_metres: point.coords.accuracy,
      client_recorded_at: new Date(point.timestamp).toISOString(),
      background: true,
    }),
  }).catch(() => undefined);
});

type LiveTour = {
  id: string;
  status: string;
  meeting_label: string;
  meeting_latitude: number;
  meeting_longitude: number;
  traveller_consented: boolean;
  guide_consented: boolean;
  traveller_arrival: string;
  guide_arrival: string;
  locations: {
    actor_id: string;
    latitude: number;
    longitude: number;
    accuracy_metres: number | null;
    spoofing_indicators: string[];
  }[];
};

export default function LiveTourScreen() {
  const [bookingId, setBookingId] = useState('');
  const [tour, setTour] = useState<LiveTour | null>(null);
  const [background, setBackground] = useState(false);
  const [message, setMessage] = useState(
    'Location is off until you explicitly consent.',
  );
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const foregroundWatcher = useRef<Location.LocationSubscription | null>(null);

  useEffect(
    () => () => {
      setActiveSession(null);
      foregroundWatcher.current?.remove();
      void Location.hasStartedLocationUpdatesAsync(TASK).then((on) => {
        if (on) return Location.stopLocationUpdatesAsync(TASK);
      });
    },
    [],
  );

  /** Runs one step with a busy indicator and readable error. */
  async function step(name: string, action: () => Promise<void>) {
    setBusy(name);
    setError('');
    try {
      await action();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : 'Something went wrong',
      );
    } finally {
      setBusy(null);
    }
  }

  const create = () =>
    step('open', async () => {
      if (!bookingId.trim())
        throw new Error('Enter your confirmed booking ID.');
      const response = await apiFetch(
        `/live-tours/bookings/${bookingId.trim()}`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            meeting_label: 'Booking meeting point',
            meeting_latitude: 26.9855,
            meeting_longitude: 75.8513,
          }),
        },
      );
      setTour((await response.json()) as LiveTour);
    });

  const consent = () =>
    step('consent', async () => {
      if (!tour) return;
      const foreground = await Location.requestForegroundPermissionsAsync();
      if (!foreground.granted) {
        setMessage(
          'Location permission was not granted. You can still use meeting-point directions.',
        );
        return;
      }
      if (background) {
        const permission = await Location.requestBackgroundPermissionsAsync();
        if (!permission.granted) {
          setBackground(false);
          setMessage(
            'Background permission declined; sharing will work only while LocalMate is open.',
          );
        }
      }
      const response = await apiFetch(
        `/live-tours/${tour.id}/consent?granted=true`,
        { method: 'POST' },
      );
      setTour((await response.json()) as LiveTour);
      setMessage(
        'Consent recorded. Sharing starts only after both participants consent and the tour starts.',
      );
    });

  const start = () =>
    step('start', async () => {
      if (!tour) return;
      const response = await apiFetch(`/live-tours/${tour.id}/start`, {
        method: 'POST',
      });
      const value = (await response.json()) as LiveTour;
      setTour(value);
      setActiveSession(value.id);
      if (background && !(await Location.hasStartedLocationUpdatesAsync(TASK)))
        await Location.startLocationUpdatesAsync(TASK, {
          accuracy: Location.Accuracy.High,
          timeInterval: 5000,
          distanceInterval: 10,
          pausesUpdatesAutomatically: true,
          foregroundService: {
            notificationTitle: 'LocalMate live tour',
            notificationBody: 'Location sharing is active for your tour.',
          },
        });
      else
        foregroundWatcher.current = await Location.watchPositionAsync(
          {
            accuracy: Location.Accuracy.High,
            timeInterval: 5000,
            distanceInterval: 10,
          },
          (point) => {
            void send(point);
          },
        );
    });

  async function send(point: Location.LocationObject) {
    if (!tour) return;
    try {
      const response = await apiFetch(`/live-tours/${tour.id}/locations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          latitude: point.coords.latitude,
          longitude: point.coords.longitude,
          accuracy_metres: point.coords.accuracy,
          client_recorded_at: new Date(point.timestamp).toISOString(),
          background: false,
        }),
      });
      setTour((await response.json()) as LiveTour);
    } catch {
      // A missed update is retried by the next position fix.
    }
  }

  const complete = () =>
    step('complete', async () => {
      if (!tour) return;
      if (await Location.hasStartedLocationUpdatesAsync(TASK))
        await Location.stopLocationUpdatesAsync(TASK);
      foregroundWatcher.current?.remove();
      foregroundWatcher.current = null;
      setActiveSession(null);
      const response = await apiFetch(`/live-tours/${tour.id}/complete`, {
        method: 'POST',
      });
      setTour((await response.json()) as LiveTour);
      setMessage(
        'Tour completed. Location access and trusted-contact sharing have expired.',
      );
    });

  function navigate() {
    if (tour)
      void Linking.openURL(
        `https://www.google.com/maps/dir/?api=1&destination=${tour.meeting_latitude},${tour.meeting_longitude}`,
      );
  }

  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="Private live tour"
        title="Meet your LocalMate"
      />
      <Notice message={message} icon="lock-closed-outline" />
      {error ? <Notice kind="danger" message={error} /> : null}

      {!tour ? (
        <Card>
          <TextField
            label="Confirmed booking ID"
            icon="receipt-outline"
            value={bookingId}
            onChangeText={setBookingId}
            placeholder="Booking ID"
            autoCapitalize="none"
          />
          <Button
            label="Open live tour"
            icon="navigate-circle-outline"
            loading={busy === 'open'}
            onPress={() => void create()}
          />
        </Card>
      ) : (
        <>
          <Card>
            <View style={styles.row}>
              <Ionicons name="flag" size={20} color={colors.terracotta} />
              <Text style={[type.heading, styles.flex, { color: colors.ink }]}>
                {tour.meeting_label}
              </Text>
              <View style={styles.status}>
                <Text style={styles.statusText}>{tour.status}</Text>
              </View>
            </View>
            <Text style={[type.caption, { color: colors.inkMuted }]}>
              {tour.meeting_latitude.toFixed(5)},{' '}
              {tour.meeting_longitude.toFixed(5)}
            </Text>
            <Button
              label="Navigate to meeting point"
              variant="secondary"
              icon="map-outline"
              onPress={navigate}
            />
          </Card>

          <Card>
            <View style={styles.row}>
              <View style={styles.flex}>
                <Text style={[type.bodyStrong, { color: colors.ink }]}>
                  Share in background
                </Text>
                <Text style={[type.caption, { color: colors.inkMuted }]}>
                  Keeps sharing while LocalMate is closed
                </Text>
              </View>
              <Switch
                value={background}
                onValueChange={setBackground}
                trackColor={{ true: colors.amber, false: colors.line }}
                thumbColor={colors.surface}
                accessibilityLabel="Allow sharing in background"
              />
            </View>
            <Button
              label="I consent to live location"
              icon="checkmark-circle-outline"
              loading={busy === 'consent'}
              onPress={() => void consent()}
            />
          </Card>

          <SectionHeader title="Participants" />
          <View style={styles.participants}>
            {tour.locations.length === 0 ? (
              <Text style={[type.caption, { color: colors.inkMuted }]}>
                No shared locations yet.
              </Text>
            ) : (
              tour.locations.map((point) => (
                <View key={point.actor_id} style={styles.pin}>
                  <Ionicons
                    name="person-circle-outline"
                    size={22}
                    color={colors.forest}
                  />
                  <View style={styles.flex}>
                    <Text style={[type.bodyStrong, { color: colors.ink }]}>
                      {point.latitude.toFixed(5)}, {point.longitude.toFixed(5)}
                    </Text>
                    <Text style={[type.caption, { color: colors.inkMuted }]}>
                      Accuracy {point.accuracy_metres ?? 'unknown'} m
                    </Text>
                    {point.spoofing_indicators.length > 0 && (
                      <Text style={[type.caption, { color: colors.warning }]}>
                        Signal quality indicators:{' '}
                        {point.spoofing_indicators.join(', ')}
                      </Text>
                    )}
                  </View>
                </View>
              ))
            )}
          </View>

          {tour.status === 'ready' && (
            <Button
              label="Start tour"
              icon="play"
              loading={busy === 'start'}
              onPress={() => void start()}
            />
          )}
          {tour.status === 'active' && (
            <Button
              label="Complete and stop sharing"
              variant="danger"
              icon="stop-circle-outline"
              loading={busy === 'complete'}
              onPress={() => void complete()}
            />
          )}
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  status: {
    backgroundColor: colors.surfaceMuted,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.inkMuted,
    textTransform: 'capitalize',
  },
  participants: {
    gap: spacing.sm,
    backgroundColor: '#e6ebdf',
    borderRadius: radius.lg,
    padding: spacing.lg,
  },
  pin: {
    flexDirection: 'row',
    gap: spacing.md,
    backgroundColor: colors.surface,
    padding: spacing.md,
    borderRadius: radius.md,
  },
});
