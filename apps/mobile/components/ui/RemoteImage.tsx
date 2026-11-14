import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import {
  ActivityIndicator,
  Image,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { imageSource } from '../../lib/images';
import { colors, radius } from '../../theme';
import type { IconName } from './index';

type Source =
  | {
      url: string;
      alt: string;
      attribution?: string | null;
    }
  | null
  | undefined;

/**
 * Remote image with a fixed aspect ratio, a placeholder while loading, an icon
 * fallback when the image is missing or fails, and an optional licence credit.
 */
export function RemoteImage({
  image,
  aspectRatio = 16 / 10,
  fallbackIcon = 'image-outline',
  showAttribution = false,
  style,
  children,
}: {
  image: Source;
  aspectRatio?: number;
  fallbackIcon?: IconName;
  showAttribution?: boolean;
  style?: StyleProp<ViewStyle>;
  children?: React.ReactNode;
}) {
  const [state, setState] = useState<'loading' | 'loaded' | 'error'>('loading');
  const failed = !image?.url || state === 'error';
  return (
    <View style={[styles.frame, { aspectRatio }, style]}>
      {!failed && (
        <Image
          source={imageSource(image.url)}
          style={StyleSheet.absoluteFill}
          resizeMode="cover"
          accessible
          accessibilityLabel={image.alt}
          accessibilityIgnoresInvertColors
          onLoad={() => setState('loaded')}
          onError={() => setState('error')}
        />
      )}
      {failed ? (
        <Ionicons name={fallbackIcon} size={30} color={colors.inkSubtle} />
      ) : state === 'loading' ? (
        <ActivityIndicator color={colors.inkSubtle} />
      ) : null}
      {showAttribution && !failed && image?.attribution ? (
        <View style={styles.credit} pointerEvents="none">
          <Text numberOfLines={1} style={styles.creditText}>
            {image.attribution}
          </Text>
        </View>
      ) : null}
      {children}
    </View>
  );
}

/** Explicit marker for fictional or sample records. */
export function DemoBadge({
  label = 'Demo',
  tone = 'light',
}: {
  label?: string;
  tone?: 'light' | 'dark';
}) {
  return (
    <View
      style={[styles.badge, tone === 'dark' && styles.badgeDark]}
      accessibilityLabel={`${label} data`}
    >
      <Ionicons
        name="flask-outline"
        size={11}
        color={tone === 'dark' ? colors.onAmber : colors.warning}
      />
      <Text
        style={[styles.badgeText, tone === 'dark' && { color: colors.onAmber }]}
      >
        {label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  frame: {
    width: '100%',
    backgroundColor: colors.surfaceMuted,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  credit: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    paddingHorizontal: 8,
    paddingVertical: 3,
    backgroundColor: 'rgba(18,34,27,0.55)',
  },
  creditText: { fontSize: 9, color: '#f6f1e5' },
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    alignSelf: 'flex-start',
    backgroundColor: colors.warningSoft,
    borderRadius: radius.pill,
    paddingHorizontal: 7,
    paddingVertical: 2,
  },
  badgeDark: { backgroundColor: colors.amber },
  badgeText: {
    fontSize: 10,
    fontWeight: '800',
    color: colors.warning,
    letterSpacing: 0.4,
  },
});
