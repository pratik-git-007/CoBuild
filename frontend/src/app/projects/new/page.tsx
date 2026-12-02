'use client';

import { ProjectForm } from '@/components/ProjectForm';

export default function NewProjectPage() {
  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="mb-1 text-xl font-bold">Post a new project</h1>
      <p className="mb-6 text-sm text-zinc-500">
        Describe the team you need — candidates with matching skills will see
        your project in their suggestions.
      </p>
      <ProjectForm />
    </div>
  );
}
