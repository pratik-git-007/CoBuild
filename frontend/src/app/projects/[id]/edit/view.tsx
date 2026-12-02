'use client';

import { useParams, useRouter } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { ProjectForm } from '@/components/ProjectForm';
import { SkillSuggestions } from '@/components/SkillSuggestions';
import { ErrorNote, Spinner, secondaryButtonClass } from '@/components/ui';
import type { Project } from '@/lib/types';

export default function EditProjectPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = params.id;
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState('');
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(() => {
    api
      .get<Project>(`/api/projects/${id}`)
      .then(setProject)
      .catch((e) => setError(e.message));
  }, [id]);

  useEffect(load, [load]);

  async function onDelete() {
    if (!confirm('Delete this project permanently?')) return;
    setDeleting(true);
    try {
      await api.delete(`/api/projects/${id}`);
      router.push('/projects');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed');
      setDeleting(false);
    }
  }

  if (error && !project) {
    return (
      <div className="space-y-4">
        <ErrorNote message={error} />
        <button onClick={() => router.back()} className={secondaryButtonClass}>
          Go back
        </button>
      </div>
    );
  }
  if (!project) return <Spinner />;

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-6 flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Edit project</h1>
          <p className="text-sm text-zinc-500">{project.title}</p>
        </div>
        <button
          onClick={onDelete}
          disabled={deleting}
          className="rounded-lg border border-red-200 bg-white px-3 py-2 text-sm font-medium text-red-600 hover:bg-red-50 disabled:opacity-50"
        >
          {deleting ? 'Deleting…' : 'Delete'}
        </button>
      </div>
      <ErrorNote message={error} />
      <SkillSuggestions entity="project" projectId={project.id} onAccepted={load} />
      <ProjectForm initial={project} />
    </div>
  );
}
