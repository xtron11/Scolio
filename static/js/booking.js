/* «Запись» клиента: перед заменой блока записи закрыть открытую шторку подтверждения. */
(function () {
  "use strict";
  document.addEventListener("htmx:beforeSwap", function (e) {
    var target = e.detail && e.detail.target;
    if (target && target.id === "booking-board" && window.closeSheet) window.closeSheet();
  });
})();
