import { useState, type FormEvent } from 'react';
import { EmployeeDraftSchema, type Employee, type EmployeeDraft } from '@makeboldspark/core';

/** Initializes a form from a server record or the shared defaults. */
export function useEmployeeEditor(
  employee: Employee | null,
  onSave: (draft: EmployeeDraft, employee?: Employee) => Promise<void>,
  onClose: () => void,
) {
  const [draft, setDraft] = useState<EmployeeDraft>({
    name: employee?.name ?? '', age: employee?.age ?? 18,
    state: employee?.state ?? '', country: employee?.country ?? '',
    department: employee?.department ?? 0, gender: employee?.gender ?? 2,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState('');

  return {
    draft, errors, error,
    setField: <K extends keyof EmployeeDraft>(field: K, value: EmployeeDraft[K]) =>
      setDraft(previous => ({ ...previous, [field]: value })),
    submit: async (event: FormEvent) => {
      event.preventDefault();
      setError('');
      const parsed = EmployeeDraftSchema.safeParse(draft);
      if (!parsed.success) {
        setErrors(Object.fromEntries(parsed.error.issues.map(issue => [String(issue.path[0]), issue.message])));
        return;
      }
      setErrors({});
      try { await onSave(parsed.data, employee ?? undefined); onClose(); }
      catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to save employee.'); }
    },
  };
}
