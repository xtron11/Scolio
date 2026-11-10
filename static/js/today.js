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

/* Полоса дней: стрелки «‹ ›» листают на ширину видимой части, выбранный день — по центру.
   Без JS стрелки остаются hidden и полоса просто прокручивается. Блок #today-body меняется HTMX целиком — инициализация на htmx:load. */
(function () {
  "use strict";

  var reduce = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  function behavior() { return reduce && reduce.matches ? "auto" : "smooth"; }

  function update(box) {
    var track = box.querySelector("[data-day-track]");
    var prev = box.querySelector('[data-day-scroll="-1"]');
    var next = box.querySelector('[data-day-scroll="1"]');
    if (!track || !prev || !next) return;
    var max = track.scrollWidth - track.clientWidth;
    var overflow = max > 1;
    prev.hidden = next.hidden = !overflow;
    box.classList.toggle("day-scroller--overflow", overflow);
    prev.disabled = track.scrollLeft <= 1;
    next.disabled = track.scrollLeft >= max - 1;
  }

  function center(box) {
    var track = box.querySelector("[data-day-track]");
    var current = track && track.querySelector('[aria-current="date"]');
    if (!current) return;
    var left = current.offsetLeft - (track.clientWidth - current.offsetWidth) / 2;
    track.scrollLeft = Math.max(0, left);
  }

  function init(root) {
    var boxes = root.querySelectorAll ? root.querySelectorAll("[data-day-scroller]") : [];
    if (root.matches && root.matches("[data-day-scroller]")) boxes = [root];
    Array.prototype.forEach.call(boxes, function (box) {
      if (box.dataset.ready) return;
      box.dataset.ready = "1";
      var track = box.querySelector("[data-day-track]");
      if (!track) return;
      update(box);  // сначала показать стрелки: от них зависит ширина полосы
      center(box);
      update(box);
      track.addEventListener("scroll", function () { update(box); }, { passive: true });
    });
  }

  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-day-scroll]");
    if (!btn) return;
    var box = btn.closest("[data-day-scroller]");
    var track = box && box.querySelector("[data-day-track]");
    if (!track) return;
    var step = Math.max(track.clientWidth * 0.85, 100);
    track.scrollBy({ left: step * Number(btn.getAttribute("data-day-scroll")), behavior: behavior() });
  });

  window.addEventListener("resize", function () {
    Array.prototype.forEach.call(document.querySelectorAll("[data-day-scroller]"), update);
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { init(document); });
  } else {
    init(document);
  }
  document.addEventListener("htmx:load", function (e) { init(e.target || document); });
})();
