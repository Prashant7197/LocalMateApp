import Ionicons from '@expo/vector-icons/Ionicons';
import { router, useFocusEffect } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import {
  forwardRef,
  useCallback,
  useState,
  type ComponentProps,
  type ReactNode,
} from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputInstance,
  type TextInputProps,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView, type Edge } from 'react-native-safe-area-context';
import {
  colors,
  radius,
  shadow,
  spacing,
  touchTarget,
  type,
} from '../../theme';
import { FadeIn, PressableScale } from './motion';

export { FadeIn, PressableScale } from './motion';
export { DemoBadge, RemoteImage } from './RemoteImage';
export type IconName = ComponentProps<typeof Ionicons>['name'];
export { Ionicons };

type Tone = 'light' | 'dark';

/* ------------------------------------------------------------------ Screen */

/**
 * Safe-area aware page wrapper. Tab screens pass `edges={['top']}` because the
 * tab bar already handles the bottom inset.
 */
export function Screen({
  children,
  tone = 'light',
  scroll = true,
  edges = ['top', 'bottom'],
  contentStyle,
  refreshControl,
}: {
  children: ReactNode;
  tone?: Tone;
  scroll?: boolean;
  edges?: Edge[];
  contentStyle?: StyleProp<ViewStyle>;
  refreshControl?: ComponentProps<typeof ScrollView>['refreshControl'];
}) {
  const background = tone === 'dark' ? colors.forest : colors.canvas;
  useStatusBar(tone);
  return (
    <SafeAreaView
      edges={edges}
      style={[styles.flex, { backgroundColor: background }]}
    >
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        {scroll ? (
          <ScrollView
            contentContainerStyle={[styles.content, contentStyle]}
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}
            refreshControl={refreshControl}
          >
            {children}
          </ScrollView>
        ) : (
          <View style={[styles.flex, styles.content, contentStyle]}>
            {children}
          </View>
        )}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

/**
 * Applies a status-bar style whenever the calling screen gains focus. Tab
 * screens stay mounted, so a mounted <StatusBar> alone would keep the style of
 * whichever screen mounted last.
 */
export function useStatusBar(tone: Tone) {
  useFocusEffect(
    useCallback(() => {
      StatusBar.setStyle(tone === 'dark' ? 'light' : 'dark');
    }, [tone]),
  );
}

/** Eyebrow + serif title (+ optional back control and supporting copy). */
export function ScreenHeader({
  eyebrow,
  title,
  subtitle,
  back = false,
  tone = 'light',
}: {
  eyebrow?: string;
  title: string;
  subtitle?: string;
  back?: boolean;
  tone?: Tone;
}) {
  const dark = tone === 'dark';
  return (
    <View style={styles.header}>
      {back && (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Go back"
          hitSlop={8}
          onPress={() =>
            router.canGoBack() ? router.back() : router.replace('/dashboard')
          }
          style={[styles.back, dark && styles.backDark]}
        >
          <Ionicons
            name="chevron-back"
            size={22}
            color={dark ? colors.onDark : colors.ink}
          />
        </Pressable>
      )}
      {eyebrow && (
        <Text
          style={[
            type.eyebrow,
            { color: dark ? colors.amber : colors.terracotta },
          ]}
        >
          {eyebrow}
        </Text>
      )}
      <Text
        accessibilityRole="header"
        style={[type.display, { color: dark ? colors.onDark : colors.ink }]}
      >
        {title}
      </Text>
      {subtitle && (
        <Text
          style={[
            type.body,
            { color: dark ? colors.onDarkMuted : colors.inkMuted },
          ]}
        >
          {subtitle}
        </Text>
      )}
    </View>
  );
}

/* ------------------------------------------------------------------ Button */

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';

export function Button({
  label,
  onPress,
  variant = 'primary',
  icon,
  loading = false,
  disabled = false,
  tone = 'light',
  style,
  accessibilityHint,
}: {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  icon?: IconName;
  loading?: boolean;
  disabled?: boolean;
  /** Surface the button sits on; adjusts secondary/ghost contrast. */
  tone?: Tone;
  style?: StyleProp<ViewStyle>;
  accessibilityHint?: string;
}) {
  const palette = buttonPalette(variant, tone);
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: disabled || loading, busy: loading }}
      disabled={disabled || loading}
      onPress={onPress}
      style={[
        styles.button,
        { backgroundColor: palette.background, borderColor: palette.border },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={palette.text} />
      ) : (
        <View style={styles.buttonInner}>
          {icon && <Ionicons name={icon} size={18} color={palette.text} />}
          <Text style={[type.button, { color: palette.text }]}>{label}</Text>
        </View>
      )}
    </PressableScale>
  );
}

function buttonPalette(variant: ButtonVariant, tone: Tone) {
  const dark = tone === 'dark';
  switch (variant) {
    case 'primary':
      return dark
        ? {
            background: colors.amber,
            border: colors.amber,
            text: colors.onAmber,
          }
        : {
            background: colors.forest,
            border: colors.forest,
            text: colors.onDark,
          };
    case 'secondary':
      return dark
        ? {
            background: 'transparent',
            border: colors.forestLine,
            text: colors.onDark,
          }
        : { background: colors.surface, border: colors.line, text: colors.ink };
    case 'danger':
      return {
        background: colors.danger,
        border: colors.danger,
        text: '#ffffff',
      };
    case 'ghost':
      return {
        background: 'transparent',
        border: 'transparent',
        text: dark ? colors.amber : colors.terracotta,
      };
  }
}

/* --------------------------------------------------------------- TextField */

type TextFieldProps = TextInputProps & {
  label?: string;
  icon?: IconName;
  error?: string;
  tone?: Tone;
  /** Shows a show/hide control and masks the value. */
  password?: boolean;
  containerStyle?: StyleProp<ViewStyle>;
};

export type TextFieldHandle = TextInputInstance;

export const TextField = forwardRef<TextFieldHandle, TextFieldProps>(
  function TextField(
    {
      label,
      icon,
      error,
      tone = 'light',
      password = false,
      containerStyle,
      style,
      onFocus,
      onBlur,
      ...input
    },
    ref,
  ) {
    const [focused, setFocused] = useState(false);
    const [hidden, setHidden] = useState(true);
    const dark = tone === 'dark';
    const borderColor = error
      ? colors.danger
      : focused
        ? colors.amber
        : dark
          ? colors.forestLine
          : colors.line;
    return (
      <View style={[styles.fieldWrap, containerStyle]}>
        {label && (
          <Text
            style={[
              styles.fieldLabel,
              { color: dark ? colors.onDarkMuted : colors.inkMuted },
            ]}
          >
            {label}
          </Text>
        )}
        <View
          style={[
            styles.field,
            {
              borderColor,
              backgroundColor: dark ? colors.forestRaised : colors.surface,
            },
          ]}
        >
          {icon && (
            <Ionicons
              name={icon}
              size={18}
              color={focused ? colors.amber : colors.inkSubtle}
            />
          )}
          <TextInput
            ref={ref}
            placeholderTextColor={colors.inkSubtle}
            {...input}
            secureTextEntry={password ? hidden : input.secureTextEntry}
            onFocus={(event) => {
              setFocused(true);
              onFocus?.(event);
            }}
            onBlur={(event) => {
              setFocused(false);
              onBlur?.(event);
            }}
            style={[
              styles.input,
              { color: dark ? colors.onDark : colors.ink },
              style,
            ]}
            accessibilityLabel={
              input.accessibilityLabel ?? label ?? input.placeholder
            }
          />
          {password && (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={hidden ? 'Show password' : 'Hide password'}
              hitSlop={10}
              onPress={() => setHidden((value) => !value)}
            >
              <Ionicons
                name={hidden ? 'eye-outline' : 'eye-off-outline'}
                size={20}
                color={colors.inkSubtle}
              />
            </Pressable>
          )}
        </View>
        {error ? (
          <Text accessibilityLiveRegion="polite" style={styles.fieldError}>
            {error}
          </Text>
        ) : null}
      </View>
    );
  },
);

/* ------------------------------------------------------- Cards & sections */

export function Card({
  children,
  style,
  onPress,
  accessibilityLabel,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  onPress?: () => void;
  accessibilityLabel?: string;
}) {
  if (onPress)
    return (
      <PressableScale
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel}
        onPress={onPress}
        style={[styles.card, shadow, style]}
      >
        {children}
      </PressableScale>
    );
  return <View style={[styles.card, shadow, style]}>{children}</View>;
}

export function SectionHeader({
  title,
  action,
}: {
  title: string;
  action?: ReactNode;
}) {
  return (
    <View style={styles.sectionHeader}>
      <Text
        accessibilityRole="header"
        style={[type.heading, { color: colors.ink }]}
      >
        {title}
      </Text>
      {action}
    </View>
  );
}

export function Chip({
  label,
  selected = false,
  icon,
  onPress,
}: {
  label: string;
  selected?: boolean;
  icon?: IconName;
  onPress: () => void;
}) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={[styles.chip, selected && styles.chipSelected]}
    >
      {icon && (
        <Ionicons
          name={icon}
          size={14}
          color={selected ? colors.onDark : colors.inkMuted}
        />
      )}
      <Text
        style={[
          type.caption,
          styles.chipText,
          selected && { color: colors.onDark },
        ]}
      >
        {label}
      </Text>
    </PressableScale>
  );
}

/** Small circular icon badge used in list rows and cards. */
export function IconBadge({
  name,
  tint = colors.forest,
  background = colors.surfaceMuted,
  size = 40,
}: {
  name: IconName;
  tint?: string;
  background?: string;
  size?: number;
}) {
  return (
    <View
      style={[
        styles.iconBadge,
        {
          width: size,
          height: size,
          borderRadius: size / 2,
          backgroundColor: background,
        },
      ]}
    >
      <Ionicons name={name} size={size * 0.48} color={tint} />
    </View>
  );
}

/* ------------------------------------------------------ Feedback & states */

type NoticeKind = 'info' | 'success' | 'warning' | 'danger';

export function Notice({
  message,
  kind = 'info',
  icon,
}: {
  message: string;
  kind?: NoticeKind;
  icon?: IconName;
}) {
  const palette = {
    info: {
      bg: colors.surfaceMuted,
      fg: colors.inkMuted,
      icon: 'information-circle-outline' as IconName,
    },
    success: {
      bg: colors.successSoft,
      fg: colors.success,
      icon: 'checkmark-circle-outline' as IconName,
    },
    warning: {
      bg: colors.warningSoft,
      fg: colors.warning,
      icon: 'alert-circle-outline' as IconName,
    },
    danger: {
      bg: colors.dangerSoft,
      fg: colors.danger,
      icon: 'warning-outline' as IconName,
    },
  }[kind];
  return (
    <View
      accessibilityLiveRegion="polite"
      style={[styles.notice, { backgroundColor: palette.bg }]}
    >
      <Ionicons name={icon ?? palette.icon} size={18} color={palette.fg} />
      <Text style={[type.caption, styles.noticeText, { color: palette.fg }]}>
        {message}
      </Text>
    </View>
  );
}

/** Loading, empty and error placeholder for lists and sections. */
export function StateView({
  kind,
  title,
  message,
  actionLabel,
  onAction,
  icon,
}: {
  kind: 'loading' | 'empty' | 'error';
  title?: string;
  message?: string;
  actionLabel?: string;
  onAction?: () => void;
  icon?: IconName;
}) {
  if (kind === 'loading')
    return (
      <View style={styles.state} accessibilityLabel={title ?? 'Loading'}>
        <ActivityIndicator color={colors.terracotta} />
        {title && (
          <Text style={[type.caption, { color: colors.inkMuted }]}>
            {title}
          </Text>
        )}
      </View>
    );
  const fallbackIcon: IconName =
    kind === 'error' ? 'cloud-offline-outline' : 'compass-outline';
  return (
    <FadeIn style={styles.state}>
      <IconBadge
        name={icon ?? fallbackIcon}
        size={52}
        tint={kind === 'error' ? colors.danger : colors.terracotta}
        background={kind === 'error' ? colors.dangerSoft : colors.surfaceMuted}
      />
      {title && (
        <Text style={[type.heading, styles.center, { color: colors.ink }]}>
          {title}
        </Text>
      )}
      {message && (
        <Text style={[type.body, styles.center, { color: colors.inkMuted }]}>
          {message}
        </Text>
      )}
      {actionLabel && onAction && (
        <Button label={actionLabel} variant="secondary" onPress={onAction} />
      )}
    </FadeIn>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  content: {
    padding: spacing.xl,
    paddingBottom: spacing.xxxl,
    gap: spacing.lg,
  },
  header: { gap: spacing.sm, marginBottom: spacing.xs },
  back: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    marginBottom: spacing.sm,
  },
  backDark: {
    backgroundColor: colors.forestRaised,
    borderColor: colors.forestLine,
  },
  button: {
    minHeight: touchTarget + 4,
    borderRadius: radius.pill,
    borderWidth: 1,
    paddingHorizontal: spacing.xl,
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonInner: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  fieldWrap: { gap: 6 },
  fieldLabel: { fontSize: 13, fontWeight: '600' },
  field: {
    minHeight: touchTarget + 4,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 1.5,
    borderRadius: radius.md,
    paddingHorizontal: spacing.lg,
  },
  input: { flex: 1, fontSize: 16, paddingVertical: spacing.md },
  fieldError: { color: colors.danger, fontSize: 13 },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    padding: spacing.lg,
    gap: spacing.sm,
    borderWidth: 1,
    borderColor: colors.line,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: spacing.sm,
  },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    minHeight: 38,
    paddingHorizontal: spacing.lg,
    borderRadius: radius.pill,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
  },
  chipSelected: { backgroundColor: colors.forest, borderColor: colors.forest },
  chipText: { color: colors.inkMuted, fontWeight: '600' },
  iconBadge: { alignItems: 'center', justifyContent: 'center' },
  notice: {
    flexDirection: 'row',
    gap: spacing.sm,
    padding: spacing.md,
    borderRadius: radius.md,
    alignItems: 'flex-start',
  },
  noticeText: { flex: 1 },
  state: {
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.xxl,
    paddingHorizontal: spacing.lg,
  },
  center: { textAlign: 'center' },
});
