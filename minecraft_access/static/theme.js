// Theme chosen by the visitor (auto, light, dark), applied before the page paints. Kept only in this browser.
(function () {
  try {
    var t = localStorage.getItem('mc-theme');
    if (t === 'light' || t === 'dark') document.documentElement.setAttribute('data-theme', t);
  } catch (e) { /* no storage: system theme */ }
})();
