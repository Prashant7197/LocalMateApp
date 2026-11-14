import { FinanceDashboard } from '../../../components/finance-dashboard';
import { Protected } from '../../../components/protected';
export default function Page() {
  return (
    <Protected>
      <FinanceDashboard />
    </Protected>
  );
}
