import { StyleSheet, Text, View } from 'react-native';
import {
  Card,
  IconBadge,
  Notice,
  Screen,
  ScreenHeader,
  type IconName,
} from '../components/ui';
import { colors, spacing, type } from '../theme';

const STEPS: { icon: IconName; title: string; text: string }[] = [
  {
    icon: 'id-card-outline',
    title: 'Onboard and verify',
    text: 'Create your owner profile, submit verification, then add properties and inventory.',
  },
  {
    icon: 'calendar-outline',
    title: 'Manage every night',
    text: 'Set recurring availability, date overrides, seasonal pricing, occupancy, taxes and policies.',
  },
];

export default function OwnerStays() {
  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="Property owner"
        title="Accommodation workspace"
      />
      {STEPS.map((step) => (
        <Card key={step.title}>
          <View style={styles.row}>
            <IconBadge name={step.icon} tint={colors.terracotta} />
            <Text style={[type.heading, styles.flex, { color: colors.ink }]}>
              {step.title}
            </Text>
          </View>
          <Text style={[type.body, { color: colors.inkMuted }]}>
            {step.text}
          </Text>
        </Card>
      ))}
      <Notice message="Owner onboarding and property editing are available in the LocalMate web workspace." />
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  flex: { flex: 1 },
});
