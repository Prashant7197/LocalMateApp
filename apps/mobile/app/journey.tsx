import Ionicons from '@expo/vector-icons/Ionicons';
import { router } from 'expo-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  Pressable,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from 'react-native';
import { routePoints } from '../components/animations/route';
import { BrandMark } from '../components/BrandMark';
import { useStatusBar } from '../components/ui';
import { useReducedMotion } from '../hooks/useReducedMotion';
import { hasSession } from '../lib/auth';
import { colors, spacing, type } from '../theme';

const ROUTE_MS = 1100;
const HOLD_MS = 450;

/**
 * Post-sign-in transition: a route draws itself, a plane follows it and a pin
 * lands on the destination, then Home opens. It is only reached from a
 * successful sign-in (never on app launch), can be skipped with a tap, and
 * collapses to a short fade when the system asks for reduced motion.
 */
export default function Journey() {
  const { width, height } = useWindowDimensions();
  const reduced = useReducedMotion();
  useStatusBar('dark');
  const [progress] = useState(() => new Animated.Value(0));
  const [reveal] = useState(() => new Animated.Value(0));
  const [exit] = useState(() => new Animated.Value(1));
  // Only read inside callbacks, never during render: guarantees a single navigation.
  const navigated = useRef(false);

  const boxHeight = Math.min(height * 0.42, 340);
  const points = useMemo(
    () => routePoints(width, boxHeight, 28),
    [width, boxHeight],
  );
  const samples = useMemo(
    () =>
      points.filter(
        (_, index) => index % 3 === 0 || index === points.length - 1,
      ),
    [points],
  );

  const finish = useCallback(() => {
    if (navigated.current) return;
    navigated.current = true;
    Animated.timing(exit, {
      toValue: 0,
      duration: 220,
      useNativeDriver: true,
    }).start(() => router.replace('/dashboard'));
  }, [exit]);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    // Defensive: this screen must never stand in for authentication.
    void hasSession().then((active) => {
      if (cancelled) return;
      if (!active) {
        navigated.current = true;
        router.replace('/login');
        return;
      }
      const sequence = reduced
        ? Animated.timing(reveal, {
            toValue: 1,
            duration: 250,
            useNativeDriver: true,
          })
        : Animated.sequence([
            Animated.timing(progress, {
              toValue: 1,
              duration: ROUTE_MS,
              useNativeDriver: true,
            }),
            Animated.spring(reveal, {
              toValue: 1,
              useNativeDriver: true,
              speed: 18,
              bounciness: 6,
            }),
          ]);
      sequence.start(({ finished }) => {
        if (finished && !cancelled)
          timer = setTimeout(finish, reduced ? 350 : HOLD_MS);
      });
    });
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      progress.stopAnimation();
      reveal.stopAnimation();
    };
  }, [finish, progress, reduced, reveal]);

  const inputRange = samples.map((_, index) => index / (samples.length - 1));
  const planeX = progress.interpolate({
    inputRange,
    outputRange: samples.map((p) => p.x - 14),
  });
  const planeY = progress.interpolate({
    inputRange,
    outputRange: samples.map((p) => p.y - 14),
  });
  // Ionicons' airplane glyph points up; rotate it to follow the path tangent.
  const planeRotate = progress.interpolate({
    inputRange,
    outputRange: samples.map((p) => `${p.angle + 90}deg`),
  });
  const end = points[points.length - 1];

  return (
    <Pressable
      style={styles.root}
      onPress={finish}
      accessibilityRole="button"
      accessibilityLabel="Starting your LocalMate journey. Tap to continue."
    >
      <Animated.View style={[styles.fill, { opacity: exit }]}>
        <View style={styles.brand}>
          <BrandMark />
        </View>

        <View
          style={[styles.route, { height: boxHeight }]}
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
        >
          {points.map((point, index) => {
            const t = index / (points.length - 1);
            return (
              <Animated.View
                key={index}
                style={[
                  styles.dot,
                  {
                    left: point.x - 3,
                    top: point.y - 3,
                    opacity: reduced
                      ? reveal
                      : progress.interpolate({
                          inputRange: [Math.max(0, t - 0.04), t],
                          outputRange: [0, 0.85],
                          extrapolate: 'clamp',
                        }),
                  },
                ]}
              />
            );
          })}
          <View
            style={[
              styles.origin,
              { left: points[0].x - 8, top: points[0].y - 8 },
            ]}
          />
          {!reduced && (
            <Animated.View
              style={[
                styles.plane,
                {
                  opacity: progress.interpolate({
                    inputRange: [0, 0.05, 0.92, 1],
                    outputRange: [0, 1, 1, 0],
                  }),
                  transform: [
                    { translateX: planeX },
                    { translateY: planeY },
                    { rotate: planeRotate },
                  ],
                },
              ]}
            >
              <Ionicons name="airplane" size={28} color={colors.onDark} />
            </Animated.View>
          )}
          <Animated.View
            style={[
              styles.pin,
              {
                left: end.x - 22,
                top: end.y - 44,
                opacity: reveal,
                transform: [
                  {
                    translateY: reveal.interpolate({
                      inputRange: [0, 1],
                      outputRange: [-18, 0],
                    }),
                  },
                  {
                    scale: reveal.interpolate({
                      inputRange: [0, 1],
                      outputRange: [0.6, 1],
                    }),
                  },
                ],
              },
            ]}
          >
            <Ionicons name="location" size={44} color={colors.amber} />
          </Animated.View>
        </View>

        <Animated.View
          style={[
            styles.copy,
            {
              opacity: reveal,
              transform: [
                {
                  translateY: reveal.interpolate({
                    inputRange: [0, 1],
                    outputRange: [12, 0],
                  }),
                },
              ],
            },
          ]}
        >
          <Text style={[type.eyebrow, { color: colors.amber }]}>
            {"You're signed in"}
          </Text>
          <Text style={[type.display, styles.title]}>
            Your local exploration journey is starting.
          </Text>
        </Animated.View>

        <Text style={[type.caption, styles.skip]}>
          Tap anywhere to continue
        </Text>
      </Animated.View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.forest },
  fill: { flex: 1, justifyContent: 'center', paddingVertical: spacing.xxxl },
  brand: {
    position: 'absolute',
    top: spacing.xxxl + spacing.xl,
    left: spacing.xl,
  },
  route: { width: '100%' },
  dot: {
    position: 'absolute',
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.amber,
  },
  origin: {
    position: 'absolute',
    width: 16,
    height: 16,
    borderRadius: 8,
    borderWidth: 3,
    borderColor: colors.amber,
    backgroundColor: colors.forest,
  },
  plane: { position: 'absolute', left: 0, top: 0, width: 28, height: 28 },
  pin: { position: 'absolute' },
  copy: {
    paddingHorizontal: spacing.xl,
    gap: spacing.sm,
    marginTop: spacing.xl,
  },
  title: { color: colors.onDark },
  skip: {
    position: 'absolute',
    bottom: spacing.xxxl,
    alignSelf: 'center',
    color: colors.onDarkMuted,
  },
});
