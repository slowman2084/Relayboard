const THEME_KEY = "agents-whiteboard-shotgun-theme";
const root = document.documentElement;
const chips = Array.from(document.querySelectorAll("[data-theme]"));

function applyTheme(theme) {
  root.dataset.theme = theme;
  window.localStorage.setItem(THEME_KEY, theme);
  chips.forEach((chip) => {
    chip.classList.toggle("is-active", chip.dataset.theme === theme);
  });
}

const savedTheme = window.localStorage.getItem(THEME_KEY) || "washi";
applyTheme(savedTheme);

chips.forEach((chip) => {
  chip.addEventListener("click", () => {
    applyTheme(chip.dataset.theme);
  });
});
