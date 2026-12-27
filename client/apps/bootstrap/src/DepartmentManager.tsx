import { useDepartmentManager, useDialog, type useEmployeeDirectory } from '@makeboldspark/react';

interface Props { directory: ReturnType<typeof useEmployeeDirectory>; onClose: () => void; }

/** Bootstrap department management over the shared .NET mutation service. */
export function DepartmentManager({ directory, onClose }: Props) {
  const ref = useDialog();
  const manager = useDepartmentManager(directory);
  return <dialog ref={ref} className="employee-dialog p-4" aria-labelledby="departments-title"
    onClose={onClose} onCancel={event => { if (directory.busy) event.preventDefault(); }}>
    <div className="d-flex justify-content-between align-items-start gap-3 mb-3">
      <div><p className="eyebrow mb-2">THE ORGANIZATION</p><h2 id="departments-title" className="h4">Manage departments</h2></div>
      <button type="button" className="btn-close" aria-label="Close" disabled={directory.busy} onClick={onClose} />
    </div>
    <p className="small text-body-secondary">Move employees to another department before deleting their current department.</p>
    <ul className="list-group mb-4 overflow-auto" style={{ maxHeight: '16rem' }}>
      {directory.departments.map(team => {
        const count = directory.employees.filter(person => person.department === team.id).length;
        return <li key={team.id} className="list-group-item d-flex justify-content-between align-items-center gap-2">
          <div><strong>{team.name}</strong><span className="d-block small text-body-secondary">{count} employees</span></div>
          <div className="d-flex gap-2">
            <button className="btn btn-sm btn-outline-secondary" aria-label={`Edit department ${team.name}`} disabled={directory.busy} onClick={() => manager.edit(team)}>Edit</button>
            <button className="btn btn-sm btn-outline-danger" aria-label={`Delete department ${team.name}`} title={count ? 'This department has assigned employees' : undefined}
              disabled={directory.busy || count > 0} onClick={() => manager.setPendingDelete(team)}>Delete</button>
          </div>
        </li>;
      })}
    </ul>
    {manager.error && <p id="department-form-error" role="alert" className="alert alert-danger">{manager.error}</p>}
    {manager.notice && <p role="status" className="alert alert-success">{manager.notice}</p>}
    {manager.pendingDelete ? <div role="group" aria-label="Confirm department deletion" className="border rounded p-3">
      <p>Delete <strong>{manager.pendingDelete.name}</strong>?</p>
      <div className="d-flex justify-content-end gap-2">
        <button className="btn btn-outline-secondary" disabled={directory.busy} onClick={() => manager.setPendingDelete(null)}>Cancel</button>
        <button className="btn btn-danger" disabled={directory.busy} onClick={() => void manager.confirmDelete()}>Confirm delete department</button>
      </div>
    </div> : <form noValidate onSubmit={manager.save} className="border-top pt-3">
      <div className="d-flex justify-content-between align-items-center mb-3"><h3 className="h6 mb-0">{manager.editing ? 'Edit department' : 'New department'}</h3>
        {manager.editing && <button type="button" className="btn btn-sm btn-outline-secondary" disabled={directory.busy} onClick={() => manager.edit(null)}>New department</button>}</div>
      <fieldset disabled={directory.busy}>
        <label className="form-label" htmlFor="department-name">Department name</label>
        <input id="department-name" className="form-control mb-3" value={manager.draft.name} maxLength={100}
          aria-describedby={manager.error ? 'department-form-error' : undefined} onChange={event => manager.setField('name', event.target.value)} />
        <label className="form-label" htmlFor="department-description">Description</label>
        <textarea id="department-description" className="form-control mb-3" rows={2} maxLength={500}
          value={manager.draft.description} onChange={event => manager.setField('description', event.target.value)} />
        <button className="btn btn-primary" type="submit">{directory.busy ? 'Saving…' : 'Save department'}</button>
      </fieldset>
    </form>}
  </dialog>;
}
