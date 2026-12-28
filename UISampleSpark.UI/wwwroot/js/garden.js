// Extras for the CSS Garden pages. Every page works without this file.
(function () {
  'use strict';

  // Light and dark, shared with the rest of the site.
  const root = document.documentElement;
  const toggle = document.querySelector('[data-mode-toggle]');
  function showMode() {
    const dark = root.getAttribute('data-bs-theme') === 'dark';
    toggle.textContent = dark ? 'Light mode' : 'Dark mode';
    toggle.setAttribute('aria-pressed', String(dark));
  }
  showMode();
  toggle.hidden = false;
  toggle.addEventListener('click', () => {
    const mode = root.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-bs-theme', mode);
    try { localStorage.setItem('mbs-theme', mode); } catch { /* The choice lasts for this page only. */ }
    showMode();
  });

  // Swap the stylesheet in place, so text typed in a form is kept. If it fails, let the server do it.
  const picker = document.querySelector('[data-theme-picker]');
  const select = picker.querySelector('select');
  select.addEventListener('change', () => {
    const id = select.value;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = select.selectedOptions[0].dataset.href;
    link.dataset.theme = id;
    link.onload = () => {
      if (select.value !== id) { link.remove(); return; } // Another theme was picked meanwhile.
      document.querySelectorAll('link[data-theme]').forEach(other => { if (other !== link) other.remove(); });
      link.id = 'spk-theme';
      document.cookie = `spk-theme=${encodeURIComponent(id)};path=/;max-age=31536000;samesite=lax`;
      const url = new URL(location.href);
      if (url.searchParams.has('theme')) {
        url.searchParams.delete('theme');
        history.replaceState(history.state, '', url);
      }
    };
    link.onerror = () => { link.remove(); picker.submit(); };
    document.head.append(link);
  });

  // Confirm deletes in a dialog instead of on a separate page.
  const dialog = document.getElementById('delete-dialog');
  if (dialog) {
    document.addEventListener('click', event => {
      const trigger = event.target.closest('a[data-delete]');
      if (!trigger || event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      dialog.querySelector('[data-delete-name]').textContent = trigger.dataset.delete;
      dialog.querySelector('form').action = trigger.href;
      dialog.showModal(); // The browser returns focus to the link when the dialog closes.
    });
    dialog.querySelector('[data-delete-cancel]').addEventListener('click', () => dialog.close());
  }
})();
