import type { Department, Employee, EmployeeDraft } from '@makeboldspark/core';
import { useDialog, useEmployeeEditor } from '@makeboldspark/react';

interface Props {
  employee: Employee | null; departments: Department[]; busy: boolean;
  onSave: (draft: EmployeeDraft, employee?: Employee) => Promise<void>; onClose: () => void;
}
const control = 'mt-2 w-full rounded-lg border border-line bg-panel px-3 py-2.5 text-ink focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20 disabled:opacity-60';

/** Tailwind form presentation over the same shared validation and save behavior. */
export function EmployeeEditor({ employee, departments, busy, onSave, onClose }: Props) {
  const ref = useDialog();
  const form = useEmployeeEditor(employee, onSave, onClose);
  const textFields = [['name', 'Full name'], ['state', 'State / region'], ['country', 'Country']] as const;
  return <dialog ref={ref} className="w-[min(35rem,calc(100%-2rem))] max-h-[calc(100dvh-2rem)] rounded-2xl border border-line bg-panel p-0 text-ink shadow-2xl backdrop:bg-black/60"
    aria-labelledby="editor-title" onClose={onClose} onCancel={event => { if (busy) event.preventDefault(); }}>
    <form noValidate onSubmit={form.submit}>
      <div className="flex items-start justify-between border-b border-line px-6 py-5">
        <div><p className="mb-2 text-[.65rem] font-bold tracking-[.18em] text-brand">THE DIRECTORY</p>
          <h2 id="editor-title" className="font-display text-2xl font-bold tracking-tight">{employee ? 'Edit employee' : 'Add employee'}</h2></div>
        <button type="button" className="rounded px-2 py-1 text-muted hover:bg-soft focus-visible:outline-2 focus-visible:outline-brand" aria-label="Close" disabled={busy} onClick={onClose}>✕</button>
      </div>
      <div className="p-6">
        <p className="mb-5 text-sm text-muted">Changes are saved to the shared directory used by every demo.</p>
        {form.error && <p role="alert" className="mb-4 rounded-lg border border-danger p-3 text-sm text-danger">{form.error}</p>}
        <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
          {textFields.map(([field, label]) => <div key={field} className={field === 'name' ? 'sm:col-span-2' : ''}>
            <label htmlFor={field} className="text-sm font-semibold">{label}</label>
            <input id={field} className={control} value={form.draft[field]}
              autoComplete={field === 'name' ? 'name' : field === 'country' ? 'country-name' : 'address-level1'}
              aria-invalid={Boolean(form.errors[field])} aria-describedby={form.errors[field] ? `${field}-error` : undefined}
              onChange={event => form.setField(field, event.target.value)} />
            {form.errors[field] && <p id={`${field}-error`} className="mt-1 text-sm text-danger">{form.errors[field]}</p>}
          </div>)}
          <div><label htmlFor="age" className="text-sm font-semibold">Age</label>
            <input id="age" type="number" min="18" step="1" className={control} value={Number.isNaN(form.draft.age) ? '' : form.draft.age}
              aria-invalid={Boolean(form.errors.age)} aria-describedby={form.errors.age ? 'age-error' : undefined}
              onChange={event => form.setField('age', event.target.valueAsNumber)} />
            {form.errors.age && <p id="age-error" className="mt-1 text-sm text-danger">{form.errors.age}</p>}
          </div>
          <div><label htmlFor="department" className="text-sm font-semibold">Department</label>
            <select id="department" className={control} value={form.draft.department}
              aria-invalid={Boolean(form.errors.department)} aria-describedby={form.errors.department ? 'department-error' : undefined}
              onChange={event => form.setField('department', Number(event.target.value))}>
              <option value="0">Choose a department</option>
              {departments.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}
            </select>
            {form.errors.department && <p id="department-error" className="mt-1 text-sm text-danger">{form.errors.department}</p>}
          </div>
        </fieldset>
      </div>
      <div className="flex justify-end gap-3 border-t border-line bg-soft px-6 py-4">
        <button type="button" className="secondary-button" disabled={busy} onClick={onClose}>Cancel</button>
        <button type="submit" className="primary-button" disabled={busy}>{busy ? 'Saving…' : 'Save employee'}</button>
      </div>
    </form>
  </dialog>;
}
