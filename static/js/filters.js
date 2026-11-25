// filters.js — makes the shop filters apply by themselves.
//
// Without JavaScript, the filters still work with the "Apply filters"
// button (this is called "progressive enhancement": the basic version
// works everywhere, JavaScript only makes it nicer).

const filterForm = document.querySelector('[data-filter-form]');

if (filterForm) {
  // 1. Apply as soon as a checkbox, a price or the sort menu changes.
  //    The sort <select> is outside the form but linked with form="filter-form",
  //    so its changes are also listened to on the whole document.
  document.addEventListener('change', (event) => {
    if (event.target.form === filterForm) {
      filterForm.requestSubmit();
    }
  });

  // 2. Keep the URL clean: don't send empty fields like "min_price=&max_price=".
  filterForm.addEventListener('submit', () => {
    const fields = [...filterForm.elements, ...document.querySelectorAll('[form="filter-form"]')];
    fields.forEach((field) => {
      if (field.name && field.value === '') field.disabled = true;
      if (field.name === 'sort' && field.value === 'newest') field.disabled = true; // default
    });
  });

  // When the user comes back with the browser's Back button, the page may be
  // restored from memory with fields still disabled: turn them back on.
  window.addEventListener('pageshow', () => {
    [...filterForm.elements, ...document.querySelectorAll('[form="filter-form"]')]
      .forEach((field) => { field.disabled = false; });
  });
}

// 3. Phones: show/hide the filter panel with the "Filters" button.
const filtersToggle = document.querySelector('.filters-toggle');
const filterPanel = document.getElementById('filter-panel');

if (filtersToggle && filterPanel) {
  filtersToggle.addEventListener('click', () => {
    const isOpen = filterPanel.classList.toggle('is-open');
    filtersToggle.setAttribute('aria-expanded', String(isOpen));
  });
}
