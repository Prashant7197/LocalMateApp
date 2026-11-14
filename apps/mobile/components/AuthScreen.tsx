import { Link, router } from 'expo-router';
import { useRef, useState } from 'react';
import { StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { login, register } from '../lib/auth';
import { colors, radius, spacing, type } from '../theme';
import { BrandMark } from './BrandMark';
import { RouteBackdrop } from './animations/RouteBackdrop';
import {
  Button,
  FadeIn,
  Notice,
  Screen,
  TextField,
  type TextFieldHandle,
} from './ui';

type Mode = 'login' | 'register';
type Errors = Partial<Record<'name' | 'email' | 'password', string>>;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Mirrors the API's registration rules so users get feedback before a round trip. */
function validate(
  mode: Mode,
  name: string,
  email: string,
  password: string,
): Errors {
  const errors: Errors = {};
  if (mode === 'register' && !name.trim())
    errors.name = 'Tell us what to call you.';
  if (!EMAIL.test(email.trim())) errors.email = 'Enter a valid email address.';
  if (!password) errors.password = 'Enter your password.';
  else if (mode === 'register' && password.length < 12)
    errors.password = 'Use at least 12 characters.';
  else if (password.length > 128)
    errors.password = 'Use 128 characters or fewer.';
  return errors;
}

export function AuthScreen({ mode }: { mode: Mode }) {
  const { width, height } = useWindowDimensions();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [errors, setErrors] = useState<Errors>({});
  const [error, setError] = useState('');
  const [registered, setRegistered] = useState('');
  const [busy, setBusy] = useState(false);
  const emailRef = useRef<TextFieldHandle>(null);
  const passwordRef = useRef<TextFieldHandle>(null);
  const isLogin = mode === 'login';

  async function submit() {
    if (busy) return;
    const found = validate(mode, name, email, password);
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    setError('');
    try {
      if (isLogin) {
        await login(email.trim(), password);
        // The journey screen plays the post-login transition, then opens Home.
        router.replace('/journey');
      } else {
        setRegistered(await register(email.trim(), password, name.trim()));
      }
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : 'Something went wrong',
      );
    } finally {
      setBusy(false);
    }
  }

  const heroHeight = Math.min(height * 0.3, 260);

  return (
    <Screen tone="dark" contentStyle={styles.content}>
      <View style={[styles.hero, { height: heroHeight }]}>
        <RouteBackdrop width={width} height={heroHeight} />
        <FadeIn>
          <BrandMark size="lg" />
        </FadeIn>
      </View>

      <FadeIn delay={120} style={styles.intro}>
        <Text style={[type.display, styles.title]}>
          {isLogin ? 'Welcome back.' : 'Travel starts here.'}
        </Text>
        <Text style={[type.body, styles.subtitle]}>
          {isLogin
            ? 'Sign in to pick up your trips, guides and saved places.'
            : 'Create an account to explore with verified local guides.'}
        </Text>
      </FadeIn>

      {registered ? (
        <FadeIn style={styles.form}>
          <Notice
            kind="success"
            message={registered}
            icon="mail-unread-outline"
          />
          <Text style={[type.body, styles.subtitle]}>
            Open the link in that email, then sign in with your new account.
          </Text>
          <Button
            tone="dark"
            label="Go to sign in"
            icon="arrow-forward"
            onPress={() => router.replace('/login')}
          />
        </FadeIn>
      ) : (
        <FadeIn delay={220} style={styles.form}>
          {!isLogin && (
            <TextField
              tone="dark"
              label="Display name"
              icon="person-outline"
              placeholder="How guides will greet you"
              value={name}
              onChangeText={setName}
              error={errors.name}
              autoComplete="name"
              textContentType="name"
              returnKeyType="next"
              submitBehavior="submit"
              onSubmitEditing={() => emailRef.current?.focus()}
            />
          )}
          <TextField
            ref={emailRef}
            tone="dark"
            label="Email"
            icon="mail-outline"
            placeholder="you@example.com"
            value={email}
            onChangeText={setEmail}
            error={errors.email}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="email-address"
            autoComplete="email"
            textContentType="emailAddress"
            returnKeyType="next"
            submitBehavior="submit"
            onSubmitEditing={() => passwordRef.current?.focus()}
          />
          <TextField
            ref={passwordRef}
            tone="dark"
            label="Password"
            icon="lock-closed-outline"
            placeholder={isLogin ? 'Your password' : 'At least 12 characters'}
            password
            value={password}
            onChangeText={setPassword}
            error={errors.password}
            autoCapitalize="none"
            autoComplete={isLogin ? 'current-password' : 'new-password'}
            textContentType={isLogin ? 'password' : 'newPassword'}
            returnKeyType="go"
            onSubmitEditing={() => void submit()}
          />
          {error ? <Notice kind="danger" message={error} /> : null}
          <Button
            tone="dark"
            label={isLogin ? 'Sign in' : 'Create account'}
            icon={isLogin ? 'log-in-outline' : 'person-add-outline'}
            loading={busy}
            onPress={() => void submit()}
            style={styles.submit}
          />
        </FadeIn>
      )}

      <FadeIn delay={320} style={styles.switch}>
        <Text style={[type.body, { color: colors.onDarkMuted }]}>
          {isLogin ? 'New to LocalMate?' : 'Already have an account?'}
        </Text>
        <Link
          replace
          href={isLogin ? '/register' : '/login'}
          style={styles.link}
        >
          {isLogin ? 'Create an account' : 'Sign in'}
        </Link>
      </FadeIn>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { paddingTop: 0, gap: spacing.xl, flexGrow: 1 },
  hero: {
    justifyContent: 'flex-end',
    paddingBottom: spacing.lg,
    marginHorizontal: -spacing.xl,
    paddingHorizontal: spacing.xl,
  },
  intro: { gap: spacing.sm },
  title: { color: colors.onDark },
  subtitle: { color: colors.onDarkMuted },
  form: {
    gap: spacing.lg,
    padding: spacing.xl,
    borderRadius: radius.xl,
    backgroundColor: 'rgba(26,46,37,0.7)',
    borderWidth: 1,
    borderColor: colors.forestLine,
  },
  submit: { marginTop: spacing.xs },
  switch: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 6,
    flexWrap: 'wrap',
    marginTop: 'auto',
  },
  link: {
    ...type.bodyStrong,
    color: colors.amber,
    paddingVertical: spacing.sm,
  },
});
