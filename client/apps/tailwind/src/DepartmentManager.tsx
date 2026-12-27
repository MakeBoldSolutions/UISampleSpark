import { useDepartmentManager, useDialog, type useEmployeeDirectory } from '@makeboldspark/react';

interface Props { directory: ReturnType<typeof useEmployeeDirectory>; onClose: () => void; }

/** Tailwind department management over the shared .NET mutation service. */
export function DepartmentManager({ directory, onClose }: Props) {
  const ref = useDialog();
  const manager = useDepartmentManager(directory);
  return <dialog ref={ref} className="w-[min(35rem,calc(100%-2rem))] max-h-[calc(100dvh-2rem)] rounded-2xl border border-line bg-panel p-6 text-ink shadow-2xl backdrop:bg-black/60"
    aria-labelledby="departments-title" onClose={onClose} onCancel={event => { if (directory.busy) event.preventDefault(); }}>
    <div className="mb-4 flex items-start justify-between gap-3">
      <div><p className="mb-2 text-[.65rem] font-bold tracking-[.18em] text-brand">THE ORGANIZATION</p><h2 id="departments-title" className="font-display text-2xl font-bold">Manage departments</h2></div>
      <button className="rounded px-2 py-1 text-muted hover:bg-soft" aria-label="Close" disabled={directory.busy} onClick={onClose}>✕</button>
    </div>
    <p className="mb-4 text-sm text-muted">Move employees to another department before deleting their current department.</p>
    <ul className="mb-5 max-h-64 divide-y divide-line overflow-auto rounded-xl border border-line">
      {directory.departments.map(team => {
        const count = directory.employees.filter(person => person.department === team.id).length;
        return <li key={team.id} className="flex items-center justify-between gap-2 p-3">
          <div><strong className="text-sm">{team.name}</strong><span className="block text-xs text-muted">{count} employees</span></div>
          <div className="flex gap-2">
            <button className="rounded px-2 py-1 text-sm font-semibold text-brand hover:bg-brand-soft" aria-label={`Edit department ${team.name}`} disabled={directory.busy} onClick={() => manager.edit(team)}>Edit</button>
            <button className="rounded px-2 py-1 text-sm text-danger hover:bg-soft" aria-label={`Delete department ${team.name}`} title={count ? 'This department has assigned employees' : undefined}
              disabled={directory.busy || count > 0} onClick={() => manager.setPendingDelete(team)}>Delete</button>
          </div>
        </li>;
      })}
    </ul>
    {manager.error && <p id="department-form-error" role="alert" className="mb-4 rounded-lg border border-danger p-3 text-sm text-danger">{manager.error}</p>}
    {manager.notice && <p role="status" className="mb-4 text-sm text-success">{manager.notice}</p>}
    {manager.pendingDelete ? <div role="group" aria-label="Confirm department deletion" className="rounded-xl border border-line p-4">
      <p>Delete <strong>{manager.pendingDelete.name}</strong>?</p>
      <div className="mt-4 flex justify-end gap-2">
        <button className="secondary-button" disabled={directory.busy} onClick={() => manager.setPendingDelete(null)}>Cancel</button>
        <button className="primary-button" disabled={directory.busy} onClick={() => void manager.confirmDelete()}>Confirm delete department</button>
      </div>
    </div> : <form noValidate onSubmit={manager.save} className="border-t border-line pt-4">
      <div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">{manager.editing ? 'Edit department' : 'New department'}</h3>
        {manager.editing && <button type="button" className="text-sm font-semibold text-brand" disabled={directory.busy} onClick={() => manager.edit(null)}>New department</button>}</div>
      <fieldset disabled={directory.busy} className="space-y-4">
        <div><label className="text-sm font-semibold" htmlFor="department-name">Department name</label>
          <input id="department-name" className="mt-2 w-full rounded-lg border border-line bg-page px-3 py-2.5 outline-none focus:border-brand" value={manager.draft.name} maxLength={100}
            aria-describedby={manager.error ? 'department-form-error' : undefined} onChange={event => manager.setField('name', event.target.value)} /></div>
        <div><label className="text-sm font-semibold" htmlFor="department-description">Description</label>
          <textarea id="department-description" className="mt-2 w-full rounded-lg border border-line bg-page px-3 py-2.5 outline-none focus:border-brand" rows={2} maxLength={500}
            value={manager.draft.description} onChange={event => manager.setField('description', event.target.value)} /></div>
        <button className="primary-button" type="submit">{directory.busy ? 'Saving…' : 'Save department'}</button>
      </fieldset>
    </form>}
  </dialog>;
}
