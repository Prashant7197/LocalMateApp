import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { Linking, StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  Notice,
  PressableScale,
  Screen,
  ScreenHeader,
  TextField,
} from '../components/ui';
import { apiFetch } from '../lib/auth';
import { colors, radius, spacing, type } from '../theme';

type Sos = {
  disclaimer: string;
  local_emergency_numbers: Record<string, string>;
  case: { id: string };
};

export default function Safety() {
  const [bookingId, setBookingId] = useState('');
  const [country, setCountry] = useState('IN');
  const [message, setMessage] = useState(
    'LocalMate AI cannot dispatch emergency services.',
  );
  const [numbers, setNumbers] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<'info' | 'sos' | null>(null);

  async function info() {
    setBusy('info');
    setError('');
    try {
      const response = await apiFetch(`/safety/emergency-info/${country}`);
      const value = (await response.json()) as {
        numbers: Record<string, string>;
        disclaimer: string;
      };
      setNumbers(value.numbers);
      setMessage(value.disclaimer);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Unable to load emergency numbers',
      );
    } finally {
      setBusy(null);
    }
  }

  async function sos() {
    if (!bookingId.trim()) {
      setError('Enter the active booking ID so support can see your trip.');
      return;
    }
    setBusy('sos');
    setError('');
    try {
      const response = await apiFetch('/safety/sos', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          booking_id: bookingId.trim(),
          message: 'I need urgent safety assistance during this trip',
          country_code: country,
        }),
      });
      const value = (await response.json()) as Sos;
      setNumbers(value.local_emergency_numbers);
      setMessage(`${value.disclaimer} Case ${value.case.id} was opened.`);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Unable to open an urgent case',
      );
    } finally {
      setBusy(null);
    }
  }

  return (
    <Screen>
      <ScreenHeader back eyebrow="Safety" title="Get help" />
      <Notice kind="warning" message={message} icon="shield-half-outline" />

      <Card>
        <TextField
          label="Active booking ID"
          icon="receipt-outline"
          value={bookingId}
          onChangeText={setBookingId}
          placeholder="Booking ID"
          autoCapitalize="none"
        />
        <TextField
          label="Country code"
          icon="flag-outline"
          value={country}
          onChangeText={(value) => setCountry(value.toUpperCase())}
          maxLength={2}
          autoCapitalize="characters"
          placeholder="IN"
        />
        <Button
          label="Show local emergency numbers"
          variant="secondary"
          icon="call-outline"
          loading={busy === 'info'}
          onPress={() => void info()}
        />
      </Card>

      {error ? <Notice kind="danger" message={error} /> : null}

      {Object.entries(numbers).length > 0 && (
        <View style={styles.numbers}>
          {Object.entries(numbers).map(([label, number]) => {
            const dialable = /^\d+$/.test(number);
            return (
              <PressableScale
                key={label}
                disabled={!dialable}
                accessibilityRole="button"
                accessibilityLabel={`Call ${label.replaceAll('_', ' ')}, ${number}`}
                onPress={() => void Linking.openURL(`tel:${number}`)}
                style={styles.number}
              >
                <Ionicons name="call" size={18} color={colors.success} />
                <Text
                  style={[
                    type.bodyStrong,
                    styles.flex,
                    { color: colors.ink, textTransform: 'capitalize' },
                  ]}
                >
                  {label.replaceAll('_', ' ')}
                </Text>
                <Text style={[type.heading, { color: colors.success }]}>
                  {number}
                </Text>
              </PressableScale>
            );
          })}
        </View>
      )}

      <Button
        label="SOS — open urgent LocalMate case"
        variant="danger"
        icon="alert-circle"
        loading={busy === 'sos'}
        onPress={() => void sos()}
      />
      <Text style={[type.caption, { color: colors.inkMuted }]}>
        Calling an emergency number requires your confirmation in the phone
        dialler.
      </Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  numbers: { gap: spacing.sm },
  number: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.lg,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.line,
    minHeight: 56,
  },
});
