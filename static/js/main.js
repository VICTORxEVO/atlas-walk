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
  toast(message, { type = 'success', image, title, details, link, id } = {}) {
    const box = document.querySelector('[data-toasts]');
    if (!box) return;
    if (id) {
      box.querySelectorAll(`[data-toast-id="${id}"]`).forEach((el) => el.remove());
    }
    const toast = document.createElement('div');
    toast.className = `toast toast--${type}`;
    toast.setAttribute('role', 'status');
    if (id) toast.dataset.toastId = id;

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

// ---------- Password strength bar ----------
// Gives a score from 0 to 4 while you type. It copies the server's rules
// (8+ characters, not only numbers, not too common, not like your name/email)
// and adds points for length and for mixing kinds of characters.
const COMMON_PASSWORDS = ['password', 'motdepasse', '123456', '12345678', 'qwerty', 'azerty', 'abc123',
  'letmein', 'welcome', 'admin', 'iloveyou', 'football', 'morocco', 'maroc'];

function passwordScore(password, personalWords) {
  if (password.length < 8) return 0;
  const lower = password.toLowerCase();
  let score = 1;
  if (password.length >= 12) score += 1;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score += 1;
  if (/\d/.test(password)) score += 1;
  if (/[^A-Za-z0-9]/.test(password)) score += 1;

  // Things that make a password easy to guess: cap the score at "Weak"
  const onlyDigits = /^\d+$/.test(password);
  const common = COMMON_PASSWORDS.some((word) => lower.includes(word));
  const repeated = /^(.)\1+$/.test(password);              // "aaaaaaaa"
  const personal = personalWords.some((word) => word.length >= 3 && lower.includes(word));
  if (onlyDigits || common || repeated || personal) score = 1;

  return Math.min(score, 4);
}

document.querySelectorAll('[data-pw-meter]').forEach((meter) => {
  const form = meter.closest('form');
  const input = meter.closest('.field').querySelector('input');
  const text = meter.querySelector('.pw-meter-text');
  const levels = ['short', 'weak', 'fair', 'good', 'strong'];

  // Your first name and the part of your email before "@" (sign up page only)
  const personalWords = () => ['first_name', 'email']
    .map((name) => form.elements[name]?.value.toLowerCase().split('@')[0].trim() || '');

  const update = () => {
    meter.hidden = input.value === '';
    const score = passwordScore(input.value, personalWords());
    meter.dataset.level = score;
    const word = meter.dataset[`text${levels[score][0].toUpperCase()}${levels[score].slice(1)}`];
    text.textContent = score === 0 ? word : `${meter.dataset.textLabel} ${word}`;
  };
  input.addEventListener('input', update);
});

// ---------- "Confirm password" box: red if different, green if the same ----------
document.querySelectorAll('[data-pw-match]').forEach((message) => {
  const field = message.closest('.field');
  const confirmInput = field.querySelector('input');
  const form = field.closest('form');
  const firstInput = form.querySelector('[data-pw-meter]')?.closest('.field').querySelector('input');
  if (!firstInput) return;
  let checked = false; // only start judging once you have left the box once

  const check = () => {
    if (!checked) return;
    if (confirmInput.value === '') {
      message.hidden = true;
      field.classList.remove('is-match', 'is-mismatch');
      return;
    }
    const same = confirmInput.value === firstInput.value;
    message.hidden = false;
    message.textContent = same ? message.dataset.textOk : message.dataset.textBad;
    field.classList.toggle('is-match', same);
    field.classList.toggle('is-mismatch', !same);
  };

  // "blur" = you leave the box. After that, it updates live while you fix it.
  confirmInput.addEventListener('blur', () => { checked = true; check(); });
  confirmInput.addEventListener('input', check);
  firstInput.addEventListener('input', check); // changing the first password re-checks too
});

// ---------- ♥ Favorites ----------
// "Event delegation": ONE listener on the whole page catches the submit of
// every ♥ form, even forms added later. Cheaper than one listener per card.
document.addEventListener('submit', async (event) => {
  const form = event.target;
  if (!form.matches('[data-fav-form]')) return;
  event.preventDefault(); // stay on the page, we send it with fetch instead

  // Every ♥ of this product on the page (e.g. a card AND the product page button)
  const buttons = document.querySelectorAll(`[data-fav-form][data-product="${form.dataset.product}"] [data-fav-button]`);
  buttons.forEach((b) => { b.disabled = true; });
  try {
    const response = await fetch(form.action, {
      method: 'POST',
      body: new FormData(form), // includes the CSRF token
      headers: { Accept: 'application/json' },
    });
    const data = await response.json();

    if (response.status === 401) {
      // Not signed in: offer a link to the login page
      AtlasWalk.toast(data.message, { type: 'info', link: { href: data.login_url, label: data.link_label } });
      return;
    }
    if (!data.ok) throw new Error('favorite failed');

    buttons.forEach((b) => {
      b.setAttribute('aria-pressed', String(data.saved));
      b.classList.remove('is-popping');
      void b.offsetWidth; // restart the "pop" animation
      if (data.saved) b.classList.add('is-popping');
    });
    AtlasWalk.toast(data.message, { link: data.link || undefined });

    // On the "My favorites" page, an un-saved product leaves the list
    const grid = form.closest('[data-fav-page]');
    if (grid && !data.saved) {
      form.closest('.product-card').remove();
      const countText = document.querySelector('[data-fav-count-text]');
      if (countText) countText.textContent = data.count_text;
      if (!grid.querySelector('.product-card')) {
        grid.remove();
        document.querySelector('[data-fav-empty]').hidden = false;
      }
    }
  } catch {
    form.submit(); // something went wrong: fall back to a normal form submit
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
  }
});

// Prevent accidental double-submits on forms marked with data-single-submit
document.addEventListener('submit', (event) => {
  const form = event.target;
  if (!form.matches('[data-single-submit]')) return;
  if (form.dataset.submitting === 'true') {
    event.preventDefault();
    return;
  }
  form.dataset.submitting = 'true';
  form.querySelectorAll('button[type="submit"], input[type="submit"]').forEach((btn) => {
    btn.disabled = true;
  });
});

window.addEventListener('pageshow', () => {
  document.querySelectorAll('form[data-single-submit]').forEach((form) => {
    delete form.dataset.submitting;
    form.querySelectorAll('button[type="submit"], input[type="submit"]').forEach((btn) => {
      btn.disabled = false;
    });
  });
});

// Ask "are you sure?" before forms marked with data-confirm (e.g. delete my review)
document.addEventListener('submit', (event) => {
  const message = event.target.dataset?.confirm;
  if (message && !window.confirm(message)) event.preventDefault();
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
  const active = document.activeElement;
  const typing = active && (['INPUT', 'TEXTAREA', 'SELECT'].includes(active.tagName) || active.isContentEditable);
  const modifier = event.ctrlKey || event.metaKey || event.altKey;
  if (event.key === '/' && !typing && !modifier && searchInput) {
    event.preventDefault(); // don't type the "/" itself
    searchInput.focus();
  }
  if (event.key === 'Escape' && active === searchInput) {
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

// ---------- Theme button: auto -> light -> dark ----------
// The choice is saved in the browser (localStorage) and written on
// <html data-theme="...">. The CSS picks the colors from that attribute;
// "auto" lets the device setting (light or dark) decide.
const themeButton = document.querySelector('[data-theme-toggle]');
if (themeButton) {
  const THEMES = ['auto', 'light', 'dark'];
  const root = document.documentElement;

  const showTheme = (theme) => {
    root.setAttribute('data-theme', theme);
    const label = themeButton.dataset[`label${theme[0].toUpperCase()}${theme.slice(1)}`];
    themeButton.setAttribute('aria-label', label);
    themeButton.title = label;
  };

  showTheme(THEMES.includes(root.dataset.theme) ? root.dataset.theme : 'auto');

  themeButton.addEventListener('click', () => {
    const next = THEMES[(THEMES.indexOf(root.dataset.theme) + 1) % THEMES.length];
    root.classList.add('theme-switching');
    showTheme(next);
    void root.offsetWidth;
    requestAnimationFrame(() => root.classList.remove('theme-switching'));
    try { localStorage.setItem('aw-theme', next); } catch (e) { /* private mode: works until reload */ }
    window.AtlasWalk.toast(themeButton.title, { id: 'theme' });
  });
}

// "Back" can show a frozen copy of a page. On checkout and payment pages that
// copy is out of date (the cart may be paid already), so load it again.
window.addEventListener('pageshow', (event) => {
  if (event.persisted && document.querySelector('[data-reload-on-back]')) location.reload();
});
