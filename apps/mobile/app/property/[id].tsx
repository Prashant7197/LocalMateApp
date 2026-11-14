import Ionicons from '@expo/vector-icons/Ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  DemoBadge,
  FadeIn,
  Notice,
  RemoteImage,
  Screen,
  ScreenHeader,
  SectionHeader,
  StateView,
} from '../../components/ui';
import { getStay, type StayDetail } from '../../lib/destinations';
import { destinationHref } from '../../lib/routes';
import { colors, radius, spacing, type } from '../../theme';

type Loaded =
  | { kind: 'ready'; stay: StayDetail }
  | { kind: 'error'; message: string };

export default function PropertyScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [state, setState] = useState<Loaded | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    getStay(id)
      .then((stay) => active && setState({ kind: 'ready', stay }))
      .catch(
        (reason: unknown) =>
          active &&
          setState({
            kind: 'error',
            message:
              reason instanceof Error ? reason.message : 'Unable to load',
          }),
      );
    return () => {
      active = false;
    };
  }, [id, attempt]);

  if (!state)
    return (
      <Screen>
        <ScreenHeader back title="Stay" />
        <StateView kind="loading" title="Loading stay" />
      </Screen>
    );
  if (state.kind === 'error')
    return (
      <Screen>
        <ScreenHeader back title="Stay" />
        <StateView
          kind="error"
          title="Stay unavailable"
          message={state.message}
          actionLabel="Try again"
          onAction={() => {
            setState(null);
            setAttempt((value) => value + 1);
          }}
        />
      </Screen>
    );

  const stay = state.stay;
  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow={`${stay.category} · ${stay.locality}`}
        title={stay.name}
      />
      <FadeIn>
        <RemoteImage
          image={stay.images[0] ?? stay.image}
          aspectRatio={16 / 10}
          fallbackIcon="bed-outline"
          showAttribution
          style={styles.image}
        />
        {stay.images[0]?.alt.includes('not this property') ? (
          <Text style={[type.caption, styles.caption]}>
            {stay.images[0].alt}
          </Text>
        ) : null}
      </FadeIn>

      {stay.is_demo ? (
        <Notice
          kind="warning"
          icon="flask-outline"
          message="Fictional demo listing for development. It is not a real property and cannot be reserved."
        />
      ) : null}

      <Card>
        {stay.is_demo && <DemoBadge />}
        <Text style={[type.body, { color: colors.ink }]}>
          {stay.description}
        </Text>
        <View style={styles.row}>
          <Ionicons
            name="location-outline"
            size={16}
            color={colors.inkSubtle}
          />
          <Text style={[type.caption, { color: colors.inkMuted }]}>
            {stay.locality}, {stay.region}
          </Text>
        </View>
        <View style={styles.row}>
          <Ionicons name="star-outline" size={16} color={colors.amber} />
          <Text style={[type.caption, { color: colors.inkMuted }]}>
            {stay.rating ? `Rated ${stay.rating}` : 'No reviews yet'}
          </Text>
        </View>
      </Card>

      {stay.amenities.length > 0 && (
        <>
          <SectionHeader title="Amenities" />
          <View style={styles.chips}>
            {stay.amenities.map((item) => (
              <View key={item} style={styles.chip}>
                <Ionicons name="checkmark" size={13} color={colors.success} />
                <Text style={styles.chipText}>{item}</Text>
              </View>
            ))}
          </View>
        </>
      )}

      <SectionHeader title="Check-in and policies" />
      <Card>
        <Info label="Check-in from" value={stay.check_in_from} />
        <Info label="Check-out until" value={stay.check_out_until} />
        {stay.policies ? <Info label="Policies" value={stay.policies} /> : null}
        {stay.cancellation_policy ? (
          <Info label="Cancellation" value={stay.cancellation_policy} />
        ) : null}
      </Card>

      <Notice
        message={
          stay.bookable
            ? 'Room selection and quotes are completed on the LocalMate website for now.'
            : 'This stay has no bookable inventory, so no price or availability is shown.'
        }
      />
      <Button
        label={`Explore ${stay.destination.name}`}
        variant="secondary"
        icon="compass-outline"
        onPress={() => router.push(destinationHref(stay.destination.slug))}
      />
    </Screen>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.info}>
      <Text style={[type.caption, { color: colors.inkMuted }]}>{label}</Text>
      <Text style={[type.body, { color: colors.ink }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  image: { borderRadius: radius.lg },
  caption: { color: colors.inkSubtle, marginTop: spacing.xs },
  row: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 6,
  },
  chipText: {
    fontSize: 13,
    color: colors.ink,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  info: { gap: 2, paddingVertical: 4 },
});
