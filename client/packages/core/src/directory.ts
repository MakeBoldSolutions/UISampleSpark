import { z } from 'zod';
import { createApiClient, ApiError, type ApiClientOptions } from './http';
import { createCache } from './cache';

/** Shared employee form validation; the .NET API remains the authority on saved data. */
export const EmployeeDraftSchema = z.object({
  name: z.string().trim().min(1, 'Name is required.'),
  age: z.number().int('Age must be a whole number.').min(18, 'Employees must be at least 18.'),
  state: z.string().trim().min(1, 'State is required.'),
  country: z.string().trim().min(1, 'Country is required.'),
  department: z.number().int().positive('Choose a department.'),
  gender: z.number().int().min(0).max(2).default(2),
});

/** Editable employee fields shared across design systems. */
export type EmployeeDraft = z.infer<typeof EmployeeDraftSchema>;

/** Existing .NET EmployeeDto wire contract. */
export const EmployeeSchema = z.object({
  id: z.number().int().positive(), name: z.string(), age: z.number(),
  state: z.string(), country: z.string(), department: z.number().int(),
  departmentName: z.string().nullable().optional(), gender: z.number().default(2),
  profile_picture: z.string().nullable().optional(),
});

/** Employee record returned by the .NET API. */
export type Employee = z.infer<typeof EmployeeSchema>;

/** Existing .NET DepartmentDto wire contract. */
export const DepartmentSchema = z.object({
  id: z.number().int(), name: z.string(), description: z.string().nullable().optional(),
});

/** Department returned by the .NET API. */
export type Department = z.infer<typeof DepartmentSchema>;

/** Shared validation for department creation and editing. */
export const DepartmentDraftSchema = z.object({
  name: z.string().trim().min(1, 'Department name is required.').max(100),
  description: z.string().trim().max(500),
});

/** Editable department fields. */
export type DepartmentDraft = z.infer<typeof DepartmentDraftSchema>;

const EmployeesSchema = z.array(EmployeeSchema);
const DepartmentsSchema = z.array(DepartmentSchema);
const OperationSchema = z.object({
  success: z.boolean(), message: z.string().optional(), resource: EmployeeSchema.nullish(),
});

/** Creates the shared directory client. All reads and writes go through the .NET API. */
export function createDirectoryClient(options: ApiClientOptions = {}) {
  const request = createApiClient(options);
  // Employee data stays in memory; it is never persisted to localStorage.
  const cache = createCache('directory');
  return {
    async listEmployees(signal?: AbortSignal): Promise<Employee[]> {
      const cached = EmployeesSchema.safeParse(cache.get('employees'));
      if (cached.success) return cached.data;
      const all: Employee[] = [];
      const pageSize = 5000;
      for (let page = 1; ; page++) {
        const batch = await request(`/api/employee?PageNumber=${page}&PageSize=${pageSize}`, EmployeesSchema, { signal });
        all.push(...batch);
        if (batch.length < pageSize) break;
      }
      cache.set('employees', all, 30_000);
      return all;
    },
    async listDepartments(signal?: AbortSignal): Promise<Department[]> {
      return request('/api/department?includeEmployees=false', DepartmentsSchema, { signal });
    },
    async saveDepartment(draft: DepartmentDraft, department?: Department): Promise<Department> {
      const body = DepartmentDraftSchema.parse(draft);
      const saved = await request(department ? `/api/department/${department.id}` : '/api/department',
        DepartmentSchema, { method: department ? 'PUT' : 'POST', body });
      cache.remove('employees');
      return saved;
    },
    async removeDepartment(id: number): Promise<void> {
      const result = await request(`/api/department/${id}`, z.object({ success: z.boolean(), message: z.string().optional() }), { method: 'DELETE' });
      if (!result.success) throw new ApiError(400, result.message ?? 'Unable to delete department.');
      cache.remove('employees');
    },
    async save(draft: EmployeeDraft, employee?: Employee): Promise<Employee> {
      const values = EmployeeDraftSchema.parse(draft);
      const body = { ...values, id: employee?.id ?? 0, profile_picture: employee?.profile_picture ?? null };
      let saved: Employee;
      if (employee) {
        const result = await request(`/api/employee/${employee.id}`, OperationSchema, { method: 'PUT', body });
        if (!result.success) throw new ApiError(400, result.message ?? 'Unable to save employee.');
        if (!result.resource) throw new ApiError(502, 'The server did not return the saved employee.');
        saved = result.resource;
      } else {
        saved = await request('/api/employee', EmployeeSchema, { method: 'POST', body });
      }
      cache.remove('employees');
      return saved;
    },
    async remove(id: number): Promise<void> {
      const result = await request(`/api/employee/${id}`, OperationSchema, { method: 'DELETE' });
      if (!result.success) throw new ApiError(400, result.message ?? 'Unable to delete employee.');
      cache.remove('employees');
    },
    invalidate(): void { cache.remove('employees'); },
  };
}

/** The directory service contract consumed by shared React hooks. */
export type DirectoryClient = ReturnType<typeof createDirectoryClient>;

/** Normalized contract exposed by the .NET third-party integration endpoint. */
export const JokeSchema = z.object({ text: z.string(), category: z.string() });
