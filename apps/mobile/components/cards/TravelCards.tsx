import Ionicons from '@expo/vector-icons/Ionicons';
import { router } from 'expo-router';
import { Image, StyleSheet, Text, View } from 'react-native';
import {
  formatPrice,
  initials,
  type DestinationSummary,
  type Image as ImageRef,
} from '../../lib/destinations';
import { imageSource } from '../../lib/images';
import { destinationHref, guideHref, stayHref } from '../../lib/routes';
import { colors, radius, shadow, spacing, type } from '../../theme';
import { DemoBadge, PressableScale, RemoteImage } from '../ui';

/* ------------------------------------------------------------ destination */

export function DestinationCard({
  destination,
  width = 260,
}: {
  destination: DestinationSummary;
  width?: number;
}) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={`${destination.name}, ${destination.country}. Open destination guide.`}
      onPress={() => router.push(destinationHref(destination.slug))}
      style={[styles.destination, shadow, { width }]}
    >
      <RemoteImage
        image={destination.cover}
        aspectRatio={4 / 3}
        fallbackIcon="earth-outline"
      >
        <View style={styles.destinationShade} />
        <View style={styles.destinationText}>
          {destination.is_demo && <DemoBadge tone="dark" label="Sample" />}
          <Text style={[type.title, styles.destinationName]} numberOfLines={1}>
            {destination.name}
          </Text>
          <Text style={[type.caption, styles.destinationMeta]}>
            {destination.country} · {destination.attraction_count} places ·{' '}
            {destination.guide_count} guides
          </Text>
        </View>
      </RemoteImage>
    </PressableScale>
  );
}

/* ------------------------------------------------------------- attraction */

export type AttractionLike = {
  id: string;
  name: string;
  subtitle?: string | null;
  category?: string | null;
  image?: ImageRef | null;
  is_demo?: boolean;
};

export function AttractionTile({
  item,
  onPress,
  width = 220,
}: {
  item: AttractionLike;
  onPress: () => void;
  width?: number;
}) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={`${item.name}. View details.`}
      onPress={onPress}
      style={[styles.tile, shadow, { width }]}
    >
      <RemoteImage
        image={item.image}
        aspectRatio={3 / 2}
        fallbackIcon="location-outline"
      />
      <View style={styles.tileBody}>
        {item.category ? (
          <Text
            numberOfLines={1}
            style={[type.eyebrow, { color: colors.terracotta }]}
          >
            {item.category}
          </Text>
        ) : null}
        <Text
          numberOfLines={2}
          style={[type.bodyStrong, { color: colors.ink }]}
        >
          {item.name}
        </Text>
        {item.subtitle ? (
          <Text
            numberOfLines={1}
            style={[type.caption, { color: colors.inkMuted }]}
          >
            {item.subtitle}
          </Text>
        ) : null}
      </View>
    </PressableScale>
  );
}

/* ------------------------------------------------------------------ guide */

export type GuideLike = {
  id: string;
  name: string;
  subtitle?: string | null;
  languages: string[];
  specialities: string[];
  experience_years?: number | null;
  price?: string | null;
  photo?: string | null;
  is_demo?: boolean;
};

export function Avatar({
  name,
  photo,
  size = 52,
}: {
  name: string;
  photo?: string | null;
  size?: number;
}) {
  if (photo)
    return (
      <Image
        source={imageSource(photo)}
        style={{ width: size, height: size, borderRadius: size / 2 }}
        accessibilityLabel={`Photo of ${name}`}
      />
    );
  return (
    <View
      style={[
        styles.avatar,
        { width: size, height: size, borderRadius: size / 2 },
      ]}
      accessibilityLabel={`${name} (no photo)`}
    >
      <Text style={[styles.avatarText, { fontSize: size * 0.36 }]}>
        {initials(name)}
      </Text>
    </View>
  );
}

export function GuideCard({
  guide,
  width,
}: {
  guide: GuideLike;
  width?: number;
}) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={`${guide.name}${guide.is_demo ? ', demo profile' : ''}. View profile.`}
      onPress={() => router.push(guideHref(guide.id))}
      style={[styles.guide, shadow, width ? { width } : null]}
    >
      <View style={styles.row}>
        <Avatar name={guide.name} photo={guide.photo} />
        <View style={styles.flex}>
          <View style={styles.row}>
            <Text
              numberOfLines={1}
              style={[type.heading, styles.flexShrink, { color: colors.ink }]}
            >
              {guide.name}
            </Text>
            {guide.is_demo && <DemoBadge />}
          </View>
          {guide.subtitle ? (
            <View style={styles.meta}>
              <Ionicons
                name="location-outline"
                size={13}
                color={colors.inkSubtle}
              />
              <Text
                numberOfLines={1}
                style={[type.caption, { color: colors.inkMuted }]}
              >
                {guide.subtitle}
              </Text>
            </View>
          ) : null}
        </View>
      </View>
      <View style={styles.meta}>
        <Ionicons name="language-outline" size={14} color={colors.terracotta} />
        <Text
          numberOfLines={1}
          style={[type.caption, { color: colors.ink, flex: 1 }]}
        >
          {guide.languages.join(' · ')}
        </Text>
      </View>
      {guide.specialities.length > 0 && (
        <View style={styles.chips}>
          {guide.specialities.slice(0, 3).map((item) => (
            <View key={item} style={styles.chip}>
              <Text style={styles.chipText}>{item}</Text>
            </View>
          ))}
        </View>
      )}
      <View style={styles.footer}>
        <Text style={[type.caption, { color: colors.inkMuted }]}>
          {guide.experience_years != null
            ? `${guide.experience_years} yrs experience`
            : ''}
        </Text>
        {guide.price ? (
          <Text style={[type.bodyStrong, { color: colors.ink }]}>
            {guide.price}
          </Text>
        ) : null}
      </View>
    </PressableScale>
  );
}

/* ------------------------------------------------------------------- stay */

export type StayLike = {
  id: string;
  name: string;
  subtitle?: string | null;
  description?: string | null;
  amenities?: string[];
  image?: ImageRef | null;
  price?: string | null;
  bookable?: boolean;
  is_demo?: boolean;
};

export function StayCard({ stay, width }: { stay: StayLike; width?: number }) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={`${stay.name}. View details.`}
      onPress={() => router.push(stayHref(stay.id))}
      style={[styles.tile, shadow, width ? { width } : null]}
    >
      <RemoteImage
        image={stay.image}
        aspectRatio={16 / 9}
        fallbackIcon="bed-outline"
      >
        {stay.is_demo && (
          <View style={styles.overlayBadge}>
            <DemoBadge tone="dark" />
          </View>
        )}
      </RemoteImage>
      <View style={styles.tileBody}>
        <Text
          numberOfLines={1}
          style={[type.bodyStrong, { color: colors.ink }]}
        >
          {stay.name}
        </Text>
        {stay.subtitle ? (
          <Text
            numberOfLines={1}
            style={[type.caption, { color: colors.inkMuted }]}
          >
            {stay.subtitle}
          </Text>
        ) : null}
        {stay.amenities && stay.amenities.length > 0 ? (
          <Text
            numberOfLines={1}
            style={[type.caption, { color: colors.inkSubtle }]}
          >
            {stay.amenities.slice(0, 3).join(' · ')}
          </Text>
        ) : null}
        <Text style={[type.caption, styles.price]}>
          {stay.price ??
            (stay.bookable
              ? 'See dates for price'
              : 'Price unavailable · not bookable')}
        </Text>
      </View>
    </PressableScale>
  );
}

/* ------------------------------------------------------------- experience */

export function ExperienceRow({
  title,
  subtitle,
  price,
  isDemo,
  onPress,
}: {
  title: string;
  subtitle?: string | null;
  price?: string | null;
  isDemo?: boolean;
  onPress?: () => void;
}) {
  return (
    <PressableScale
      accessibilityRole={onPress ? 'button' : undefined}
      disabled={!onPress}
      onPress={onPress}
      pressedScale={0.985}
      style={styles.experience}
    >
      <View style={styles.experienceIcon}>
        <Ionicons name="sparkles-outline" size={18} color={colors.terracotta} />
      </View>
      <View style={styles.flex}>
        <Text
          numberOfLines={2}
          style={[type.bodyStrong, { color: colors.ink }]}
        >
          {title}
        </Text>
        {subtitle ? (
          <Text
            numberOfLines={1}
            style={[type.caption, { color: colors.inkMuted }]}
          >
            {subtitle}
          </Text>
        ) : null}
      </View>
      <View style={styles.experienceEnd}>
        {price ? (
          <Text
            style={[type.caption, { color: colors.ink, fontWeight: '700' }]}
          >
            {price}
          </Text>
        ) : null}
        {isDemo ? <DemoBadge /> : null}
      </View>
    </PressableScale>
  );
}

export { formatPrice };

const styles = StyleSheet.create({
  flex: { flex: 1 },
  flexShrink: { flexShrink: 1 },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  destination: {
    borderRadius: radius.lg,
    overflow: 'hidden',
    backgroundColor: colors.surface,
  },
  destinationShade: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: 'rgba(18,34,27,0.35)',
  },
  destinationText: {
    position: 'absolute',
    left: spacing.lg,
    right: spacing.lg,
    bottom: spacing.lg,
    gap: 4,
  },
  destinationName: { color: colors.onDark },
  destinationMeta: { color: colors.onDark },
  tile: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    overflow: 'hidden',
  },
  tileBody: { padding: spacing.md, gap: 3 },
  overlayBadge: { position: 'absolute', top: spacing.sm, left: spacing.sm },
  price: { color: colors.ink, fontWeight: '700', marginTop: 2 },
  guide: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  avatar: {
    backgroundColor: colors.forest,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: { color: colors.amber, fontWeight: '800' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: {
    backgroundColor: colors.surfaceMuted,
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 3,
  },
  chipText: {
    fontSize: 12,
    color: colors.inkMuted,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  footer: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    borderTopWidth: 1,
    borderTopColor: colors.line,
    paddingTop: spacing.sm,
  },
  experience: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.line,
    padding: spacing.md,
  },
  experienceIcon: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: colors.surfaceMuted,
    alignItems: 'center',
    justifyContent: 'center',
  },
  experienceEnd: { alignItems: 'flex-end', gap: 4 },
});
