import { Suspense } from 'react';
import { Spinner } from '@/components/ui';
import EditProjectView from './view';

export default function Page() {
  return (
    <Suspense fallback={<Spinner />}>
      <EditProjectView />
    </Suspense>
  );
}
