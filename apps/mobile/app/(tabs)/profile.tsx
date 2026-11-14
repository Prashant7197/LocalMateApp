import Ionicons from '@expo/vector-icons/Ionicons';
import { router, type Href } from 'expo-router';
import { useState } from 'react';
import { Alert, RefreshControl, StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  FadeIn,
  IconBadge,
  Notice,
  PressableScale,
  Screen,
  SectionHeader,
  StateView,
  type IconName,
} from '../../components/ui';
import { displayName, useAccount } from '../../hooks/useAccount';
import { clearSession } from '../../lib/auth';
import { colors, radius, spacing, type } from '../../theme';

type Row = { label: string; hint: string; icon: IconName; href: Href };

const ROLE_LABELS: Record<string, string> = {
  traveller: 'Traveller',
  guide_applicant: 'Guide applicant',
  guide: 'Guide',
  support: 'Support',
  admin: 'Admin',
};

/** Workspace entries for the existing screens, shown only to the roles that can use them. */
function workspaceRows(roles: string[]): Row[] {
  const rows: Row[] = [];
  if (roles.includes('guide'))
    rows.push({
      label: 'Guide services',
      hint: 'Create remote consultation drafts',
      icon: 'briefcase-outline',
      href: '/guide-experiences',
    });
  else
    rows.push({
      label: 'Become a guide',
      hint: 'Apply and verify your profile',
      icon: 'ribbon-outline',
      href: '/guide-onboarding',
    });
  rows.push({
    label: 'Host a stay',
    hint: 'Property owner workspace',
    icon: 'home-outline',
    href: '/owner-stays',
  });
  if (roles.includes('support') || roles.includes('admin')) {
    rows.push({
      label: 'Guide verifications',
      hint: 'Review submitted applications',
      icon: 'shield-checkmark-outline',
      href: '/admin-verifications',
    });
    rows.push({
      label: 'Accommodation review',
      hint: 'Owner and property moderation',
      icon: 'business-outline',
      href: '/admin-accommodations',
    });
  }
  // The demo-data API is restricted to admins (support staff cannot seed or delete).
  if (roles.includes('admin'))
    rows.push({
      label: 'Demo data',
      hint: 'Seed or remove development sample data',
      icon: 'flask-outline',
      href: '/admin-demo',
    });
  return rows;
}

export default function Profile() {
  const { user, profile, loading, error, reload } = useAccount();
  const [refreshing, setRefreshing] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const name = displayName(user, profile);

  async function signOut() {
    setSigningOut(true);
    await clearSession();
    router.replace('/login');
  }

  function confirmSignOut() {
    Alert.alert(
      'Sign out?',
      'You will need to sign in again to see your trips and bookings.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Sign out',
          style: 'destructive',
          onPress: () => void signOut(),
        },
      ],
    );
  }

  return (
    <Screen
      edges={['top']}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={async () => {
            setRefreshing(true);
            await reload();
            setRefreshing(false);
          }}
          tintColor={colors.terracotta}
          colors={[colors.terracotta]}
        />
      }
    >
      {loading && !user ? (
        <StateView kind="loading" title="Loading your profile" />
      ) : error && !user ? (
        <StateView
          kind="error"
          title="We couldn't load your account"
          message={`${error}. If your session has expired, sign in again.`}
          actionLabel="Sign in again"
          onAction={() => void signOut()}
        />
      ) : user ? (
        <>
          <FadeIn style={styles.header}>
            <View style={styles.avatar}>
              <Text style={styles.avatarText}>
                {(name ?? '?').charAt(0).toUpperCase()}
              </Text>
            </View>
            <View style={styles.flex}>
              <Text
                numberOfLines={1}
                style={[type.title, { color: colors.onDark }]}
              >
                {name}
              </Text>
              <Text
                numberOfLines={1}
                style={[type.caption, { color: colors.onDarkMuted }]}
              >
                {user.email}
              </Text>
              <View style={styles.roles}>
                {user.roles.map((role) => (
                  <View key={role} style={styles.role}>
                    <Text style={styles.roleText}>
                      {ROLE_LABELS[role] ?? role}
                    </Text>
                  </View>
                ))}
              </View>
            </View>
          </FadeIn>

          <FadeIn delay={80} style={styles.section}>
            <SectionHeader title="Account" />
            <Card>
              <InfoRow
                icon={
                  user.email_verified
                    ? 'checkmark-circle'
                    : 'alert-circle-outline'
                }
                tint={user.email_verified ? colors.success : colors.warning}
                label="Email"
                value={user.email_verified ? 'Verified' : 'Not verified yet'}
              />
              <InfoRow
                icon="pulse-outline"
                label="Account status"
                value={user.status.replaceAll('_', ' ')}
              />
            </Card>
          </FadeIn>

          <FadeIn delay={140} style={styles.section}>
            <SectionHeader title="Travel profile" />
            {profile ? (
              <Card>
                {profile.home_city ? (
                  <InfoRow
                    icon="home-outline"
                    label="Home city"
                    value={profile.home_city}
                  />
                ) : null}
                {profile.travel_style ? (
                  <InfoRow
                    icon="walk-outline"
                    label="Travel style"
                    value={profile.travel_style}
                  />
                ) : null}
                {profile.languages.length > 0 ? (
                  <InfoRow
                    icon="language-outline"
                    label="Languages"
                    value={profile.languages.join(', ')}
                  />
                ) : null}
                {profile.interests.length > 0 ? (
                  <InfoRow
                    icon="heart-outline"
                    label="Interests"
                    value={profile.interests.join(', ')}
                  />
                ) : null}
                {!profile.home_city &&
                !profile.travel_style &&
                !profile.languages.length &&
                !profile.interests.length ? (
                  <Text style={[type.caption, { color: colors.inkMuted }]}>
                    No travel preferences added yet.
                  </Text>
                ) : null}
              </Card>
            ) : (
              <Notice message="You haven't set up travel preferences yet. You can add them from your account on the LocalMate website." />
            )}
          </FadeIn>

          <FadeIn delay={200} style={styles.section}>
            <SectionHeader title="Workspace" />
            <Card style={styles.list}>
              {workspaceRows(user.roles).map((row, index) => (
                <LinkRow key={row.label} row={row} divider={index > 0} />
              ))}
            </Card>
          </FadeIn>

          <FadeIn delay={260} style={styles.section}>
            <SectionHeader title="Support" />
            <Card style={styles.list}>
              <LinkRow
                row={{
                  label: 'Safety & support',
                  hint: 'Emergency numbers and urgent help',
                  icon: 'medkit-outline',
                  href: '/safety',
                }}
              />
            </Card>
          </FadeIn>

          <Button
            label="Sign out"
            variant="secondary"
            icon="log-out-outline"
            loading={signingOut}
            onPress={confirmSignOut}
          />
        </>
      ) : null}
    </Screen>
  );
}

function InfoRow({
  icon,
  label,
  value,
  tint = colors.inkMuted,
}: {
  icon: IconName;
  label: string;
  value: string;
  tint?: string;
}) {
  return (
    <View style={styles.info}>
      <Ionicons name={icon} size={18} color={tint} />
      <Text style={[type.body, styles.flex, { color: colors.inkMuted }]}>
        {label}
      </Text>
      <Text numberOfLines={2} style={[type.bodyStrong, styles.value]}>
        {value}
      </Text>
    </View>
  );
}

function LinkRow({ row, divider = false }: { row: Row; divider?: boolean }) {
  return (
    <PressableScale
      pressedScale={0.985}
      accessibilityRole="button"
      accessibilityLabel={`${row.label}. ${row.hint}`}
      onPress={() => router.push(row.href)}
      style={[styles.link, divider && styles.divider]}
    >
      <IconBadge name={row.icon} tint={colors.terracotta} size={38} />
      <View style={styles.flex}>
        <Text style={[type.bodyStrong, { color: colors.ink }]}>
          {row.label}
        </Text>
        <Text style={[type.caption, { color: colors.inkMuted }]}>
          {row.hint}
        </Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={colors.inkSubtle} />
    </PressableScale>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.lg,
    backgroundColor: colors.forest,
    borderRadius: radius.xl,
    padding: spacing.xl,
  },
  avatar: {
    width: 64,
    height: 64,
    borderRadius: 32,
    backgroundColor: colors.amber,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: { fontSize: 26, fontWeight: '800', color: colors.onAmber },
  roles: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: spacing.sm,
  },
  role: {
    backgroundColor: colors.forestRaised,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
  },
  roleText: { fontSize: 11, fontWeight: '700', color: colors.amber },
  section: { gap: spacing.md },
  info: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: 6,
  },
  value: {
    color: colors.ink,
    maxWidth: '55%',
    textAlign: 'right',
    textTransform: 'capitalize',
  },
  list: { paddingVertical: spacing.xs, gap: 0 },
  link: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.md,
    minHeight: 56,
  },
  divider: { borderTopWidth: 1, borderTopColor: colors.line },
});
