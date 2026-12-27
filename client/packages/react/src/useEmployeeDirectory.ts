import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  createDirectoryClient, type Department, type DepartmentDraft, type DirectoryClient, type Employee, type EmployeeDraft,
} from '@makeboldspark/core';

const defaultClient = createDirectoryClient();

/** Shared state and operations; presentation belongs to the consuming design system. */
export function useEmployeeDirectory(client: DirectoryClient = defaultClient) {
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [query, setQueryValue] = useState('');
  const [department, setDepartmentValue] = useState('');
  const [page, setPage] = useState(1);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError('');
    try {
      const [people, teams] = await Promise.all([
        client.listEmployees(signal), client.listDepartments(signal),
      ]);
      if (signal?.aborted) return;
      setEmployees(people);
      setDepartments(teams.filter(team => team.id > 0));
    } catch (cause) {
      if (!signal?.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load the directory.');
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const filtered = useMemo(() => employees.filter(employee =>
    (!department || employee.department === Number(department)) &&
    [employee.name, employee.state, employee.country, employee.departmentName ?? '']
      .join(' ').toLowerCase().includes(query.trim().toLowerCase()),
  ).sort((a, b) => a.name.localeCompare(b.name)), [employees, query, department]);
  const pageSize = 8;
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, pageCount);

  /** Saves through .NET and uses the server-returned record to update this view. */
  const save = async (draft: EmployeeDraft, employee?: Employee) => {
    setBusy(true);
    try {
      const saved = await client.save(draft, employee);
      setEmployees(previous => employee
        ? previous.map(item => item.id === saved.id ? saved : item)
        : [...previous, saved]);
      setNotice(employee ? 'Employee updated.' : 'Employee created.');
      setPage(1);
    } finally { setBusy(false); }
  };

  /** Deletes through .NET before removing the record from the view. */
  const remove = async (employee: Employee) => {
    setBusy(true);
    setError('');
    try {
      await client.remove(employee.id);
      setEmployees(previous => previous.filter(item => item.id !== employee.id));
      setNotice('Employee deleted.');
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to delete employee.');
      return false;
    } finally { setBusy(false); }
  };

  return {
    employees, departments, loading, busy, error, notice, query, department,
    currentPage, pageCount, totalMatches: filtered.length,
    visibleEmployees: filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize),
    setQuery: (value: string) => { setQueryValue(value); setPage(1); },
    setDepartment: (value: string) => { setDepartmentValue(value); setPage(1); },
    setPage, save, remove,
    saveDepartment: async (draft: DepartmentDraft, department?: Department) => {
      setBusy(true);
      try {
        const saved = await client.saveDepartment(draft, department);
        setDepartments(previous => (department
          ? previous.map(item => item.id === saved.id ? saved : item)
          : [...previous, saved]).sort((a, b) => a.name.localeCompare(b.name)));
        setEmployees(previous => previous.map(item => item.department === saved.id
          ? { ...item, departmentName: saved.name } : item));
        setNotice(department ? 'Department updated.' : 'Department created.');
      } finally { setBusy(false); }
    },
    removeDepartment: async (team: Department) => {
      setBusy(true);
      try {
        await client.removeDepartment(team.id);
        setDepartments(previous => previous.filter(item => item.id !== team.id));
        if (department === String(team.id)) setDepartmentValue('');
        setNotice('Department deleted.');
      } finally { setBusy(false); }
    },
    refresh: () => { client.invalidate(); void load(); },
  };
}
