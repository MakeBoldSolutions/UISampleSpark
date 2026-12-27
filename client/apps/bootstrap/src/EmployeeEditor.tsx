import type { Department, Employee, EmployeeDraft } from '@makeboldspark/core';
import { useDialog, useEmployeeEditor } from '@makeboldspark/react';

interface Props {
  employee: Employee | null;
  departments: Department[];
  busy: boolean;
  onSave: (draft: EmployeeDraft, employee?: Employee) => Promise<void>;
  onClose: () => void;
}

/** Bootstrap form presentation over shared validation and save behavior. */
export function EmployeeEditor({ employee, departments, busy, onSave, onClose }: Props) {
  const ref = useDialog();
  const form = useEmployeeEditor(employee, onSave, onClose);
  const textFields = [['name', 'Full name'], ['state', 'State / region'], ['country', 'Country']] as const;
  return <dialog ref={ref} className="employee-dialog" aria-labelledby="editor-title"
    onClose={onClose} onCancel={event => { if (busy) event.preventDefault(); }}>
    <form noValidate onSubmit={form.submit}>
      <div className="modal-header p-4 border-bottom">
        <div><p className="eyebrow mb-2">THE DIRECTORY</p><h2 id="editor-title" className="h4 mb-0">{employee ? 'Edit employee' : 'Add employee'}</h2></div>
        <button type="button" className="btn-close" aria-label="Close" disabled={busy} onClick={onClose} />
      </div>
      <div className="p-4">
        <p className="text-body-secondary small">Changes are saved to the shared directory used by every demo.</p>
        {form.error && <p role="alert" className="alert alert-danger">{form.error}</p>}
        <fieldset disabled={busy} className="row g-3">
          {textFields.map(([field, label]) => <div className={field === 'name' ? 'col-12' : 'col-sm-6'} key={field}>
            <label className="form-label" htmlFor={field}>{label}</label>
            <input id={field} className={`form-control ${form.errors[field] ? 'is-invalid' : ''}`}
              value={form.draft[field]} autoComplete={field === 'name' ? 'name' : field === 'country' ? 'country-name' : 'address-level1'}
              aria-invalid={Boolean(form.errors[field])} aria-describedby={form.errors[field] ? `${field}-error` : undefined}
              onChange={event => form.setField(field, event.target.value)} />
            {form.errors[field] && <div id={`${field}-error`} className="invalid-feedback">{form.errors[field]}</div>}
          </div>)}
          <div className="col-sm-4">
            <label htmlFor="age" className="form-label">Age</label>
            <input id="age" type="number" min="18" step="1" className={`form-control ${form.errors.age ? 'is-invalid' : ''}`}
              value={Number.isNaN(form.draft.age) ? '' : form.draft.age} aria-invalid={Boolean(form.errors.age)}
              aria-describedby={form.errors.age ? 'age-error' : undefined}
              onChange={event => form.setField('age', event.target.valueAsNumber)} />
            {form.errors.age && <div id="age-error" className="invalid-feedback">{form.errors.age}</div>}
          </div>
          <div className="col-sm-8">
            <label htmlFor="department" className="form-label">Department</label>
            <select id="department" className={`form-select ${form.errors.department ? 'is-invalid' : ''}`}
              value={form.draft.department} aria-invalid={Boolean(form.errors.department)}
              aria-describedby={form.errors.department ? 'department-error' : undefined}
              onChange={event => form.setField('department', Number(event.target.value))}>
              <option value="0">Choose a department</option>
              {departments.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}
            </select>
            {form.errors.department && <div id="department-error" className="invalid-feedback">{form.errors.department}</div>}
          </div>
        </fieldset>
      </div>
      <div className="modal-footer p-4 border-top gap-2">
        <button type="button" className="btn btn-outline-secondary" disabled={busy} onClick={onClose}>Cancel</button>
        <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Save employee'}</button>
      </div>
    </form>
  </dialog>;
}
