import { Suspense } from 'react';
import { Spinner } from '@/components/ui';
import QueueView from './view';

export default function Page() {
  return (
    <Suspense fallback={<Spinner />}>
      <QueueView />
    </Suspense>
  );
}
