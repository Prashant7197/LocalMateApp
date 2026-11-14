import { router } from 'expo-router';
import { Tabs } from 'expo-router/tabs';
import { useEffect } from 'react';
import { TabBar } from '../../components/navigation/TabBar';
import { hasSession } from '../../lib/auth';
import { FEATURES } from '../../lib/features';
import { colors } from '../../theme';

/**
 * Primary destinations. Route groups do not change URLs, so /dashboard,
 * /discover and /trips keep working for existing links.
 */
export default function TabsLayout() {
  useEffect(() => {
    // Protected area: without a stored session, return to sign-in.
    void hasSession().then((active) => {
      if (!active) router.replace('/login');
    });
  }, []);
  return (
    <Tabs
      tabBar={(props) => <TabBar {...props} />}
      screenOptions={{
        headerShown: false,
        sceneStyle: { backgroundColor: colors.canvas },
        animation: 'fade',
      }}
    >
      <Tabs.Screen name="dashboard" options={{ title: 'Home' }} />
      <Tabs.Screen name="discover" options={{ title: 'Explore' }} />
      <Tabs.Screen
        name="assistant"
        options={{
          title: 'Assistant',
          href: FEATURES.assistant ? undefined : null,
        }}
      />
      <Tabs.Screen name="trips" options={{ title: 'Trips' }} />
      <Tabs.Screen name="profile" options={{ title: 'Profile' }} />
    </Tabs>
  );
}
