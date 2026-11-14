import Ionicons from '@expo/vector-icons/Ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Avatar, ExperienceRow } from '../../components/cards/TravelCards';
import {
  Button,
  Card,
  DemoBadge,
  FadeIn,
  Notice,
  Screen,
  ScreenHeader,
  SectionHeader,
  StateView,
} from '../../components/ui';
import {
  formatPrice,
  getGuide,
  type GuideDetail,
} from '../../lib/destinations';
import { destinationHref } from '../../lib/routes';
import { colors, radius, spacing, type } from '../../theme';

type Loaded =
  | { kind: 'ready'; guide: GuideDetail }
  | { kind: 'error'; message: string };

export default function GuideScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [state, setState] = useState<Loaded | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    getGuide(id)
      .then((guide) => active && setState({ kind: 'ready', guide }))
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
        <ScreenHeader back title="Local guide" />
        <StateView kind="loading" title="Loading profile" />
      </Screen>
    );
  if (state.kind === 'error')
    return (
      <Screen>
        <ScreenHeader back title="Local guide" />
        <StateView
          kind="error"
          title="Profile unavailable"
          message={state.message}
          actionLabel="Try again"
          onAction={() => {
            setState(null);
            setAttempt((value) => value + 1);
          }}
        />
      </Screen>
    );

  const guide = state.guide;
  const price = formatPrice(guide.hourly_price, guide.currency, ' per hour');
  return (
    <Screen>
      <ScreenHeader back eyebrow="Local guide" title={guide.name} />
      <FadeIn style={styles.hero}>
        <Avatar name={guide.name} photo={guide.profile_photo_url} size={72} />
        <View style={styles.flex}>
          {guide.is_demo && <DemoBadge label="Demo profile" tone="dark" />}
          <Text style={[type.caption, { color: colors.onDarkMuted }]}>
            {guide.cities.join(', ') || 'Location not set'}
            {guide.destinations.length
              ? ` · ${guide.destinations.map((d) => d.name).join(', ')}`
              : ''}
          </Text>
          <Text style={[type.bodyStrong, { color: colors.onDark }]}>
            {guide.experience_years} years guiding
          </Text>
          <Text style={[type.caption, { color: colors.amber }]}>
            {guide.rating
              ? `★ ${guide.rating} · ${guide.review_count} reviews`
              : 'No reviews yet'}
          </Text>
        </View>
      </FadeIn>

      {guide.is_demo ? (
        <Notice
          kind="warning"
          icon="flask-outline"
          message="Fictional demo profile for development. This is not a real or verified guide, has no contact details and cannot be booked."
        />
      ) : null}

      <Card>
        <Text style={[type.body, { color: colors.ink }]}>{guide.bio}</Text>
      </Card>

      <SectionHeader title="Languages" />
      <View style={styles.chips}>
        {guide.languages.map((language) => (
          <View key={language} style={styles.chip}>
            <Ionicons
              name="language-outline"
              size={13}
              color={colors.terracotta}
            />
            <Text style={styles.chipText}>{language}</Text>
          </View>
        ))}
      </View>

      <SectionHeader title="Specialities" />
      <View style={styles.chips}>
        {guide.specialities.map((item) => (
          <View key={item} style={styles.chip}>
            <Text style={styles.chipText}>{item}</Text>
          </View>
        ))}
      </View>

      {price ? (
        <Card>
          <View style={styles.row}>
            <Text style={[type.body, styles.flex, { color: colors.inkMuted }]}>
              Hourly rate
            </Text>
            <Text style={[type.heading, { color: colors.ink }]}>{price}</Text>
          </View>
          {guide.is_demo ? (
            <Text style={[type.caption, { color: colors.inkSubtle }]}>
              Demo value — not a real price.
            </Text>
          ) : null}
        </Card>
      ) : null}

      {guide.experiences.length > 0 && (
        <>
          <SectionHeader title="Experiences" />
          {guide.experiences.map((item) => (
            <ExperienceRow
              key={item.id}
              title={item.title}
              subtitle={item.summary}
              price={formatPrice(item.base_price, item.currency)}
              isDemo={item.is_demo}
            />
          ))}
        </>
      )}

      {guide.destinations[0] ? (
        <Button
          label={`Explore ${guide.destinations[0].name}`}
          variant="secondary"
          icon="compass-outline"
          onPress={() =>
            router.push(destinationHref(guide.destinations[0].slug))
          }
        />
      ) : null}
      {!guide.is_demo ? (
        <Button
          label="Talk to a local now"
          icon="chatbubbles-outline"
          onPress={() => router.push('/consultations')}
        />
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  row: { flexDirection: 'row', alignItems: 'center' },
  hero: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.lg,
    backgroundColor: colors.forest,
    borderRadius: radius.xl,
    padding: spacing.xl,
  },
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
});
