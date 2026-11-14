import { GuideOnboarding } from '@/components/guide-onboarding';
import { Protected } from '@/components/protected';
export default function Page() {
  return (
    <Protected>
      <main>
        <GuideOnboarding />
      </main>
    </Protected>
  );
}
