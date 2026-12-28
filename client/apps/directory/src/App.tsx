import { useEffect, useState } from 'react';
import type { Employee } from '@makeboldspark/core';
import { useColorMode, useDialog, useEmployeeDirectory, useJoke, useSpkTheme } from '@makeboldspark/react';
import { EmployeeEditor } from './EmployeeEditor';
import { DepartmentManager } from './DepartmentManager';

function DeleteDialog({ employee, busy, error, onConfirm, onClose }: {
  employee: Employee; busy: boolean; error: string; onConfirm: () => void; onClose: () => void;
}) {
  const ref = useDialog();
  return <dialog ref={ref} className="spk-dialog" aria-labelledby="delete-title"
    onClose={onClose} onCancel={event => { if (busy) event.preventDefault(); }}>
    <h2 id="delete-title">Delete employee?</h2>
    <p>Remove <strong>{employee.name}</strong> from the shared directory? This affects every demo.</p>
    {error && <p role="alert" className="spk-alert spk-alert--danger">{error}</p>}
    <div className="spk-actions">
      <button type="button" className="spk-btn" disabled={busy} onClick={onClose}>Cancel</button>
      <button type="button" className="spk-btn spk-btn--danger" disabled={busy} onClick={onConfirm}>{busy ? 'Deleting…' : 'Delete employee'}</button>
    </div>
  </dialog>;
}

function ThemePicker({ themes, current, onChange }: {
  themes: ReturnType<typeof useSpkTheme>['themes']; current: string; onChange: (id: string) => void;
}) {
  const frameworks = [...new Set(themes.map(theme => theme.framework))];
  return <div className="spk-theme-picker"><label className="spk-label" htmlFor="theme">Theme</label>
    <select id="theme" className="spk-select" value={current} onChange={event => onChange(event.target.value)}>
      {frameworks.map(framework => <optgroup key={framework} label={framework}>
        {themes.filter(theme => theme.framework === framework).map(theme => <option key={theme.id} value={theme.id}>{theme.name}</option>)}
      </optgroup>)}
    </select>
  </div>;
}

/**
 * The employee directory for every theme. Markup uses only spk- classes, and nothing here depends on
 * which framework built the stylesheet. Table roles are explicit because a theme may lay rows out as
 * cards, which can otherwise remove table semantics.
 */
export function App() {
  const directory = useEmployeeDirectory();
  const colors = useColorMode();
  const theme = useSpkTheme();
  const joke = useJoke();
  const [editing, setEditing] = useState<Employee | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<Employee | null>(null);
  const [managingDepartments, setManagingDepartments] = useState(false);
  useEffect(() => { document.documentElement.dataset.bsTheme = colors.mode; }, [colors.mode]);
  const stats = [[directory.employees.length, 'People'], [directory.departments.length, 'Departments'], ['One', 'Shared API']];

  return <div className="spk-shell">
    <a className="spk-skip-link" href="#main">Skip to directory</a>
    <header className="spk-header">
      <a href="/" className="spk-brand"><img src="/images/brand/logo-mark.svg" width="40" height="22" alt="" />UISampleSpark</a>
      <nav aria-label="Demo navigation" className="spk-nav">
        <a href="/react/" aria-current="page">React + themes</a>
        <a href="/Garden/Employees">Server version</a>
        <a href="/EmployeeReact">React basics</a>
      </nav>
      <div className="spk-toolbar">
        <ThemePicker themes={theme.themes} current={theme.current} onChange={theme.setTheme} />
        <button type="button" className="spk-btn spk-btn--small" aria-pressed={colors.mode === 'dark'}
          onClick={colors.toggleMode}>{colors.mode === 'dark' ? 'Light mode' : 'Dark mode'}</button>
      </div>
    </header>
    <main id="main" className="spk-main">
      {theme.error && <p role="alert" className="spk-alert spk-alert--danger">{theme.error}</p>}
      <section className="spk-section">
        <p className="spk-eyebrow">One React app. Many themes.</p>
        <h1 className="spk-title">Same markup. Different design.</h1>
        <p className="spk-lead">Pick a theme built with Bootstrap or Tailwind CSS. The HTML and the behavior stay the same. Only the stylesheet changes.</p>
      </section>
      <section className="spk-grid" aria-label="Directory overview">
        {stats.map(([value, label]) => <div className="spk-stat" key={label}><strong>{value}</strong><span>{label}</span></div>)}
      </section>
      <section className="spk-card" aria-labelledby="directory-title">
        <div className="spk-toolbar">
          <div><h2 id="directory-title">Employee directory</h2><p className="spk-muted">Browse the team. Keep the details up to date.</p></div>
          <div className="spk-actions">
            <button type="button" className="spk-btn" aria-label="Manage departments" disabled={directory.loading || directory.busy} onClick={() => setManagingDepartments(true)}>Departments</button>
            <button type="button" className="spk-btn spk-btn--primary" disabled={directory.loading || directory.busy || !directory.departments.length} onClick={() => setEditing(null)}>+ Add employee</button>
          </div>
        </div>
        <div className="spk-form">
          <div className="spk-field"><label htmlFor="search" className="spk-label">Search directory</label>
            <input id="search" type="search" className="spk-input" placeholder="Name, department, or location…" value={directory.query} onChange={event => directory.setQuery(event.target.value)} /></div>
          <div className="spk-field"><label htmlFor="filter-department" className="spk-label">Department filter</label>
            <select id="filter-department" className="spk-select" value={directory.department} onChange={event => directory.setDepartment(event.target.value)}>
              <option value="">All departments</option>{directory.departments.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}
            </select></div>
          <button type="button" className="spk-btn" disabled={directory.loading || directory.busy} onClick={directory.refresh}>Refresh</button>
        </div>
        {directory.notice && <p role="status" className="spk-alert spk-alert--success">{directory.notice}</p>}
        {directory.error && !deleting && <div role="alert" className="spk-alert spk-alert--danger">{directory.error} <button type="button" className="spk-btn spk-btn--small" onClick={directory.refresh}>Try again</button></div>}
        {directory.loading ? <p role="status" className="spk-empty">Loading the directory…</p> : directory.visibleEmployees.length > 0 && <div className="spk-scroll">
          <table className="spk-table" role="table" aria-label="Employees from the shared directory">
            <thead role="rowgroup"><tr role="row">
              {['Employee', 'Department', 'Location', 'Age', 'Actions'].map(heading => <th key={heading} scope="col" role="columnheader">{heading}</th>)}
            </tr></thead>
            <tbody role="rowgroup">{directory.visibleEmployees.map(employee => <tr key={employee.id} role="row" className="spk-row">
              <th scope="row" role="rowheader" data-label="Employee"><span className="spk-avatar" aria-hidden="true">{employee.name.split(' ').map(word => word[0]).slice(0, 2).join('')}</span>{employee.name}<span className="spk-muted">ID {employee.id}</span></th>
              <td role="cell" data-label="Department"><span className="spk-badge">{employee.departmentName || 'Unassigned'}</span></td>
              <td role="cell" data-label="Location">{employee.state}, {employee.country}</td>
              <td role="cell" data-label="Age">{employee.age}</td>
              <td role="cell" data-label="Actions"><div className="spk-actions">
                <button type="button" className="spk-btn spk-btn--small" aria-label={`Edit ${employee.name}`} disabled={directory.busy} onClick={() => setEditing(employee)}>Edit</button>
                <button type="button" className="spk-btn spk-btn--small" aria-label={`Delete ${employee.name}`} disabled={directory.busy} onClick={() => setDeleting(employee)}>Delete</button>
              </div></td>
            </tr>)}</tbody>
          </table>
        </div>}
        {!directory.loading && !directory.visibleEmployees.length && <p className="spk-empty">No employees match your search.</p>}
        <div className="spk-toolbar">
          <span className="spk-muted">{directory.totalMatches} matching employees · Page {directory.currentPage} of {directory.pageCount}</span>
          <nav aria-label="Directory pagination" className="spk-pager">
            <button type="button" className="spk-btn spk-btn--small" disabled={directory.currentPage === 1 || directory.loading} onClick={() => directory.setPage(directory.currentPage - 1)}>Previous</button>
            <button type="button" className="spk-btn spk-btn--small" disabled={directory.currentPage === directory.pageCount || directory.loading} onClick={() => directory.setPage(directory.currentPage + 1)}>Next</button>
          </nav>
        </div>
      </section>
      <section className="spk-grid" aria-label="About this example">
        <div><p className="spk-eyebrow">How this pattern works</p><h2>The stylesheet changes. The app does not.</h2>
          <p className="spk-muted">Every element uses a small set of spk- class names. Each theme styles those names in its own way. Shared React hooks manage filtering, paging, validation and saving through the same .NET API as the other demos.</p></div>
        <div><p className="spk-eyebrow">The .NET integration layer</p><h2>A little programming humor</h2>
          <p className="spk-muted">This request also goes through .NET. The server wraps JokeAPI and caches a safe-mode joke for five minutes.</p>
          <button type="button" className="spk-btn spk-btn--small" disabled={joke.loading} onClick={() => void joke.load()}>{joke.loading ? 'Loading…' : 'Load programming joke'}</button>
          {joke.text && <p role="status">{joke.text}</p>}{joke.error && <p role="alert">{joke.error}</p>}</div>
      </section>
    </main>
    <footer className="spk-footer"><span>UISampleSpark · A Make Bold Spark project</span><span>Educational sample · Data resets when the server restarts</span></footer>
    {editing !== undefined && <EmployeeEditor employee={editing} departments={directory.departments} busy={directory.busy} onSave={directory.save} onClose={() => setEditing(undefined)} />}
    {managingDepartments && <DepartmentManager directory={directory} onClose={() => setManagingDepartments(false)} />}
    {deleting && <DeleteDialog employee={deleting} busy={directory.busy} error={directory.error} onClose={() => setDeleting(null)}
      onConfirm={() => { void directory.remove(deleting).then(removed => { if (removed) setDeleting(null); }); }} />}
  </div>;
}
