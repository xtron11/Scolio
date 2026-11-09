/* «Проверка ДЗ»: «+ Отметка m:ss» по текущему времени плеера (в позицию курсора), чипы готовых фраз.
   Блок #review меняется HTMX целиком, поэтому обработчики — делегированные на document. */
(function () {
  "use strict";

  function stamp(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    return Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0");
  }

  function note() { return document.getElementById("note"); }

  function insertAtCursor(area, text) {
    var start = area.selectionStart != null ? area.selectionStart : area.value.length;
    var end = area.selectionEnd != null ? area.selectionEnd : start;
    var before = area.value.slice(0, start);
    if (before && !/\s$/.test(before)) text = " " + text;
    area.value = before + text + area.value.slice(end);
    var pos = start + text.length;
    area.focus();
    area.setSelectionRange(pos, pos);
  }

  function append(area, phrase) {
    var text = /[.!?…]$/.test(phrase) ? phrase : phrase + ".";
    var value = area.value.replace(/\s+$/, "");
    area.value = value ? value + " " + text : text;
    area.focus();
    area.setSelectionRange(area.value.length, area.value.length);
  }

  // timeupdate не всплывает — ловим на фазе захвата
  document.addEventListener("timeupdate", function (e) {
    if (e.target.id !== "review-video") return;
    var label = document.querySelector("[data-review-time]");
    if (label) label.textContent = stamp(e.target.currentTime);
  }, true);

  document.addEventListener("click", function (e) {
    var area = note();
    if (!area) return;
    if (e.target.closest("[data-review-stamp]")) {
      var video = document.getElementById("review-video");
      insertAtCursor(area, "[" + stamp(video ? video.currentTime : 0) + "] ");
      return;
    }
    var chip = e.target.closest("[data-review-phrase]");
    if (chip) append(area, chip.getAttribute("data-review-phrase"));
  });
})();
