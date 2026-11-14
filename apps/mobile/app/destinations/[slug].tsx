import Ionicons from '@expo/vector-icons/Ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import {
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import {
  AttractionSheet,
  type AttractionDetails,
} from '../../components/cards/AttractionSheet';
import {
  AttractionTile,
  ExperienceRow,
  GuideCard,
  StayCard,
} from '../../components/cards/TravelCards';
import {
  Button,
  Chip,
  DemoBadge,
  FadeIn,
  Notice,
  RemoteImage,
  SectionHeader,
  StateView,
  useStatusBar,
} from '../../components/ui';
import {
  formatPrice,
  getDestination,
  type DestinationDetail,
  type KnowledgeItem,
} from '../../lib/destinations';
import { PhotoStrip, VideoStrip } from '../../components/media/MediaGallery';
import { FEATURES } from '../../lib/features';
import { guideHref } from '../../lib/routes';
import { colors, radius, spacing, type } from '../../theme';

const TOPIC_ICONS: Record<
  string,
  React.ComponentProps<typeof Ionicons>['name']
> = {
  overview: 'information-circle-outline',
  highlights: 'star-outline',
  culture: 'people-outline',
  languages: 'language-outline',
  best_time: 'sunny-outline',
  getting_around: 'bus-outline',
  travel_tips: 'bulb-outline',
  local_experiences: 'sparkles-outline',
};

type Loaded =
  | { kind: 'ready'; data: DestinationDetail }
  | { kind: 'error'; message: string };

export default function DestinationScreen() {
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const insets = useSafeAreaInsets();
  useStatusBar('dark');
  const [state, setState] = useState<Loaded | null>(null);
  const [area, setArea] = useState<string | null>(null);
  const [sheet, setSheet] = useState<AttractionDetails | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    getDestination(slug)
      .then((data) => active && setState({ kind: 'ready', data }))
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
  }, [slug, attempt]);

  const data = state?.kind === 'ready' ? state.data : null;
  const attractions = useMemo(
    () =>
      data
        ? data.attractions.filter((item) => !area || item.area === area)
        : [],
    [data, area],
  );

  if (!state || state.kind === 'error') {
    return (
      <View style={[styles.root, styles.center, { paddingTop: insets.top }]}>
        <BackButton top={insets.top} />
        {state ? (
          <StateView
            kind="error"
            title="Destination unavailable"
            message={state.message}
            actionLabel="Try again"
            onAction={() => {
              setState(null);
              setAttempt((value) => value + 1);
            }}
          />
        ) : (
          <StateView kind="loading" title="Loading destination" />
        )}
      </View>
    );
  }
  const destination = state.data;
  const overview = destination.knowledge.find(
    (item) => item.topic === 'overview',
  );
  const information = destination.knowledge.filter(
    (item) => item.topic !== 'overview',
  );
  // Destination photos after the cover, then one extra photo per attraction.
  const photos = [
    ...destination.images.slice(1),
    ...destination.attractions.flatMap(
      (item) => item.gallery?.slice(0, 1) ?? [],
    ),
  ].slice(0, 12);
  const videos = destination.videos ?? [];

  return (
    <View style={styles.root}>
      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{ paddingBottom: insets.bottom + spacing.xxxl }}
      >
        <RemoteImage
          image={destination.cover}
          aspectRatio={4 / 3}
          fallbackIcon="earth-outline"
          showAttribution
        >
          <View style={styles.coverShade} />
          <View style={[styles.coverText, { paddingTop: insets.top }]}>
            {destination.is_demo && (
              <DemoBadge tone="dark" label="Sample destination" />
            )}
            <Text style={[type.display, styles.coverTitle]}>
              {destination.name}
            </Text>
            <Text style={[type.body, styles.coverSubtitle]}>
              {destination.country}
            </Text>
          </View>
        </RemoteImage>
        <BackButton top={insets.top} overlay />

        <View style={styles.body}>
          {destination.is_demo && (
            <Notice
              kind="warning"
              icon="flask-outline"
              message="Development sample data. Places are real and sourced; guides, stays and experiences are fictional demo profiles and cannot be booked."
            />
          )}

          <FadeIn style={styles.section}>
            <Text style={[type.body, { color: colors.ink }]}>
              {overview?.content ?? destination.summary}
            </Text>
            <View style={styles.stats}>
              <Stat
                icon="location-outline"
                value={destination.attraction_count}
                label="places"
              />
              <Stat
                icon="people-outline"
                value={destination.guide_count}
                label="guides"
              />
              <Stat
                icon="bed-outline"
                value={destination.stay_count}
                label="stays"
              />
            </View>
            {FEATURES.assistant && (
              <Button
                label={`Ask the assistant about ${destination.name}`}
                icon="chatbubble-ellipses-outline"
                onPress={() =>
                  router.navigate({
                    pathname: '/assistant',
                    params: { q: `Tell me about ${destination.name}` },
                  })
                }
              />
            )}
          </FadeIn>

          {(photos.length > 0 || videos.length > 0) && (
            <FadeIn delay={40} style={styles.section}>
              <SectionHeader title="Photos & videos" />
              <PhotoStrip images={photos} />
              <VideoStrip videos={videos} />
            </FadeIn>
          )}

          <FadeIn delay={60} style={styles.section}>
            <SectionHeader title="Places to visit" />
            {destination.areas.length > 1 && (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.chips}
              >
                <Chip
                  label="All"
                  selected={area === null}
                  onPress={() => setArea(null)}
                />
                {destination.areas.map((item) => (
                  <Chip
                    key={item}
                    label={item}
                    selected={area === item}
                    onPress={() => setArea(item)}
                  />
                ))}
              </ScrollView>
            )}
            {attractions.length === 0 ? (
              <StateView kind="empty" title="No places listed yet" />
            ) : (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.carousel}
              >
                {attractions.map((item) => (
                  <AttractionTile
                    key={item.id}
                    item={{ ...item, subtitle: item.area }}
                    onPress={() =>
                      setSheet({
                        name: item.name,
                        category: item.category,
                        address: item.address,
                        description: item.description,
                        image: item.image,
                        gallery: item.gallery,
                        videos: item.videos,
                        latitude: item.latitude,
                        longitude: item.longitude,
                        sourceUrl: item.source_url,
                        hiddenGemReason: item.hidden_gem_reason,
                        isDemo: item.is_demo,
                      })
                    }
                  />
                ))}
              </ScrollView>
            )}
          </FadeIn>

          <FadeIn delay={120} style={styles.section}>
            <SectionHeader title="Local guides" />
            {destination.guides.length === 0 ? (
              <StateView
                kind="empty"
                icon="people-outline"
                title="No guides here yet"
              />
            ) : (
              destination.guides.map((guide) => (
                <GuideCard
                  key={guide.id}
                  guide={{
                    ...guide,
                    subtitle: guide.cities.join(', '),
                    photo: guide.profile_photo_url,
                    price: formatPrice(
                      guide.hourly_price,
                      guide.currency,
                      '/hr',
                    ),
                  }}
                />
              ))
            )}
          </FadeIn>

          <FadeIn delay={180} style={styles.section}>
            <SectionHeader title="Stays" />
            {destination.stays.length === 0 ? (
              <StateView
                kind="empty"
                icon="bed-outline"
                title="No stays listed yet"
              />
            ) : (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.carousel}
              >
                {destination.stays.map((stay) => (
                  <StayCard
                    key={stay.id}
                    width={250}
                    stay={{
                      ...stay,
                      subtitle: `${stay.category} · ${stay.locality}`,
                    }}
                  />
                ))}
              </ScrollView>
            )}
          </FadeIn>

          {destination.experiences.length > 0 && (
            <FadeIn delay={220} style={styles.section}>
              <SectionHeader title="Experiences" />
              {destination.experiences.map((item) => (
                <ExperienceRow
                  key={item.id}
                  title={item.title}
                  subtitle={`${Math.round(item.duration_minutes / 60)} h · with ${item.guide_name ?? 'a local guide'}`}
                  price={formatPrice(item.base_price, item.currency)}
                  isDemo={item.is_demo}
                  onPress={() => router.push(guideHref(item.guide_id))}
                />
              ))}
            </FadeIn>
          )}

          {information.length > 0 && (
            <FadeIn delay={260} style={styles.section}>
              <SectionHeader title="Travel information" />
              {information.map((item) => (
                <KnowledgeSection key={item.topic} item={item} />
              ))}
            </FadeIn>
          )}
        </View>
      </ScrollView>
      <AttractionSheet item={sheet} onClose={() => setSheet(null)} />
    </View>
  );
}

function BackButton({
  top,
  overlay = false,
}: {
  top: number;
  overlay?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="Go back"
      hitSlop={8}
      onPress={() =>
        router.canGoBack() ? router.back() : router.replace('/dashboard')
      }
      style={[
        styles.back,
        { top: top + spacing.sm },
        !overlay && styles.backInline,
      ]}
    >
      <Ionicons name="chevron-back" size={22} color={colors.onDark} />
    </Pressable>
  );
}

function Stat({
  icon,
  value,
  label,
}: {
  icon: React.ComponentProps<typeof Ionicons>['name'];
  value: number;
  label: string;
}) {
  return (
    <View style={styles.stat}>
      <Ionicons name={icon} size={18} color={colors.terracotta} />
      <Text style={[type.heading, { color: colors.ink }]}>{value}</Text>
      <Text style={[type.caption, { color: colors.inkMuted }]}>{label}</Text>
    </View>
  );
}

function KnowledgeSection({ item }: { item: KnowledgeItem }) {
  const [open, setOpen] = useState(item.topic === 'highlights');
  return (
    <View style={styles.knowledge}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        onPress={() => setOpen((value) => !value)}
        style={styles.knowledgeHead}
      >
        <Ionicons
          name={TOPIC_ICONS[item.topic] ?? 'document-text-outline'}
          size={18}
          color={colors.terracotta}
        />
        <Text style={[type.bodyStrong, styles.flex, { color: colors.ink }]}>
          {item.title}
        </Text>
        <Ionicons
          name={open ? 'chevron-up' : 'chevron-down'}
          size={18}
          color={colors.inkSubtle}
        />
      </Pressable>
      {open && (
        <View style={styles.knowledgeBody}>
          <Text style={[type.body, { color: colors.ink }]}>{item.content}</Text>
          <Text style={[type.caption, { color: colors.inkSubtle }]}>
            {item.verification_status === 'verified'
              ? 'Verified'
              : 'General guidance · not independently verified'}
          </Text>
          {item.sources.map((source) => (
            <Text
              key={source.url}
              accessibilityRole="link"
              onPress={() => void Linking.openURL(source.url)}
              style={[type.caption, styles.source]}
            >
              {source.title}
            </Text>
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.canvas },
  center: { justifyContent: 'center' },
  flex: { flex: 1 },
  coverShade: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: 'rgba(18,34,27,0.38)',
  },
  coverText: {
    position: 'absolute',
    left: spacing.xl,
    right: spacing.xl,
    bottom: spacing.xxl,
    gap: 4,
  },
  coverTitle: { color: colors.onDark, fontSize: 40, lineHeight: 46 },
  coverSubtitle: { color: colors.onDark },
  back: {
    position: 'absolute',
    left: spacing.lg,
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(18,34,27,0.55)',
    zIndex: 2,
  },
  backInline: { backgroundColor: colors.forest },
  body: {
    marginTop: -spacing.xl,
    backgroundColor: colors.canvas,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    padding: spacing.xl,
    gap: spacing.xl,
  },
  section: { gap: spacing.md },
  stats: { flexDirection: 'row', gap: spacing.md },
  stat: {
    flex: 1,
    alignItems: 'center',
    gap: 2,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.line,
    paddingVertical: spacing.md,
  },
  chips: { gap: spacing.sm },
  carousel: {
    gap: spacing.md,
    paddingRight: spacing.xl,
    paddingVertical: spacing.xs,
  },
  knowledge: {
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.line,
    overflow: 'hidden',
  },
  knowledgeHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.lg,
    minHeight: 52,
  },
  knowledgeBody: {
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.lg,
    gap: spacing.sm,
  },
  source: { color: colors.terracotta, fontWeight: '700' },
});
