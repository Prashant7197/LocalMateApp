import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  FadeIn,
  Notice,
  Screen,
  ScreenHeader,
  StateView,
  TextField,
} from '../components/ui';
import { publicFetch } from '../lib/auth';
import { colors, spacing, type } from '../theme';

type Property = {
  id: string;
  name: string;
  category: string;
  locality: string;
  rating: number;
  from_price?: string;
  currency?: string;
};

export default function Stays() {
  const [query, setQuery] = useState('');
  const [items, setItems] = useState<Property[]>([]);
  const [phase, setPhase] = useState<'idle' | 'loading' | 'ready' | 'error'>(
    'idle',
  );
  const [status, setStatus] = useState('');

  async function search() {
    setPhase('loading');
    try {
      const data = (await (
        await publicFetch(`/properties/search?q=${encodeURIComponent(query)}`)
      ).json()) as { results: Property[] };
      setItems(data.results);
      setStatus(
        `${data.results.length} ${data.results.length === 1 ? 'property' : 'properties'} found`,
      );
      setPhase('ready');
    } catch (reason) {
      setStatus(
        reason instanceof Error
          ? reason.message
          : 'Search is temporarily unavailable.',
      );
      setPhase('error');
    }
  }

  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="LocalMate stays"
        title="Stay somewhere worth remembering."
      />
      <TextField
        icon="search"
        value={query}
        onChangeText={setQuery}
        placeholder="Destination or property"
        returnKeyType="search"
        onSubmitEditing={() => void search()}
        accessibilityLabel="Search stays"
      />
      <Button
        label="Search stays"
        icon="bed-outline"
        loading={phase === 'loading'}
        onPress={() => void search()}
      />
      <Notice message="Search lists stays with priced, bookable inventory. Sample stays for each destination appear in its destination guide on Home; room booking in the app isn't available yet." />

      {phase === 'idle' ? (
        <StateView
          kind="empty"
          icon="bed-outline"
          title="Find verified stays"
          message="Search by city, neighbourhood or property name."
        />
      ) : phase === 'loading' ? (
        <StateView kind="loading" title="Searching stays" />
      ) : phase === 'error' ? (
        <StateView
          kind="error"
          title="Search is unavailable"
          message={status}
          actionLabel="Try again"
          onAction={() => void search()}
        />
      ) : items.length === 0 ? (
        <StateView
          kind="empty"
          title="No stays found"
          message="Try a nearby area or a broader search."
        />
      ) : (
        <>
          <Text style={[type.caption, { color: colors.inkMuted }]}>
            {status}
          </Text>
          {items.map((item, index) => (
            <FadeIn key={item.id} delay={Math.min(index, 6) * 50}>
              <Card>
                <Text style={[type.eyebrow, { color: colors.terracotta }]}>
                  {item.category} · {item.locality}
                </Text>
                <Text style={[type.heading, { color: colors.ink }]}>
                  {item.name}
                </Text>
                <View style={styles.row}>
                  <View style={styles.rating}>
                    <Ionicons name="star" size={14} color={colors.amber} />
                    <Text style={[type.bodyStrong, { color: colors.ink }]}>
                      {item.rating}
                    </Text>
                  </View>
                  {item.from_price ? (
                    <Text style={[type.bodyStrong, { color: colors.ink }]}>
                      {item.currency} {item.from_price}
                      <Text style={[type.caption, { color: colors.inkMuted }]}>
                        {' '}
                        / night
                      </Text>
                    </Text>
                  ) : null}
                </View>
              </Card>
            </FadeIn>
          ))}
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: spacing.xs,
  },
  rating: { flexDirection: 'row', alignItems: 'center', gap: 4 },
});
