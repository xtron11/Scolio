/* Аккаунты: «Сгенерировать» пароль, «Скопировать» текст (K-added: «✓ Скопировано»), «Поиск» у плиток клиентов, календарь карточки клиента, автозагрузка аватара, «Сменить пароль» (чек-лист), глаз у пароля. Делегирование — работает и для HTMX-фрагментов. */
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
        function () {
          // «Скопировать текст» → «✓ Скопировано» (K-added); без подписи — тост
          var done = copy.getAttribute("data-copied-label");
          if (done) { copy.textContent = done; copy.classList.add("is-copied"); } else { window.showToast("Скопировано"); }
        },
        function () { window.showToast("Не получилось скопировать — выделите текст вручную"); }
      );
      return;
    }
    // «Поиск» у плиток клиентов (K3-grid): показать/скрыть поле
    var search = e.target.closest("[data-search-toggle]");
    if (search) {
      var form = document.getElementById(search.getAttribute("aria-controls"));
      if (!form) return;
      var open = form.hidden;
      form.hidden = !open;
      search.setAttribute("aria-expanded", String(open));
      if (open) { var q = form.querySelector("input[type=search]"); if (q) q.focus(); }
      return;
    }
    // календарь карточки клиента (K-profile): выбранный день и его подробности под календарём
    var day = e.target.closest("[data-cal] [data-day-title]");
    if (day) {
      Array.prototype.forEach.call(day.parentNode.querySelectorAll("[data-day-title]"), function (el) {
        el.setAttribute("aria-pressed", String(el === day));
      });
      var info = document.getElementById("day-info");
      if (!info) return;
      info.querySelector("[data-day-title-out]").textContent = day.getAttribute("data-day-title");
      info.querySelector("[data-day-sub-out]").textContent = day.getAttribute("data-day-sub");
      info.querySelector("[data-day-dot]").className = "kc-info__dot kc-info__dot--" + day.getAttribute("data-day-tone");
    }
  });

  // шторка, пришедшая открытой с сервера («Записать» без HTMX)
  document.addEventListener("DOMContentLoaded", function () {
    var auto = document.querySelector(".sheet-backdrop[data-autoopen]");
    if (auto && window.openSheet) window.openSheet(auto);
  });

  // Выбор файла аватара сразу отправляет форму
  document.addEventListener("change", function (e) {
    if (e.target.matches && e.target.matches("[data-autosubmit]") && e.target.files && e.target.files.length) {
      e.target.form.submit();
    }
  });

  // «Сменить пароль» клиентки: глаз показывает/скрывает новый пароль; чек-лист и «Пароли не совпадают» — по вводу.
  // Те же правила проверяет сервер (accounts.forms.ClientPasswordForm); здесь только подсказка.
  var pwdForm = document.querySelector("[data-pwd-form]");
  if (pwdForm) {
    var newInput = pwdForm.querySelector("[data-pwd-new]");
    var repeatInput = pwdForm.querySelector("[data-pwd-repeat]");
    var mismatch = pwdForm.querySelector("[data-pwd-mismatch]");
    var rules = {
      length: function (v) { return v.length >= 8; },
      digit: function (v) { return /[0-9]/.test(v); }
    };

    var checkRules = function () {
      var v = newInput.value;
      Array.prototype.forEach.call(pwdForm.querySelectorAll("[data-pwd-rule]"), function (el) {
        var rule = rules[el.getAttribute("data-pwd-rule")];
        el.setAttribute("data-ok", String(!!(rule && rule(v))));
      });
    };

    var checkRepeat = function () {
      var differs = repeatInput.value !== "" && repeatInput.value !== newInput.value;
      mismatch.hidden = !differs;
      repeatInput.closest("[data-pwd-repeat-field]").classList.toggle("pwd-field--invalid", differs);
      if (differs) repeatInput.setAttribute("aria-invalid", "true");
      else repeatInput.removeAttribute("aria-invalid");
      Array.prototype.forEach.call(pwdForm.querySelectorAll("[data-pwd-server-error]"), function (el) {
        el.hidden = true; // ответ сервера устарел — дальше подсказывает живая проверка
      });
    };

    newInput.addEventListener("input", function () {
      checkRules();
      if (repeatInput.value) checkRepeat();
    });
    repeatInput.addEventListener("input", checkRepeat);
    checkRules();
  }

  // Глаз у пароля (вход и «Сменить пароль»): показывает/скрывает поле из aria-controls.
  function setShown(eye, show) {
    var input = document.getElementById(eye.getAttribute("aria-controls"));
    if (!input) return;
    input.type = show ? "text" : "password";
    eye.setAttribute("aria-label", show ? "Скрыть пароль" : "Показать пароль");
    eye.setAttribute("data-shown", String(show));
  }

  document.addEventListener("click", function (e) {
    var eye = e.target.closest && e.target.closest("[data-pwd-eye]");
    if (eye) setShown(eye, eye.getAttribute("data-shown") !== "true");
  });

  // перед отправкой — снова скрыть: браузер не сохраняет открытый пароль как текст в автозаполнении
  document.addEventListener("submit", function (e) {
    Array.prototype.forEach.call(e.target.querySelectorAll("[data-pwd-eye]"), function (eye) { setShown(eye, false); });
  });
})();
