/* Аккаунты: «Сгенерировать» пароль, «Скопировать» текст, автозагрузка аватара. Делегирование — работает и для HTMX-фрагментов. */
(function () {
  "use strict";

  function randomPassword(alphabet, length) {
    var out = "";
    var buf = new Uint32Array(length);
    window.crypto.getRandomValues(buf);
    for (var i = 0; i < length; i++) out += alphabet[buf[i] % alphabet.length];
    return out;
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (resolve, reject) {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      if (ok) { resolve(); } else { reject(); }
    });
  }

  document.addEventListener("click", function (e) {
    var gen = e.target.closest("[data-generate-password]");
    if (gen) {
      var input = document.getElementById(gen.getAttribute("data-generate-password"));
      if (input) input.value = randomPassword(gen.getAttribute("data-alphabet"), 8);
      return;
    }
    var copy = e.target.closest("[data-copy]");
    if (copy) {
      var src = document.getElementById(copy.getAttribute("data-copy"));
      if (!src) return;
      copyText(src.textContent).then(
        function () { window.showToast("Скопировано"); },
        function () { window.showToast("Не получилось скопировать — выделите текст вручную"); }
      );
    }
  });

  // Выбор файла аватара сразу отправляет форму
  document.addEventListener("change", function (e) {
    if (e.target.matches && e.target.matches("[data-autosubmit]") && e.target.files && e.target.files.length) {
      e.target.form.submit();
    }
  });
})();
