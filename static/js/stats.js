/* Статистика: повтор анимации серии, подтверждение смены типа клиента, обновление таблицы после «Добавить клиента». */
(function () {
  "use strict";

  // Карточка серии: клик повторяет анимацию (при prefers-reduced-motion она выключена в CSS)
  document.addEventListener("click", function (e) {
    var card = e.target.closest("[data-streak-replay]");
    if (!card) return;
    card.classList.add("is-replaying");
    void card.offsetWidth;
    card.classList.remove("is-replaying");
  });

  // Таблица клиентов: кнопка типа → шторка подтверждения
  var pending = null;

  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-type-toggle]");
    if (!btn) return;
    var sheet = document.getElementById("type-sheet");
    if (!sheet) return;
    pending = btn.getAttribute("data-url");
    sheet.querySelector("[data-type-name]").textContent = btn.getAttribute("data-name");
    sheet.querySelector("[data-type-change]").textContent =
      btn.getAttribute("data-from") + " → " + btn.getAttribute("data-to");
    window.openSheet(sheet);
  });

  document.addEventListener("submit", function (e) {
    var form = e.target.closest && e.target.closest("[data-type-form]");
    if (!form) return;
    e.preventDefault();
    if (!pending || !window.htmx) return;
    var filters = document.getElementById("clients-filter");
    var values = {};
    if (filters) new FormData(filters).forEach(function (v, k) { values[k] = v; });
    window.htmx.ajax("POST", pending, {
      source: form, target: "#clients-table", swap: "innerHTML", values: values
    }).then(function () { window.closeSheet("type-sheet"); });
  });

  // После создания клиента в шторке — обновить таблицу под текущими фильтрами
  document.addEventListener("htmx:afterSwap", function (e) {
    var t = e.detail && e.detail.target;
    if (t && t.id === "add-client-body" && window.htmx && document.getElementById("clients-filter")) {
      window.htmx.trigger("#clients-filter", "change");
    }
  });
})();
