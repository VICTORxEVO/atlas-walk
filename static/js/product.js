// product.js — makes the product page interactive:
//   1. Photo gallery: click a small photo to show it big.
//   2. Size/color picker: sold-out sizes are disabled, the stock is shown,
//      and the "Add to cart" button turns on only when a size is chosen.

// ---------- 1. Gallery ----------
const mainImage = document.querySelector('[data-gallery-main]');
const thumbs = document.querySelectorAll('.gallery-thumbs button');

thumbs.forEach((thumb) => {
  thumb.addEventListener('click', () => {
    mainImage.src = thumb.dataset.src;
    mainImage.alt = thumb.dataset.alt;
    // Highlight the clicked thumbnail only
    thumbs.forEach((t) => t.removeAttribute('aria-current'));
    thumb.setAttribute('aria-current', 'true');
  });
});

// ---------- 2. Variant picker ----------
const form = document.querySelector('[data-variant-form]');

if (form) {
  // Data that Django put in the page with |json_script
  const variants = JSON.parse(document.getElementById('variant-data').textContent);
  const texts = JSON.parse(document.getElementById('product-texts').textContent);

  const colorInputs = form.querySelectorAll('input[name="color"]');
  const sizeInputs = form.querySelectorAll('input[name="size"]');
  const colorName = form.querySelector('[data-color-name]');
  const stockNote = form.querySelector('[data-stock-note]');
  const addButton = form.querySelector('[data-add-button]');

  // Find the variant for a color + size (ids are numbers in the data)
  const findVariant = (colorId, sizeId) =>
    variants.find((v) => v.color === Number(colorId) && v.size === Number(sizeId));

  const selected = (inputs) => [...inputs].find((input) => input.checked);

  function update() {
    const color = selected(colorInputs);
    if (!color) {
      // Product has no variants at all yet
      addButton.disabled = true;
      addButton.textContent = texts.soldOut;
      return;
    }
    colorName.textContent = color.dataset.name;

    // Disable the sizes that are sold out (or don't exist) in this color
    sizeInputs.forEach((sizeInput) => {
      const variant = findVariant(color.value, sizeInput.value);
      const available = variant && variant.stock > 0;
      sizeInput.disabled = !available;
      if (!available && sizeInput.checked) sizeInput.checked = false;
    });

    const size = selected(sizeInputs);
    if (!size) {
      const anyLeft = [...sizeInputs].some((input) => !input.disabled);
      stockNote.textContent = anyLeft ? '' : texts.unavailable;
      stockNote.classList.remove('is-low');
      addButton.disabled = true;
      addButton.textContent = anyLeft ? texts.selectSize : texts.soldOut;
      return;
    }

    const variant = findVariant(color.value, size.value);
    const isLow = variant.stock <= 5;
    stockNote.textContent = isLow ? texts.fewLeft.replace('__N__', variant.stock) : texts.inStock;
    stockNote.classList.toggle('is-low', isLow);
    addButton.disabled = false;
    addButton.textContent = texts.add;
  }

  form.addEventListener('change', update);

  // The cart is built in step 5. For now, don't reload the page.
  form.addEventListener('submit', (event) => {
    event.preventDefault();
  });

  update(); // run once when the page loads
}
