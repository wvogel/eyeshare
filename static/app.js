/* ── eyeshare – Frontend Logic ─────────────────────────────── */

(function () {
  "use strict";

  /* ── Helpers ──────────────────────────────────────────────── */

  function formatSize(bytes) {
    if (bytes >= 1073741824) return (bytes / 1073741824).toFixed(1) + " GB";
    if (bytes >= 1048576) return (bytes / 1048576).toFixed(1) + " MB";
    if (bytes >= 1024) return Math.round(bytes / 1024) + " KB";
    return bytes + " B";
  }

  function showToast(msg, isError) {
    var existing = document.querySelector(".toast");
    if (existing) existing.remove();
    var el = document.createElement("div");
    el.className = "toast" + (isError ? " toast-error" : "");
    el.textContent = msg;
    document.body.appendChild(el);
    requestAnimationFrame(function () {
      el.classList.add("show");
    });
    setTimeout(function () {
      el.classList.remove("show");
      setTimeout(function () { el.remove(); }, 300);
    }, 3000);
  }

  function apiRequest(method, url, body) {
    var opts = {
      method: method,
      headers: { "Content-Type": "application/json" },
    };
    if (body) opts.body = JSON.stringify(body);
    return fetch(url, opts).then(function (r) {
      if (!r.ok) {
        return r.json().then(function (d) {
          throw new Error(d.detail || "Error");
        });
      }
      return r.json();
    });
  }

  /* ── Upload Zone ─────────────────────────────────────────── */

  var selectedFiles = [];

  window.showUploadZone = function () {
    var zone = document.getElementById("upload-zone");
    if (!zone) return;
    zone.style.display = zone.style.display === "none" ? "block" : "none";
    selectedFiles = [];
    renderUploadPreview();
  };

  function initDropzone() {
    var dropzone = document.getElementById("dropzone");
    var fileInput = document.getElementById("file-input");
    if (!dropzone || !fileInput) return;

    dropzone.addEventListener("click", function () {
      fileInput.click();
    });

    dropzone.addEventListener("dragenter", function (e) {
      e.preventDefault();
      dropzone.classList.add("drag-over");
    });

    dropzone.addEventListener("dragover", function (e) {
      e.preventDefault();
      dropzone.classList.add("drag-over");
    });

    dropzone.addEventListener("dragleave", function (e) {
      e.preventDefault();
      dropzone.classList.remove("drag-over");
    });

    dropzone.addEventListener("drop", function (e) {
      e.preventDefault();
      dropzone.classList.remove("drag-over");
      if (e.dataTransfer.files.length) {
        selectedFiles = Array.from(e.dataTransfer.files);
        renderUploadPreview();
      }
    });

    fileInput.addEventListener("change", function () {
      if (fileInput.files.length) {
        selectedFiles = Array.from(fileInput.files);
        renderUploadPreview();
      }
    });
  }

  function renderUploadPreview() {
    var preview = document.getElementById("upload-preview");
    var list = document.getElementById("upload-file-list");
    var summary = document.getElementById("upload-summary-text");
    var progress = document.getElementById("upload-progress");
    var startBtn = document.getElementById("upload-start-btn");
    if (!preview) return;

    if (!selectedFiles.length) {
      preview.style.display = "none";
      return;
    }

    preview.style.display = "block";
    if (progress) progress.style.display = "none";
    if (startBtn) startBtn.disabled = false;

    var html = "";
    var total = 0;
    for (var i = 0; i < selectedFiles.length; i++) {
      var f = selectedFiles[i];
      total += f.size;
      html +=
        '<div class="upload-file-item">' +
        '<span class="file-name">' + escapeHtml(f.name) + "</span>" +
        '<span class="file-size">' + formatSize(f.size) + "</span>" +
        "</div>";
    }
    list.innerHTML = html;
    summary.textContent =
      T("upload.selected_files", "count", selectedFiles.length) +
      " \u2013 " +
      T("upload.total_size", "size", formatSize(total));
  }

  function escapeHtml(s) {
    var d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  window.startUpload = function () {
    if (!selectedFiles.length) return;

    var startBtn = document.getElementById("upload-start-btn");
    var progress = document.getElementById("upload-progress");
    var fill = document.getElementById("progress-fill");
    var text = document.getElementById("progress-text");
    if (startBtn) startBtn.disabled = true;
    if (progress) progress.style.display = "flex";

    var formData = new FormData();
    formData.append("path", typeof CURRENT_PATH !== "undefined" ? CURRENT_PATH : "");
    for (var i = 0; i < selectedFiles.length; i++) {
      formData.append("file_" + i, selectedFiles[i]);
    }

    var xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/upload", true);

    xhr.upload.addEventListener("progress", function (e) {
      if (e.lengthComputable) {
        var pct = Math.round((e.loaded / e.total) * 100);
        if (fill) fill.style.width = pct + "%";
        if (text) text.textContent = pct + "%";
      }
    });

    xhr.addEventListener("load", function () {
      if (xhr.status >= 200 && xhr.status < 300) {
        showToast(T("upload.complete"));
        setTimeout(function () { location.reload(); }, 800);
      } else {
        var detail = "Error";
        try { detail = JSON.parse(xhr.responseText).detail; } catch (e) {}
        showToast(detail, true);
        if (startBtn) startBtn.disabled = false;
      }
    });

    xhr.addEventListener("error", function () {
      showToast(T("upload.error"), true);
      if (startBtn) startBtn.disabled = false;
    });

    xhr.send(formData);
  };

  /* ── Create Folder ───────────────────────────────────────── */

  window.showMkdirModal = function () {
    var modal = document.getElementById("modal-mkdir");
    if (modal) {
      modal.style.display = "flex";
      var input = document.getElementById("mkdir-name");
      if (input) { input.value = ""; input.focus(); }
    }
  };

  window.closeMkdirModal = function () {
    var modal = document.getElementById("modal-mkdir");
    if (modal) modal.style.display = "none";
  };

  window.doMkdir = function (e) {
    e.preventDefault();
    var name = document.getElementById("mkdir-name").value.trim();
    if (!name) return;

    apiRequest("POST", "/api/mkdir", {
      path: typeof CURRENT_PATH !== "undefined" ? CURRENT_PATH : "",
      name: name,
    })
      .then(function () {
        closeMkdirModal();
        location.reload();
      })
      .catch(function (err) {
        showToast(err.message, true);
      });
  };

  /* ── Rename ──────────────────────────────────────────────── */

  window.showRenameModal = function (path, currentName) {
    var modal = document.getElementById("modal-rename");
    if (modal) {
      modal.style.display = "flex";
      document.getElementById("rename-path").value = path;
      var input = document.getElementById("rename-name");
      input.value = currentName;
      input.focus();
      input.select();
    }
  };

  window.closeRenameModal = function () {
    var modal = document.getElementById("modal-rename");
    if (modal) modal.style.display = "none";
  };

  window.doRename = function (e) {
    e.preventDefault();
    var path = document.getElementById("rename-path").value;
    var newName = document.getElementById("rename-name").value.trim();
    if (!newName) return;

    apiRequest("POST", "/api/rename", {
      path: path,
      new_name: newName,
    })
      .then(function () {
        closeRenameModal();
        location.reload();
      })
      .catch(function (err) {
        showToast(err.message, true);
      });
  };

  /* ── Delete ──────────────────────────────────────────────── */

  window.showDeleteModal = function (path, name, isDir) {
    var modal = document.getElementById("modal-delete");
    if (modal) {
      modal.style.display = "flex";
      document.getElementById("delete-path").value = path;
      var msgKey = isDir ? "admin.confirm_delete_folder" : "admin.confirm_delete";
      document.getElementById("delete-message").textContent = T(msgKey, "name", name);
    }
  };

  window.closeDeleteModal = function () {
    var modal = document.getElementById("modal-delete");
    if (modal) modal.style.display = "none";
  };

  window.doDelete = function () {
    var path = document.getElementById("delete-path").value;

    apiRequest("DELETE", "/api/delete", { path: path })
      .then(function () {
        closeDeleteModal();
        location.reload();
      })
      .catch(function (err) {
        showToast(err.message, true);
      });
  };

  /* ── Copy Link ───────────────────────────────────────────── */

  window.copyLink = function (path, type) {
    var url = location.origin + "/" + type + "/" + path;
    if (navigator.clipboard) {
      navigator.clipboard.writeText(url).then(function () {
        showToast(T("browse.link_copied"));
      });
    } else {
      showToast(url);
    }
  };

  /* ── Keyboard shortcuts ──────────────────────────────────── */

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      closeMkdirModal();
      closeRenameModal();
      closeDeleteModal();
    }
  });

  /* ── Init ────────────────────────────────────────────────── */

  document.addEventListener("DOMContentLoaded", function () {
    initDropzone();
  });
})();
