// main.js — small scripts used on every page.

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
