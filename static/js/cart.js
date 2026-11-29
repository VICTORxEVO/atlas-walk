// cart.js — the cart page without page reloads:
//   − / + buttons, typing a quantity, and removing an item all talk to the
//   server in the background, then update the totals on the page.

const cartPage = document.querySelector('[data-cart-page]');

if (cartPage) {
  const texts = JSON.parse(document.getElementById('cart-texts').textContent);

  // Send a form in the background and get JSON back
  async function send(form, extraFields = {}) {
    const body = new FormData(form);
    Object.entries(extraFields).forEach(([name, value]) => body.set(name, value));
    const response = await fetch(form.action, {
      method: 'POST',
      body,
      headers: { Accept: 'application/json' },
    });
    if (!response.ok && response.status !== 400) throw new Error(response.status);
    return response.json();
  }

  // Put the new totals from the server on the page
  function showSummary(summary) {
    AtlasWalk.setCartCount(summary.count);
    cartPage.querySelector('[data-cart-count-text]').textContent = summary.count_text;

    if (summary.is_empty) {
      cartPage.querySelector('[data-cart-content]')?.remove();
      cartPage.querySelector('[data-cart-empty]').hidden = false;
      return;
    }
    cartPage.querySelector('[data-summary="subtotal"]').textContent = summary.subtotal;
    cartPage.querySelector('[data-summary="shipping"]').textContent = summary.shipping;
    cartPage.querySelector('[data-summary="total"]').textContent = summary.total;
    // This text comes from our own server and is already HTML-escaped by Django
    cartPage.querySelector('[data-free-ship-text]').innerHTML = summary.free_shipping_text;
    const bar = cartPage.querySelector('[data-free-ship-bar]');
    bar.style.width = `${summary.free_shipping_progress}%`;
    bar.parentElement?.setAttribute('aria-valuenow', summary.free_shipping_progress);
    cartPage.querySelector('[data-free-ship]').classList.toggle('is-free', summary.is_free_shipping);
  }

  // Remove a line with a small fade-out
  function removeLine(line) {
    line.classList.add('is-removing');
    setTimeout(() => line.remove(), 250);
  }

  // ---------- Quantity: − / + buttons and typing ----------
  cartPage.querySelectorAll('[data-qty-form]').forEach((form) => {
    const line = form.closest('[data-cart-line]');
    const input = form.querySelector('[data-qty-input]');
    const plus = form.querySelector('[data-step="1"]');

    async function update(quantity) {
      line.classList.add('is-busy');
      try {
        const data = await send(form, { quantity, step: 0 });
        if (!data.ok) throw new Error(data.message);
        if (data.quantity === 0) {
          removeLine(line);
          if (data.message) AtlasWalk.toast(data.message, { type: 'warning' });
        } else {
          input.max = data.max_quantity;
          input.value = data.quantity;
          plus.disabled = data.quantity >= data.max_quantity;
          line.querySelector('[data-line-total]').textContent = data.line_total;
          line.querySelector('[data-line-note]').textContent = data.message;
        }
        showSummary(data.summary);
      } catch (error) {
        AtlasWalk.toast(texts.error, { type: 'error' });
      }
      line.classList.remove('is-busy');
    }

    // The buttons are normal submit buttons: we catch the click instead
    form.querySelectorAll('[data-step]').forEach((button) => {
      button.addEventListener('click', (event) => {
        event.preventDefault();
        update(Number(input.value) + Number(button.dataset.step));
      });
    });
    input.addEventListener('change', () => update(Math.max(0, Number(input.value) || 0)));
    form.addEventListener('submit', (event) => {
      event.preventDefault(); // pressing Enter in the box
      update(Math.max(0, Number(input.value) || 0));
    });
  });

  // ---------- Remove buttons ----------
  cartPage.querySelectorAll('[data-remove-form]').forEach((form) => {
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const line = form.closest('[data-cart-line]');
      try {
        const data = await send(form);
        removeLine(line);
        showSummary(data.summary);
      } catch (error) {
        AtlasWalk.toast(texts.error, { type: 'error' });
      }
    });
  });
}
