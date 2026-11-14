import { useEffect, useMemo, useState } from 'react';
import { Animated, StyleSheet, View } from 'react-native';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useReducedMotion } from '../../hooks/useReducedMotion';
import { colors } from '../../theme';
import { routePoints } from './route';

/**
 * Decorative dotted travel route for the sign-in and launch screens. It draws
 * itself once on mount (no looping animation) and is hidden from screen readers.
 */
export function RouteBackdrop({
  width,
  height,
}: {
  width: number;
  height: number;
}) {
  const reduced = useReducedMotion();
  const [progress] = useState(() => new Animated.Value(0));
  const points = useMemo(() => routePoints(width, height, 22), [width, height]);
  useEffect(() => {
    const animation = Animated.timing(progress, {
      toValue: 1,
      duration: reduced ? 0 : 1400,
      delay: reduced ? 0 : 150,
      useNativeDriver: true,
    });
    animation.start();
    return () => animation.stop();
  }, [progress, reduced]);
  const end = points[points.length - 1];
  const start = points[0];
  return (
    <View
      pointerEvents="none"
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={[StyleSheet.absoluteFill, { height }]}
    >
      <View
        style={[
          styles.ring,
          {
            width: width * 0.9,
            height: width * 0.9,
            borderRadius: width,
            left: width * 0.45,
            top: -width * 0.35,
          },
        ]}
      />
      <View
        style={[
          styles.ring,
          {
            width: width * 0.6,
            height: width * 0.6,
            borderRadius: width,
            left: -width * 0.25,
            top: height * 0.45,
          },
        ]}
      />
      {points.map((point, index) => {
        const t = index / (points.length - 1);
        const opacity = progress.interpolate({
          inputRange: [Math.max(0, t - 0.06), t],
          outputRange: [0, 0.75],
          extrapolate: 'clamp',
        });
        return (
          <Animated.View
            key={index}
            style={[
              styles.dot,
              { left: point.x - 2.5, top: point.y - 2.5, opacity },
            ]}
          />
        );
      })}
      <View style={[styles.origin, { left: start.x - 7, top: start.y - 7 }]} />
      <Animated.View
        style={{
          position: 'absolute',
          left: end.x - 14,
          top: end.y - 28,
          opacity: progress.interpolate({
            inputRange: [0.85, 1],
            outputRange: [0, 1],
            extrapolate: 'clamp',
          }),
          transform: [
            {
              translateY: progress.interpolate({
                inputRange: [0.85, 1],
                outputRange: [-10, 0],
                extrapolate: 'clamp',
              }),
            },
          ],
        }}
      >
        <Ionicons name="location" size={28} color={colors.amber} />
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  ring: {
    position: 'absolute',
    borderWidth: 1,
    borderColor: 'rgba(227,172,89,0.10)',
  },
  dot: {
    position: 'absolute',
    width: 5,
    height: 5,
    borderRadius: 3,
    backgroundColor: colors.amber,
  },
  origin: {
    position: 'absolute',
    width: 14,
    height: 14,
    borderRadius: 7,
    borderWidth: 3,
    borderColor: colors.amber,
    backgroundColor: colors.forest,
  },
});
