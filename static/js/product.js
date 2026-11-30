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
      qtyInput.max = maxPerOrder;
      clampQty();
      return;
    }

    const variant = findVariant(color.value, size.value);
    const isLow = variant.stock <= 5;
    stockNote.textContent = isLow ? texts.fewLeft.replace('__N__', variant.stock) : texts.inStock;
    stockNote.classList.toggle('is-low', isLow);
    addButton.disabled = false;
    addButton.textContent = texts.add;

    // The quantity can't go above the stock of the chosen size/color
    qtyInput.max = Math.min(variant.stock, maxPerOrder);
    clampQty();
  }

  // ---------- 3. Quantity − / + ----------
  const qtyInput = form.querySelector('input[name="quantity"]');
  const maxPerOrder = Number(qtyInput.max);

  function clampQty() {
    const max = Math.max(1, Number(qtyInput.max) || maxPerOrder);
    const val = Math.floor(Number(qtyInput.value) || 1);
    qtyInput.value = Math.min(Math.max(val, 1), max);
  }

  form.querySelectorAll('[data-product-qty] [data-step]').forEach((button) => {
    button.addEventListener('click', () => {
      qtyInput.value = (Number(qtyInput.value) || 1) + Number(button.dataset.step);
      clampQty();
    });
  });

  form.addEventListener('change', update);

  // ---------- 4. Add to cart without reloading the page ----------
  form.addEventListener('submit', async (event) => {
    event.preventDefault(); // stop the normal form submit (page reload)
    addButton.disabled = true;
    addButton.textContent = texts.adding;

    try {
      // fetch() sends the form in the background. FormData collects all the
      // fields, including the hidden CSRF token Django needs.
      const response = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: { Accept: 'application/json' }, // ask the server for JSON
      });
      const data = await response.json();

      if (data.ok) {
        AtlasWalk.setCartCount(data.summary.count);
        AtlasWalk.toast(data.message, {
          image: data.item.image,
          title: data.item.name,
          details: `${data.item.details} · ${data.item.price}`,
          link: { href: document.querySelector('[data-cart-link]').href, label: texts.viewCart },
        });
        qtyInput.value = 1;
      } else {
        AtlasWalk.toast(data.message, { type: 'error' });
      }
    } catch (error) {
      // Network problem or bad answer: tell the user (alert as a last resort)
      if (window.AtlasWalk) AtlasWalk.toast(texts.error, { type: 'error' });
      else alert(texts.error);
    } finally {
      // "finally" ALWAYS runs, even after an error, so the button can never
      // stay stuck on "Adding…" again
      update();
    }
  });

  update(); // run once when the page loads
}
