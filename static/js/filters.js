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

// 3. Price slider: two handles + two boxes that always agree, in steps of 10 MAD.
const priceFilter = document.querySelector('[data-price-filter]');

if (priceFilter) {
  const ceiling = Number(priceFilter.dataset.ceiling);
  const minSlider = priceFilter.querySelector('[data-range="min"]');
  const maxSlider = priceFilter.querySelector('[data-range="max"]');
  const minBox = priceFilter.querySelector('input[name="min_price"]');
  const maxBox = priceFilter.querySelector('input[name="max_price"]');
  const fill = priceFilter.querySelector('.range-fill');
  const STEP = Number(minSlider.step); // 10

  const roundToStep = (value) => Math.round(value / STEP) * STEP;

  // Color the bar between the two handles
  function paintFill() {
    const low = Math.min(Number(minSlider.value), Number(maxSlider.value));
    const high = Math.max(Number(minSlider.value), Number(maxSlider.value));
    fill.style.setProperty('--from', `${(low / ceiling) * 100}%`);
    fill.style.setProperty('--to', `${(high / ceiling) * 100}%`);
  }

  // Slider moved -> update the box (empty box = "no limit")
  function onSliderInput(event) {
    let low = Number(minSlider.value);
    let high = Number(maxSlider.value);
    // Handles can't cross: keep at least one step between them
    if (low > high - STEP) {
      if (event.target === minSlider) low = minSlider.value = high - STEP;
      else high = maxSlider.value = low + STEP;
    }
    minBox.value = low > 0 ? low : '';
    maxBox.value = high < ceiling ? high : '';
    paintFill();
  }

  // Box typed in -> round to 10 MAD, keep inside 0..ceiling, move the slider
  function onBoxChange(box, slider, emptyValue) {
    const parsed = Number(box.value);
    if (box.value === '' || !Number.isFinite(parsed)) {
      box.value = '';
      slider.value = emptyValue;
    } else {
      const value = Math.min(Math.max(roundToStep(parsed), 0), ceiling);
      box.value = value;
      slider.value = value;
    }
    paintFill();
  }

  minSlider.addEventListener('input', onSliderInput);
  maxSlider.addEventListener('input', onSliderInput);
  minBox.addEventListener('change', () => onBoxChange(minBox, minSlider, 0));
  maxBox.addEventListener('change', () => onBoxChange(maxBox, maxSlider, ceiling));

  // Arrow keys in the boxes move by 10 (step="10"); start from the slider value if empty
  [[minBox, minSlider], [maxBox, maxSlider]].forEach(([box, slider]) => {
    box.addEventListener('keydown', (event) => {
      if ((event.key === 'ArrowUp' || event.key === 'ArrowDown') && box.value === '') {
        box.value = slider.value;
      }
    });
  });

  paintFill();
}

// 4. Phones: show/hide the filter panel with the "Filters" button.
const filtersToggle = document.querySelector('.filters-toggle');
const filterPanel = document.getElementById('filter-panel');

if (filtersToggle && filterPanel) {
  filtersToggle.addEventListener('click', () => {
    const isOpen = filterPanel.classList.toggle('is-open');
    filtersToggle.setAttribute('aria-expanded', String(isOpen));
  });
}
