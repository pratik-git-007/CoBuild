import { Suspense } from 'react';
import { Spinner } from '@/components/ui';
import ProfileView from './view';

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense fallback={<Spinner />}>
      {/* Keying by id remounts the view so one profile's state can never leak
          into another when navigating between profiles. */}
      <ProfileView key={id} />
    </Suspense>
  );
}
