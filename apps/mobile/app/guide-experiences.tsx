import { useState } from 'react';
import { StyleSheet } from 'react-native';
import {
  Button,
  Card,
  Notice,
  Screen,
  ScreenHeader,
  TextField,
} from '../components/ui';
import { apiFetch } from '../lib/auth';

export default function GuideExperiences() {
  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [price, setPrice] = useState('');
  const [message, setMessage] = useState<{
    kind: 'success' | 'danger';
    text: string;
  } | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      const response = await apiFetch('/guide/experiences', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          type: 'remote_consultation',
          destination_id: null,
          title,
          summary,
          description: `${summary} A personalised remote consultation designed around the traveller's questions.`,
          duration_minutes: 60,
          capacity: 1,
          languages: ['English'],
          specialities: [],
          inclusions: ['Video call'],
          exclusions: [],
          meeting_point: null,
          base_price: price,
          currency: 'INR',
          cancellation_policy:
            'Free cancellation until twenty-four hours before the scheduled start.',
          media: [],
        }),
      });
      await response.json();
      setMessage({
        kind: 'success',
        text: 'Draft saved. Add weekly availability on the web studio before publishing.',
      });
    } catch (error) {
      setMessage({
        kind: 'danger',
        text: error instanceof Error ? error.message : 'Unable to save',
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Screen>
      <ScreenHeader
        back
        eyebrow="Guide workspace"
        title="Create a service"
        subtitle="Remote consultations are 60 minutes, one traveller, by video call."
      />
      <Card>
        <TextField
          label="Consultation title"
          icon="create-outline"
          value={title}
          onChangeText={setTitle}
          placeholder="e.g. Plan your first week in Jaipur"
        />
        <TextField
          label="Summary"
          multiline
          value={summary}
          onChangeText={setSummary}
          placeholder="What travellers will get from the call"
          style={styles.area}
        />
        <TextField
          label="Base price (INR)"
          icon="cash-outline"
          keyboardType="decimal-pad"
          value={price}
          onChangeText={setPrice}
          placeholder="0.00"
        />
        <Button
          label="Save draft"
          icon="save-outline"
          loading={saving}
          onPress={() => void save()}
        />
      </Card>
      {message ? <Notice kind={message.kind} message={message.text} /> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  area: { minHeight: 110, textAlignVertical: 'top' },
});
