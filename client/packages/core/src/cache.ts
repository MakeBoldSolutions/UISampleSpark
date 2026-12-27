/** Minimal storage contract; callers decide whether data belongs in memory or browser storage. */
export interface CacheStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** Creates a versioned, namespaced cache that only removes keys it owns. */
export function createCache(namespace: string, storage?: CacheStorage, now = Date.now) {
  const memory = new Map<string, string>();
  const store = storage ?? {
    getItem: (key: string) => memory.get(key) ?? null,
    setItem: (key: string, value: string) => { memory.set(key, value); },
    removeItem: (key: string) => { memory.delete(key); },
  };
  const keyFor = (key: string) => `uisamplespark:${namespace}:v1:${key}`;
  return {
    get(key: string): unknown {
      try {
        const raw = store.getItem(keyFor(key));
        if (!raw) return null;
        const entry: unknown = JSON.parse(raw);
        if (!entry || typeof entry !== 'object' || !('expires' in entry) ||
            typeof entry.expires !== 'number' || entry.expires <= now() || !('data' in entry)) {
          store.removeItem(keyFor(key));
          return null;
        }
        return entry.data;
      } catch { return null; }
    },
    set(key: string, data: unknown, ttlMs: number): void {
      try { store.setItem(keyFor(key), JSON.stringify({ data, expires: now() + ttlMs })); }
      catch { /* A storage failure must not prevent a successful request from rendering. */ }
    },
    remove(key: string): void {
      try { store.removeItem(keyFor(key)); } catch { /* Storage can be disabled by the browser. */ }
    },
  };
}
