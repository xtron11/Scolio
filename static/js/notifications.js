/* «Уведомления» (клиент и инструктор): перед заменой списка закрыть шторку «Очистить уведомления?» — она внутри заменяемого блока. */
(function () {
  "use strict";
  document.addEventListener("htmx:beforeSwap", function (e) {
    var target = e.detail && e.detail.target;
    if (target && (target.id === "notif-list" || target.id === "coach-notif") && window.closeSheet) window.closeSheet();
  });
})();
