import Ionicons from '@expo/vector-icons/Ionicons';
import {
  Linking,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import type { Image, Video } from '../../lib/destinations';
import { colors, radius, spacing, type } from '../../theme';
import { PhotoStrip, VideoStrip } from '../media/MediaGallery';
import { Button, DemoBadge, RemoteImage } from '../ui';

export type AttractionDetails = {
  name: string;
  category?: string | null;
  address?: string | null;
  description?: string | null;
  image?: Image | null;
  gallery?: Image[];
  videos?: Video[];
  latitude?: number | null;
  longitude?: number | null;
  sourceUrl?: string | null;
  hiddenGemReason?: string | null;
  isDemo?: boolean;
};

/**
 * Bottom sheet with an attraction's details. Only information present on the
 * record is shown; no opening hours or fees are implied.
 */
export function AttractionSheet({
  item,
  onClose,
}: {
  item: AttractionDetails | null;
  onClose: () => void;
}) {
  const insets = useSafeAreaInsets();
  return (
    <Modal
      visible={item !== null}
      transparent
      animationType="slide"
      onRequestClose={onClose}
    >
      <Pressable
        style={styles.backdrop}
        onPress={onClose}
        accessibilityLabel="Close details"
      />
      {item && (
        <View
          style={[
            styles.sheet,
            { paddingBottom: Math.max(insets.bottom, spacing.lg) },
          ]}
        >
          <View style={styles.handle} />
          <ScrollView
            contentContainerStyle={styles.content}
            showsVerticalScrollIndicator={false}
          >
            <RemoteImage
              image={item.image}
              aspectRatio={16 / 10}
              fallbackIcon="location-outline"
              showAttribution
              style={styles.image}
            />
            <View style={styles.titleRow}>
              <View style={styles.flex}>
                {item.category ? (
                  <Text style={[type.eyebrow, { color: colors.terracotta }]}>
                    {item.category}
                  </Text>
                ) : null}
                <Text style={[type.title, { color: colors.ink }]}>
                  {item.name}
                </Text>
              </View>
              <Pressable
                onPress={onClose}
                hitSlop={10}
                accessibilityRole="button"
                accessibilityLabel="Close"
              >
                <Ionicons name="close" size={24} color={colors.inkMuted} />
              </Pressable>
            </View>
            {item.address ? (
              <View style={styles.meta}>
                <Ionicons
                  name="location-outline"
                  size={15}
                  color={colors.inkSubtle}
                />
                <Text style={[type.caption, { color: colors.inkMuted }]}>
                  {item.address}
                </Text>
              </View>
            ) : null}
            {item.description ? (
              <Text style={[type.body, { color: colors.ink }]}>
                {item.description}
              </Text>
            ) : null}
            {item.gallery?.length ? (
              <View style={styles.media}>
                <Text style={[type.eyebrow, { color: colors.terracotta }]}>
                  More photos
                </Text>
                <PhotoStrip
                  images={
                    item.image ? [item.image, ...item.gallery] : item.gallery
                  }
                  tileWidth={160}
                />
              </View>
            ) : null}
            {item.videos?.length ? (
              <View style={styles.media}>
                <Text style={[type.eyebrow, { color: colors.terracotta }]}>
                  Videos
                </Text>
                <VideoStrip videos={item.videos} />
              </View>
            ) : null}
            {item.hiddenGemReason ? (
              <View style={styles.gem}>
                <Ionicons
                  name="diamond-outline"
                  size={16}
                  color={colors.terracotta}
                />
                <Text
                  style={[type.caption, styles.flex, { color: colors.ink }]}
                >
                  {item.hiddenGemReason}
                </Text>
              </View>
            ) : null}
            {item.isDemo ? (
              <View style={styles.meta}>
                <DemoBadge label="Sample data" />
                <Text
                  style={[
                    type.caption,
                    styles.flex,
                    { color: colors.inkMuted },
                  ]}
                >
                  A real place stored as development sample data. Check opening
                  times and fees with the official source before visiting.
                </Text>
              </View>
            ) : null}
            <View style={styles.actions}>
              {item.latitude != null && item.longitude != null ? (
                <Button
                  label="Open in maps"
                  variant="secondary"
                  icon="map-outline"
                  onPress={() =>
                    void Linking.openURL(
                      `https://www.google.com/maps/search/?api=1&query=${item.latitude},${item.longitude}`,
                    )
                  }
                />
              ) : null}
              {item.sourceUrl ? (
                <Button
                  label="Read more at the source"
                  variant="ghost"
                  icon="open-outline"
                  onPress={() => void Linking.openURL(item.sourceUrl!)}
                />
              ) : null}
            </View>
          </ScrollView>
        </View>
      )}
    </Modal>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  backdrop: { flex: 1, backgroundColor: 'rgba(18,34,27,0.45)' },
  sheet: {
    maxHeight: '85%',
    backgroundColor: colors.canvas,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
  },
  handle: {
    alignSelf: 'center',
    width: 42,
    height: 5,
    borderRadius: 3,
    backgroundColor: colors.line,
    marginVertical: spacing.sm,
  },
  content: {
    paddingHorizontal: spacing.xl,
    paddingBottom: spacing.lg,
    gap: spacing.md,
  },
  image: { borderRadius: radius.lg },
  titleRow: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.md },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  gem: {
    flexDirection: 'row',
    gap: spacing.sm,
    backgroundColor: colors.surfaceMuted,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  actions: { gap: spacing.sm, marginTop: spacing.xs },
  media: { gap: spacing.sm },
});
