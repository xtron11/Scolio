/* «Домашки» клиента: проверка длительности, загрузка кусками по 8 МБ с прогрессом, отменой и докачкой после обрыва
   сети, история с плеером и отметками. */
(function () {
  "use strict";

  function csrfToken() {
    try {
      return JSON.parse(document.body.getAttribute("hx-headers") || "{}")["X-CSRFToken"] || "";
    } catch (e) {
      return "";
    }
  }

  // ---------- история: плеер грузится только при раскрытии, [1:35] перематывает ----------

  function prepareVideo(details) {
    var video = details.querySelector("video[data-src]");
    if (video && !video.getAttribute("src")) {
      video.setAttribute("src", video.getAttribute("data-src"));
      video.preload = "metadata";
    }
    return video;
  }

  document.addEventListener("toggle", function (e) {
    var d = e.target;
    if (d.classList && d.classList.contains("hw-item") && d.open) prepareVideo(d);
    if (d.classList && d.classList.contains("hw-item") && !d.open) {
      var v = d.querySelector("video");
      if (v && !v.paused) v.pause();
    }
  }, true);

  // жёлтая кнопка «Смотреть видео» поверх плеера: загрузить и запустить; после старта скрыть
  document.addEventListener("click", function (e) {
    var play = e.target.closest("[data-hw-play]");
    if (!play) return;
    var item = play.closest(".hw-item");
    var video = item && prepareVideo(item);
    if (video) video.play().catch(function () {});
  });

  document.addEventListener("play", function (e) {
    var box = e.target && e.target.closest && e.target.closest(".hw-video");
    if (box) box.classList.add("is-played");
  }, true);

  document.addEventListener("click", function (e) {
    var stamp = e.target.closest(".ts-link");
    if (stamp) {
      var item = stamp.closest(".hw-item");
      var video = item && prepareVideo(item);
      if (!video) return;
      var t = parseInt(stamp.getAttribute("data-t"), 10) || 0;
      var seek = function () { video.currentTime = t; video.play().catch(function () {}); };
      if (video.readyState >= 1) seek();
      else video.addEventListener("loadedmetadata", seek, { once: true });
      video.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    var opener = e.target.closest("[data-open-item]");
    if (opener) openItem(opener.getAttribute("data-open-item"));
  });

  function openItem(id) {
    var el = id && document.getElementById(id);
    if (el && el.tagName === "DETAILS") {
      el.open = true;
      prepareVideo(el);
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (location.hash) openItem(location.hash.slice(1));
  });

  // ---------- загрузка ----------
  // Состояния (#hw-upload[data-state] и карточка [data-hw-state]): idle | checking | uploading | error | rejected | done.
  // error — обрыв сети: загрузка на паузе и продолжается с места обрыва сама (событие online) или по «Повторить сейчас».
  // Докачка — по протоколу resumable-сессий (Диск и LocalStorage одинаково): PUT «bytes */N» без тела → 308 + Range
  // (сколько дошло) или 200/201 (файл уже целиком); 404/410 — сессия протухла, загрузка начинается заново без ошибки.

  var root = document.getElementById("hw-upload");
  if (!root) return;

  var input = document.getElementById("hw-file");
  var texts = {};
  try { texts = JSON.parse(root.querySelector("template[data-hw-texts]").innerHTML); } catch (e) { texts = {}; }
  function num(name, fallback) {
    var v = parseInt(root.getAttribute(name), 10);
    return isNaN(v) ? fallback : v;
  }
  var maxDuration = num("data-max-duration", 300);
  var maxSize = num("data-max-size", 1073741824) || 1073741824;
  var chunkSize = num("data-chunk-size", 8 * 1024 * 1024) || 8 * 1024 * 1024;
  var current = null; // {file, duration, session, offset} — выбранное видео и сколько байт хранилище уже приняло
  var card = root.closest(".hw-card") || root;
  var percentEl = card.querySelector("[data-hw-percent]");
  var cancelBtn = root.querySelector('[data-show="uploading"] [data-hw-cancel]');
  var run = null; // {cancelled, xhr, controller} — текущая загрузка, чтобы «Отменить» её прервала

  function setState(state) {
    root.setAttribute("data-state", state);
    card.setAttribute("data-hw-state", state);
    Array.prototype.forEach.call(root.querySelectorAll("[data-show]"), function (el) {
      el.hidden = el.getAttribute("data-show") !== state;
    });
    if (percentEl) percentEl.hidden = state !== "uploading";
  }

  function fill(template, values) {
    return String(template || "").replace(/\{(\w+)\}/g, function (m, key) {
      return values[key] !== undefined ? values[key] : m;
    });
  }

  /** Розовая карточка отказа: заголовок (только у «длиннее 5 минут») и текст. */
  function reject(text, title) {
    var heading = root.querySelector("[data-hw-reject-title]");
    heading.hidden = !title;
    if (title) root.querySelector("[data-hw-reject-heading]").textContent = title;
    root.querySelector("[data-hw-reject]").textContent = text;
    current = null;
    setState("rejected");
  }

  function rejectLong(duration) {
    reject(fill(texts.long, { duration: mss(duration) }), texts.long_title);
  }

  /** Размер в МБ для строки «38 из 60 МБ»: от 10 МБ — целые, меньше — с одним знаком. */
  function mb(bytes) {
    var v = bytes / 1048576;
    return v >= 10 ? String(Math.round(v)) : String(Math.round(v * 10) / 10).replace(".", ",");
  }

  function mss(sec) {
    sec = Math.round(sec || 0);
    return Math.floor(sec / 60) + ":" + ("0" + (sec % 60)).slice(-2);
  }

  function percent(done) {
    return Math.max(0, Math.min(100, Math.floor(done * 100)));
  }

  /** «2:41 · 38 из 60 МБ»: длительность видео и сколько уже ушло. */
  function setMeta(done) {
    var meta = root.querySelector("[data-hw-meta]");
    if (!meta || !current) return;
    var total = current.file.size;
    meta.textContent = mss(current.duration) + " · " + mb(Math.min(total, done * total)) + " из " + mb(total) + " МБ";
  }

  function setProgress(done) {
    var p = percent(done);
    if (percentEl) percentEl.textContent = p + "%";
    setMeta(done);
    root.querySelector("[data-hw-bar]").style.width = p + "%";
    root.querySelector("[data-hw-progress]").setAttribute("aria-valuenow", String(p));
  }

  /** Янтарная карточка «Нет интернета»: сколько уже загружено, прогресс на паузе. */
  function pause() {
    var total = current.file.size;
    var p = percent(current.offset / total);
    root.querySelector("[data-hw-error]").textContent = fill(texts.network, { done: mb(current.offset), total: mb(total) });
    root.querySelector("[data-hw-pause-bar]").style.width = p + "%";
    root.querySelector("[data-hw-pause]").setAttribute("aria-valuenow", String(p));
    setState("error");
  }

  setState(card.getAttribute("data-hw-state") === "training" ? "training" : root.getAttribute("data-state") || "idle");

  var reveal = document.querySelector("[data-hw-reveal]");
  if (reveal) {
    reveal.addEventListener("click", function () {
      root.hidden = false;
      reveal.hidden = true;
      var training = document.querySelector("[data-hw-training]");
      if (training) training.hidden = true;
      setState("idle");
    });
  }

  // label[role=button] — открыть выбор файла с клавиатуры (и «Заменить видео» в истории)
  document.addEventListener("keydown", function (e) {
    var pick = e.target.closest && e.target.closest("[data-hw-pick]");
    if (pick && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      input.click();
    }
  });

  // «Заменить видео» из истории: прогресс загрузки — в карточке «Сегодня», показать её
  document.addEventListener("click", function (e) {
    var pick = e.target.closest && e.target.closest("[data-hw-pick]");
    if (pick && !root.contains(pick)) root.scrollIntoView({ behavior: "smooth", block: "center" });
  });

  /** Длительность из метаданных видео (секунды); null — не прочиталось. */
  function readDuration(file) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file);
      var v = document.createElement("video");
      var timer = setTimeout(function () { done(null); }, 15000);
      function done(value) {
        clearTimeout(timer);
        v.removeAttribute("src");
        v.load();
        URL.revokeObjectURL(url);
        resolve(value);
      }
      v.preload = "metadata";
      v.muted = true;
      v.onloadedmetadata = function () {
        if (isFinite(v.duration) && v.duration > 0) return done(v.duration);
        // у части файлов длительность появляется только после перемотки в конец
        v.ondurationchange = function () { if (isFinite(v.duration)) done(v.duration); };
        try { v.currentTime = 1e7; } catch (e) { done(null); }
      };
      v.onerror = function () { done(null); };
      v.src = url;
    });
  }

  input.addEventListener("change", function () {
    var file = input.files && input.files[0];
    input.value = "";
    if (!file) return;
    stop();
    current = null;
    if (file.size > maxSize) return reject(texts.big);
    setState("checking");
    readDuration(file).then(function (duration) {
      if (duration === null) return reject(texts.unreadable);
      if (duration > maxDuration) return rejectLong(duration); // загрузка не начинается
      current = { file: file, duration: Math.round(duration), session: null, offset: 0 };
      upload();
    });
  });

  root.querySelector("[data-hw-retry]").addEventListener("click", function () {
    if (current) upload();
    else input.click();
  });

  // сеть вернулась — продолжить с места обрыва, не дожидаясь нажатия
  window.addEventListener("online", function () {
    if (current && !run && root.getAttribute("data-state") === "error") upload();
  });

  function postForm(url, data, signal) {
    var body = new FormData();
    Object.keys(data).forEach(function (k) { body.append(k, data[k]); });
    return fetch(url, {
      method: "POST", body: body, credentials: "same-origin", signal: signal,
      headers: { "X-CSRFToken": csrfToken() },
    }).then(function (resp) {
      return resp.json().catch(function () { return {}; }).then(function (json) {
        return { status: resp.status, json: json };
      });
    });
  }

  /** «bytes=0-N» → N + 1 (сколько байт дошло); нет заголовка — 0. */
  function received(range) {
    var m = /bytes=0-(\d+)/.exec(range || "");
    return m ? parseInt(m[1], 10) + 1 : 0;
  }

  /** PUT по адресу сессии → {status, offset, id}; обрыв сети — reject. */
  function put(session, contentRange, body, ctl, onProgress) {
    return new Promise(function (resolve, reject) {
      var xhr = new XMLHttpRequest();
      ctl.xhr = xhr;
      xhr.open("PUT", session.upload_url);
      xhr.setRequestHeader("Content-Range", contentRange);
      if (session.same_origin) xhr.setRequestHeader("X-CSRFToken", csrfToken());
      if (onProgress) {
        xhr.upload.onprogress = function (e) { if (e.lengthComputable && !ctl.cancelled) onProgress(e.loaded); };
      }
      xhr.onload = function () {
        var res = { status: xhr.status, offset: received(xhr.getResponseHeader("Range")), id: null };
        if (xhr.status === 200 || xhr.status === 201) {
          try { res.id = JSON.parse(xhr.responseText).id || ""; } catch (e) { res.id = ""; }
        }
        resolve(res);
      };
      xhr.onerror = function () { reject(new Error("network")); };
      xhr.onabort = xhr.onerror;
      xhr.ontimeout = xhr.onerror;
      xhr.send(body);
    });
  }

  function expired(status) {
    return status === 404 || status === 410;
  }

  /** Новая сессия загрузки; файл пойдёт с первого байта. */
  function begin(ctl) {
    var file = current.file;
    return postForm(root.getAttribute("data-start-url"), {
      size: file.size, mime: file.type || "video/mp4", duration: current.duration, filename: file.name || "",
    }, ctl.controller ? ctl.controller.signal : undefined).then(function (res) {
      if (ctl.cancelled) return null;
      if (res.status !== 200) {
        if (res.json.error && res.status < 500) {
          if (res.json.error === texts.long_server) rejectLong(current.duration);
          else reject(res.json.error);
          return null;
        }
        throw new Error(res.json.error || "start");
      }
      current.session = res.json;
      current.offset = 0;
      return send(ctl, true);
    });
  }

  /** После обрыва: спросить хранилище, сколько дошло, и продолжить оттуда; протухла сессия — заново. */
  function resume(ctl) {
    var file = current.file;
    return put(current.session, "bytes */" + file.size, null, ctl).then(function (res) {
      if (ctl.cancelled) return null;
      if (res.id !== null) return res.id; // файл дошёл целиком ещё до обрыва
      if (res.status === 308) {
        current.offset = res.offset;
        setProgress(current.offset / file.size);
        return send(ctl, false);
      }
      if (expired(res.status) || res.status === 400) return begin(ctl);
      throw new Error("status " + res.status);
    });
  }

  /** Куски с current.offset до конца → id файла. 308/416 — дальше с того, что хранилище подтвердило (Range);
   *  404/410 у старой сессии — новая сессия (у только что созданной — ошибка, без бесконечного круга). */
  function send(ctl, fresh) {
    var file = current.file;
    var session = current.session;
    var size = session.chunk_size || chunkSize;
    var start = current.offset;
    var end = Math.min(start + size, file.size);
    var range = "bytes " + start + "-" + (end - 1) + "/" + file.size;
    return put(session, range, file.slice(start, end), ctl, function (loaded) {
      setProgress((start + loaded) / file.size);
    }).then(function (res) {
      if (ctl.cancelled) return null;
      if (res.id !== null) return res.id;
      if (res.status === 308 || res.status === 416) {
        current.offset = res.status === 308 && !res.offset ? end : res.offset;
        return send(ctl, fresh);
      }
      if (expired(res.status) && !fresh) return begin(ctl);
      throw new Error("status " + res.status);
    });
  }

  function stop() {
    if (!run) return;
    run.cancelled = true;
    if (run.xhr) run.xhr.abort();
    if (run.controller) run.controller.abort();
    run = null;
  }

  // «Отменить» (во время загрузки и на паузе): прервать запрос, забыть выбранный файл и вернуться к выбору файла.
  Array.prototype.forEach.call(root.querySelectorAll("[data-hw-cancel]"), function (btn) {
    btn.addEventListener("click", function () {
      stop();
      current = null;
      setProgress(0);
      setState("idle");
    });
  });

  function upload() {
    var ctl = { cancelled: false, xhr: null, controller: window.AbortController ? new AbortController() : null };
    run = ctl;
    setState("uploading");
    setProgress(current.offset / current.file.size);
    if (cancelBtn) cancelBtn.hidden = false;
    (current.session ? resume(ctl) : begin(ctl)).then(function (fileId) {
      if (ctl.cancelled || fileId === null || fileId === undefined) return null;
      if (!fileId) throw new Error("no id");
      setProgress(1);
      if (cancelBtn) cancelBtn.hidden = true; // дальше — сохранение на сервере, прервать уже нельзя
      return postForm(root.getAttribute("data-finish-url"), { ticket: current.session.ticket, file_id: fileId })
        .then(function (fin) {
          if (ctl.cancelled) return;
          if (fin.status !== 200 || !fin.json.ok) {
            if (fin.json.error && fin.status < 500) return reject(fin.json.error);
            throw new Error("finish");
          }
          current = null;
          setState("done");
          setTimeout(function () { window.location.assign(fin.json.redirect || window.location.pathname); }, 1600);
        });
    }).catch(function () {
      if (ctl.cancelled) return;
      if (current) pause();
    }).then(function () {
      if (run === ctl) run = null;
    });
  }
})();
