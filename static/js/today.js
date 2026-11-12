/* «Сегодня» инструктора: раскрывающиеся панели (разворот клиента в шторке окна, «Другой день…», «+ Записать»)
   и шторка окна после HTMX-ответа. Состояние панелей хранится в разметке (hidden + aria-expanded). */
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
      var input = panel.querySelector('input[type="date"]');
      if (input && input.offsetParent !== null) input.focus({ preventScroll: true });
    }
  });

  /* Ответ на действие заменяет #today-body целиком (вместе со шторками). Кнопки с data-keep-sheet («Пришла?»,
     «Отметить всех») оставляют ту же шторку открытой; после остальных действий шторка закрывается. */
  var keep = null;
  var waiting = false;

  document.addEventListener("htmx:beforeRequest", function (e) {
    var target = e.detail && e.detail.target;
    if (!target || target.id !== "today-body") return;
    var elt = e.detail.elt;
    var sheet = elt && elt.closest && elt.closest(".sheet-backdrop");
    keep = sheet && elt.closest("[data-keep-sheet]") ? sheet.id : null;
    waiting = true;
  });

  document.addEventListener("htmx:afterSettle", function () {
    if (!waiting) return;
    waiting = false;
    var id = keep;
    keep = null;
    if (id && document.getElementById(id)) {
      window.openSheet(id);
    } else {
      window.closeSheet();
    }
  });
})();
