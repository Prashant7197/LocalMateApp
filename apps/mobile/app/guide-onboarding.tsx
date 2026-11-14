import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import {
  Button,
  Card,
  Notice,
  Screen,
  ScreenHeader,
  SectionHeader,
  TextField,
} from '../components/ui';
import { apiFetch } from '../lib/auth';
import { colors, spacing, type } from '../theme';

type Step = 'save' | 'photo' | 'doc' | 'submit';

export default function Page() {
  const [bio, setBio] = useState('');
  const [languages, setLanguages] = useState('');
  const [specialities, setSpecialities] = useState('');
  const [cityId, setCityId] = useState('');
  const [msg, setMsg] = useState<{
    kind: 'info' | 'success' | 'danger';
    text: string;
  }>({ kind: 'info', text: 'Complete every step, then submit for review.' });
  const [busy, setBusy] = useState<Step | null>(null);
  const [done, setDone] = useState<Partial<Record<Step, boolean>>>({});

  async function run(stepName: Step, action: () => Promise<string | null>) {
    setBusy(stepName);
    try {
      const text = await action();
      if (text) {
        setMsg({ kind: 'success', text });
        setDone((value) => ({ ...value, [stepName]: true }));
      }
    } catch (e) {
      setMsg({
        kind: 'danger',
        text: e instanceof Error ? e.message : 'Something went wrong',
      });
    } finally {
      setBusy(null);
    }
  }

  const save = () =>
    run('save', async () => {
      await apiFetch('/guides/onboarding/me', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          bio,
          languages: languages.split(','),
          specialities: specialities.split(','),
          experience_years: 1,
          city_ids: [cityId],
          hourly_price: 1000,
          currency: 'INR',
          service_areas: [
            {
              label: 'Primary area',
              coordinates: [
                [
                  [72.8, 18.9],
                  [72.9, 18.9],
                  [72.9, 19],
                  [72.8, 18.9],
                ],
              ],
            },
          ],
        }),
      });
      return 'Profile saved.';
    });

  const photo = () =>
    run('photo', async () => {
      const r = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ['images'],
      });
      if (r.canceled) return null;
      const f = new FormData();
      f.append('photo', {
        uri: r.assets[0].uri,
        name: r.assets[0].fileName ?? 'photo.jpg',
        type: r.assets[0].mimeType ?? 'image/jpeg',
      } as unknown as Blob);
      await apiFetch('/guides/onboarding/photo', { method: 'POST', body: f });
      return 'Photo uploaded.';
    });

  const doc = () =>
    run('doc', async () => {
      const r = await DocumentPicker.getDocumentAsync({
        type: ['application/pdf', 'image/jpeg', 'image/png'],
      });
      if (r.canceled) return null;
      const f = new FormData();
      f.append('document_type', 'government_id');
      f.append('document', {
        uri: r.assets[0].uri,
        name: r.assets[0].name,
        type: r.assets[0].mimeType ?? 'application/pdf',
      } as unknown as Blob);
      await apiFetch('/guides/onboarding/documents', {
        method: 'POST',
        body: f,
      });
      return 'ID uploaded privately.';
    });

  const submit = () =>
    run('submit', async () => {
      await apiFetch('/guides/onboarding/submit', { method: 'POST' });
      return 'Submitted for review.';
    });

  return (
    <Screen>
      <ScreenHeader back eyebrow="Guide onboarding" title="Share your city." />
      <Notice kind={msg.kind} message={msg.text} />

      <SectionHeader title="1 · Your profile" />
      <Card>
        <TextField
          label="Bio"
          multiline
          placeholder="At least 80 characters about you and your city"
          value={bio}
          onChangeText={setBio}
          style={styles.area}
        />
        <Text
          style={[
            type.caption,
            { color: bio.length >= 80 ? colors.success : colors.inkMuted },
          ]}
        >
          {bio.length} / 80 characters minimum
        </Text>
        <TextField
          label="Languages"
          icon="language-outline"
          placeholder="Comma separated, e.g. English, Hindi"
          value={languages}
          onChangeText={setLanguages}
        />
        <TextField
          label="Specialities"
          icon="sparkles-outline"
          placeholder="Comma separated, e.g. food, heritage"
          value={specialities}
          onChangeText={setSpecialities}
        />
        <TextField
          label="City ID"
          icon="business-outline"
          placeholder="City ID"
          value={cityId}
          onChangeText={setCityId}
          autoCapitalize="none"
        />
        <Button
          label={done.save ? 'Profile saved' : 'Save profile'}
          icon={done.save ? 'checkmark' : 'save-outline'}
          loading={busy === 'save'}
          onPress={() => void save()}
        />
      </Card>

      <SectionHeader title="2 · Verification" />
      <View style={styles.stack}>
        <Button
          label={done.photo ? 'Photo uploaded' : 'Choose profile photo'}
          variant="secondary"
          icon={done.photo ? 'checkmark' : 'image-outline'}
          loading={busy === 'photo'}
          onPress={() => void photo()}
        />
        <Button
          label={done.doc ? 'ID uploaded' : 'Upload verification ID'}
          variant="secondary"
          icon={done.doc ? 'checkmark' : 'document-attach-outline'}
          loading={busy === 'doc'}
          onPress={() => void doc()}
        />
        <Text style={[type.caption, { color: colors.inkMuted }]}>
          Documents are stored privately and only shown to verification
          reviewers.
        </Text>
      </View>

      <SectionHeader title="3 · Submit" />
      <Button
        label="Submit for review"
        icon="paper-plane-outline"
        loading={busy === 'submit'}
        onPress={() => void submit()}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  area: { minHeight: 110, textAlignVertical: 'top' },
  stack: { gap: spacing.md },
});
