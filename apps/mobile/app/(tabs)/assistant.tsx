import Ionicons from '@expo/vector-icons/Ionicons';
import { Redirect, router, useLocalSearchParams } from 'expo-router';
import { FEATURES } from '../../lib/features';
import { useEffect, useEffectEvent, useRef, useState } from 'react';
import {
  Animated,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type ScrollViewInstance,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import {
  AttractionSheet,
  type AttractionDetails,
} from '../../components/cards/AttractionSheet';
import {
  AttractionTile,
  ExperienceRow,
  GuideCard,
  StayCard,
} from '../../components/cards/TravelCards';
import {
  Chip,
  DemoBadge,
  FadeIn,
  PressableScale,
  RemoteImage,
  useStatusBar,
} from '../../components/ui';
import { useReducedMotion } from '../../hooks/useReducedMotion';
import {
  askAssistant,
  formatMinor,
  type AssistantReply,
  type Recommendation,
} from '../../lib/assistant';
import { listDestinations } from '../../lib/destinations';
import { destinationHref } from '../../lib/routes';
import { colors, radius, spacing, type } from '../../theme';

type Message =
  | { id: string; role: 'user'; text: string }
  | { id: string; role: 'assistant'; reply: AssistantReply }
  | { id: string; role: 'error'; text: string; retry: string };

// Ids must stay unique even when Fast Refresh re-runs this module (resetting
// any module-level counter) while the thread in component state survives.
let counter = 0;
const session = Math.random().toString(36).slice(2, 8);
const nextId = () => `m-${session}-${Date.now().toString(36)}-${++counter}`;

// Hidden from the frontend while FEATURES.assistant is off; deep links bounce home.
export default function AssistantRoute() {
  if (!FEATURES.assistant) return <Redirect href="/dashboard" />;
  return <Assistant />;
}

function Assistant() {
  useStatusBar('light');
  const params = useLocalSearchParams<{ q?: string }>();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [starters, setStarters] = useState<string[]>([]);
  const [sheet, setSheet] = useState<AttractionDetails | null>(null);
  const handled = useRef<string | undefined>(undefined);
  const scroll = useRef<ScrollViewInstance>(null);

  // Starter prompts only for destinations that actually exist.
  useEffect(() => {
    const controller = new AbortController();
    listDestinations(controller.signal)
      .then((items) => {
        const names = items.map((item) => item.name);
        setStarters([
          ...names.slice(0, 3).map((name) => `Tell me about ${name}`),
          ...(names[0] ? [`Find local guides in ${names[0]}`] : []),
          ...(names[1] ? [`Show stays in ${names[1]}`] : []),
          ...(names[0] ? [`Plan a weekend trip to ${names[0]}`] : []),
        ]);
      })
      .catch(() => setStarters([]));
    return () => controller.abort();
  }, []);

  async function send(text: string) {
    const question = text.trim();
    if (!question || sending) return;
    setInput('');
    setSending(true);
    // Ids are created outside the state updaters: React may call updaters
    // twice in development, so they must stay free of side effects.
    const userId = nextId();
    setMessages((all) => [
      ...all.filter((m) => m.role !== 'error'),
      { id: userId, role: 'user', text: question },
    ]);
    try {
      const reply = await askAssistant(question, conversationId);
      setConversationId(reply.conversation_id);
      const replyId = nextId();
      setMessages((all) => [...all, { id: replyId, role: 'assistant', reply }]);
    } catch (reason) {
      const errorId = nextId();
      setMessages((all) => [
        ...all,
        {
          id: errorId,
          role: 'error',
          text:
            reason instanceof Error
              ? reason.message
              : 'The assistant is unavailable.',
          retry: question,
        },
      ]);
    } finally {
      setSending(false);
    }
  }

  // A question handed over from another screen (?q=…) is sent once per new value.
  const sendHandedOver = useEffectEvent((question: string) => {
    void send(question);
  });
  useEffect(() => {
    const question = params.q;
    if (!question || handled.current === question) return;
    handled.current = question;
    void Promise.resolve().then(() => sendHandedOver(question));
  }, [params.q]);

  function reset() {
    setMessages([]);
    setConversationId(null);
    setInput('');
  }

  return (
    <SafeAreaView edges={['top']} style={styles.root}>
      <View style={styles.header}>
        <View style={styles.flex}>
          <Text style={[type.eyebrow, { color: colors.amber }]}>
            LocalMate AI
          </Text>
          <Text style={[type.title, { color: colors.onDark }]}>
            Travel assistant
          </Text>
        </View>
        {messages.length > 0 && (
          <Pressable
            onPress={reset}
            accessibilityRole="button"
            accessibilityLabel="Start a new chat"
            style={styles.newChat}
            hitSlop={6}
          >
            <Ionicons name="add" size={18} color={colors.onDark} />
            <Text
              style={[
                type.caption,
                { color: colors.onDark, fontWeight: '700' },
              ]}
            >
              New chat
            </Text>
          </Pressable>
        )}
      </View>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          ref={scroll}
          style={styles.thread}
          contentContainerStyle={styles.threadContent}
          keyboardShouldPersistTaps="handled"
          onContentSizeChange={() =>
            scroll.current?.scrollToEnd({ animated: true })
          }
        >
          {messages.length === 0 ? (
            <FadeIn style={styles.welcome}>
              <View style={styles.welcomeIcon}>
                <Ionicons
                  name="chatbubble-ellipses"
                  size={28}
                  color={colors.onAmber}
                />
              </View>
              <Text
                style={[type.heading, styles.center, { color: colors.ink }]}
              >
                Ask about a destination
              </Text>
              <Text
                style={[type.body, styles.center, { color: colors.inkMuted }]}
              >
                Answers use LocalMate records — places, guides, stays and travel
                information — and say when something isn&apos;t available.
              </Text>
              <View style={styles.starters}>
                {starters.map((item) => (
                  <Chip
                    key={item}
                    label={item}
                    icon="sparkles-outline"
                    onPress={() => void send(item)}
                  />
                ))}
              </View>
            </FadeIn>
          ) : (
            messages.map((message) =>
              message.role === 'user' ? (
                <FadeIn key={message.id} style={styles.userBubble}>
                  <Text style={[type.body, { color: colors.onDark }]}>
                    {message.text}
                  </Text>
                </FadeIn>
              ) : message.role === 'error' ? (
                <FadeIn key={message.id} style={styles.errorBubble}>
                  <Ionicons
                    name="cloud-offline-outline"
                    size={18}
                    color={colors.danger}
                  />
                  <Text
                    style={[
                      type.caption,
                      styles.flex,
                      { color: colors.danger },
                    ]}
                  >
                    {message.text}
                  </Text>
                  <Pressable
                    onPress={() => void send(message.retry)}
                    accessibilityRole="button"
                    hitSlop={6}
                  >
                    <Text style={styles.retry}>Retry</Text>
                  </Pressable>
                </FadeIn>
              ) : (
                <ReplyView
                  key={message.id}
                  reply={message.reply}
                  onAsk={(text) => void send(text)}
                  onDraft={setInput}
                  onOpenPlace={setSheet}
                />
              ),
            )
          )}
          {sending && <Typing />}
        </ScrollView>

        <View style={styles.composer}>
          <TextInput
            value={input}
            onChangeText={setInput}
            placeholder="Ask about places, guides or stays…"
            placeholderTextColor={colors.inkSubtle}
            style={styles.input}
            multiline
            maxLength={4000}
            accessibilityLabel="Message the travel assistant"
            onSubmitEditing={() => void send(input)}
            submitBehavior="submit"
            returnKeyType="send"
          />
          <PressableScale
            accessibilityRole="button"
            accessibilityLabel="Send"
            disabled={!input.trim() || sending}
            onPress={() => void send(input)}
            style={styles.send}
          >
            <Ionicons name="arrow-up" size={20} color={colors.onAmber} />
          </PressableScale>
        </View>
      </KeyboardAvoidingView>
      <AttractionSheet item={sheet} onClose={() => setSheet(null)} />
    </SafeAreaView>
  );
}

/* --------------------------------------------------------------- reply */

function ReplyView({
  reply,
  onAsk,
  onDraft,
  onOpenPlace,
}: {
  reply: AssistantReply;
  onAsk: (text: string) => void;
  onDraft: (text: string) => void;
  onOpenPlace: (item: AttractionDetails) => void;
}) {
  const byKind = (kind: Recommendation['kind']) =>
    reply.recommendations.filter((r) => r.kind === kind);
  const places = byKind('place');
  const guides = byKind('guide');
  const stays = byKind('stay');
  const experiences = byKind('experience');
  const destinations = byKind('destination');
  const destination = reply.destination;
  return (
    <FadeIn style={styles.reply}>
      <View style={styles.assistantBubble}>
        <Text style={[type.body, { color: colors.ink }]}>{reply.message}</Text>
      </View>

      {destination && (
        <PressableScale
          accessibilityRole="button"
          accessibilityLabel={`Open the ${destination.name} destination guide`}
          onPress={() => router.push(destinationHref(destination.slug))}
          style={styles.destination}
        >
          <RemoteImage
            image={destination.image}
            aspectRatio={21 / 9}
            fallbackIcon="earth-outline"
          />
          <View style={styles.destinationBody}>
            <View style={styles.flex}>
              <Text style={[type.heading, { color: colors.ink }]}>
                {destination.area && destination.area !== destination.name
                  ? `${destination.area}, ${destination.name}`
                  : destination.name}
              </Text>
              <Text style={[type.caption, { color: colors.inkMuted }]}>
                {destination.country}
              </Text>
            </View>
            {destination.is_demo && <DemoBadge label="Sample" />}
            <Ionicons
              name="chevron-forward"
              size={18}
              color={colors.inkSubtle}
            />
          </View>
        </PressableScale>
      )}

      {destinations.length > 0 && (
        <Section title="Destinations">
          {destinations.map((item) => (
            <ExperienceRow
              key={item.id}
              title={item.title}
              subtitle={item.subtitle}
              isDemo={item.is_demo}
              onPress={() =>
                item.destination_slug &&
                router.push(destinationHref(item.destination_slug))
              }
            />
          ))}
        </Section>
      )}

      {places.length > 0 && (
        <Section title="Places to visit">
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.carousel}
          >
            {places.map((item) => (
              <AttractionTile
                key={item.id}
                width={200}
                item={{ ...item, name: item.title }}
                onPress={() =>
                  onOpenPlace({
                    name: item.title,
                    category: item.category,
                    address: item.subtitle,
                    description: item.description,
                    image: item.image,
                    isDemo: item.is_demo,
                  })
                }
              />
            ))}
          </ScrollView>
        </Section>
      )}

      {guides.length > 0 && (
        <Section title="Local guides">
          {guides.map((item) => (
            <GuideCard
              key={item.id}
              guide={{
                id: item.id,
                name: item.title,
                subtitle: item.subtitle,
                languages: item.languages ?? [],
                specialities: item.specialities ?? [],
                price:
                  formatMinor(item.price_minor, item.currency)?.concat('/hr') ??
                  null,
                is_demo: item.is_demo,
              }}
            />
          ))}
        </Section>
      )}

      {stays.length > 0 && (
        <Section title="Stays">
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.carousel}
          >
            {stays.map((item) => (
              <StayCard
                key={item.id}
                width={230}
                stay={{
                  id: item.id,
                  name: item.title,
                  subtitle: item.subtitle,
                  image: item.image,
                  price:
                    formatMinor(item.price_minor, item.currency)?.concat(
                      ' / night',
                    ) ?? null,
                  bookable: false,
                  is_demo: item.is_demo,
                }}
              />
            ))}
          </ScrollView>
        </Section>
      )}

      {experiences.length > 0 && (
        <Section title="Experiences">
          {experiences.map((item) => (
            <ExperienceRow
              key={item.id}
              title={item.title}
              subtitle={item.subtitle}
              price={formatMinor(item.price_minor, item.currency)}
              isDemo={item.is_demo}
            />
          ))}
        </Section>
      )}

      {(reply.travel_tips ?? []).length > 0 && (
        <Section title="Travel tips">
          {(reply.travel_tips ?? []).map((tip) => (
            <Tip
              key={tip.topic}
              title={tip.title}
              content={tip.content}
              verified={tip.verification_status === 'verified'}
            />
          ))}
        </Section>
      )}

      {reply.follow_up_questions.length > 0 && (
        <View style={styles.chips}>
          {reply.follow_up_questions.map((question) => (
            <Chip
              key={question}
              label={question}
              icon="create-outline"
              onPress={() => onDraft(question.replace(/\?$/, ': '))}
            />
          ))}
        </View>
      )}

      {(reply.unavailable_real_time_information.length > 0 ||
        reply.disclaimers.length > 0) && (
        <View style={styles.notes}>
          {[
            ...reply.unavailable_real_time_information,
            ...reply.disclaimers.slice(0, 1),
          ].map((note) => (
            <Text
              key={note}
              style={[type.caption, { color: colors.inkSubtle }]}
            >
              • {note}
            </Text>
          ))}
        </View>
      )}

      {(reply.suggested_questions ?? []).length > 0 && (
        <View style={styles.chips}>
          {(reply.suggested_questions ?? []).map((question) => (
            <Chip
              key={question}
              label={question}
              icon="arrow-forward"
              onPress={() => onAsk(question)}
            />
          ))}
        </View>
      )}
    </FadeIn>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <View style={styles.section}>
      <Text style={[type.eyebrow, { color: colors.terracotta }]}>{title}</Text>
      {children}
    </View>
  );
}

function Tip({
  title,
  content,
  verified,
}: {
  title: string;
  content: string;
  verified: boolean;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ expanded: open }}
      onPress={() => setOpen((value) => !value)}
      style={styles.tip}
    >
      <View style={styles.tipHead}>
        <Ionicons name="bulb-outline" size={16} color={colors.terracotta} />
        <Text style={[type.bodyStrong, styles.flex, { color: colors.ink }]}>
          {title}
        </Text>
        <Ionicons
          name={open ? 'chevron-up' : 'chevron-down'}
          size={16}
          color={colors.inkSubtle}
        />
      </View>
      {open && (
        <>
          <Text style={[type.caption, { color: colors.ink }]}>{content}</Text>
          {!verified && (
            <Text style={[type.caption, { color: colors.inkSubtle }]}>
              General guidance · not independently verified
            </Text>
          )}
        </>
      )}
    </Pressable>
  );
}

function Typing() {
  const reduced = useReducedMotion();
  const [dots] = useState(() => [0, 1, 2].map(() => new Animated.Value(0.3)));
  useEffect(() => {
    if (reduced) return;
    const loop = Animated.loop(
      Animated.stagger(
        160,
        dots.map((dot) =>
          Animated.sequence([
            Animated.timing(dot, {
              toValue: 1,
              duration: 280,
              useNativeDriver: true,
            }),
            Animated.timing(dot, {
              toValue: 0.3,
              duration: 280,
              useNativeDriver: true,
            }),
          ]),
        ),
      ),
    );
    loop.start();
    return () => loop.stop();
  }, [dots, reduced]);
  return (
    <View
      style={styles.typing}
      accessibilityLabel="The assistant is preparing an answer"
    >
      {dots.map((dot, index) => (
        <Animated.View key={index} style={[styles.dot, { opacity: dot }]} />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.forest },
  flex: { flex: 1 },
  center: { textAlign: 'center' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.xl,
    paddingTop: spacing.md,
    paddingBottom: spacing.lg,
    gap: spacing.md,
  },
  newChat: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: spacing.md,
    minHeight: 36,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.forestLine,
  },
  thread: {
    flex: 1,
    backgroundColor: colors.canvas,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
  },
  threadContent: {
    padding: spacing.lg,
    paddingBottom: spacing.xl,
    gap: spacing.lg,
  },
  welcome: {
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.xl,
  },
  welcomeIcon: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: colors.amber,
    alignItems: 'center',
    justifyContent: 'center',
  },
  starters: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    justifyContent: 'center',
    marginTop: spacing.sm,
  },
  userBubble: {
    alignSelf: 'flex-end',
    maxWidth: '85%',
    backgroundColor: colors.forest,
    borderRadius: radius.lg,
    borderBottomRightRadius: 6,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
  },
  reply: { gap: spacing.md },
  assistantBubble: {
    alignSelf: 'flex-start',
    maxWidth: '92%',
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderBottomLeftRadius: 6,
    borderWidth: 1,
    borderColor: colors.line,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
  },
  errorBubble: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: colors.dangerSoft,
    borderRadius: radius.md,
    padding: spacing.md,
  },
  retry: { color: colors.danger, fontWeight: '800' },
  destination: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    overflow: 'hidden',
  },
  destinationBody: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    padding: spacing.md,
  },
  section: { gap: spacing.sm },
  carousel: { gap: spacing.md, paddingRight: spacing.lg, paddingVertical: 2 },
  tip: {
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.line,
    padding: spacing.md,
    gap: 6,
  },
  tipHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  notes: { gap: 2 },
  typing: {
    flexDirection: 'row',
    gap: 6,
    alignSelf: 'flex-start',
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.terracotta,
  },
  composer: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.sm,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    backgroundColor: colors.canvas,
    borderTopWidth: 1,
    borderTopColor: colors.line,
  },
  input: {
    flex: 1,
    minHeight: 46,
    maxHeight: 120,
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    paddingHorizontal: spacing.lg,
    paddingTop: 12,
    paddingBottom: 12,
    fontSize: 16,
    color: colors.ink,
  },
  send: {
    width: 46,
    height: 46,
    borderRadius: 23,
    backgroundColor: colors.amber,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
