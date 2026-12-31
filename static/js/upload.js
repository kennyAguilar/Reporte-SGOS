// SGOS — Carga de Excel: avisa ANTES de subir si el archivo supera el máximo.
// El servidor también lo rechaza (MAX_CONTENT_LENGTH, error 413), pero si el
// navegador todavía está enviando el archivo puede cortar la conexión sin
// mostrar el mensaje. El máximo llega en el atributo data-max-bytes del input.
(function () {
  "use strict";

  function enMb(bytes) {
    return (bytes / 1048576).toFixed(1).replace(".", ",");
  }

  document.querySelectorAll('input[type="file"][data-max-bytes]').forEach(function (input) {
    const maximo = parseInt(input.dataset.maxBytes, 10);
    if (!maximo) return;

    function validar() {
      const archivo = input.files && input.files[0];
      const excede = Boolean(archivo) && archivo.size > maximo;
      input.setCustomValidity(
        excede
          ? "El archivo pesa " + enMb(archivo.size) + " MB y el máximo es " + enMb(maximo) + " MB."
          : ""
      );
      return !excede;
    }

    input.addEventListener("change", function () {
      if (!validar()) input.reportValidity();
    });
    if (input.form) {
      input.form.addEventListener("submit", function (evento) {
        if (!validar()) {
          evento.preventDefault();
          input.reportValidity();
        }
      });
    }
  });
})();
