import { useDepartmentManager, useDialog, type useEmployeeDirectory } from '@makeboldspark/react';

interface Props { directory: ReturnType<typeof useEmployeeDirectory>; onClose: () => void; }

/** Department management over the shared .NET mutation service. */
export function DepartmentManager({ directory, onClose }: Props) {
  const ref = useDialog();
  const manager = useDepartmentManager(directory);
  return <dialog ref={ref} className="spk-dialog" aria-labelledby="departments-title"
    onClose={onClose} onCancel={event => { if (directory.busy) event.preventDefault(); }}>
    <div className="spk-toolbar">
      <h2 id="departments-title">Manage departments</h2>
      <button type="button" className="spk-btn spk-btn--small" aria-label="Close" disabled={directory.busy} onClick={onClose}>✕</button>
    </div>
    <p className="spk-muted">Move employees to another department before deleting their current department.</p>
    <ul className="spk-list">
      {directory.departments.map(team => {
        const count = directory.employees.filter(person => person.department === team.id).length;
        return <li key={team.id}>
          <div><strong>{team.name}</strong> <span className="spk-muted">{count} employees</span></div>
          <div className="spk-actions">
            <button type="button" className="spk-btn spk-btn--small" aria-label={`Edit department ${team.name}`} disabled={directory.busy} onClick={() => manager.edit(team)}>Edit</button>
            <button type="button" className="spk-btn spk-btn--small" aria-label={`Delete department ${team.name}`} title={count ? 'This department has assigned employees' : undefined}
              disabled={directory.busy || count > 0} onClick={() => manager.setPendingDelete(team)}>Delete</button>
          </div>
        </li>;
      })}
    </ul>
    {manager.error && <p id="department-form-error" role="alert" className="spk-alert spk-alert--danger">{manager.error}</p>}
    {manager.notice && <p role="status" className="spk-alert spk-alert--success">{manager.notice}</p>}
    {manager.pendingDelete ? <div role="group" aria-label="Confirm department deletion">
      <p>Delete <strong>{manager.pendingDelete.name}</strong>?</p>
      <div className="spk-actions">
        <button type="button" className="spk-btn" disabled={directory.busy} onClick={() => manager.setPendingDelete(null)}>Cancel</button>
        <button type="button" className="spk-btn spk-btn--danger" disabled={directory.busy} onClick={() => void manager.confirmDelete()}>Confirm delete department</button>
      </div>
    </div> : <form noValidate onSubmit={manager.save}>
      <div className="spk-toolbar"><h3>{manager.editing ? 'Edit department' : 'New department'}</h3>
        {manager.editing && <button type="button" className="spk-btn spk-btn--small" disabled={directory.busy} onClick={() => manager.edit(null)}>New department</button>}</div>
      <fieldset disabled={directory.busy} className="spk-form">
        <div className="spk-field spk-field--wide">
          <label className="spk-label" htmlFor="department-name">Department name</label>
          <input id="department-name" className="spk-input" value={manager.draft.name} maxLength={100}
            aria-describedby={manager.error ? 'department-form-error' : undefined} onChange={event => manager.setField('name', event.target.value)} />
        </div>
        <div className="spk-field spk-field--wide">
          <label className="spk-label" htmlFor="department-description">Description</label>
          <textarea id="department-description" className="spk-input" rows={2} maxLength={500}
            value={manager.draft.description} onChange={event => manager.setField('description', event.target.value)} />
        </div>
      </fieldset>
      <div className="spk-actions">
        <button className="spk-btn spk-btn--primary" type="submit" disabled={directory.busy}>{directory.busy ? 'Saving…' : 'Save department'}</button>
      </div>
    </form>}
  </dialog>;
}
