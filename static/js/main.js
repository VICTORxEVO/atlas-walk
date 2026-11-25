// main.js — small scripts used on every page.

// ---------- Shared helpers, used by product.js and cart.js ----------
window.AtlasWalk = {
  // Update the number on the header cart icon (with a little "pop" animation)
  setCartCount(count) {
    const badge = document.querySelector('[data-cart-badge]');
    if (!badge) return;
    badge.textContent = count;
    badge.hidden = count === 0;
    badge.classList.remove('is-bumped');
    void badge.offsetWidth; // restart the CSS animation
    badge.classList.add('is-bumped');
  },

  // Show a small pop-up message in the corner, which hides itself after 4 s.
  // We build it with createElement + textContent (never innerHTML with server
  // text), so no HTML can be injected into the page.
  toast(message, { type = 'success', image, title, details, link } = {}) {
    const box = document.querySelector('[data-toasts]');
    const toast = document.createElement('div');
    toast.className = `toast toast--${type}`;
    toast.setAttribute('role', 'status');

    if (image) {
      const img = document.createElement('img');
      img.src = image;
      img.alt = '';
      toast.append(img);
    }
    const body = document.createElement('div');
    body.className = 'toast-body';
    const strong = document.createElement('strong');
    strong.textContent = message;
    body.append(strong);
    if (title) {
      const p = document.createElement('p');
      p.textContent = details ? `${title} — ${details}` : title;
      body.append(p);
    }
    if (link) {
      const a = document.createElement('a');
      a.href = link.href;
      a.textContent = link.label;
      a.className = 'toast-link';
      body.append(a);
    }
    toast.append(body);
    box.append(toast);

    setTimeout(() => toast.classList.add('is-leaving'), 4000);
    setTimeout(() => toast.remove(), 4400);
  },
};

// Show / hide password buttons (the eye icon in password boxes)
document.querySelectorAll('[data-password-toggle]').forEach((button) => {
  const input = button.parentElement.querySelector('input');
  button.hidden = false; // only shown when JavaScript works
  button.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    button.classList.toggle('is-showing', show);
    button.setAttribute('aria-label', show ? button.dataset.labelHide : button.dataset.labelShow);
  });
});

// Django messages (shown after a normal form submit) also disappear by themselves
document.querySelectorAll('[data-toasts] .toast').forEach((toast) => {
  setTimeout(() => toast.classList.add('is-leaving'), 5000);
  setTimeout(() => toast.remove(), 5400);
});

// Mobile menu: open/close the navigation when the ☰ button is clicked.
const menuButton = document.querySelector('.menu-toggle');
const nav = document.getElementById('main-nav');

// Keyboard shortcut: press "/" to jump to the search box (like GitHub or YouTube).
const searchInput = document.getElementById('site-search');

document.addEventListener('keydown', (event) => {
  const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName);
  if (event.key === '/' && !typing && searchInput) {
    event.preventDefault(); // don't type the "/" itself
    searchInput.focus();
  }
  if (event.key === 'Escape' && document.activeElement === searchInput) {
    searchInput.blur();
  }
});

if (menuButton && nav) {
  menuButton.addEventListener('click', () => {
    const isOpen = nav.classList.toggle('is-open');
    // aria-expanded tells screen readers whether the menu is open
    menuButton.setAttribute('aria-expanded', String(isOpen));
  });
}
