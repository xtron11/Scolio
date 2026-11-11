/* Выбор окна на клиенте («Запись» и «Вся неделя»): без запросов.
   Выбираемый элемент — [data-pick-slot="<pk>"] с data-pick-title и data-pick-sub;
   плашка [data-pick-bar] (title/sub внутри — [data-pick-title], [data-pick-sub]) показывает выбранное,
   кнопка [data-pick-book] открывает шторку book-<pk>. */
(function () {
  "use strict";
  var picked = null;

  function bar() { return document.querySelector("[data-pick-bar]"); }

  function items() { return document.querySelectorAll("[data-pick-slot]"); }

  function mark(el, on) {
    var label = el.querySelector("[data-pick-label]");
    var radio = el.querySelector("input[type=radio]");
    el.classList.toggle("is-picked", on);
    if (el.getAttribute("role") === "radio") el.setAttribute("aria-checked", on ? "true" : "false");
    if (radio) radio.checked = on;
    if (label) {
      if (label.dataset.pickLabelDefault === undefined) label.dataset.pickLabelDefault = label.textContent;
      label.textContent = on ? label.dataset.pickLabelPicked : label.dataset.pickLabelDefault;
    }
  }

  function render() {
    var panel = bar();
    var current = null;
    items().forEach(function (el) {
      var on = el.getAttribute("data-pick-slot") === picked;
      mark(el, on);
      if (on) current = el;
    });
    if (!current) picked = null;
    document.body.classList.toggle("has-pick-bar", !!current);
    if (!panel) return;
    panel.hidden = !current;
    if (current) {
      panel.querySelector("[data-pick-title]").textContent = current.getAttribute("data-pick-title");
      panel.querySelector("[data-pick-sub]").textContent = current.getAttribute("data-pick-sub");
    }
  }

  document.addEventListener("click", function (e) {
    var el = e.target.closest("[data-pick-slot]");
    if (el) {
      picked = el.getAttribute("data-pick-slot");
      render();
      return;
    }
    if (e.target.closest("[data-pick-book]") && picked && window.openSheet) window.openSheet("book-" + picked);
  });

  document.addEventListener("htmx:beforeSwap", function (e) {
    var target = e.detail && e.detail.target;
    if (target && (target.id === "booking-board" || target.id === "week-board") && window.closeSheet) window.closeSheet();
  });

  // выбор переживает перерисовку блока, только если окно всё ещё на экране
  document.addEventListener("htmx:afterSettle", function (e) {
    var target = e.detail && e.detail.elt;
    if (target && (target.id === "booking-board" || target.id === "week-board")) render();
  });
})();
