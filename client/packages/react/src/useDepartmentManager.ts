import { useState, type FormEvent } from 'react';
import { DepartmentDraftSchema, type Department, type DepartmentDraft } from '@makeboldspark/core';

interface Operations {
  saveDepartment: (draft: DepartmentDraft, department?: Department) => Promise<void>;
  removeDepartment: (department: Department) => Promise<void>;
}

/** Shared department form, validation, deletion confirmation, and error behavior. */
export function useDepartmentManager(operations: Operations) {
  const [editing, setEditing] = useState<Department | null>(null);
  const [draft, setDraft] = useState<DepartmentDraft>({ name: '', description: '' });
  const [pendingDelete, setPendingDelete] = useState<Department | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const edit = (department: Department | null) => {
    setEditing(department);
    setDraft({ name: department?.name ?? '', description: department?.description ?? '' });
    setError('');
    setNotice('');
    setPendingDelete(null);
  };
  return {
    editing, draft, error, notice, pendingDelete, edit, setPendingDelete,
    setField: (field: keyof DepartmentDraft, value: string) => setDraft(previous => ({ ...previous, [field]: value })),
    save: async (event: FormEvent) => {
      event.preventDefault();
      setError('');
      const parsed = DepartmentDraftSchema.safeParse(draft);
      if (!parsed.success) { setError(parsed.error.issues.map(issue => issue.message).join(' ')); return; }
      try {
        await operations.saveDepartment(parsed.data, editing ?? undefined);
        edit(null);
        setNotice('Department saved.');
      } catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to save department.'); }
    },
    confirmDelete: async () => {
      if (!pendingDelete) return;
      setError('');
      try {
        await operations.removeDepartment(pendingDelete);
        edit(null);
        setNotice('Department deleted.');
      } catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to delete department.'); }
    },
  };
}
