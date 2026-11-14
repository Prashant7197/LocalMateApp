import { notFound } from 'next/navigation';
import { AssistantChat } from '@/components/assistant-chat';
import { FEATURES } from '@/lib/features';

export default function AssistantPage() {
  if (!FEATURES.assistant) notFound();
  return <AssistantChat />;
}
