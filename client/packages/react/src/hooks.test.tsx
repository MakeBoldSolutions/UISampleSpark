import { act, cleanup, render, renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { FormEvent } from 'react';
import { ApiError, type DirectoryClient, type Employee } from '@makeboldspark/core';
import { useEmployeeDirectory } from './useEmployeeDirectory';
import { useEmployeeEditor } from './useEmployeeEditor';
import { useDialog } from './useDialog';
import { useColorMode } from './useColorMode';
import { useJoke } from './useJoke';
import { useDepartmentManager } from './useDepartmentManager';

const person: Employee = { id: 1, name: 'Ada', age: 31, department: 2, departmentName: 'IT', state: 'TX', country: 'USA', gender: 2 };
function client(): DirectoryClient {
  return {
    listEmployees: vi.fn().mockResolvedValue(Array.from({ length: 10 }, (_, index) => ({ ...person, id: index + 1, name: `Person ${index}`, department: index < 5 ? 2 : 1 }))),
    listDepartments: vi.fn().mockResolvedValue([{ id: 0, name: 'Unknown' }, { id: 2, name: 'IT' }, { id: 1, name: 'HR' }]),
    save: vi.fn().mockResolvedValue(person), remove: vi.fn().mockResolvedValue(undefined), invalidate: vi.fn(),
    saveDepartment: vi.fn().mockResolvedValue({ id: 2, name: 'Engineering', description: '' }),
    removeDepartment: vi.fn().mockResolvedValue(undefined),
  };
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('shared React behavior', () => {
  it('keeps department changes and employee labels synchronized with server records', async () => {
    const service = client();
    const { result } = renderHook(() => useEmployeeDirectory(service));
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(() => result.current.saveDepartment({ name: 'Engineering', description: '' }, { id: 2, name: 'IT' }));
    expect(result.current.departments.find(team => team.id === 2)?.name).toBe('Engineering');
    expect(result.current.employees.find(employee => employee.department === 2)?.departmentName).toBe('Engineering');
    vi.mocked(service.saveDepartment).mockResolvedValueOnce({ id: 7, name: 'New team', description: '' });
    await act(() => result.current.saveDepartment({ name: 'New team', description: '' }));
    expect(result.current.departments).toHaveLength(3);
    act(() => result.current.setDepartment('7'));
    await act(() => result.current.removeDepartment({ id: 7, name: 'New team' }));
    expect(result.current.department).toBe('');
    expect(result.current.departments).toHaveLength(2);
  });

  it('shares department validation, editing, confirmation, and provider errors', async () => {
    const operations = { saveDepartment: vi.fn().mockResolvedValue(undefined), removeDepartment: vi.fn().mockResolvedValue(undefined) };
    const event = { preventDefault: vi.fn() } as unknown as FormEvent;
    const { result } = renderHook(() => useDepartmentManager(operations));
    await act(() => result.current.save(event));
    expect(result.current.error).toContain('name is required');
    act(() => {
      result.current.edit({ id: 7, name: 'Team', description: 'Description' });
      result.current.setField('name', 'Updated team');
    });
    operations.saveDepartment.mockRejectedValueOnce(new Error('Duplicate name.'));
    await act(() => result.current.save(event));
    expect(result.current.error).toBe('Duplicate name.');
    await act(() => result.current.save(event));
    expect(result.current.notice).toBe('Department saved.');
    await act(() => result.current.confirmDelete());
    expect(operations.removeDepartment).not.toHaveBeenCalled();
    act(() => result.current.setPendingDelete({ id: 7, name: 'Updated team' }));
    operations.removeDepartment.mockRejectedValueOnce(new Error('Assigned employees.'));
    await act(() => result.current.confirmDelete());
    expect(result.current.error).toBe('Assigned employees.');
    await act(() => result.current.confirmDelete());
    expect(result.current.notice).toBe('Department deleted.');
  });

  it('loads, filters, paginates, and refreshes the same data for either presentation', async () => {
    const service = client();
    const { result } = renderHook(() => useEmployeeDirectory(service));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.visibleEmployees).toHaveLength(8);
    expect(result.current.departments).toHaveLength(2);
    act(() => result.current.setPage(2));
    expect(result.current.visibleEmployees).toHaveLength(2);
    act(() => result.current.setDepartment('2'));
    expect(result.current.currentPage).toBe(1);
    expect(result.current.totalMatches).toBe(5);
    act(() => result.current.setQuery('Person 3'));
    expect(result.current.visibleEmployees[0]?.id).toBe(4);
    act(() => result.current.refresh());
    await waitFor(() => expect(service.listEmployees).toHaveBeenCalledTimes(2));
    expect(service.invalidate).toHaveBeenCalledOnce();
  });

  it('updates the view only after successful .NET mutations and reports deletion failures', async () => {
    const service = client();
    const { result } = renderHook(() => useEmployeeDirectory(service));
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(() => result.current.save({ ...person }, person));
    expect(result.current.employees[0]?.name).toBe('Ada');
    expect(result.current.notice).toBe('Employee updated.');
    await act(() => result.current.save({ ...person }));
    expect(result.current.employees).toHaveLength(11);
    expect(result.current.notice).toBe('Employee created.');
    await act(() => result.current.remove(person));
    expect(result.current.employees.every(item => item.id !== 1)).toBe(true);
    vi.mocked(service.remove).mockRejectedValueOnce(new Error('Server refused deletion.'));
    await act(() => result.current.remove(person));
    expect(result.current.error).toBe('Server refused deletion.');
    expect(result.current.busy).toBe(false);
  });

  it('reports load failures and cancels reads when unmounted', async () => {
    const service = client();
    vi.mocked(service.listEmployees).mockRejectedValueOnce(new Error('Directory unavailable.'));
    const { result, unmount } = renderHook(() => useEmployeeDirectory(service));
    await waitFor(() => expect(result.current.error).toBe('Directory unavailable.'));
    const signal = vi.mocked(service.listEmployees).mock.calls[0]?.[0];
    unmount();
    expect(signal?.aborted).toBe(true);
  });

  it('shares form validation and keeps server errors visible in the editor', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const close = vi.fn();
    const event = { preventDefault: vi.fn() } as unknown as FormEvent;
    const { result } = renderHook(() => useEmployeeEditor(null, save, close));
    await act(() => result.current.submit(event));
    expect(result.current.errors.name).toBe('Name is required.');
    expect(save).not.toHaveBeenCalled();
    act(() => {
      result.current.setField('name', 'Ada');
      result.current.setField('state', 'TX');
      result.current.setField('country', 'USA');
      result.current.setField('department', 2);
    });
    save.mockRejectedValueOnce(new ApiError(400, 'Server validation failed.'));
    await act(() => result.current.submit(event));
    expect(result.current.error).toBe('Server validation failed.');
    expect(close).not.toHaveBeenCalled();
    await act(() => result.current.submit(event));
    expect(close).toHaveBeenCalledOnce();
  });

  it('initializes edits from a server record', () => {
    const { result } = renderHook(() => useEmployeeEditor(person, vi.fn(), vi.fn()));
    expect(result.current.draft).toMatchObject({ name: 'Ada', age: 31, gender: 2 });
  });

  it('uses native modal focus behavior', () => {
    const showModal = vi.fn();
    Object.defineProperty(HTMLDialogElement.prototype, 'showModal', { configurable: true, value: showModal });
    Object.defineProperty(HTMLDialogElement.prototype, 'close', { configurable: true, value: vi.fn() });
    function Dialog() { return <dialog ref={useDialog()} />; }
    render(<Dialog />);
    expect(showModal).toHaveBeenCalledOnce();
  });

  it('persists the shared host color preference and falls back to system preference', () => {
    localStorage.setItem('mbs-theme', 'dark');
    const { result } = renderHook(() => useColorMode());
    expect(result.current.mode).toBe('dark');
    act(() => result.current.toggleMode());
    expect(localStorage.getItem('mbs-theme')).toBe('light');
    act(() => result.current.toggleMode());
    expect(result.current.mode).toBe('dark');
    localStorage.removeItem('mbs-theme');
    vi.stubGlobal('matchMedia', () => ({ matches: false }));
    expect(renderHook(() => useColorMode()).result.current.mode).toBe('light');
  });

  it('requests jokes only through .NET and exposes upstream failures', async () => {
    const send = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(JSON.stringify({ text: 'Test joke.', category: 'Programming' })))
      .mockResolvedValueOnce(new Response(JSON.stringify({ title: 'Unavailable' }), { status: 502 }));
    vi.stubGlobal('fetch', send);
    const { result } = renderHook(() => useJoke());
    await act(() => result.current.load());
    expect(result.current.text).toBe('Test joke.');
    expect(send.mock.calls[0]?.[0]).toBe('/api/integrations/joke');
    await act(() => result.current.load());
    expect(result.current.error).toContain('unavailable');
    expect(result.current.loading).toBe(false);
  });
});
