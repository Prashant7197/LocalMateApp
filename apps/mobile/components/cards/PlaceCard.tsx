import Ionicons from '@expo/vector-icons/Ionicons';
import { Image, Linking, StyleSheet, Text, View } from 'react-native';
import { formatDistance, type Place } from '../../lib/places';
import { colors, radius, shadow, spacing, type } from '../../theme';
import { imageSource } from '../../lib/images';
import { DemoBadge, PressableScale } from '../ui';

/**
 * Place card. Shows the place's own media when the API returns it; otherwise a
 * neutral icon block (no stock imagery is substituted). Provider attribution
 * always stays visible, as the maps provider terms require.
 */
export function PlaceCard({
  place,
  compact = false,
}: {
  place: Place;
  compact?: boolean;
}) {
  const image = place.media?.[0]?.url;
  const url = place.source_url;
  const body = (
    <>
      <View style={[styles.media, compact && styles.mediaCompact]}>
        {image ? (
          <Image
            source={imageSource(image)}
            style={StyleSheet.absoluteFill}
            resizeMode="cover"
            accessibilityIgnoresInvertColors
          />
        ) : (
          <Ionicons
            name={place.hidden_gem ? 'diamond-outline' : 'location-outline'}
            size={compact ? 26 : 30}
            color={colors.terracotta}
          />
        )}
        {place.hidden_gem && (
          <View style={styles.badge}>
            <Ionicons name="sparkles" size={11} color={colors.onAmber} />
            <Text style={styles.badgeText}>Hidden gem</Text>
          </View>
        )}
      </View>
      <View style={styles.body}>
        {place.category || place.is_demo ? (
          <View style={styles.meta}>
            {place.category ? (
              <Text
                numberOfLines={1}
                style={[type.eyebrow, styles.category, styles.flex]}
              >
                {place.category.replaceAll('_', ' ')}
              </Text>
            ) : null}
            {place.is_demo ? <DemoBadge label="Sample" /> : null}
          </View>
        ) : null}
        <Text numberOfLines={2} style={[type.heading, styles.name]}>
          {place.name}
        </Text>
        {place.address ? (
          <View style={styles.meta}>
            <Ionicons
              name="location-outline"
              size={13}
              color={colors.inkSubtle}
            />
            <Text
              numberOfLines={compact ? 1 : 2}
              style={[type.caption, styles.muted, styles.flex]}
            >
              {place.address}
            </Text>
          </View>
        ) : null}
        {!compact && place.description ? (
          <Text numberOfLines={3} style={[type.body, styles.muted]}>
            {place.description}
          </Text>
        ) : null}
        <View style={styles.footer}>
          {place.distance_meters != null ? (
            <View style={styles.meta}>
              <Ionicons name="walk-outline" size={13} color={colors.success} />
              <Text
                style={[
                  type.caption,
                  { color: colors.success, fontWeight: '600' },
                ]}
              >
                {formatDistance(place.distance_meters)}
              </Text>
            </View>
          ) : (
            <View />
          )}
          {url && !compact ? (
            <Text style={[type.caption, styles.link]}>
              View source <Ionicons name="open-outline" size={12} />
            </Text>
          ) : null}
        </View>
        <Text numberOfLines={1} style={styles.attribution}>
          {place.attribution}
        </Text>
      </View>
    </>
  );
  const style = [styles.card, shadow, compact && styles.cardCompact];
  if (url)
    return (
      <PressableScale
        style={style}
        accessibilityRole="link"
        accessibilityLabel={`${place.name}. Opens the source page.`}
        onPress={() => void Linking.openURL(url)}
      >
        {body}
      </PressableScale>
    );
  return (
    <View style={style} accessible accessibilityLabel={place.name}>
      {body}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    overflow: 'hidden',
  },
  cardCompact: { width: 240 },
  media: {
    height: 140,
    backgroundColor: colors.surfaceMuted,
    alignItems: 'center',
    justifyContent: 'center',
  },
  mediaCompact: { height: 110 },
  badge: {
    position: 'absolute',
    top: spacing.sm,
    left: spacing.sm,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.amber,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
  },
  badgeText: { fontSize: 11, fontWeight: '700', color: colors.onAmber },
  body: { padding: spacing.lg, gap: 6 },
  category: { color: colors.terracotta },
  name: { color: colors.ink },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  muted: { color: colors.inkMuted },
  flex: { flex: 1 },
  footer: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 2,
  },
  link: { color: colors.terracotta, fontWeight: '700' },
  attribution: { fontSize: 10, color: colors.inkSubtle, marginTop: 2 },
});
