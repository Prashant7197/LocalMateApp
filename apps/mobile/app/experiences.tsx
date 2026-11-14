import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  FadeIn,
  Screen,
  ScreenHeader,
  StateView,
  TextField,
} from '../components/ui';
import { publicFetch } from '../lib/auth';
import { colors, radius, spacing, type } from '../theme';

type Experience = {
  id: string;
  title: string;
  summary: string;
  type: string;
  duration_minutes: number;
  base_price: string;
  currency: string;
  rating: string;
  languages: string[];
};

const DATE = /^\d{4}-\d{2}-\d{2}$/;

export default function Experiences() {
  const [date, setDate] = useState('');
  const [language, setLanguage] = useState('');
  const [speciality, setSpeciality] = useState('');
  const [dateError, setDateError] = useState('');
  const [items, setItems] = useState<Experience[]>([]);
  const [phase, setPhase] = useState<'idle' | 'loading' | 'ready' | 'error'>(
    'idle',
  );
  const [message, setMessage] = useState('');

  async function search() {
    if (date && !DATE.test(date)) {
      setDateError('Use the format YYYY-MM-DD.');
      return;
    }
    setDateError('');
    setPhase('loading');
    const query = new URLSearchParams();
    if (date) query.set('date', date);
    if (language) query.set('language', language);
    if (speciality) query.set('speciality', speciality);
    query.set('available', 'true');
    try {
      const data = (await (
        await publicFetch(`/experiences?${query}`)
      ).json()) as { results: Experience[]; total: number };
      setItems(data.results);
      setMessage(
        `${data.total} ${data.total === 1 ? 'experience' : 'experiences'} found`,
      );
      setPhase('ready');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Search unavailable');
      setPhase('error');
    }
  }

  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="Experiences"
        title="Explore with a local"
        subtitle="Tours, consultations and personal services matched to your schedule."
      />
      <Card>
        <TextField
          label="Date"
          icon="calendar-outline"
          value={date}
          onChangeText={setDate}
          placeholder="YYYY-MM-DD"
          error={dateError}
          keyboardType="numbers-and-punctuation"
        />
        <TextField
          label="Language"
          icon="language-outline"
          value={language}
          onChangeText={setLanguage}
          placeholder="e.g. English"
        />
        <TextField
          label="Speciality"
          icon="sparkles-outline"
          value={speciality}
          onChangeText={setSpeciality}
          placeholder="e.g. food, heritage"
          returnKeyType="search"
          onSubmitEditing={() => void search()}
        />
        <Button
          label="Search available experiences"
          icon="search"
          loading={phase === 'loading'}
          onPress={() => void search()}
        />
      </Card>

      {phase === 'idle' ? (
        <StateView
          kind="empty"
          icon="sparkles-outline"
          title="Find an experience for your trip"
          message="Filter by date, language or speciality — or search with no filters to see everything available."
        />
      ) : phase === 'loading' ? (
        <StateView kind="loading" title="Searching experiences" />
      ) : phase === 'error' ? (
        <StateView
          kind="error"
          title="Search is unavailable"
          message={message}
          actionLabel="Try again"
          onAction={() => void search()}
        />
      ) : items.length === 0 ? (
        <StateView
          kind="empty"
          title="No experiences match"
          message="Try another date or fewer filters."
        />
      ) : (
        <>
          <Text style={[type.caption, { color: colors.inkMuted }]}>
            {message}
          </Text>
          {items.map((item, index) => (
            <FadeIn key={item.id} delay={Math.min(index, 6) * 50}>
              <Card>
                <Text style={[type.eyebrow, { color: colors.terracotta }]}>
                  {item.type.replaceAll('_', ' ')}
                </Text>
                <Text style={[type.heading, { color: colors.ink }]}>
                  {item.title}
                </Text>
                <Text
                  numberOfLines={3}
                  style={[type.body, { color: colors.inkMuted }]}
                >
                  {item.summary}
                </Text>
                <View style={styles.meta}>
                  <Meta
                    icon="time-outline"
                    text={`${item.duration_minutes} min`}
                  />
                  <Meta icon="star" text={item.rating} tint={colors.amber} />
                  {item.languages.length > 0 && (
                    <Meta
                      icon="language-outline"
                      text={item.languages.join(' · ')}
                    />
                  )}
                </View>
                <View style={styles.price}>
                  <Text style={[type.caption, { color: colors.inkMuted }]}>
                    From
                  </Text>
                  <Text style={[type.heading, { color: colors.ink }]}>
                    {item.currency} {item.base_price}
                  </Text>
                </View>
              </Card>
            </FadeIn>
          ))}
        </>
      )}
    </Screen>
  );
}

function Meta({
  icon,
  text,
  tint = colors.inkMuted,
}: {
  icon: 'time-outline' | 'star' | 'language-outline';
  text: string;
  tint?: string;
}) {
  return (
    <View style={styles.metaItem}>
      <Ionicons name={icon} size={14} color={tint} />
      <Text style={[type.caption, { color: colors.inkMuted }]}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  meta: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  metaItem: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  price: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.line,
    paddingTop: spacing.md,
    marginTop: spacing.xs,
    borderRadius: radius.sm,
  },
});
