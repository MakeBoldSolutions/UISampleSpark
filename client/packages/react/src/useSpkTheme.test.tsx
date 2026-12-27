import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, expect, test } from 'vitest';
import { useSpkTheme } from './useSpkTheme';

const themes = [
  { id: 'one', name: 'One', framework: 'Bootstrap', href: '/one.css' },
  { id: 'two', name: 'Two', framework: 'Tailwind', href: '/two.css' },
];

beforeEach(() => {
  document.head.innerHTML = `<link id="spk-theme" data-theme="one" href="/one.css">
    <script id="spk-themes" type="application/json">${JSON.stringify(themes)}</script>`;
  history.replaceState(null, '', '/react/?theme=one&page=2');
});
afterEach(() => { document.head.innerHTML = ''; });

const pending = () => document.querySelector<HTMLLinkElement>('link[data-pending]')!;

test('keeps the old theme until the new one loads, then remembers it', () => {
  const { result } = renderHook(() => useSpkTheme());
  expect(result.current.current).toBe('one');
  act(() => result.current.setTheme('two'));
  expect(result.current.current).toBe('one');
  expect(document.querySelectorAll('link')).toHaveLength(2);
  act(() => { pending().onload!(new Event('load')); });
  expect(result.current.current).toBe('two');
  expect(document.querySelectorAll('link')).toHaveLength(1);
  expect(document.getElementById('spk-theme')?.dataset.theme).toBe('two');
  expect(document.cookie).toContain('spk-theme=two');
  expect(location.search).toBe('?page=2');
});

test('keeps the old theme when the new one fails, and ignores unknown names', () => {
  const { result } = renderHook(() => useSpkTheme());
  act(() => result.current.setTheme('missing'));
  expect(pending()).toBeNull();
  act(() => result.current.setTheme('two'));
  act(() => { (pending().onerror as () => void)(); });
  expect(result.current.current).toBe('one');
  expect(result.current.error).toContain('Two');
  expect(document.querySelectorAll('link')).toHaveLength(1);
});
