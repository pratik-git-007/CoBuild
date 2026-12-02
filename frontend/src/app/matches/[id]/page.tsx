import { Suspense } from 'react';
import { Spinner } from '@/components/ui';
import ChatView from './view';

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense fallback={<Spinner />}>
      {/* Keying by id remounts the view so one chat's state can never leak into
          another when switching between conversations. */}
      <ChatView key={id} />
    </Suspense>
  );
}
