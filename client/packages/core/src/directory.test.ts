import { describe, expect, it, vi } from 'vitest';
import { createDirectoryClient, EmployeeDraftSchema, type Employee } from './directory';

const employee: Employee = { id: 12, name: 'Ada', age: 31, state: 'TX', country: 'USA', department: 2, departmentName: 'IT', gender: 2 };
const draft = { name: ' Ada ', age: 31, state: ' TX ', country: ' USA ', department: 2, gender: 2 };
const response = (data: unknown) => new Response(JSON.stringify(data));

describe('directory client', () => {
  it('routes department CRUD through .NET and preserves mutation failures', async () => {
    const team = { id: 7, name: 'Engineering', description: '' };
    const send = vi.fn<typeof fetch>().mockResolvedValueOnce(response(team))
      .mockResolvedValueOnce(response(team)).mockResolvedValueOnce(response({ success: true }))
      .mockResolvedValueOnce(response({ success: false, message: 'Department still in use.' }));
    const client = createDirectoryClient({ fetchImpl: send });
    expect(await client.saveDepartment(team)).toEqual(team);
    expect(await client.saveDepartment(team, team)).toEqual(team);
    await client.removeDepartment(7);
    await expect(client.removeDepartment(7)).rejects.toThrow('Department still in use.');
    expect(send.mock.calls.map(([url, init]) => [url, init?.method])).toEqual([
      ['/api/department', 'POST'], ['/api/department/7', 'PUT'],
      ['/api/department/7', 'DELETE'], ['/api/department/7', 'DELETE'],
    ]);
  });

  it('reads employees and departments from .NET, caches in memory, and invalidates explicitly', async () => {
    const send = vi.fn<typeof fetch>().mockImplementation(async input =>
      response(String(input).startsWith('/api/department') ? [{ id: 2, name: 'IT' }] : [employee]));
    const client = createDirectoryClient({ fetchImpl: send });
    expect(await client.listEmployees()).toEqual([employee]);
    expect(await client.listEmployees()).toEqual([employee]);
    expect(send).toHaveBeenCalledTimes(1);
    expect(await client.listDepartments()).toEqual([{ id: 2, name: 'IT' }]);
    client.invalidate();
    await client.listEmployees();
    expect(send).toHaveBeenCalledTimes(3);
    expect(send.mock.calls.every(([path]) => String(path).startsWith('/api/'))).toBe(true);
  });

  it('loads additional server pages before applying client filtering', async () => {
    const send = vi.fn<typeof fetch>().mockResolvedValueOnce(response(Array.from({ length: 5000 }, () => employee)))
      .mockResolvedValueOnce(response([{ ...employee, id: 13 }]));
    const client = createDirectoryClient({ fetchImpl: send });
    expect(await client.listEmployees()).toHaveLength(5001);
    expect(send.mock.calls[1]?.[0]).toBe('/api/employee?PageNumber=2&PageSize=5000');
  });

  it('creates, updates, and deletes using the canonical server records', async () => {
    const send = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(response(employee))
      .mockResolvedValueOnce(response({ success: true, resource: { ...employee, name: 'Updated' } }))
      .mockResolvedValueOnce(response({ success: true, resource: null }));
    const client = createDirectoryClient({ fetchImpl: send });
    expect(await client.save(draft)).toEqual(employee);
    const body = JSON.parse(send.mock.calls[0]?.[1]?.body as string) as Record<string, unknown>;
    expect(body).toMatchObject({ name: 'Ada', state: 'TX', id: 0 });
    expect((await client.save(draft, employee)).name).toBe('Updated');
    await client.remove(employee.id);
    expect(send.mock.calls.map(([, init]) => init?.method)).toEqual(['POST', 'PUT', 'DELETE']);
  });

  it('propagates legacy operation failures and missing saved records', async () => {
    const send = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(response({ success: false, message: 'Save failed.' }))
      .mockResolvedValueOnce(response({ success: true, resource: null }))
      .mockResolvedValueOnce(response({ success: false, message: 'Delete failed.' }));
    const client = createDirectoryClient({ fetchImpl: send });
    await expect(client.save(draft, employee)).rejects.toThrow('Save failed.');
    await expect(client.save(draft, employee)).rejects.toThrow('did not return');
    await expect(client.remove(12)).rejects.toThrow('Delete failed.');
  });

  it('validates required fields and whole-number adult ages before making requests', () => {
    expect(EmployeeDraftSchema.safeParse({ ...draft, name: ' ', department: 0, age: 17 }).success).toBe(false);
    expect(EmployeeDraftSchema.safeParse({ ...draft, age: 18.5 }).success).toBe(false);
    expect(EmployeeDraftSchema.parse(draft).name).toBe('Ada');
  });
});
