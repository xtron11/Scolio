/* «Создать запись»: переключатель типа и «Убрать» у окна в предпросмотре, сброс правок при смене интервала. */
(function () {
  "use strict";

  function form() { return document.getElementById("slots-form"); }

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

  function clearOverrides(kindsOnly) {
    var f = form();
    if (!f) return;
    f.querySelectorAll('#slots-preview input[type="hidden"]').forEach(function (el) {
      if (el.name.indexOf("kind_") === 0 || (!kindsOnly && el.name === "off")) el.remove();
    });
  }

  document.addEventListener("click", function (e) {
    var kindBtn = e.target.closest("[data-kind-toggle]");
    if (kindBtn) {
      var key = kindBtn.getAttribute("data-kind-toggle");
      var next = kindBtn.getAttribute("data-kind") === "group" ? "individual" : "group";
      var old = form().querySelector('input[name="kind_' + key + '"]');
      if (old) old.remove();
      kindBtn.after(hidden("kind_" + key, next));
      refresh();
      return;
    }
    var offBtn = e.target.closest("[data-off-toggle]");
    if (offBtn) {
      var k = offBtn.getAttribute("data-off-toggle");
      var existing = Array.prototype.find.call(form().querySelectorAll('input[name="off"]'), function (el) {
        return el.value === k;
      });
      if (existing) existing.remove(); else offBtn.after(hidden("off", k));
      refresh();
    }
  });

  // Правки отдельных окон сбрасываются, когда меняется нарезка (как в макете); смена типа по умолчанию — только типы.
  document.addEventListener("change", function (e) {
    var name = e.target && e.target.name;
    if (name === "kind") clearOverrides(true);
    else if (name === "tpl" || name === "duration" || name === "start" || name === "end") clearOverrides(false);
  }, true);

  // Шаблон сохранён или удалён (блок чипов заменён) — пересчитать предпросмотр.
  document.addEventListener("htmx:afterRequest", function (e) {
    var path = e.detail && e.detail.pathInfo && e.detail.pathInfo.requestPath;
    if (e.detail.successful && path && path.indexOf("/coach/slots/templates/") !== -1) refresh();
  });
})();
