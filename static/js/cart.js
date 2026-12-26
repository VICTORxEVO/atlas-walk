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
    let target = Number(input.value) || 0;
    let confirmed = target;
    let busy = false;

    async function flush() {
      if (busy) return;
      busy = true;
      line.classList.add('is-busy');
      try {
        while (target !== confirmed) {
          const nextQty = target;
          const data = await send(form, { quantity: nextQty, step: 0 });
          if (!data.ok) throw new Error(data.message);
          confirmed = data.quantity;
          if (data.quantity === 0) {
            target = 0;
            removeLine(line);
            if (data.message) AtlasWalk.toast(data.message, { type: 'warning' });
            showSummary(data.summary);
            return;
          }
          input.max = data.max_quantity;
          if (target === nextQty) {
            target = data.quantity;
            input.value = data.quantity;
          }
          plus.disabled = target >= data.max_quantity;
          line.querySelector('[data-line-total]').textContent = data.line_total;
          line.querySelector('[data-line-note]').textContent = data.message;
          showSummary(data.summary);
        }
      } catch (error) {
        target = confirmed;
        input.value = confirmed;
        plus.disabled = confirmed >= Number(input.max);
        AtlasWalk.toast(texts.error, { type: 'error' });
      } finally {
        busy = false;
        line.classList.remove('is-busy');
      }
    }

    function update(quantity) {
      const clamped = Math.max(0, Number(quantity) || 0);
      if (clamped === target && (busy || clamped === confirmed)) return;
      target = clamped;
      input.value = clamped;
      plus.disabled = clamped >= Number(input.max);
      flush();
    }

    // An empty box is not "0": put the last quantity back, don't remove the item
    function updateFromBox() {
      if (input.value.trim() === '') input.value = target;
      else update(input.value);
    }

    // The buttons are normal submit buttons without JS; turn them into plain
    // buttons under JS so pressing Enter in the box can never trigger "−" or "+".
    form.querySelectorAll('[data-step]').forEach((button) => {
      button.type = 'button';
      button.addEventListener('click', (event) => {
        event.preventDefault();
        update(target + Number(button.dataset.step));
      });
    });
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        updateFromBox();
      }
    });
    input.addEventListener('change', () => updateFromBox());
    form.addEventListener('submit', (event) => {
      event.preventDefault(); // pressing Enter in the box
      updateFromBox();
    });
  });

  // ---------- Remove buttons ----------
  cartPage.querySelectorAll('[data-remove-form]').forEach((form) => {
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const line = form.closest('[data-cart-line]');
      const button = form.querySelector('button[type="submit"]');
      if (button.disabled) return;
      button.disabled = true;
      try {
        const data = await send(form);
        removeLine(line);
        showSummary(data.summary);
      } catch (error) {
        button.disabled = false;
        AtlasWalk.toast(texts.error, { type: 'error' });
      }
    });
  });
}
