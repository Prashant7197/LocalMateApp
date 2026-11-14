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

const AREAS: { icon: IconName; title: string; text: string }[] = [
  {
    icon: 'person-outline',
    title: 'Owner verification',
    text: 'Review legal identity and business information.',
  },
  {
    icon: 'business-outline',
    title: 'Property moderation',
    text: 'Review profiles, locations, policies, inventory and media before publication.',
  },
];

export default function AdminAccommodations() {
  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="Administration"
        title="Accommodation verification"
      />
      {AREAS.map((area) => (
        <Card key={area.title}>
          <View style={styles.row}>
            <IconBadge name={area.icon} tint={colors.terracotta} />
            <Text style={[type.heading, styles.flex, { color: colors.ink }]}>
              {area.title}
            </Text>
          </View>
          <Text style={[type.body, { color: colors.inkMuted }]}>
            {area.text}
          </Text>
        </Card>
      ))}
      <Notice message="Review queues for owners and properties are available in the LocalMate web admin." />
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  flex: { flex: 1 },
});
