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

  /* ── View switch (list ⇄ gallery) ────────────────────────── */

  var VIEW_KEY = "eyeshare-view";

  function currentView() {
    if (!document.getElementById("gallery-grid")) return "list";
    var stored = localStorage.getItem(VIEW_KEY);
    if (stored === "list" || stored === "gallery") return stored;
    return typeof DEFAULT_VIEW !== "undefined" ? DEFAULT_VIEW : "list";
  }

  window.setView = function (view) {
    if (!document.getElementById("gallery-grid")) view = "list";
    localStorage.setItem(VIEW_KEY, view);
    applyView(view);
  };

  function applyView(view) {
    // On <html>, so the inline bootstrap in browse.html can set it before paint.
    document.documentElement.classList.toggle("view-gallery", view === "gallery");
    document.documentElement.classList.toggle("view-list", view !== "gallery");
    var buttons = document.querySelectorAll(".view-btn");
    for (var i = 0; i < buttons.length; i++) {
      var active = buttons[i].getAttribute("data-view") === view;
      buttons[i].classList.toggle("view-btn-active", active);
      buttons[i].setAttribute("aria-pressed", active ? "true" : "false");
    }
    syncSelectionUI();
  }

  /* ── Selection & ZIP download ────────────────────────────── */

  // One name may carry two checkboxes (table row + gallery tile), so the set is
  // the source of truth and the boxes are mirrored from it.
  var selected = new Set();

  function visibleCheckboxes() {
    var inGallery = document.documentElement.classList.contains("view-gallery");
    var scope = inGallery
      ? document.getElementById("gallery-grid")
      : document.querySelector(".file-list");
    if (!scope) return [];
    return Array.prototype.slice.call(scope.querySelectorAll("input[data-select]"));
  }

  window.onSelectionChange = function (input) {
    var name = input.getAttribute("data-select");
    if (input.checked) selected.add(name);
    else selected.delete(name);
    syncSelectionUI();
  };

  function syncSelectionUI() {
    var all = document.querySelectorAll("input[data-select]");
    for (var i = 0; i < all.length; i++) {
      var name = all[i].getAttribute("data-select");
      all[i].checked = selected.has(name);
      var tile = all[i].closest(".gallery-tile");
      if (tile) tile.classList.toggle("tile-selected", all[i].checked);
      var row = all[i].closest("tr");
      if (row) row.classList.toggle("row-selected", all[i].checked);
    }

    var count = selected.size;
    var counter = document.getElementById("selection-count");
    if (counter) {
      counter.textContent = T("browse.selected", "count", count);
      counter.hidden = count === 0;
    }
    var zipBtn = document.getElementById("zip-selection-btn");
    if (zipBtn) zipBtn.disabled = count === 0;

    var boxes = visibleCheckboxes();
    var allChecked = boxes.length > 0 && boxes.every(function (b) { return b.checked; });
    var selectBtn = document.getElementById("select-all-btn");
    if (selectBtn) {
      selectBtn.textContent = allChecked ? T("browse.select_none") : T("browse.select_all");
      selectBtn.setAttribute("data-mode", allChecked ? "none" : "all");
    }
  }

  window.toggleSelectAll = function () {
    var boxes = visibleCheckboxes();
    var check = !(boxes.length > 0 && boxes.every(function (b) { return b.checked; }));
    boxes.forEach(function (b) {
      var name = b.getAttribute("data-select");
      if (check) selected.add(name);
      else selected.delete(name);
    });
    syncSelectionUI();
  };

  window.noteZipStart = function () {
    showToast(T("browse.zip_started"));
  };

  // A GET keeps the download shareable and needs no CSRF dance; only an
  // over-long URL (hundreds of files) falls back to the POST form.
  var MAX_ZIP_URL = 4000;

  window.downloadSelection = function () {
    if (!selected.size) return;
    var names = Array.from(selected);
    var base = "/zip/" + CURRENT_PATH.split("/").map(encodeURIComponent).join("/");
    var query = names.map(function (n) { return "n=" + encodeURIComponent(n); }).join("&");
    var url = base + "?" + query;

    if (url.length <= MAX_ZIP_URL) {
      window.location.href = url;
    } else {
      var form = document.getElementById("zip-post-form");
      if (!form) return;
      form.innerHTML = "";
      names.forEach(function (n) {
        var input = document.createElement("input");
        input.type = "hidden";
        input.name = "n";
        input.value = n;
        form.appendChild(input);
      });
      form.submit();
    }
    noteZipStart();
  };

  /* ── Lightbox / slideshow ────────────────────────────────── */

  var SLIDESHOW_MS = 4500;
  var lightboxIndex = -1;
  var slideshowTimer = null;

  function galleryItems() {
    return typeof GALLERY !== "undefined" ? GALLERY : [];
  }

  window.openLightbox = function (index) {
    var box = document.getElementById("lightbox");
    if (!box || !galleryItems().length) return;
    box.hidden = false;
    document.body.classList.add("lightbox-open");
    showImage(index);
  };

  window.closeLightbox = function () {
    var box = document.getElementById("lightbox");
    if (!box) return;
    stopSlideshow();
    box.hidden = true;
    document.body.classList.remove("lightbox-open");
    lightboxIndex = -1;
    if (document.fullscreenElement) document.exitFullscreen();
  };

  function showImage(index) {
    var items = galleryItems();
    if (!items.length) return;
    // Wrap around so the slideshow loops forever.
    lightboxIndex = (index + items.length) % items.length;
    var item = items[lightboxIndex];

    var img = document.getElementById("lightbox-img");
    var spinner = document.getElementById("lightbox-spinner");
    var title = document.getElementById("lightbox-title");
    var counter = document.getElementById("lightbox-counter");
    var download = document.getElementById("lightbox-download");

    if (spinner) spinner.style.display = "block";
    img.classList.remove("is-loaded");
    img.onload = function () {
      img.classList.add("is-loaded");
      if (spinner) spinner.style.display = "none";
    };
    img.onerror = function () {
      if (spinner) spinner.style.display = "none";
    };
    img.src = item.url;
    img.alt = item.name;
    if (title) title.textContent = item.name;
    if (counter) counter.textContent = T("gallery.counter", "current", lightboxIndex + 1, "total", items.length);
    if (download) download.href = item.download_url;

    preload(lightboxIndex + 1);
    preload(lightboxIndex - 1);
  }

  function preload(index) {
    var items = galleryItems();
    if (!items.length) return;
    var item = items[(index + items.length) % items.length];
    var img = new Image();
    img.src = item.url;
  }

  window.stepLightbox = function (delta) {
    if (lightboxIndex < 0) return;
    showImage(lightboxIndex + delta);
  };

  window.toggleSlideshow = function () {
    if (slideshowTimer) stopSlideshow();
    else startSlideshow();
  };

  function startSlideshow() {
    var box = document.getElementById("lightbox");
    if (!box || box.hidden) return;
    slideshowTimer = setInterval(function () { stepLightbox(1); }, SLIDESHOW_MS);
    box.classList.add("slideshow-running");
    var btn = document.getElementById("lightbox-play");
    if (btn) btn.setAttribute("title", T("gallery.slideshow_stop"));
  }

  function stopSlideshow() {
    if (slideshowTimer) clearInterval(slideshowTimer);
    slideshowTimer = null;
    var box = document.getElementById("lightbox");
    if (box) box.classList.remove("slideshow-running");
    var btn = document.getElementById("lightbox-play");
    if (btn) btn.setAttribute("title", T("gallery.slideshow"));
  }

  window.toggleGalleryFullscreen = function () {
    var box = document.getElementById("lightbox");
    if (!box) return;
    if (document.fullscreenElement) document.exitFullscreen();
    else if (box.requestFullscreen) box.requestFullscreen();
  };

  function initLightboxGestures() {
    var stage = document.getElementById("lightbox-stage");
    if (!stage) return;

    var startX = 0;
    var startY = 0;
    stage.addEventListener("touchstart", function (e) {
      startX = e.changedTouches[0].clientX;
      startY = e.changedTouches[0].clientY;
    }, { passive: true });

    stage.addEventListener("touchend", function (e) {
      var dx = e.changedTouches[0].clientX - startX;
      var dy = e.changedTouches[0].clientY - startY;
      if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
        stopSlideshow();
        stepLightbox(dx < 0 ? 1 : -1);
      } else if (dy > 80 && Math.abs(dy) > Math.abs(dx)) {
        closeLightbox();
      }
    }, { passive: true });

    // Click on the backdrop (not the image) closes the viewer.
    stage.addEventListener("click", function (e) {
      if (e.target === stage) closeLightbox();
    });
  }

  /* ── Keyboard shortcuts ──────────────────────────────────── */

  document.addEventListener("keydown", function (e) {
    var box = document.getElementById("lightbox");
    var lightboxOpen = box && !box.hidden;

    if (e.key === "Escape") {
      if (lightboxOpen) closeLightbox();
      closeMkdirModal();
      closeRenameModal();
      closeDeleteModal();
      return;
    }
    if (!lightboxOpen) return;

    if (e.key === "ArrowRight") { stopSlideshow(); stepLightbox(1); }
    else if (e.key === "ArrowLeft") { stopSlideshow(); stepLightbox(-1); }
    else if (e.key === "Home") { stopSlideshow(); showImage(0); }
    else if (e.key === "End") { stopSlideshow(); showImage(galleryItems().length - 1); }
    else if (e.key === " ") { e.preventDefault(); toggleSlideshow(); }
    else if (e.key === "f" || e.key === "F") { toggleGalleryFullscreen(); }
  });

  /* ── Init ────────────────────────────────────────────────── */

  document.addEventListener("DOMContentLoaded", function () {
    initDropzone();
    applyView(currentView());
    initLightboxGestures();
  });
})();
