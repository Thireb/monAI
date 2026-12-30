// Receipt photo pickers. A phone shows Camera and Gallery. A computer shows Gallery only.
(function () {
  'use strict';

  function isPhone() {
    return window.matchMedia('(pointer: coarse)').matches || navigator.maxTouchPoints > 0;
  }

  function showPickers() {
    const phone = isPhone();
    document.querySelectorAll('[data-photo-camera]').forEach((node) => {
      node.hidden = !phone;
    });
  }

  window.monaiShowPhotoPickers = showPickers;

  document.body.addEventListener('htmx:afterSwap', showPickers);
  document.body.addEventListener('change', (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.matches('[data-photo-input]')) return;
    if (!(input.files && input.files.length && input.form)) return;
    // The line sheet is swapped in by HTMX. Process the new form before submit,
    // so a quick file choice posts the photo instead of reloading the page.
    if (window.htmx) window.htmx.process(input.form);
    input.form.requestSubmit();
  });

  showPickers();
})();
