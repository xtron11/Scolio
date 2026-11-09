/* «Сегодня»: раскрывающиеся панели («Изменить», «+ Записать клиента», «Другой день…»). Состояние хранится в разметке. */
(function () {
  "use strict";

  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-toggle]");
    if (!btn) return;
    var panel = document.getElementById(btn.getAttribute("data-toggle"));
    if (!panel) return;
    var open = panel.hidden;
    panel.hidden = !open;
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      var input = panel.querySelector("input");
      if (input) input.focus({ preventScroll: true });
    }
  });
})();
