/* Шторка «Выбрать период» на Прогрессе: год со стрелками, 12 месяцев, выбор первого и последнего.
   Данные — на [data-period]: data-first / data-last (YYYY-MM, доступные границы), data-default-from, data-hint.
   «Показать …» шлёт существующий диапазон ?mode=range&from=&to= (HTMX-подмена #progress-view). */
(function () {
  "use strict";

  var root = document.querySelector("[data-period]");
  if (!root) return;

  var NAMES = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"];
  var grid = root.querySelector("[data-period-months]");
  var yearLabel = root.querySelector("[data-period-year-label]");
  var hint = root.querySelector("[data-period-hint]");
  var cta = root.querySelector("[data-period-cta]");
  var prev = root.querySelector('[data-period-year="-1"]');
  var next = root.querySelector('[data-period-year="1"]');
  var baseHint = root.getAttribute("data-hint");

  function index(key) {
    var p = key.split("-");
    return parseInt(p[0], 10) * 12 + parseInt(p[1], 10) - 1;
  }
  function key(i) { return Math.floor(i / 12) + "-" + ("0" + ((i % 12) + 1)).slice(-2); }

  var first = index(root.getAttribute("data-first"));
  var last = index(root.getAttribute("data-last"));
  var from = index(root.getAttribute("data-default-from"));
  var to = last;
  var year = Math.floor(last / 12);

  function lower(i) { return NAMES[i % 12].toLowerCase(); }

  function pick(i) {
    if (to === null && i >= from) to = i;
    else { from = i; to = null; }
    render();
  }

  function render() {
    yearLabel.textContent = String(year);
    prev.disabled = (year - 1) * 12 + 11 < first;
    next.disabled = (year + 1) * 12 > last;
    grid.textContent = "";
    NAMES.forEach(function (name, m) {
      var i = year * 12 + m;
      var btn = document.createElement("button");
      var edge = i === from || i === to;
      var inside = to !== null && i > from && i < to;
      btn.type = "button";
      btn.className = "period-sheet__month" + (edge ? " is-edge" : inside ? " is-inside" : "");
      btn.textContent = name;
      btn.setAttribute("aria-pressed", edge ? "true" : "false");
      if (i < first || i > last) btn.disabled = true;
      else btn.addEventListener("click", function () { pick(i); });
      grid.appendChild(btn);
    });
    hint.textContent = to === null ? "Теперь выберите последний месяц" : baseHint;
    var end = to === null ? from : to;
    cta.textContent = "Показать " + lower(from) + (end !== from ? " — " + lower(end) : "");
    var url = root.getAttribute("data-url") + "?mode=range&from=" + key(from) + "&to=" + key(end);
    cta.setAttribute("href", url);
  }

  [prev, next].forEach(function (btn) {
    btn.addEventListener("click", function () {
      year += parseInt(btn.getAttribute("data-period-year"), 10);
      render();
    });
  });

  // при открытии подхватываем выбранный сейчас диапазон
  document.addEventListener("click", function (e) {
    if (!e.target.closest("[data-sheet-open=\"period-sheet\"]")) return;
    var view = document.getElementById("progress-view");
    var f = view && view.getAttribute("data-from");
    var t = view && view.getAttribute("data-to");
    if (f && t) {
      from = Math.min(Math.max(index(f), first), last);
      to = Math.min(Math.max(index(t), first), last);
    } else {
      from = index(root.getAttribute("data-default-from"));
      to = last;
    }
    year = Math.floor((to === null ? from : to) / 12);
    render();
  });

  cta.addEventListener("click", function (e) {
    if (!window.htmx) return; // без HTMX — обычный переход по href
    e.preventDefault();
    var url = cta.getAttribute("href");
    if (window.closeSheet) window.closeSheet("period-sheet");
    window.htmx.ajax("GET", url, { target: "#progress-view", swap: "outerHTML" }).then(function () {
      window.history.pushState({}, "", url);
    });
  });

  render();
})();
