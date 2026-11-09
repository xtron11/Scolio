/* «Расписание»: раскрывающиеся панели («Изменить», «+ Записать клиента», «Другой день…», «Показать всех»).
   Состояние хранится в разметке; у кнопки с data-label-open подпись меняется («Показать всех (13)» ⇄ «Свернуть»). */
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
    if (btn.hasAttribute("data-label-open")) {
      if (!btn.hasAttribute("data-label-closed")) btn.setAttribute("data-label-closed", btn.textContent);
      btn.textContent = btn.getAttribute(open ? "data-label-open" : "data-label-closed");
    }
    if (open) {
      var input = panel.querySelector("input");
      if (input) input.focus({ preventScroll: true });
    }
  });
})();
