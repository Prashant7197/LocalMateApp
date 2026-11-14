import Ionicons from '@expo/vector-icons/Ionicons';
import { StyleSheet, Text, View } from 'react-native';
import { colors, type } from '../theme';

/** Text-and-icon wordmark. The project has no logo asset, so none is invented. */
export function BrandMark({ size = 'md' }: { size?: 'md' | 'lg' }) {
  const badge = size === 'lg' ? 52 : 40;
  return (
    <View
      style={styles.row}
      accessibilityRole="header"
      accessibilityLabel="LocalMate AI"
    >
      <View
        style={[
          styles.badge,
          { width: badge, height: badge, borderRadius: badge / 2 },
        ]}
      >
        <Ionicons name="navigate" size={badge * 0.46} color={colors.onAmber} />
      </View>
      <View>
        <Text style={[styles.name, size === 'lg' && styles.nameLg]}>
          LocalMate
        </Text>
        <Text style={[type.eyebrow, styles.tag]}>AI · Local guides</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  badge: {
    backgroundColor: colors.amber,
    alignItems: 'center',
    justifyContent: 'center',
  },
  name: { ...type.heading, fontSize: 20, color: colors.onDark },
  nameLg: { fontSize: 24, lineHeight: 30 },
  tag: { color: colors.amber, fontSize: 10, letterSpacing: 1.8 },
});
