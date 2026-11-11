/* Циферблат «Выбрать своё время» (напоминание клиента о ДЗ, утренняя сводка инструктора): часы → минуты (шаг 5),
   ввод цифрами, «ОК»/«Сохранить» — HTMX-POST своего поля. Источник выбранного времени — data-clock-source, час по умолчанию — data-clock-default. */
(function () {
  "use strict";

  var root = document.querySelector("[data-clock]");
  if (!root || !document.querySelector("[data-clock-open]")) return;

  // Без JS кнопки нет — работает <noscript>-поле. Кнопка может приехать в HTMX-ответе (у клиентки «Своё»
  // живёт внутри #remind-times), поэтому показываем после каждой вставки, а открытие — делегированием.
  function showOpeners() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-clock-open]"), function (b) { b.hidden = false; });
  }
  showOpeners();
  document.addEventListener("htmx:afterSwap", showOpeners);

  var form = root.querySelector("form");
  var dial = root.querySelector("[data-clock-dial]");
  var hand = root.querySelector("[data-clock-hand]");
  var hint = root.querySelector("[data-clock-hint]");
  var hhBtn = root.querySelector("[data-clock-hh]");
  var mmBtn = root.querySelector("[data-clock-mm]");
  var valueInput = root.querySelector("[data-clock-value]");
  var dialView = root.querySelector("[data-clock-dial-view]");
  var inputsView = root.querySelector("[data-clock-inputs]");
  var kbdBtn = root.querySelector("[data-clock-kbd]");
  var hourInput = root.querySelector('[data-clock-input="hours"]');
  var minuteInput = root.querySelector('[data-clock-input="minutes"]');
  var kbdLabel = kbdBtn.getAttribute("aria-label") || "Ввести цифрами"; // подпись — из шаблона (у клиентки своя)

  var OUTER = 0.84; // радиус внешнего кольца (доля половины циферблата)
  var INNER = 0.54; // внутреннее кольцо 13–23 и 00
  var source = root.getAttribute("data-clock-source") || "#remind-times";
  var defaultHour = parseInt(root.getAttribute("data-clock-default"), 10);
  if (isNaN(defaultHour)) defaultHour = 20;
  var state = { h: defaultHour, m: 0, mode: "hours", typing: false };
  var lastFocus = null;

  function pad(n) { return (n < 10 ? "0" : "") + n; }

  function plural(n, one, few, many) {
    var d = n % 10, dd = n % 100;
    if (d === 1 && dd !== 11) return one;
    if (d >= 2 && d <= 4 && (dd < 12 || dd > 14)) return few;
    return many;
  }

  function hoursLabel(h) { return h + " " + plural(h, "час", "часа", "часов"); }
  function minutesLabel(m) { return m + " " + plural(m, "минута", "минуты", "минут"); }

  /** Числа текущего режима: [{value, label, ring}] — позиция по value. */
  function numbers() {
    var list = [];
    var i;
    if (state.mode === "hours") {
      for (i = 1; i <= 12; i++) list.push({ value: i, label: String(i), ring: OUTER, pos: i % 12 });
      for (i = 13; i <= 24; i++) list.push({ value: i % 24, label: pad(i % 24), ring: INNER, pos: i % 12 });
    } else {
      for (i = 0; i < 60; i += 5) list.push({ value: i, label: pad(i), ring: OUTER, pos: i / 5 });
    }
    return list;
  }

  function current() { return state.mode === "hours" ? state.h : state.m; }

  function render() {
    hhBtn.textContent = pad(state.h);
    mmBtn.textContent = pad(state.m);
    hhBtn.setAttribute("aria-pressed", String(state.mode === "hours"));
    mmBtn.setAttribute("aria-pressed", String(state.mode === "minutes"));
    valueInput.value = pad(state.h) + ":" + pad(state.m);
    hint.textContent = state.mode === "hours" ? "Выберите час" : "Выберите минуты";

    Array.prototype.forEach.call(dial.querySelectorAll(".clock__num"), function (b) { b.remove(); });
    var selected = null;
    numbers().forEach(function (n) {
      var angle = n.pos * 30 * Math.PI / 180;
      var b = document.createElement("button");
      b.type = "button";
      b.className = "clock__num" + (n.ring === INNER ? " clock__num--inner" : "");
      b.textContent = n.label;
      b.setAttribute("data-value", String(n.value));
      b.setAttribute("aria-label", state.mode === "hours" ? hoursLabel(n.value) : minutesLabel(n.value));
      var on = n.value === current();
      b.setAttribute("aria-pressed", String(on));
      b.style.left = (50 + 50 * n.ring * Math.sin(angle)) + "%";
      b.style.top = (50 - 50 * n.ring * Math.cos(angle)) + "%";
      if (on) selected = n;
      dial.appendChild(b);
    });
    if (selected) {
      hand.hidden = false;
      hand.style.height = (50 * selected.ring) + "%";
      hand.style.transform = "translate(-50%, -100%) rotate(" + (selected.pos * 30) + "deg)";
    } else {
      hand.hidden = true;
    }
  }

  function focusSelected() {
    var b = dial.querySelector('.clock__num[aria-pressed="true"]') || dial.querySelector(".clock__num");
    if (b) b.focus({ preventScroll: true });
  }

  function setMode(mode) {
    state.mode = mode;
    render();
  }

  function setTyping(on) {
    state.typing = on;
    dialView.hidden = on;
    inputsView.hidden = !on;
    kbdBtn.setAttribute("aria-pressed", String(on));
    kbdBtn.setAttribute("aria-label", on ? "Выбрать на циферблате" : kbdLabel);
    if (on) {
      hourInput.value = pad(state.h);
      minuteInput.value = pad(state.m);
      hourInput.focus();
      hourInput.select();
    } else {
      render();
      focusSelected();
    }
  }

  /** Текущее выбранное время из группы кнопок (source); «Выкл.» — час по умолчанию. */
  function selectedTime() {
    var b = document.querySelector(source + ' [aria-pressed="true"]');
    var m = b && /^(\d{2}):(\d{2})$/.exec(b.value);
    return m ? { h: parseInt(m[1], 10), m: parseInt(m[2], 10) } : { h: defaultHour, m: 0 };
  }

  function open() {
    var t = selectedTime();
    state.h = t.h;
    state.m = t.m - (t.m % 5);
    state.mode = "hours";
    lastFocus = document.activeElement;
    root.hidden = false;
    document.body.classList.add("sheet-open");
    if (state.typing) setTyping(false);
    render();
    focusSelected();
  }

  function close() {
    if (root.hidden) return;
    root.hidden = true;
    document.body.classList.remove("sheet-open");
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }

  /** Ввод цифрами: часы 0–23, минуты как набраны (сервер проверит шаг 5 и ответит тостом). */
  function readInputs() {
    var h = parseInt(hourInput.value, 10);
    var m = parseInt(minuteInput.value, 10);
    if (!isNaN(h) && h >= 0 && h <= 23) state.h = h;
    if (!isNaN(m) && m >= 0 && m <= 59) state.m = m;
    hhBtn.textContent = pad(state.h);
    mmBtn.textContent = pad(state.m);
    valueInput.value = pad(state.h) + ":" + pad(state.m);
  }

  document.addEventListener("click", function (e) {
    if (e.target.closest && e.target.closest("[data-clock-open]")) open();
  });

  root.addEventListener("click", function (e) {
    if (e.target === root) return close(); // клик по затемнению
    var num = e.target.closest(".clock__num");
    if (num) {
      var v = parseInt(num.getAttribute("data-value"), 10);
      if (state.mode === "hours") {
        state.h = v;
        setMode("minutes"); // после часа — сразу минуты
      } else {
        state.m = v;
        render();
      }
      focusSelected();
      return;
    }
    var part = e.target.closest("[data-clock-mode]");
    if (part) {
      if (state.typing) setTyping(false);
      setMode(part.getAttribute("data-clock-mode"));
      focusSelected();
      return;
    }
    if (e.target.closest("[data-clock-kbd]")) return setTyping(!state.typing);
    if (e.target.closest("[data-clock-cancel]")) close();
  });

  [hourInput, minuteInput].forEach(function (input) {
    input.addEventListener("input", function () {
      input.value = input.value.replace(/\D/g, "").slice(0, 2);
      readInputs();
      if (input === hourInput && input.value.length === 2) minuteInput.focus();
    });
  });

  form.addEventListener("submit", function () {
    if (state.typing) readInputs();
  });

  // Ответ на «ОК» пришёл: успех — закрыть; ошибку (400) показать тостом и обновить кнопки, диалог оставить
  form.addEventListener("htmx:afterRequest", function (e) {
    if (e.detail && e.detail.xhr && e.detail.xhr.status >= 200 && e.detail.xhr.status < 300) close();
  });

  document.addEventListener("htmx:beforeSwap", function (e) {
    var elt = e.detail && e.detail.requestConfig && e.detail.requestConfig.elt;
    if (e.detail.xhr && e.detail.xhr.status === 400 && elt && elt.closest && elt.closest("[data-remind]")) {
      e.detail.shouldSwap = true; // в ответе 400 — те же кнопки и тост с причиной
      e.detail.isError = false;
    }
  });

  root.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
      return;
    }
    if (e.key === "Tab") { // фокус не уходит из диалога
      var items = Array.prototype.filter.call(
        root.querySelectorAll("button, input:not([type=hidden])"),
        function (el) { return !el.disabled && el.offsetParent !== null; });
      if (!items.length) return;
      var first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
})();
