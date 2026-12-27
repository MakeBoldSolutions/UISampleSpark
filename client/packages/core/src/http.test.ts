import { describe, expect, it, vi } from 'vitest';
import { z } from 'zod';
import { ApiError, createApiClient } from './http';

const schema = z.object({ name: z.string() });
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

describe('same-origin API client', () => {
  it('uses credentials only for the .NET origin and validates JSON', async () => {
    const send = vi.fn<typeof fetch>().mockResolvedValue(json({ name: 'Server value' }));
    const request = createApiClient({ fetchImpl: send });
    await expect(request('/api/employee', schema, { method: 'POST', body: { name: 'Draft' } }))
      .resolves.toEqual({ name: 'Server value' });
    expect(send).toHaveBeenCalledWith('/api/employee', expect.objectContaining({
      credentials: 'same-origin', method: 'POST', body: '{"name":"Draft"}',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    }));
    await expect(request('https://provider.example/api', schema)).rejects.toThrow(ApiError);
    await expect(request('/api/\\other', schema)).rejects.toThrow(ApiError);
    expect(send).toHaveBeenCalledTimes(1);
  });

  it('normalizes ProblemDetails, legacy errors, and non-JSON errors without leaking server failures', async () => {
    const send = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(json({ detail: 'Name is required.' }, 400))
      .mockResolvedValueOnce(json({ error: 'Department not found.' }, 400))
      .mockResolvedValueOnce(new Response('', { status: 401 }))
      .mockResolvedValueOnce(json({ detail: 'upstream credential' }, 502));
    const request = createApiClient({ fetchImpl: send });
    await expect(request('/api/employee', schema)).rejects.toMatchObject({ status: 400, message: 'Name is required.' });
    await expect(request('/api/employee', schema)).rejects.toThrow('Department not found.');
    await expect(request('/api/employee', schema)).rejects.toMatchObject({ status: 401 });
    await expect(request('/api/employee', schema)).rejects.toThrow('The service is unavailable.');
  });

  it('rejects malformed JSON and unexpected success contracts', async () => {
    const send = vi.fn<typeof fetch>().mockResolvedValueOnce(new Response('invalid'))
      .mockResolvedValueOnce(json({ different: true })).mockRejectedValueOnce(new TypeError('Failed to fetch'));
    const request = createApiClient({ fetchImpl: send });
    await expect(request('/api/employee', schema)).rejects.toMatchObject({ status: 502 });
    await expect(request('/api/employee', schema)).rejects.toMatchObject({ status: 502 });
    await expect(request('/api/employee', schema)).rejects.toMatchObject({ status: 0 });
  });

  it('bounds slow requests and preserves caller cancellation', async () => {
    const send = vi.fn<typeof fetch>().mockImplementation((_url, init) => new Promise((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')));
    }));
    const request = createApiClient({ fetchImpl: send, timeoutMs: 5 });
    await expect(request('/api/employee', schema)).rejects.toMatchObject({ status: 408 });
    const controller = new AbortController();
    const pending = request('/api/employee', schema, { signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' });
  });
});
