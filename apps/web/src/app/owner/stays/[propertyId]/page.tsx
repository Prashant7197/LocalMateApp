import { PropertyOperations } from '@/components/property-editor';
export default async function Page({ params }: { params: Promise<{ propertyId: string }> }) { const { propertyId } = await params; return <main><PropertyOperations propertyId={propertyId} /></main>; }
