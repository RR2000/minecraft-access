// The only script of the pages: copy buttons, the theme switch, confirmations on dangerous buttons.
// Everything works without it (the confirmations are skipped, the theme follows the system).
document.querySelectorAll('[data-copy]').forEach((b) => {
  b.addEventListener('click', async () => {
    const text = document.getElementById(b.dataset.copy).textContent.trim();
    try {
      await navigator.clipboard.writeText(text);
      const old = b.textContent;
      b.textContent = b.dataset.done;
      setTimeout(() => { b.textContent = old; }, 1500);
    } catch (e) { /* no clipboard: copy by hand */ }
  });
});

const toggle = document.querySelector('[data-theme-toggle]');
if (toggle) {
  const order = ['auto', 'light', 'dark'];
  const labels = toggle.dataset.labels.split('|');
  const current = () => document.documentElement.getAttribute('data-theme') || 'auto';
  const show = () => {
    const i = order.indexOf(current());
    toggle.setAttribute('aria-label', labels[i]);
    toggle.title = labels[i];
  };
  show();
  toggle.addEventListener('click', () => {
    const next = order[(order.indexOf(current()) + 1) % order.length];
    if (next === 'auto') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.setAttribute('data-theme', next);
    try { if (next === 'auto') localStorage.removeItem('mc-theme'); else localStorage.setItem('mc-theme', next); } catch (e) { /* ignore */ }
    show();
  });
}

document.querySelectorAll('form[data-confirm]').forEach((f) => {
  f.addEventListener('submit', (ev) => {
    if (!window.confirm(f.dataset.confirm)) ev.preventDefault();
  });
});
