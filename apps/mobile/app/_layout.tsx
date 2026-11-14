import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { colors } from '../theme';

export default function Layout() {
  return (
    <>
      <StatusBar style="light" />
      <Stack
        screenOptions={{
          headerShown: false,
          animation: 'slide_from_right',
          contentStyle: { backgroundColor: colors.canvas },
        }}
      >
        {/* Entry, auth and the post-login journey replace each other, so fade rather than slide. */}
        <Stack.Screen
          name="index"
          options={{
            animation: 'none',
            contentStyle: { backgroundColor: colors.forest },
          }}
        />
        <Stack.Screen
          name="login"
          options={{
            animation: 'fade',
            contentStyle: { backgroundColor: colors.forest },
          }}
        />
        <Stack.Screen
          name="register"
          options={{
            animation: 'fade',
            contentStyle: { backgroundColor: colors.forest },
          }}
        />
        <Stack.Screen
          name="journey"
          options={{
            animation: 'fade',
            gestureEnabled: false,
            contentStyle: { backgroundColor: colors.forest },
          }}
        />
        <Stack.Screen name="(tabs)" options={{ animation: 'fade' }} />
      </Stack>
    </>
  );
}
