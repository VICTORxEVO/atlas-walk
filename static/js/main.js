// main.js — small scripts used on every page.

// Mobile menu: open/close the navigation when the ☰ button is clicked.
const menuButton = document.querySelector('.menu-toggle');
const nav = document.getElementById('main-nav');

if (menuButton && nav) {
  menuButton.addEventListener('click', () => {
    const isOpen = nav.classList.toggle('is-open');
    // aria-expanded tells screen readers whether the menu is open
    menuButton.setAttribute('aria-expanded', String(isOpen));
  });
}
