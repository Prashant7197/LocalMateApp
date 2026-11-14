import { PlaceCuration } from '@/components/place-curation';
import { Protected } from '@/components/protected';
export default function Page() {
  return (
    <Protected>
      <main>
        <PlaceCuration />
      </main>
    </Protected>
  );
}
