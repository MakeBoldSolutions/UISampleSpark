import { useEffect, useState } from 'react';

/** A theme the server offers. Each one is a single stylesheet for the same spk- markup. */
export interface SpkTheme { id: string; name: string; framework: string; href: string; }

const linkId = 'spk-theme';

function readThemes(): SpkTheme[] {
  const text = document.getElementById('spk-themes')?.textContent;
  return text ? JSON.parse(text) as SpkTheme[] : [];
}

function remember(id: string) {
  document.cookie = `${linkId}=${encodeURIComponent(id)};path=/;max-age=31536000;samesite=lax`;
}

/** Reads the themes that the server put in the page, and swaps the stylesheet without a reload. */
export function useSpkTheme() {
  const [themes] = useState(readThemes);
  const [current, setCurrent] = useState(() => document.getElementById(linkId)?.dataset.theme ?? '');
  const [error, setError] = useState('');
  useEffect(() => { if (current) remember(current); }, [current]);

  function setTheme(id: string) {
    const theme = themes.find(item => item.id === id);
    const active = document.getElementById(linkId);
    if (!theme || !active || id === current) return;
    document.querySelectorAll('link[data-pending]').forEach(link => link.remove());
    setError('');
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = theme.href;
    link.dataset.theme = id;
    link.dataset.pending = '';
    // Keep the old theme until the new one is ready, so the page is never unstyled.
    link.onload = () => {
      active.remove();
      link.id = linkId;
      delete link.dataset.pending;
      setCurrent(id);
      const url = new URL(location.href);
      if (url.searchParams.has('theme')) {
        url.searchParams.delete('theme');
        history.replaceState(history.state, '', url);
      }
    };
    link.onerror = () => { link.remove(); setError(`The ${theme.name} theme could not be loaded.`); };
    active.after(link);
  }
  return { themes, current, setTheme, error };
}
