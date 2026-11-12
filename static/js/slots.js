/* «Создать запись» (S1-form): окна формы — скрытые win_start/win_end/win_kind в строках [data-window].
   «+ Добавить окно» и «⋯» открывают шторку #win-sheet (S1-custom / S1-edit): «Начало»/«Конец» — циферблат
   (часы, затем минуты шагом 5; после минут начала — сразу конец), тип, «Удалить окно» при правке.
   «Добавить»/«Сохранить» и «×» в строке меняют поля формы и просят сервер перерисовать её (slots:refresh). */
(function () {
  "use strict";

  var sheet = document.getElementById("win-sheet");
  if (!sheet) return;

  var LAST = 23 * 60 + 55;
  var title = sheet.querySelector("[data-win-title]");
  var picker = sheet.querySelector("[data-win-picker]");
  var dial = sheet.querySelector("[data-win-dial]");
  var hand = sheet.querySelector("[data-win-hand]");
  var hint = sheet.querySelector("[data-win-hint]");
  var saveBtn = sheet.querySelector("[data-win-save]");
  var doneBtn = sheet.querySelector("[data-win-done]");
  var deleteBtn = sheet.querySelector("[data-win-delete]");
  var error = sheet.querySelector("[data-win-error]");
  // from/to — минуты от полуночи; picking — какой край выбирается (null — циферблат скрыт); mode — h|m
  var state = { row: null, from: 720, to: 780, kind: "individual", picking: null, mode: "h" };

  function form() { return document.getElementById("slots-form"); }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function fmt(m) { return pad(Math.floor(m / 60)) + ":" + pad(m % 60); }
  function parse(v) {
    var m = /^(\d{2}):(\d{2})$/.exec(v || "");
    return m ? parseInt(m[1], 10) * 60 + parseInt(m[2], 10) : null;
  }
  function plural(n, one, few, many) {
    var d = n % 10, dd = n % 100;
    if (d === 1 && dd !== 11) return one;
    if (d >= 2 && d <= 4 && (dd < 12 || dd > 14)) return few;
    return many;
  }

  function refresh() {
    var f = form();
    if (f && window.htmx) window.htmx.trigger(f, "slots:refresh");
  }

  function field(row, name) { return row.querySelector("input[name='" + name + "']"); }

  /** Новое значение края; конец всегда позже начала, если это возможно до 23:55. */
  function setEdge(v) {
    if (state.picking === "from") {
      state.from = v;
      if (state.to <= v) state.to = Math.min(v + 60, LAST);
    } else {
      state.to = v <= state.from ? Math.min(state.from + 30, LAST) : v;
    }
  }

  function marks() {
    var list = [], i;
    if (state.mode === "h") {
      for (i = 0; i < 12; i++) list.push({ v: i === 0 ? 12 : i, pos: i, outer: true });
      for (i = 0; i < 12; i++) list.push({ v: i === 0 ? 0 : i + 12, pos: i, outer: false });
    } else {
      for (i = 0; i < 12; i++) list.push({ v: i * 5, pos: i, outer: true });
    }
    return list;
  }

  function renderDial() {
    Array.prototype.forEach.call(dial.querySelectorAll(".sf-mark"), function (b) { b.remove(); });
    var cur = state.picking === "to" ? state.to : state.from;
    var sel = state.mode === "h" ? Math.floor(cur / 60) : cur % 60 - (cur % 5);
    var handAt = null;
    marks().forEach(function (k) {
      var angle = k.pos * Math.PI / 6, r = k.outer ? 0.8 : 0.5;
      var x = 50 + 50 * r * Math.sin(angle), y = 50 - 50 * r * Math.cos(angle);
      var b = document.createElement("button");
      var on = k.v === sel;
      b.type = "button";
      b.className = "sf-mark" + (k.outer ? "" : " sf-mark--inner");
      b.textContent = state.mode === "h" && k.outer ? String(k.v) : pad(k.v);
      b.setAttribute("data-value", String(k.v));
      b.setAttribute("aria-pressed", String(on));
      b.setAttribute("aria-label", state.mode === "h" ? k.v + " " + plural(k.v, "час", "часа", "часов")
        : k.v + " " + plural(k.v, "минута", "минуты", "минут"));
      b.style.left = x + "%";
      b.style.top = y + "%";
      if (on) handAt = { x: x, y: y };
      dial.appendChild(b);
    });
    hand.style.visibility = handAt ? "visible" : "hidden";
    if (handAt) {
      hand.setAttribute("x2", String(handAt.x * 2.4));
      hand.setAttribute("y2", String(handAt.y * 2.4));
    }
  }

  function render() {
    ["from", "to"].forEach(function (key) {
      var btn = sheet.querySelector('[data-win-edge="' + key + '"]');
      var value = key === "from" ? state.from : state.to;
      sheet.querySelector('[data-win-value="' + key + '"]').textContent = fmt(value);
      btn.setAttribute("aria-pressed", String(state.picking === key));
      btn.setAttribute("aria-label", (key === "from" ? "Начало " : "Конец ") + fmt(value) + ", выбрать время");
    });
    Array.prototype.forEach.call(sheet.querySelectorAll("[data-win-kind]"), function (b) {
      b.setAttribute("aria-checked", String(b.getAttribute("data-win-kind") === state.kind));
    });
    var picking = !!state.picking;
    picker.hidden = !picking;
    doneBtn.hidden = !picking;
    Array.prototype.forEach.call(sheet.querySelectorAll("[data-win-idle]"), function (b) { b.hidden = picking; });
    deleteBtn.hidden = picking || !state.row;
    var bad = state.to <= state.from;
    saveBtn.disabled = bad;
    error.hidden = !bad;
    if (picking) {
      hint.textContent = (state.picking === "to" ? "Конец: " : "Начало: ")
        + (state.mode === "h" ? "выберите час" : "выберите минуты");
      renderDial();
    }
  }

  function open(row) {
    state.row = row;
    state.picking = null;
    state.mode = "h";
    if (row) {
      state.from = parse(field(row, "win_start").value);
      state.to = parse(field(row, "win_end").value);
      state.kind = field(row, "win_kind").value;
    } else {
      var rows = form().querySelectorAll("[data-window]");
      var last = rows.length ? rows[rows.length - 1] : null;
      state.from = last ? Math.min(parse(field(last, "win_end").value), LAST) : 12 * 60;
      state.to = Math.min(state.from + 60, LAST);
      state.kind = last ? field(last, "win_kind").value : "individual";
    }
    title.textContent = row ? "Изменить окно" : "Добавить окно";
    saveBtn.textContent = row ? "Сохранить" : "Добавить";
    render();
    if (window.openSheet) window.openSheet(sheet);
  }

  function hidden(name, value) {
    var input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    return input;
  }

  function save() {
    if (state.to <= state.from) return;
    var row = state.row;
    if (!row) {
      row = document.createElement("div");
      row.setAttribute("data-window", "");
      row.hidden = true;
      row.appendChild(hidden("win_start", ""));
      row.appendChild(hidden("win_end", ""));
      row.appendChild(hidden("win_kind", ""));
      form().querySelector("[data-windows]").appendChild(row);
    }
    field(row, "win_start").value = fmt(state.from);
    field(row, "win_end").value = fmt(state.to);
    field(row, "win_kind").value = state.kind;
    if (window.closeSheet) window.closeSheet(sheet);
    refresh();
  }

  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!t.closest) return;
    if (t.closest("[data-window-add]")) return open(null);
    var edit = t.closest("[data-window-edit]");
    if (edit) return open(edit.closest("[data-window]"));
    var remove = t.closest("[data-window-remove]");
    if (remove) {
      remove.closest("[data-window]").remove();
      return refresh();
    }
    if (!sheet.contains(t)) return;
    var edge = t.closest("[data-win-edge]");
    if (edge) {
      state.picking = edge.getAttribute("data-win-edge");
      state.mode = "h";
      return render();
    }
    var mark = t.closest(".sf-mark");
    if (mark) {
      var v = parseInt(mark.getAttribute("data-value"), 10);
      var cur = state.picking === "to" ? state.to : state.from;
      if (state.mode === "h") {
        setEdge(Math.min(v * 60 + cur % 60, LAST));
        state.mode = "m";
      } else {
        setEdge(Math.floor(cur / 60) * 60 + v);
        state.picking = state.picking === "from" ? "to" : null;
        state.mode = "h";
      }
      render();
      var next = dial.querySelector('.sf-mark[aria-pressed="true"]') || doneBtn;
      if (state.picking && next.focus) next.focus({ preventScroll: true });
      return;
    }
    var kind = t.closest("[data-win-kind]");
    if (kind) {
      state.kind = kind.getAttribute("data-win-kind");
      return render();
    }
    if (t.closest("[data-win-done]")) {
      state.picking = null;
      return render();
    }
    if (t.closest("[data-win-save]")) return save();
    if (t.closest("[data-win-delete]") && state.row) {
      state.row.remove();
      if (window.closeSheet) window.closeSheet(sheet);
      refresh();
    }
  });
})();
