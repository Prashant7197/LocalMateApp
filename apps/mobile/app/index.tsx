import { router } from 'expo-router';
import { useEffect } from 'react';
import {
  ActivityIndicator,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from 'react-native';
import { BrandMark } from '../components/BrandMark';
import { RouteBackdrop } from '../components/animations/RouteBackdrop';
import { useStatusBar } from '../components/ui';
import { hasSession } from '../lib/auth';
import { colors, spacing, type } from '../theme';

/** Launch gate: checks the stored session and routes straight on (no journey animation here). */
export default function Home() {
  const { width, height } = useWindowDimensions();
  useStatusBar('dark');
  useEffect(() => {
    void hasSession().then((active) =>
      router.replace(active ? '/dashboard' : '/login'),
    );
  }, []);
  return (
    <View style={styles.root}>
      <RouteBackdrop width={width} height={height * 0.45} />
      <View style={styles.body}>
        <BrandMark size="lg" />
        <Text style={[type.display, styles.title]}>
          Your next place,{'\n'}through local eyes.
        </Text>
        <ActivityIndicator
          color={colors.amber}
          style={styles.spinner}
          accessibilityLabel="Loading"
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.forest },
  body: {
    flex: 1,
    justifyContent: 'flex-end',
    padding: spacing.xxl,
    paddingBottom: spacing.xxxl * 2,
    gap: spacing.xl,
  },
  title: { color: colors.onDark, fontSize: 38, lineHeight: 46 },
  spinner: { alignSelf: 'flex-start' },
});
