// SGOS — Home / Resumen: panel de filtros retráctil
(function () {
  "use strict";

  const layout = document.getElementById("dashboard-layout");
  const toggleBtn = document.getElementById("btn-toggle-filtros");
  const todosBtn = document.getElementById("btn-todos");
  const ningunoBtn = document.getElementById("btn-ninguno");
  const form = document.getElementById("filters-form");

  // Escritorio: el panel es una columna que se colapsa (filters-collapsed).
  // Pantalla angosta (≤900px, dashboard.css): es un panel superpuesto que
  // empieza cerrado y se abre con filters-open (DESIGN.md §8.1).
  const angosta = window.matchMedia("(max-width: 900px)");

  function panelVisible() {
    return angosta.matches
      ? layout.classList.contains("filters-open")
      : !layout.classList.contains("filters-collapsed");
  }

  function actualizarAria() {
    toggleBtn.setAttribute("aria-expanded", String(panelVisible()));
  }

  if (toggleBtn && layout) {
    actualizarAria();
    toggleBtn.addEventListener("click", function () {
      layout.classList.toggle(angosta.matches ? "filters-open" : "filters-collapsed");
      actualizarAria();
    });
    angosta.addEventListener("change", actualizarAria);
    document.addEventListener("keydown", function (evento) {
      if (evento.key === "Escape" && angosta.matches && layout.classList.contains("filters-open")) {
        layout.classList.remove("filters-open");
        actualizarAria();
        toggleBtn.focus();
      }
    });
  }

  // "Todos": limpia filtros y recarga mostrando todos los datos.
  if (todosBtn && form) {
    todosBtn.addEventListener("click", function () {
      window.location.href = form.getAttribute("action");
    });
  }

  // "Exportar a Excel" sin año ni mes: confirmar antes de exportar todo
  // (FUNCTIONAL_RULES.md §5). El texto viene del header (data-confirmar).
  const exportarBtn = document.getElementById("btn-exportar");
  if (exportarBtn && exportarBtn.dataset.confirmar) {
    exportarBtn.addEventListener("click", function (evento) {
      if (!window.confirm(exportarBtn.dataset.confirmar)) evento.preventDefault();
    });
  }

  // "Ninguno": vacía los campos del formulario sin recargar.
  if (ningunoBtn && form) {
    ningunoBtn.addEventListener("click", function () {
      form.reset();
      form.querySelectorAll("select").forEach((s) => (s.value = ""));
      form.querySelectorAll('input[type="text"]').forEach((i) => (i.value = ""));
    });
  }
})();
