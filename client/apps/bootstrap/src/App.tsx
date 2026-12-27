import { useEffect, useState } from 'react';
import type { Employee } from '@makeboldspark/core';
import { useColorMode, useDialog, useEmployeeDirectory, useJoke } from '@makeboldspark/react';
import { EmployeeEditor } from './EmployeeEditor';
import { DepartmentManager } from './DepartmentManager';

function DeleteDialog({ employee, busy, error, onConfirm, onClose }: {
  employee: Employee; busy: boolean; error: string; onConfirm: () => void; onClose: () => void;
}) {
  const ref = useDialog();
  return <dialog ref={ref} className="employee-dialog p-4" aria-labelledby="delete-title"
    onClose={onClose} onCancel={event => { if (busy) event.preventDefault(); }}>
    <h2 id="delete-title" className="h4">Delete employee?</h2>
    <p>Remove <strong>{employee.name}</strong> from the shared directory? This affects every demo.</p>
    {error && <p role="alert" className="alert alert-danger">{error}</p>}
    <div className="d-flex justify-content-end gap-2">
      <button className="btn btn-outline-secondary" disabled={busy} onClick={onClose}>Cancel</button>
      <button className="btn btn-danger" disabled={busy} onClick={onConfirm}>{busy ? 'Deleting…' : 'Delete employee'}</button>
    </div>
  </dialog>;
}

/** Bootstrap table showcase, powered entirely by the shared .NET API and React hooks. */
export function App() {
  const directory = useEmployeeDirectory();
  const theme = useColorMode();
  const joke = useJoke();
  const [editing, setEditing] = useState<Employee | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<Employee | null>(null);
  const [managingDepartments, setManagingDepartments] = useState(false);
  useEffect(() => { document.documentElement.dataset.bsTheme = theme.mode; }, [theme.mode]);

  return <>
    <a className="visually-hidden-focusable skip-link" href="#main">Skip to directory</a>
    <header className="demo-header border-bottom">
      <div className="container d-flex flex-wrap align-items-center justify-content-between gap-3 py-3">
        <a href="/" className="brand"><img src="/images/brand/logo-mark.svg" width="40" height="22" alt="" />UISample<span>Spark</span></a>
        <nav aria-label="Demo navigation" className="d-flex flex-wrap align-items-center gap-2">
          <a className="demo-tab active" href="/react/bootstrap/" aria-current="page">Bootstrap</a>
          <a className="demo-tab" href="/react/tailwind/">Tailwind</a>
          <a className="demo-tab" href="/EmployeeReact">React basics</a>
          <button className="btn btn-sm btn-outline-secondary ms-2" aria-pressed={theme.mode === 'dark'}
            onClick={theme.toggleMode}>{theme.mode === 'dark' ? 'Light mode' : 'Dark mode'}</button>
        </nav>
      </div>
    </header>
    <main id="main" className="container pb-5">
      <section className="directory-hero row align-items-center g-4">
        <div className="col-lg-8">
          <p className="eyebrow">ONE DIRECTORY. TWO DESIGN SYSTEMS.</p>
          <h1>Familiar components.<br /><span className="brand-accent">A shared foundation.</span></h1>
          <p className="hero-description">An employee directory built with React and Bootstrap. Explore the same people and workflows through a different design system.</p>
        </div>
        <div className="col-lg-4">
          <div className="framework-note"><span className="framework-glyph" aria-hidden="true">B</span><div><strong>React + Bootstrap 5</strong><p className="mb-0 small text-body-secondary">Component classes · responsive grid · tables</p></div></div>
        </div>
      </section>
      <section className="row g-3 mb-4" aria-label="Directory overview">
        {[['01', directory.employees.length, 'PEOPLE IN THE DIRECTORY'], ['02', directory.departments.length, 'DEPARTMENTS'], ['03', 'One API', 'SHARED ACROSS EVERY VIEW']].map(([number, value, label]) =>
          <div className="col-md-4" key={number}><div className="stat-card"><span className="stat-index">{number}</span><div><strong>{value}</strong><span>{label}</span></div></div></div>)}
      </section>
      <section aria-labelledby="directory-title" className="card directory-card">
        <div className="card-header p-4 d-flex flex-wrap justify-content-between align-items-center gap-3">
          <div><h2 id="directory-title" className="h4 mb-1">Employee directory</h2><p className="text-body-secondary small mb-0">Browse the team. Keep the details up to date.</p></div>
          <div className="d-flex flex-wrap gap-2"><button className="btn btn-outline-secondary" aria-label="Manage departments" disabled={directory.loading || directory.busy} onClick={() => setManagingDepartments(true)}>Departments</button>
            <button className="btn btn-primary" disabled={directory.loading || directory.busy || !directory.departments.length} onClick={() => setEditing(null)}>+ Add employee</button></div>
        </div>
        <div className="p-4 border-bottom">
          <div className="row g-3 align-items-end">
            <div className="col-md-6"><label htmlFor="search" className="form-label small">Search directory</label>
              <input id="search" type="search" className="form-control" placeholder="Name, department, or location…" value={directory.query} onChange={event => directory.setQuery(event.target.value)} /></div>
            <div className="col-md-4"><label htmlFor="filter-department" className="form-label small">Department filter</label>
              <select id="filter-department" className="form-select" value={directory.department} onChange={event => directory.setDepartment(event.target.value)}>
                <option value="">All departments</option>{directory.departments.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}
              </select></div>
            <div className="col-md-2"><button className="btn btn-outline-secondary w-100" disabled={directory.loading || directory.busy} onClick={directory.refresh}>Refresh</button></div>
          </div>
        </div>
        {directory.notice && <p role="status" className="alert alert-success m-3 mb-0">{directory.notice}</p>}
        {directory.error && !deleting && <div role="alert" className="alert alert-danger m-3 mb-0">{directory.error} <button className="btn btn-sm btn-outline-danger ms-2" onClick={directory.refresh}>Try again</button></div>}
        {directory.loading ? <p role="status" className="p-5 text-center">Loading the directory…</p> :
          <div className="table-responsive"><table className="table align-middle mb-0 directory-table">
            <caption className="visually-hidden">Employees from the shared directory</caption>
            <thead><tr><th scope="col">Employee</th><th scope="col">Department</th><th scope="col">Location</th><th scope="col">Age</th><th scope="col" className="text-end">Actions</th></tr></thead>
            <tbody>{directory.visibleEmployees.map(employee => <tr key={employee.id}>
              <th scope="row"><div className="d-flex align-items-center gap-3"><span className="avatar" aria-hidden="true">{employee.name.split(' ').map(word => word[0]).slice(0, 2).join('')}</span><div>{employee.name}<span className="employee-id">ID {employee.id}</span></div></div></th>
              <td><span className="department-badge">{employee.departmentName || 'Unassigned'}</span></td>
              <td>{employee.state}, {employee.country}</td><td>{employee.age}</td>
              <td><div className="d-flex justify-content-end gap-2"><button className="btn btn-sm btn-outline-secondary" aria-label={`Edit ${employee.name}`} disabled={directory.busy} onClick={() => setEditing(employee)}>Edit</button>
                <button className="btn btn-sm btn-outline-danger" aria-label={`Delete ${employee.name}`} disabled={directory.busy} onClick={() => setDeleting(employee)}>Delete</button></div></td>
            </tr>)}</tbody>
          </table>{!directory.visibleEmployees.length && <p className="p-5 text-center text-body-secondary">No employees match your search.</p>}</div>}
        <div className="card-footer p-3 d-flex flex-wrap justify-content-between align-items-center gap-3">
          <span className="small text-body-secondary">{directory.totalMatches} matching employees · Page {directory.currentPage} of {directory.pageCount}</span>
          <nav aria-label="Directory pagination" className="btn-group">
            <button className="btn btn-sm btn-outline-secondary" disabled={directory.currentPage === 1 || directory.loading} onClick={() => directory.setPage(directory.currentPage - 1)}>Previous</button>
            <button className="btn btn-sm btn-outline-secondary" disabled={directory.currentPage === directory.pageCount || directory.loading} onClick={() => directory.setPage(directory.currentPage + 1)}>Next</button>
          </nav>
        </div>
      </section>
      <section className="row g-4 mt-4" aria-label="About this example">
        <div className="col-lg-7"><p className="eyebrow">HOW THIS PATTERN WORKS</p><h2 className="h4">The presentation changes. The behavior is shared.</h2>
          <p className="text-body-secondary">Bootstrap supplies the grid, form controls, table, and button styles. Shared React hooks manage filtering, pagination, validation, and mutations. Employee reads and writes, and department lookups, use the same .NET API as the other demos.</p>
          <a className="text-link" href="/react/tailwind/">See the Tailwind interpretation →</a>
        </div>
        <div className="col-lg-5"><div className="integration-card p-4"><span className="eyebrow">THE .NET INTEGRATION LAYER</span><h2 className="h5 mt-2">A little programming humor</h2>
          <p className="small text-body-secondary">This request also goes through .NET. The server wraps JokeAPI and caches a safe-mode joke for five minutes.</p>
          <button className="btn btn-outline-primary btn-sm" disabled={joke.loading} onClick={() => void joke.load()}>{joke.loading ? 'Loading…' : 'Load programming joke'}</button>
          {joke.text && <p role="status" className="mt-3 mb-0">{joke.text}</p>}{joke.error && <p role="alert" className="mt-3 mb-0">{joke.error}</p>}
        </div></div>
      </section>
    </main>
    <footer className="container border-top py-4 d-flex flex-wrap justify-content-between gap-2 small text-body-secondary"><span>UISampleSpark · A Make Bold Spark project</span><span>Educational sample · Data resets when the server restarts</span></footer>
    {editing !== undefined && <EmployeeEditor employee={editing} departments={directory.departments} busy={directory.busy} onSave={directory.save} onClose={() => setEditing(undefined)} />}
    {managingDepartments && <DepartmentManager directory={directory} onClose={() => setManagingDepartments(false)} />}
    {deleting && <DeleteDialog employee={deleting} busy={directory.busy} error={directory.error} onClose={() => setDeleting(null)}
      onConfirm={() => { void directory.remove(deleting).then(removed => { if (removed) setDeleting(null); }); }} />}
  </>;
}
