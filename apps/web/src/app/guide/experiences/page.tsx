import { ExperienceStudio } from '../../../components/experience-studio';
import { Protected } from '../../../components/protected';
export default function Page() {
  return (
    <Protected>
      <ExperienceStudio />
    </Protected>
  );
}
