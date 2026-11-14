import Ionicons from '@expo/vector-icons/Ionicons';
import { useEvent } from 'expo';
import { useVideoPlayer, VideoView } from 'expo-video';
import { useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Image as NativeImage,
  Linking,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import type { Image, Video } from '../../lib/destinations';
import { IMAGE_USER_AGENT, imageSource } from '../../lib/images';
import { formatDuration, playableSource } from '../../lib/media';
import { colors, radius, spacing, type } from '../../theme';
import { RemoteImage } from '../ui/RemoteImage';

/* ------------------------------------------------------------- photos */

/** Horizontal strip of photos; tapping one opens a full-screen, swipeable viewer. */
export function PhotoStrip({
  images,
  tileWidth = 220,
}: {
  images: Image[];
  tileWidth?: number;
}) {
  const [open, setOpen] = useState<number | null>(null);
  if (images.length === 0) return null;
  return (
    <>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.strip}
      >
        {images.map((image, index) => (
          <Pressable
            key={`${image.url}-${index}`}
            accessibilityRole="imagebutton"
            accessibilityLabel={`${image.alt}. Photo ${index + 1} of ${images.length}`}
            onPress={() => setOpen(index)}
            style={[styles.tile, { width: tileWidth }]}
          >
            <RemoteImage image={image} aspectRatio={4 / 3} />
          </Pressable>
        ))}
      </ScrollView>
      <PhotoViewer images={images} index={open} onClose={() => setOpen(null)} />
    </>
  );
}

function PhotoViewer({
  images,
  index,
  onClose,
}: {
  images: Image[];
  index: number | null;
  onClose: () => void;
}) {
  const { width } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const [current, setCurrent] = useState(0);
  const photo = images[current];
  return (
    <Modal
      visible={index !== null}
      animationType="fade"
      onShow={() => setCurrent(index ?? 0)}
      onRequestClose={onClose}
      supportedOrientations={['portrait', 'landscape']}
    >
      <View style={styles.viewer}>
        {index !== null && (
          <FlatList
            data={images}
            horizontal
            pagingEnabled
            initialScrollIndex={index}
            getItemLayout={(_, i) => ({
              length: width,
              offset: width * i,
              index: i,
            })}
            keyExtractor={(item, i) => `${item.url}-${i}`}
            showsHorizontalScrollIndicator={false}
            onMomentumScrollEnd={(event) =>
              setCurrent(Math.round(event.nativeEvent.contentOffset.x / width))
            }
            renderItem={({ item }) => (
              <View style={[styles.page, { width }]}>
                <NativeImage
                  source={imageSource(item.url)}
                  style={styles.full}
                  resizeMode="contain"
                  accessible
                  accessibilityLabel={item.alt}
                />
              </View>
            )}
          />
        )}
        <View style={[styles.viewerTop, { paddingTop: insets.top + 8 }]}>
          <Text style={[type.caption, styles.onDark]}>
            {current + 1} / {images.length}
          </Text>
          <CloseButton onPress={onClose} />
        </View>
        {photo && (
          <View
            style={[
              styles.viewerCaption,
              { paddingBottom: insets.bottom + spacing.lg },
            ]}
          >
            <Text style={[type.body, styles.onDark]}>{photo.alt}</Text>
            <Credit
              text={photo.attribution}
              url={photo.attribution_url}
              light
            />
          </View>
        )}
      </View>
    </Modal>
  );
}

/* ------------------------------------------------------------- videos */

/** Poster cards for short clips; tapping one plays it in a full-screen player. */
export function VideoStrip({ videos }: { videos: Video[] }) {
  const [playing, setPlaying] = useState<Video | null>(null);
  const playable = videos.filter((video) => playableSource(video));
  if (playable.length === 0) return null;
  return (
    <>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.strip}
      >
        {playable.map((video) => (
          <VideoCard
            key={video.sources[0]?.url ?? video.title}
            video={video}
            onPress={() => setPlaying(video)}
          />
        ))}
      </ScrollView>
      <VideoPlayerModal video={playing} onClose={() => setPlaying(null)} />
    </>
  );
}

function VideoCard({ video, onPress }: { video: Video; onPress: () => void }) {
  const duration = formatDuration(video.duration_seconds);
  const label = video.place_name ?? video.title;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Play video: ${label}${duration ? `, ${duration}` : ''}`}
      onPress={onPress}
      style={styles.videoCard}
    >
      <RemoteImage
        image={
          video.poster_url ? { url: video.poster_url, alt: video.title } : null
        }
        aspectRatio={16 / 9}
        fallbackIcon="videocam-outline"
      >
        <View style={styles.play}>
          <Ionicons name="play" size={22} color={colors.onAmber} />
        </View>
        {duration && (
          <View style={styles.duration}>
            <Text style={styles.durationText}>{duration}</Text>
          </View>
        )}
      </RemoteImage>
      <Text
        numberOfLines={2}
        style={[type.caption, styles.videoTitle, { color: colors.ink }]}
      >
        {label}
      </Text>
    </Pressable>
  );
}

function VideoPlayerModal({
  video,
  onClose,
}: {
  video: Video | null;
  onClose: () => void;
}) {
  return (
    <Modal
      visible={video !== null}
      animationType="fade"
      onRequestClose={onClose}
      supportedOrientations={['portrait', 'landscape']}
    >
      {/* Mounted only while open, so each clip gets its own player and it is released on close. */}
      {video && <Player video={video} onClose={onClose} />}
    </Modal>
  );
}

function Player({ video, onClose }: { video: Video; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  const source = playableSource(video);
  const player = useVideoPlayer(
    source
      ? {
          uri: source.url,
          // Wikimedia rejects generic HTTP client user agents (see lib/images.ts).
          headers: { 'User-Agent': IMAGE_USER_AGENT },
          metadata: { title: video.title },
        }
      : null,
    (instance) => {
      instance.loop = false;
      instance.play();
    },
  );
  const { status } = useEvent(player, 'statusChange', {
    status: player.status,
  });
  return (
    <View style={styles.viewer}>
      <View style={styles.full}>
        <VideoView
          player={player}
          style={styles.full}
          contentFit="contain"
          nativeControls
          fullscreenOptions={{ enable: true }}
        />
        {(status === 'loading' || status === 'idle') && source && (
          <View style={styles.center} pointerEvents="none">
            <ActivityIndicator color={colors.onDark} size="large" />
          </View>
        )}
        {(status === 'error' || !source) && (
          <View style={styles.center}>
            <Ionicons
              name="cloud-offline-outline"
              size={30}
              color={colors.onDark}
            />
            <Text style={[type.body, styles.onDark]}>
              This video can&apos;t be played on this device.
            </Text>
          </View>
        )}
      </View>
      <View style={[styles.viewerTop, { paddingTop: insets.top + 8 }]}>
        <Text numberOfLines={1} style={[type.bodyStrong, styles.onDark]}>
          {video.place_name ?? 'Video'}
        </Text>
        <CloseButton onPress={onClose} />
      </View>
      <View
        style={[
          styles.viewerCaption,
          { paddingBottom: insets.bottom + spacing.lg },
        ]}
      >
        <Text numberOfLines={3} style={[type.caption, styles.onDark]}>
          {video.title}
        </Text>
        <Credit text={video.attribution} url={video.attribution_url} light />
      </View>
    </View>
  );
}

/* -------------------------------------------------------------- shared */

function CloseButton({ onPress }: { onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel="Close"
      hitSlop={10}
      style={styles.close}
    >
      <Ionicons name="close" size={22} color={colors.onDark} />
    </Pressable>
  );
}

/** Licence credit; links to the Commons file page when there is one. */
function Credit({
  text,
  url,
  light = false,
}: {
  text: string | null | undefined;
  url: string | null | undefined;
  light?: boolean;
}) {
  if (!text) return null;
  return (
    <Text
      numberOfLines={2}
      accessibilityRole={url ? 'link' : undefined}
      onPress={url ? () => void Linking.openURL(url) : undefined}
      style={[styles.credit, light && { color: 'rgba(246,241,229,0.75)' }]}
    >
      {text}
    </Text>
  );
}

const styles = StyleSheet.create({
  strip: {
    gap: spacing.md,
    paddingRight: spacing.xl,
    paddingVertical: spacing.xs,
  },
  tile: { borderRadius: radius.md, overflow: 'hidden' },
  viewer: { flex: 1, backgroundColor: '#0b1410' },
  page: { flex: 1, justifyContent: 'center' },
  full: { flex: 1, width: '100%' },
  center: {
    ...StyleSheet.absoluteFill,
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    padding: spacing.xl,
  },
  viewerTop: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  viewerCaption: {
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    gap: 4,
    backgroundColor: 'rgba(11,20,16,0.85)',
  },
  onDark: { color: colors.onDark, flexShrink: 1 },
  close: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(18,34,27,0.6)',
  },
  credit: { fontSize: 11, color: colors.inkSubtle },
  videoCard: { width: 240, gap: spacing.xs },
  videoTitle: { fontWeight: '700' },
  play: {
    width: 48,
    height: 48,
    borderRadius: 24,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.amber,
    paddingLeft: 3,
  },
  duration: {
    position: 'absolute',
    right: 8,
    bottom: 8,
    borderRadius: radius.pill,
    paddingHorizontal: 7,
    paddingVertical: 2,
    backgroundColor: 'rgba(18,34,27,0.75)',
  },
  durationText: { fontSize: 11, fontWeight: '700', color: '#f6f1e5' },
});
