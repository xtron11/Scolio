/* «Домашки» клиента: проверка длительности, загрузка кусками по 8 МБ с прогрессом, история с плеером и отметками. */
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

  var root = document.getElementById("hw-upload");
  if (!root) return;

  var input = document.getElementById("hw-file");
  var texts = {};
  try { texts = JSON.parse(root.querySelector("template[data-hw-texts]").innerHTML); } catch (e) { texts = {}; }
  var maxDuration = parseInt(root.getAttribute("data-max-duration"), 10) || 300;
  var maxSize = parseInt(root.getAttribute("data-max-size"), 10) || 1073741824;
  var chunkSize = parseInt(root.getAttribute("data-chunk-size"), 10) || 8 * 1024 * 1024;
  var current = null; // {file, duration}

  function setState(state) {
    root.setAttribute("data-state", state);
    Array.prototype.forEach.call(root.querySelectorAll("[data-show]"), function (el) {
      el.hidden = el.getAttribute("data-show") !== state;
    });
  }

  function reject(text) {
    root.querySelector("[data-hw-reject]").textContent = text;
    setState("rejected");
  }

  function fail(text) {
    root.querySelector("[data-hw-error]").textContent = text || texts.network;
    setState("error");
  }

  function setProgress(done) {
    var p = Math.max(0, Math.min(100, Math.floor(done * 100)));
    root.querySelector("[data-hw-percent]").textContent = p + "%";
    root.querySelector("[data-hw-bar]").style.width = p + "%";
    root.querySelector('[role="progressbar"]').setAttribute("aria-valuenow", String(p));
  }

  setState(root.getAttribute("data-state") || "idle");

  var reveal = document.querySelector("[data-hw-reveal]");
  if (reveal) {
    reveal.addEventListener("click", function () {
      root.hidden = false;
      reveal.hidden = true;
      var training = document.querySelector("[data-hw-training]");
      if (training) training.hidden = true;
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
    if (file.size > maxSize) return reject(texts.big);
    setState("checking");
    readDuration(file).then(function (duration) {
      if (duration === null) return reject(texts.unreadable);
      if (duration > maxDuration) return reject(texts.long);
      current = { file: file, duration: Math.round(duration) };
      upload();
    });
  });

  root.querySelector("[data-hw-retry]").addEventListener("click", function () {
    if (current) upload();
    else input.click();
  });

  function postForm(url, data) {
    var body = new FormData();
    Object.keys(data).forEach(function (k) { body.append(k, data[k]); });
    return fetch(url, {
      method: "POST", body: body, credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
    }).then(function (resp) {
      return resp.json().catch(function () { return {}; }).then(function (json) {
        return { status: resp.status, json: json };
      });
    });
  }

  function putChunk(session, file, start, end) {
    return new Promise(function (resolve, reject) {
      var xhr = new XMLHttpRequest();
      xhr.open("PUT", session.upload_url);
      xhr.setRequestHeader("Content-Range", "bytes " + start + "-" + (end - 1) + "/" + file.size);
      if (session.same_origin) xhr.setRequestHeader("X-CSRFToken", csrfToken());
      xhr.upload.onprogress = function (e) {
        if (e.lengthComputable) setProgress((start + e.loaded) / file.size);
      };
      xhr.onload = function () {
        if (xhr.status === 308) return resolve(null);
        if (xhr.status === 200 || xhr.status === 201) {
          try { return resolve(JSON.parse(xhr.responseText).id || ""); } catch (e) { return resolve(""); }
        }
        reject(new Error("status " + xhr.status));
      };
      xhr.onerror = function () { reject(new Error("network")); };
      xhr.ontimeout = xhr.onerror;
      xhr.send(file.slice(start, end));
    });
  }

  // Повтор начинает загрузку заново: новая сессия, с первого байта.
  function upload() {
    var file = current.file;
    setProgress(0);
    setState("uploading");
    postForm(root.getAttribute("data-start-url"), {
      size: file.size, mime: file.type || "video/mp4", duration: current.duration, filename: file.name || "",
    }).then(function (res) {
      if (res.status !== 200) {
        if (res.json.error && res.status < 500) return reject(res.json.error);
        throw new Error(res.json.error || "start");
      }
      var session = res.json;
      var size = session.chunk_size || chunkSize;
      var offset = 0;
      function next() {
        var end = Math.min(offset + size, file.size);
        return putChunk(session, file, offset, end).then(function (fileId) {
          offset = end;
          if (offset < file.size) return next();
          if (!fileId) throw new Error("no id");
          setProgress(1);
          return postForm(root.getAttribute("data-finish-url"), { ticket: session.ticket, file_id: fileId });
        });
      }
      return next().then(function (fin) {
        if (fin.status !== 200 || !fin.json.ok) {
          if (fin.json.error && fin.status < 500) return reject(fin.json.error);
          throw new Error("finish");
        }
        current = null;
        setState("done");
        setTimeout(function () { window.location.assign(fin.json.redirect || window.location.pathname); }, 1600);
      });
    }).catch(function () {
      fail(texts.network);
    });
  }
})();
