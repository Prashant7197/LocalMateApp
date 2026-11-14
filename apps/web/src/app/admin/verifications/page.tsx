import { Protected } from '@/components/protected';
import { VerificationQueue } from '@/components/verification-queue';
export default function Page() {
  return (
    <Protected>
      <main>
        <VerificationQueue />
      </main>
    </Protected>
  );
}
