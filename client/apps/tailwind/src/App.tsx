import { useEffect, useState } from 'react';
import type { Employee } from '@makeboldspark/core';
import { useColorMode, useDialog, useEmployeeDirectory, useJoke } from '@makeboldspark/react';
import { EmployeeEditor } from './EmployeeEditor';
import { DepartmentManager } from './DepartmentManager';

function DeleteDialog({ employee, busy, error, onConfirm, onClose }: {
  employee: Employee; busy: boolean; error: string; onConfirm: () => void; onClose: () => void;
}) {
  const ref = useDialog();
  return <dialog ref={ref} className="w-[min(30rem,calc(100%-2rem))] rounded-2xl border border-line bg-panel p-6 text-ink shadow-2xl backdrop:bg-black/60"
    aria-labelledby="delete-title" onClose={onClose} onCancel={event => { if (busy) event.preventDefault(); }}>
    <h2 id="delete-title" className="font-display text-2xl font-bold tracking-tight">Delete employee?</h2>
    <p className="mt-3 text-muted">Remove <strong className="text-ink">{employee.name}</strong> from the shared directory? This affects every demo.</p>
    {error && <p role="alert" className="mt-3 text-danger">{error}</p>}
    <div className="mt-6 flex justify-end gap-3">
      <button className="secondary-button" disabled={busy} onClick={onClose}>Cancel</button>
      <button className="primary-button" disabled={busy} onClick={onConfirm}>{busy ? 'Deleting…' : 'Delete employee'}</button>
    </div>
  </dialog>;
}

/** Tailwind card showcase, powered entirely by the shared .NET API and React hooks. */
export function App() {
  const directory = useEmployeeDirectory();
  const theme = useColorMode();
  const joke = useJoke();
  const [editing, setEditing] = useState<Employee | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<Employee | null>(null);
  const [managingDepartments, setManagingDepartments] = useState(false);
  useEffect(() => { document.documentElement.classList.toggle('dark', theme.mode === 'dark'); }, [theme.mode]);

  return <>
    <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-10 focus:rounded-lg focus:bg-panel focus:p-4">Skip to directory</a>
    <header className="border-b border-line bg-panel">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4 lg:px-10">
        <a href="/" className="flex items-center gap-3 font-display text-xl font-bold tracking-tight"><img src="/images/brand/logo-mark.svg" width="40" height="22" alt="" /><span>UISample<span className="text-brand">Spark</span></span></a>
        <nav aria-label="Demo navigation" className="flex flex-wrap items-center gap-1 text-sm">
          <a href="/react/bootstrap/" className="rounded-lg px-3 py-2 text-muted hover:bg-soft">Bootstrap</a>
          <a href="/react/tailwind/" aria-current="page" className="rounded-lg bg-brand-soft px-3 py-2 font-semibold text-brand">Tailwind</a>
          <a href="/EmployeeReact" className="rounded-lg px-3 py-2 text-muted hover:bg-soft">React basics</a>
          <button className="secondary-button ml-2" aria-pressed={theme.mode === 'dark'} onClick={theme.toggleMode}>{theme.mode === 'dark' ? 'Light mode' : 'Dark mode'}</button>
        </nav>
      </div>
    </header>
    <main id="main" className="mx-auto max-w-7xl px-6 pb-12 lg:px-10">
      <section className="grid gap-8 py-10 lg:grid-cols-[1.6fr_1fr] lg:items-center lg:py-14">
        <div><p className="mb-4 text-[.68rem] font-bold tracking-[.18em] text-brand">ONE DIRECTORY. TWO DESIGN SYSTEMS.</p>
          <h1 className="font-display text-4xl leading-[1.12] font-bold tracking-[-.045em] sm:text-5xl">People first.<br /><span className="text-brand">Every detail considered.</span></h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-muted">An employee directory built with React and Tailwind CSS. The same people and workflows, composed with utilities and semantic design tokens.</p>
        </div>
        <div className="rounded-2xl border border-line bg-panel p-6">
          <div className="mb-5 flex items-center gap-3"><span className="grid size-12 place-items-center rounded-xl bg-brand-soft text-2xl font-bold text-brand" aria-hidden="true">≈</span>
            <div><strong className="block">React + Tailwind CSS 4</strong><span className="text-sm text-muted">Utilities · semantic tokens · card layouts</span></div></div>
          <div className="grid grid-cols-3 gap-3 border-t border-line pt-5">
            <div><strong className="block text-2xl font-bold">{directory.employees.length}</strong><span className="text-xs text-muted">People</span></div>
            <div><strong className="block text-2xl font-bold">{directory.departments.length}</strong><span className="text-xs text-muted">Departments</span></div>
            <div><strong className="block text-2xl font-bold">One</strong><span className="text-xs text-muted">Shared API</span></div>
          </div>
        </div>
      </section>
      <section aria-labelledby="directory-title">
        <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
          <div><p className="mb-1 text-[.65rem] font-bold tracking-[.18em] text-brand">THE TEAM</p>
            <h2 id="directory-title" className="font-display text-2xl font-bold tracking-tight">Employee directory</h2></div>
          <div className="flex flex-wrap gap-2"><button className="secondary-button" aria-label="Manage departments" disabled={directory.loading || directory.busy} onClick={() => setManagingDepartments(true)}>Departments</button>
            <button className="primary-button" disabled={directory.loading || directory.busy || !directory.departments.length} onClick={() => setEditing(null)}>+ Add employee</button></div>
        </div>
        <div className="mb-6 grid gap-3 rounded-xl border border-line bg-panel p-4 md:grid-cols-[1fr_15rem_auto] md:items-end">
          <div><label htmlFor="search" className="text-xs font-semibold text-muted">Search directory</label>
            <input id="search" type="search" className="mt-1.5 w-full rounded-lg border border-line bg-page px-3 py-2.5 outline-none focus:border-brand focus:ring-2 focus:ring-brand/20"
              placeholder="Name, department, or location…" value={directory.query} onChange={event => directory.setQuery(event.target.value)} /></div>
          <div><label htmlFor="filter-department" className="text-xs font-semibold text-muted">Department filter</label>
            <select id="filter-department" className="mt-1.5 w-full rounded-lg border border-line bg-page px-3 py-2.5 outline-none focus:border-brand focus:ring-2 focus:ring-brand/20"
              value={directory.department} onChange={event => directory.setDepartment(event.target.value)}>
              <option value="">All departments</option>{directory.departments.map(team => <option key={team.id} value={team.id}>{team.name}</option>)}
            </select></div>
          <button className="secondary-button py-2.5" disabled={directory.loading || directory.busy} onClick={directory.refresh}>Refresh</button>
        </div>
        {directory.notice && <p role="status" className="mb-4 rounded-lg border border-success/40 bg-panel px-4 py-3 text-success">{directory.notice}</p>}
        {directory.error && !deleting && <div role="alert" className="mb-4 rounded-lg border border-danger bg-panel p-4 text-danger">{directory.error}
          <button className="ml-3 underline" onClick={directory.refresh}>Try again</button></div>}
        {directory.loading ? <p role="status" className="py-16 text-center text-muted">Loading the directory…</p> :
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {directory.visibleEmployees.map(employee => <article key={employee.id} className="group flex flex-col rounded-xl border border-line bg-panel p-5 transition-shadow hover:shadow-md" aria-label={employee.name}>
              <div className="mb-4 flex items-start justify-between gap-3"><span className="grid size-12 place-items-center rounded-xl bg-brand-soft font-bold text-brand" aria-hidden="true">{employee.name.split(' ').map(word => word[0]).slice(0, 2).join('')}</span>
                <span className="rounded-full bg-soft px-2.5 py-1 text-[.65rem] font-semibold">{employee.departmentName || 'Unassigned'}</span></div>
              <h3 className="text-lg leading-snug font-bold">{employee.name}</h3><p className="mt-1 text-xs text-muted">Employee #{employee.id}</p>
              <dl className="my-5 grid grid-cols-[auto_1fr] gap-x-3 gap-y-2 text-sm"><dt className="text-muted">Location</dt><dd className="text-right">{employee.state}, {employee.country}</dd><dt className="text-muted">Age</dt><dd className="text-right">{employee.age}</dd></dl>
              <div className="mt-auto flex justify-between gap-2 border-t border-line pt-4">
                <button className="rounded px-2 py-1 text-sm font-semibold text-brand hover:bg-brand-soft" disabled={directory.busy} aria-label={`Edit ${employee.name}`} onClick={() => setEditing(employee)}>Edit details ↗</button>
                <button className="rounded px-2 py-1 text-sm text-muted hover:bg-soft hover:text-danger" disabled={directory.busy} aria-label={`Delete ${employee.name}`} onClick={() => setDeleting(employee)}>Delete</button>
              </div>
            </article>)}
          </div>}
        {!directory.loading && !directory.visibleEmployees.length && <p className="rounded-xl border border-dashed border-line p-12 text-center text-muted">No employees match your search.</p>}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
          <span className="text-sm text-muted">{directory.totalMatches} matching employees · Page {directory.currentPage} of {directory.pageCount}</span>
          <nav aria-label="Directory pagination" className="flex gap-2"><button className="secondary-button" disabled={directory.currentPage === 1 || directory.loading} onClick={() => directory.setPage(directory.currentPage - 1)}>Previous</button>
            <button className="secondary-button" disabled={directory.currentPage === directory.pageCount || directory.loading} onClick={() => directory.setPage(directory.currentPage + 1)}>Next</button></nav>
        </div>
      </section>
      <section className="mt-12 grid gap-8 border-t border-line pt-8 lg:grid-cols-[1.4fr_1fr]" aria-label="About this example">
        <div><p className="mb-3 text-[.65rem] font-bold tracking-[.18em] text-brand">HOW THIS PATTERN WORKS</p>
          <h2 className="font-display text-xl font-bold tracking-tight">One foundation. Room for a different expression.</h2>
          <p className="mt-3 leading-relaxed text-muted">Tailwind utilities and semantic tokens compose this card layout. Shared React hooks manage filtering, pagination, validation, and mutations. Employee reads and writes, and department lookups, use the same .NET API as the other demos.</p>
          <a href="/react/bootstrap/" className="mt-4 inline-block text-sm font-semibold text-brand hover:underline">See the Bootstrap interpretation →</a></div>
        <div className="rounded-xl bg-soft p-6"><p className="text-[.65rem] font-bold tracking-[.18em] text-brand">THE .NET INTEGRATION LAYER</p>
          <h2 className="mt-3 text-lg font-bold">A little programming humor</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted">This request also goes through .NET. The server wraps JokeAPI and caches a safe-mode joke for five minutes.</p>
          <button className="secondary-button mt-4" disabled={joke.loading} onClick={() => void joke.load()}>{joke.loading ? 'Loading…' : 'Load programming joke'}</button>
          {joke.text && <p role="status" className="mt-4 text-sm">{joke.text}</p>}{joke.error && <p role="alert" className="mt-4 text-sm text-danger">{joke.error}</p>}
        </div>
      </section>
    </main>
    <footer className="mx-auto flex max-w-7xl flex-wrap justify-between gap-3 border-t border-line px-6 py-6 text-xs text-muted lg:px-10"><span>UISampleSpark · A Make Bold Spark project</span><span>Educational sample · Data resets when the server restarts</span></footer>
    {editing !== undefined && <EmployeeEditor employee={editing} departments={directory.departments} busy={directory.busy} onSave={directory.save} onClose={() => setEditing(undefined)} />}
    {managingDepartments && <DepartmentManager directory={directory} onClose={() => setManagingDepartments(false)} />}
    {deleting && <DeleteDialog employee={deleting} busy={directory.busy} error={directory.error} onClose={() => setDeleting(null)}
      onConfirm={() => { void directory.remove(deleting).then(removed => { if (removed) setDeleting(null); }); }} />}
  </>;
}
