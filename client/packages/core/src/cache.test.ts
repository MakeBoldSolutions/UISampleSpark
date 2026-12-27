import { describe, expect, it, vi } from 'vitest';
import { createCache, type CacheStorage } from './cache';

describe('namespaced cache', () => {
  it('expires entries at the boundary and only removes its own keys', () => {
    localStorage.clear();
    localStorage.setItem('another-app_v1', 'untouched');
    let time = 100;
    const cache = createCache('test', localStorage, () => time);
    cache.set('people', [1], 50);
    expect(cache.get('people')).toEqual([1]);
    expect(cache.get('missing')).toBeNull();
    time = 150;
    expect(cache.get('people')).toBeNull();
    expect(localStorage.getItem('another-app_v1')).toBe('untouched');
    cache.set('people', [2], 100);
    cache.remove('people');
    expect(cache.get('people')).toBeNull();
  });

  it('supports memory-only operation and rejects corrupt cache payloads', () => {
    const memory = createCache('memory');
    memory.set('key', 'value', 1000);
    expect(memory.get('key')).toBe('value');
    memory.remove('key');
    expect(memory.get('key')).toBeNull();
    const store: CacheStorage = {
      getItem: vi.fn().mockReturnValueOnce('invalid json').mockReturnValueOnce('{}'),
      setItem: vi.fn(), removeItem: vi.fn(),
    };
    const cache = createCache('corrupt', store);
    expect(cache.get('key')).toBeNull();
    expect(cache.get('key')).toBeNull();
    expect(store.removeItem).toHaveBeenCalledWith('uisamplespark:corrupt:v1:key');
  });

  it('tolerates disabled browser storage', () => {
    const fail = () => { throw new Error('Storage disabled'); };
    const cache = createCache('blocked', { getItem: fail, setItem: fail, removeItem: fail });
    expect(cache.get('key')).toBeNull();
    expect(() => cache.set('key', [], 100)).not.toThrow();
    expect(() => cache.remove('key')).not.toThrow();
  });
});
