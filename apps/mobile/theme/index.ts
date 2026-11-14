import { Platform, type TextStyle } from 'react-native';

/**
 * LocalMate design tokens. The palette keeps the original forest-green and
 * amber brand colours and adds the neutrals and status colours the screens
 * previously hard-coded one by one.
 */
export const colors = {
  // Brand
  forest: '#12221b',
  forestRaised: '#1a2e25',
  forestLine: '#2c4538',
  amber: '#e3ac59',
  amberSoft: '#f3d9ad',
  terracotta: '#9f4d2e',

  // Light surfaces
  canvas: '#f7f3ec',
  surface: '#ffffff',
  surfaceMuted: '#efe8dd',
  line: '#e2d9cc',

  // Text
  ink: '#16261f',
  inkMuted: '#5b665f',
  inkSubtle: '#8a948d',
  onDark: '#f6f1e5',
  onDarkMuted: '#b9c7bd',
  onAmber: '#12221b',

  // Status
  success: '#2f7d5b',
  successSoft: '#e1f1e8',
  warning: '#a8661a',
  warningSoft: '#fff1dc',
  danger: '#b3342b',
  dangerSoft: '#fbe5e2',
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 28,
  xxxl: 40,
} as const;

export const radius = {
  sm: 10,
  md: 14,
  lg: 20,
  xl: 28,
  pill: 999,
} as const;

const display = Platform.select({
  ios: 'Georgia',
  android: 'serif',
  default: undefined,
});

/** Text roles. Display titles use the platform serif for a travel-editorial feel. */
export const type = {
  display: {
    fontFamily: display,
    fontSize: 34,
    lineHeight: 40,
    fontWeight: '700',
  },
  title: {
    fontFamily: display,
    fontSize: 26,
    lineHeight: 32,
    fontWeight: '700',
  },
  heading: { fontSize: 18, lineHeight: 24, fontWeight: '700' },
  body: { fontSize: 15, lineHeight: 22, fontWeight: '400' },
  bodyStrong: { fontSize: 15, lineHeight: 22, fontWeight: '600' },
  caption: { fontSize: 13, lineHeight: 18, fontWeight: '400' },
  eyebrow: {
    fontSize: 11,
    lineHeight: 14,
    fontWeight: '700',
    letterSpacing: 2.2,
    textTransform: 'uppercase',
  },
  button: { fontSize: 15, lineHeight: 20, fontWeight: '700' },
} as const satisfies Record<string, TextStyle>;

export const shadow = Platform.select({
  ios: {
    shadowColor: '#12221b',
    shadowOpacity: 0.08,
    shadowRadius: 14,
    shadowOffset: { width: 0, height: 6 },
  },
  default: { elevation: 2 },
});

/** Minimum comfortable touch target (Android guidance is 48dp). */
export const touchTarget = 48;
