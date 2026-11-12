/* «Сегодня» инструктора: раскрывающиеся панели (разворот клиента в шторке окна), шторка окна после HTMX-ответа,
   выбор клиента в «+ Записать» (подпись кнопки) и шторка с итогом «Напоминание отправлено».
   Состояние панелей хранится в разметке (hidden + aria-expanded). */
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
  });

  /* «+ Записать» (C1-assign): «Записать Тимура на 14:00» и «Тимур получит уведомление о записи» следуют за выбором. */
  document.addEventListener("change", function (e) {
    var radio = e.target.closest && e.target.closest("[data-assign-radio]");
    if (!radio) return;
    var form = radio.form;
    var cta = form && form.querySelector("[data-assign-cta]");
    var note = form && form.querySelector("[data-assign-note]");
    if (cta) cta.textContent = "Записать " + radio.getAttribute("data-acc") + " на " + cta.getAttribute("data-time");
    if (note) note.textContent = radio.getAttribute("data-first") + " получит уведомление о записи";
  });

  /* Ответ на действие заменяет #today-body целиком (вместе со шторками). Кнопки с data-keep-sheet («Пришла?»,
     «Отметить всех») оставляют ту же шторку открытой; после остальных действий шторка закрывается; шторка с
     data-autoopen (итог «Напомнить») открывается сама. */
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
    var auto = document.querySelector("#today-body [data-autoopen]");
    if (id && document.getElementById(id)) {
      window.openSheet(id);
    } else {
      window.closeSheet();
      if (auto) window.openSheet(auto.id);
    }
  });
})();
