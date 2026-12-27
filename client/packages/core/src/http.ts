import type { z } from 'zod';

/** A user-facing error normalized from HTTP, ProblemDetails, or response validation. */
export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

/** Dependencies and timeout policy for requests to the .NET API. */
export interface ApiClientOptions {
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
}

/** Creates a JSON client restricted to same-origin .NET API paths. */
export function createApiClient({ fetchImpl, timeoutMs = 10_000 }: ApiClientOptions = {}) {
  return async function request<T>(
    path: string, schema: z.ZodType<T>,
    options: { method?: 'GET' | 'POST' | 'PUT' | 'DELETE'; body?: unknown; signal?: AbortSignal } = {},
  ): Promise<T> {
    if (!path.startsWith('/api/') || path.includes('\\')) {
      throw new ApiError(400, 'Only same-origin .NET API paths are supported.');
    }
    const timeout = new AbortController();
    const timer = setTimeout(() => timeout.abort(), timeoutMs);
    const signal = options.signal
      ? AbortSignal.any([options.signal, timeout.signal])
      : timeout.signal;
    try {
      const response = await (fetchImpl ?? globalThis.fetch)(path, {
        method: options.method ?? 'GET',
        credentials: 'same-origin',
        signal,
        headers: { Accept: 'application/json', ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }) },
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
      });
      let json: unknown;
      try { json = await response.json(); }
      catch {
        if (response.ok) throw new ApiError(502, 'The server returned an unexpected response.');
      }
      if (!response.ok) {
        const problem = json && typeof json === 'object' ? json as Record<string, unknown> : {};
        const detail = problem.detail ?? problem.message ?? problem.error ?? problem.title;
        throw new ApiError(response.status,
          response.status >= 500 ? 'The service is unavailable. Please try again.' :
          typeof detail === 'string' ? detail : 'The request could not be completed.');
      }
      const parsed = schema.safeParse(json);
      if (!parsed.success) throw new ApiError(502, 'The server returned an unexpected response.');
      return parsed.data;
    } catch (error) {
      if (options.signal?.aborted) throw error;
      if (timeout.signal.aborted) throw new ApiError(408, 'The request timed out. Please try again.');
      if (error instanceof ApiError) throw error;
      throw new ApiError(0, 'Unable to reach the service. Please try again.');
    } finally {
      clearTimeout(timer);
    }
  };
}
