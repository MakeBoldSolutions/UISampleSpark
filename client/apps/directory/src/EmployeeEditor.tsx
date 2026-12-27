import type { Department, Employee, EmployeeDraft } from '@makeboldspark/core';
import { useDialog, useEmployeeEditor } from '@makeboldspark/react';

interface Props {
  employee: Employee | null;
  departments: Department[];
  busy: boolean;
  onSave: (draft: EmployeeDraft, employee?: Employee) => Promise<void>;
  onClose: () => void;
}

/** Employee form over shared validation and save behavior. */
export function EmployeeEditor({ employee, departments, busy, onSave, onClose }: Props) {
  const ref = useDialog();
  const form = useEmployeeEditor(employee, onSave, onClose);
  const textFields = [['name', 'Full name'], ['state', 'State / region'], ['country', 'Country']] as const;
  return <dialog ref={ref} className="spk-dialog" aria-labelledby="editor-title"
    onClose={onClose} onCancel={event => { if (busy) event.preventDefault(); }}>
    <div className="spk-toolbar">
      <h2 id="editor-title">{employee ? 'Edit employee' : 'Add employee'}</h2>
      <button type="button" className="spk-btn spk-btn--small" aria-label="Close" disabled={busy} onClick={onClose}>✕</button>
    </div>
    <p className="spk-muted">Changes are saved to the shared directory used by every demo.</p>
    {form.error && <p role="alert" className="spk-alert spk-alert--danger">{form.error}</p>}
    <form noValidate onSubmit={form.submit}>
      <fieldset disabled={busy} className="spk-form">
        {textFields.map(([field, label]) => <div className={field === 'name' ? 'spk-field spk-field--wide' : 'spk-field'} key={field}>
          <label className="spk-label" htmlFor={field}>{label}</label>
          <input id={field} className="spk-input" value={form.draft[field]}
            autoComplete={field === 'name' ? 'name' : field === 'country' ? 'country-name' : 'address-level1'}
            aria-invalid={Boolean(form.errors[field])} aria-describedby={form.errors[field] ? `${field}-error` : undefined}
            onChange={event => form.setField(field, event.target.value)} />
          {form.errors[field] && <p id={`${field}-error`} className="spk-error">{form.errors[field]}</p>}
        </div>)}
        <div className="spk-field">
          <label htmlFor="age" className="spk-label">Age</label>
          <input id="age" type="number" min="18" step="1" className="spk-input"
            value={Number.isNaN(form.draft.age) ? '' : form.draft.age} aria-invalid={Boolean(form.errors.age)}
            aria-describedby={form.errors.age ? 'age-error' : undefined}
            onChange={event => form.setField('age', event.target.valueAsNumber)} />
          {form.errors.age && <p id="age-error" className="spk-error">{form.errors.age}</p>}
        </div>
        <div className="spk-field">
          <label htmlFor="department" className="spk-label">Department</label>
          <select id="department" className="spk-select" value={form.draft.department}
            aria-invalid={Boolean(form.errors.department)} aria-describedby={form.errors.department ? 'department-error' : undefined}
            onChange={event => form.setField('department', Number(event.target.value))}>
            <option value="0">Choose a department</option>
            {departments.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}
          </select>
          {form.errors.department && <p id="department-error" className="spk-error">{form.errors.department}</p>}
        </div>
      </fieldset>
      <div className="spk-actions">
        <button type="button" className="spk-btn" disabled={busy} onClick={onClose}>Cancel</button>
        <button type="submit" className="spk-btn spk-btn--primary" disabled={busy}>{busy ? 'Saving…' : 'Save employee'}</button>
      </div>
    </form>
  </dialog>;
}
