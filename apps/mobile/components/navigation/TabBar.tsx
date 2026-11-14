import Ionicons from '@expo/vector-icons/Ionicons';
import type { BottomTabBarProps } from 'expo-router/tabs';
import { useEffect, useState } from 'react';
import {
  Animated,
  Keyboard,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useReducedMotion } from '../../hooks/useReducedMotion';
import { FEATURES } from '../../lib/features';
import { colors, radius, spacing } from '../../theme';
import type { IconName } from '../ui';

/** Icon pairs per tab route: outline when idle, filled when active. */
export const TAB_ICONS: Record<string, [IconName, IconName]> = {
  dashboard: ['home-outline', 'home'],
  discover: ['compass-outline', 'compass'],
  assistant: ['chatbubble-ellipses-outline', 'chatbubble-ellipses'],
  trips: ['map-outline', 'map'],
  profile: ['person-circle-outline', 'person-circle'],
};

/** Custom bottom tab bar with an animated active pill. Navigation itself is untouched. */
export function TabBar({
  state,
  descriptors,
  emitter,
  navigateToTab,
  insets,
}: BottomTabBarProps) {
  const keyboardOpen = useKeyboardOpen();
  // On Android the window resizes for the keyboard, which would lift the bar over inputs.
  if (keyboardOpen && Platform.OS === 'android') return null;
  return (
    <View
      style={[
        styles.bar,
        { paddingBottom: Math.max(insets.bottom, spacing.sm) },
      ]}
      accessibilityRole="tablist"
    >
      {state.routes.map((route, index) => {
        // Feature-flagged tabs stay registered but get no button.
        if (route.name === 'assistant' && !FEATURES.assistant) return null;
        const { options } = descriptors[route.key];
        const label =
          typeof options.title === 'string' ? options.title : route.name;
        const focused = state.index === index;
        const onPress = () => {
          const event = emitter.emit({
            type: 'tabPress',
            target: route.key,
            canPreventDefault: true,
          });
          // Same contract as the built-in bar: re-pressing the active tab never pushes a duplicate.
          if (!focused && !event.defaultPrevented) navigateToTab(route.key);
        };
        return (
          <TabItem
            key={route.key}
            label={label}
            icons={TAB_ICONS[route.name] ?? ['ellipse-outline', 'ellipse']}
            focused={focused}
            onPress={onPress}
            onLongPress={() =>
              emitter.emit({ type: 'tabLongPress', target: route.key })
            }
          />
        );
      })}
    </View>
  );
}

function TabItem({
  label,
  icons,
  focused,
  onPress,
  onLongPress,
}: {
  label: string;
  icons: [IconName, IconName];
  focused: boolean;
  onPress: () => void;
  onLongPress: () => void;
}) {
  const reduced = useReducedMotion();
  const [active] = useState(() => new Animated.Value(focused ? 1 : 0));
  useEffect(() => {
    Animated.timing(active, {
      toValue: focused ? 1 : 0,
      duration: reduced ? 0 : 220,
      useNativeDriver: true,
    }).start();
  }, [active, focused, reduced]);
  return (
    <Pressable
      accessibilityRole="tab"
      accessibilityState={{ selected: focused }}
      accessibilityLabel={label}
      onPress={onPress}
      onLongPress={onLongPress}
      style={styles.item}
    >
      <View style={styles.iconWrap}>
        <Animated.View
          style={[
            styles.pill,
            {
              opacity: active,
              transform: [
                {
                  scaleX: active.interpolate({
                    inputRange: [0, 1],
                    outputRange: [0.5, 1],
                  }),
                },
              ],
            },
          ]}
        />
        <Animated.View
          style={{
            transform: [
              {
                scale: active.interpolate({
                  inputRange: [0, 1],
                  outputRange: [1, 1.08],
                }),
              },
            ],
          }}
        >
          <Ionicons
            name={focused ? icons[1] : icons[0]}
            size={22}
            color={focused ? colors.onAmber : colors.onDarkMuted}
          />
        </Animated.View>
      </View>
      <Text
        numberOfLines={1}
        style={[styles.label, focused && styles.labelActive]}
      >
        {label}
      </Text>
    </Pressable>
  );
}

function useKeyboardOpen() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const show = Keyboard.addListener('keyboardDidShow', () => setOpen(true));
    const hide = Keyboard.addListener('keyboardDidHide', () => setOpen(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);
  return open;
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    backgroundColor: colors.forest,
    paddingTop: spacing.sm,
    paddingHorizontal: spacing.sm,
    borderTopLeftRadius: radius.lg,
    borderTopRightRadius: radius.lg,
  },
  item: {
    flex: 1,
    alignItems: 'center',
    gap: 4,
    minHeight: 52,
    justifyContent: 'center',
  },
  iconWrap: {
    width: 60,
    height: 32,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pill: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    borderRadius: radius.pill,
    backgroundColor: colors.amber,
  },
  label: { fontSize: 11, fontWeight: '600', color: colors.onDarkMuted },
  labelActive: { color: colors.onDark },
});
