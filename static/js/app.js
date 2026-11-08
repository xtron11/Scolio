/* Scolio — общие JS-хелперы: тост, шторки, связка с HTMX. Без сборщика. */
(function () {
  "use strict";

  var toastTimer = null;

  /** Показать тост внизу экрана. */
  function showToast(text, ms) {
    var el = document.getElementById("toast");
    if (!el || !text) return;
    el.textContent = text;
    el.hidden = false;
    // перезапуск анимации появления
    el.style.animation = "none";
    void el.offsetWidth;
    el.style.animation = "";
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, ms || 3500);
  }

  var lastFocus = null;

  /** Открыть шторку по id (элемент .sheet-backdrop). */
  function openSheet(id) {
    var el = typeof id === "string" ? document.getElementById(id) : id;
    if (!el) return;
    lastFocus = document.activeElement;
    el.hidden = false;
    document.body.classList.add("sheet-open");
    var focusable = el.querySelector("[autofocus], button, a[href], input, select, textarea");
    if (focusable) focusable.focus({ preventScroll: true });
  }

  /** Закрыть шторку по id; без id — все открытые. */
  function closeSheet(id) {
    var list = id
      ? [typeof id === "string" ? document.getElementById(id) : id]
      : Array.prototype.slice.call(document.querySelectorAll(".sheet-backdrop:not([hidden])"));
    list.forEach(function (el) { if (el) el.hidden = true; });
    if (!document.querySelector(".sheet-backdrop:not([hidden])")) {
      document.body.classList.remove("sheet-open");
      if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
    }
  }

  document.addEventListener("click", function (e) {
    var opener = e.target.closest("[data-sheet-open]");
    if (opener) {
      e.preventDefault();
      openSheet(opener.getAttribute("data-sheet-open"));
      return;
    }
    var closer = e.target.closest("[data-sheet-close]");
    if (closer) {
      e.preventDefault();
      closeSheet(closer.closest(".sheet-backdrop"));
      return;
    }
    // клик по затемнению вокруг шторки
    if (e.target.classList && e.target.classList.contains("sheet-backdrop")) {
      closeSheet(e.target);
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeSheet();
  });

  // Тост с сервера: заголовок HX-Trigger: {"toast": "текст"}
  document.addEventListener("toast", function (e) {
    var d = e.detail;
    var text = d && (typeof d.value === "string" ? d.value : d.text);
    if (typeof d === "string") text = d;
    showToast(text);
  });

  document.addEventListener("htmx:afterSwap", function (e) {
    // HTMX-фрагмент загружен внутрь шторки — открыть её
    var target = e.detail && e.detail.target;
    var sheet = target && target.closest && target.closest(".sheet-backdrop");
    if (sheet && sheet.hidden) openSheet(sheet);
  });

  document.addEventListener("htmx:responseError", function () {
    showToast("Что-то пошло не так — попробуйте ещё раз");
  });
  document.addEventListener("htmx:sendError", function () {
    showToast("Нет связи — проверьте интернет и попробуйте ещё раз");
  });

  // Сообщение Django messages, отрендеренное в разметке, — показать после загрузки
  document.addEventListener("DOMContentLoaded", function () {
    var el = document.getElementById("toast");
    if (el && el.dataset.message) showToast(el.dataset.message, 4000);
  });

  window.showToast = showToast;
  window.openSheet = openSheet;
  window.closeSheet = closeSheet;
})();
