import { useEffect, useState } from 'react';

type ColorMode = 'light' | 'dark';
const key = 'mbs-theme';

function initialMode(): ColorMode {
  try {
    const stored = localStorage.getItem(key);
    if (stored === 'light' || stored === 'dark') return stored;
  } catch { /* Fall back to the system preference when storage is disabled. */ }
  return globalThis.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

/** Shares the host's intentional color preference; each app applies its own theme adapter. */
export function useColorMode() {
  const [mode, setMode] = useState<ColorMode>(initialMode);
  useEffect(() => {
    try { localStorage.setItem(key, mode); } catch { /* Theme switching still works without storage. */ }
  }, [mode]);
  return { mode, toggleMode: () => setMode(value => value === 'light' ? 'dark' : 'light') };
}
