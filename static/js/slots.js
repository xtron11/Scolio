/* «Создать запись»: правка новых окон справа (тип, «Убрать», «+ Добавить окно», «Сбросить по шаблону»),
   пересборка окон при смене шаблона/длительности, закрытие «Удалить окно?» перед запросом. */
(function () {
  "use strict";

  function form() { return document.getElementById("slots-form"); }
  function side() { return document.getElementById("slots-preview"); }

  function refresh() {
    var f = form();
    if (f && window.htmx) window.htmx.trigger(f, "slots:refresh");
  }

  function hidden(name, value) {
    var input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    return input;
  }

  /** Убрать правки окон — сервер нарежет их заново по шаблону и длительности. */
  function clearWindows() {
    var s = side();
    if (!s) return;
    s.querySelectorAll("[data-window], input[name='windows'], input[name='add']").forEach(function (el) { el.remove(); });
  }

  var KIND_LABEL = { individual: "Индивидуальная", group: "Группа · до 2" };

  document.addEventListener("click", function (e) {
    var kindBtn = e.target.closest("[data-kind-toggle]");
    if (kindBtn) {
      var input = kindBtn.closest("[data-window]").querySelector("input[name='win_kind']");
      input.value = input.value === "group" ? "individual" : "group";
      kindBtn.textContent = KIND_LABEL[input.value];
      kindBtn.classList.toggle("chip--group", input.value === "group");
      refresh();
      return;
    }
    var removeBtn = e.target.closest("[data-window-remove]");
    if (removeBtn) {
      removeBtn.closest("[data-window]").remove();
      refresh();
      return;
    }
    if (e.target.closest("[data-window-add]")) {
      var s = side();
      if (!s.querySelector("input[name='windows']")) s.appendChild(hidden("windows", "1"));
      s.appendChild(hidden("add", "1"));
      refresh();
      return;
    }
    if (e.target.closest("[data-windows-reset]")) {
      clearWindows();
      refresh();
    }
  });

  // Смена шаблона или длительности пересобирает окна; смена типа по умолчанию — меняет тип у всех окон.
  document.addEventListener("change", function (e) {
    var name = e.target && e.target.name;
    if (name === "tpl" || name === "duration" || name === "minutes" || name === "start" || name === "end") {
      clearWindows();
    } else if (name === "kind" && e.target.checked) {
      var s = side();
      if (s) s.querySelectorAll("input[name='win_kind']").forEach(function (el) { el.value = e.target.value; });
    }
  }, true);

  // «Да, удалить» в диалоге — закрыть шторку до того, как ответ заменит колонку.
  document.addEventListener("htmx:beforeRequest", function (e) {
    var elt = e.detail && e.detail.elt;
    if (elt && elt.closest && elt.closest(".sheet-backdrop") && window.closeSheet) window.closeSheet();
  });

  // Шаблон сохранён или удалён (блок чипов заменён) — пересчитать предпросмотр.
  document.addEventListener("htmx:afterRequest", function (e) {
    var path = e.detail && e.detail.pathInfo && e.detail.pathInfo.requestPath;
    if (e.detail.successful && path && path.indexOf("/coach/slots/templates/") !== -1) refresh();
  });
})();
