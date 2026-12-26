const grid = document.getElementById("galleryGrid");
const searchInput = document.getElementById("gallerySearch");
const sortSelect = document.getElementById("gallerySort");
const deleteAllBtn = document.getElementById("deleteAllBtn");
const selectModeBtn = document.getElementById("selectModeBtn");
const selectionBar = document.getElementById("selectionBar");
const selectionCount = document.getElementById("selectionCount");
const selectAllBtn = document.getElementById("selectAllBtn");
const downloadSelectedBtn = document.getElementById("downloadSelectedBtn");
const cancelSelectBtn = document.getElementById("cancelSelectBtn");
const noMatchState = document.getElementById("noMatchState");
const totalCountChip = document.getElementById("totalCountChip");
const totalSizeChip = document.getElementById("totalSizeChip");
const statsChips = document.getElementById("statsChips");
const toastEl = document.getElementById("toast");

const modal = document.getElementById("confirmModal");
const confirmTitle = document.getElementById("confirmTitle");
const confirmMessage = document.getElementById("confirmMessage");
const confirmCancel = document.getElementById("confirmCancel");
const confirmOk = document.getElementById("confirmOk");

let pendingAction = null;
let selectMode = false;

function showToast(msg) {
  if (!toastEl) return;
  toastEl.textContent = msg;
  toastEl.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => toastEl.classList.add("hidden"), 2500);
}

function openConfirm(title, message, onConfirm) {
  if (!modal) {
    onConfirm();
    return;
  }
  confirmTitle.textContent = title;
  confirmMessage.textContent = message;
  pendingAction = onConfirm;
  modal.classList.remove("hidden");
  confirmOk.focus();
}

function closeConfirm() {
  if (!modal) return;
  modal.classList.add("hidden");
  pendingAction = null;
}

if (confirmCancel) confirmCancel.addEventListener("click", closeConfirm);
if (modal) {
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeConfirm();
  });
}
if (confirmOk) {
  confirmOk.addEventListener("click", async () => {
    const fn = pendingAction;
    closeConfirm();
    if (fn) await fn();
  });
}
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeConfirm();
});

function updateStats(total, totalMb) {
  if (totalCountChip) totalCountChip.textContent = `🎬 ${total} reels`;
  if (totalSizeChip) totalSizeChip.textContent = `💾 ${totalMb} MB`;
  if (statsChips) statsChips.style.display = total > 0 ? "" : "none";
}

function getReelChecks() {
  return grid ? Array.from(grid.querySelectorAll(".reel-check")) : [];
}

function getSelectedChecks() {
  return getReelChecks().filter((cb) => cb.checked);
}

function isVisibleCheck(cb) {
  const card = cb.closest(".gallery-item");
  return !!(card && !card.classList.contains("hidden"));
}

function syncSelectedVisual(cb) {
  const card = cb.closest(".gallery-item");
  if (card) card.classList.toggle("selected", cb.checked);
}

function updateSelectionState() {
  const checks = getReelChecks();
  const selected = checks.filter((cb) => cb.checked).length;
  if (selectionCount) {
    selectionCount.textContent = selected ? `${selected} selected` : "0 selected";
  }
  if (downloadSelectedBtn) {
    downloadSelectedBtn.disabled = selected === 0;
    downloadSelectedBtn.textContent = selected ? `📦 ZIP Download (${selected})` : "📦 ZIP Download";
  }
  if (selectAllBtn) {
    const visible = checks.filter(isVisibleCheck);
    const allSelected = visible.length > 0 && visible.every((cb) => cb.checked);
    selectAllBtn.textContent = allSelected ? "Unselect All" : "Select All";
  }
}

function setSelectMode(on) {
  selectMode = !!on;
  document.body.classList.toggle("select-mode", selectMode);
  if (selectionBar) selectionBar.classList.toggle("hidden", !selectMode);
  if (selectModeBtn) selectModeBtn.classList.toggle("hidden", selectMode);
  if (!selectMode) {
    getReelChecks().forEach((cb) => {
      cb.checked = false;
      syncSelectedVisual(cb);
    });
  }
  updateSelectionState();
}

function filterAndSort() {
  if (!grid) return;
  const query = (searchInput?.value || "").trim().toLowerCase();
  const sort = sortSelect?.value || "newest";
  const items = Array.from(grid.querySelectorAll(".gallery-item"));

  items.sort((a, b) => {
    const am = Number(a.dataset.mtime || 0);
    const bm = Number(b.dataset.mtime || 0);
    const as = Number(a.dataset.size || 0);
    const bs = Number(b.dataset.size || 0);
    if (sort === "oldest") return am - bm;
    if (sort === "largest") return bs - as;
    if (sort === "smallest") return as - bs;
    return bm - am;
  });

  let visible = 0;
  items.forEach((item) => {
    const hay = item.dataset.name || "";
    const show = !query || hay.includes(query);
    item.classList.toggle("hidden", !show);
    if (show) visible += 1;
    if (!show) {
      const cb = item.querySelector(".reel-check");
      if (cb && cb.checked) {
        cb.checked = false;
        syncSelectedVisual(cb);
      }
    }
    grid.appendChild(item);
  });

  if (noMatchState) {
    noMatchState.classList.toggle("hidden", !(items.length > 0 && visible === 0));
  }
  updateSelectionState();
}

if (searchInput) searchInput.addEventListener("input", filterAndSort);
if (sortSelect) sortSelect.addEventListener("change", filterAndSort);

// Video error fallback
if (grid) {
  grid.querySelectorAll("video").forEach((v) => {
    v.addEventListener("error", () => {
      const wrap = v.parentElement;
      if (wrap && !wrap.querySelector(".video-err")) {
        const msg = document.createElement("div");
        msg.className = "video-err";
        msg.textContent = "Preview load nahi hua";
        wrap.appendChild(msg);
      }
    });
  });

  grid.addEventListener("change", (e) => {
    const cb = e.target.closest(".reel-check");
    if (!cb) return;
    syncSelectedVisual(cb);
    updateSelectionState();
  });

  grid.addEventListener("click", (e) => {
    const shareBtn = e.target.closest(".share-btn");
    if (shareBtn) {
      const relUrl = shareBtn.dataset.url;
      const fullUrl = new URL(relUrl, window.location.origin).href;
      const title = shareBtn.dataset.title || "ReelMaker Short";
      if (navigator.share) {
        navigator.share({ title, url: fullUrl }).catch(() => {});
      } else if (navigator.clipboard) {
        navigator.clipboard
          .writeText(fullUrl)
          .then(() => showToast("Link copy ho gaya!"))
          .catch(() => showToast("Link copy nahi ho paya"));
      } else {
        showToast(fullUrl);
      }
      return;
    }

    const delBtn = e.target.closest(".delete-btn");
    if (delBtn) {
      const filename = delBtn.dataset.filename;
      const title = delBtn.dataset.title || filename;
      openConfirm(
        "Reel Delete Karein?",
        `"${title}" permanently delete ho jayega.`,
        async () => {
          try {
            const res = await fetch(`/delete/${encodeURIComponent(filename)}`, {
              method: "POST",
              headers: { "X-Requested-With": "fetch", Accept: "application/json" },
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(data.error || "Delete fail hua");
            const card = delBtn.closest(".gallery-item");
            if (card) card.remove();
            updateStats(data.total ?? 0, data.total_mb ?? 0);
            showToast("Reel delete ho gayi");
            if (!grid.querySelector(".gallery-item")) {
              window.location.reload();
            } else {
              filterAndSort();
            }
          } catch (err) {
            showToast(err.message || "Delete error");
          }
        }
      );
      return;
    }

    // Selection mode: clicking the card (outside video/buttons/checkbox) toggles selection
    if (!selectMode) return;
    if (e.target.closest("video, .select-box, input")) return;
    const card = e.target.closest(".gallery-item");
    const cb = card && card.querySelector(".reel-check");
    if (!cb) return;
    cb.checked = !cb.checked;
    syncSelectedVisual(cb);
    updateSelectionState();
  });
}

if (selectModeBtn) {
  selectModeBtn.addEventListener("click", () => setSelectMode(true));
}

if (cancelSelectBtn) {
  cancelSelectBtn.addEventListener("click", () => setSelectMode(false));
}

if (selectAllBtn) {
  selectAllBtn.addEventListener("click", () => {
    const visible = getReelChecks().filter(isVisibleCheck);
    const allSelected = visible.length > 0 && visible.every((cb) => cb.checked);
    visible.forEach((cb) => {
      cb.checked = !allSelected;
      syncSelectedVisual(cb);
    });
    updateSelectionState();
  });
}

if (downloadSelectedBtn) {
  downloadSelectedBtn.addEventListener("click", async () => {
    const files = getSelectedChecks().map((cb) => cb.value);
    if (!files.length) {
      showToast("Pehle koi reel select karein");
      return;
    }
    downloadSelectedBtn.disabled = true;
    downloadSelectedBtn.textContent = "⏳ ZIP ban raha hai...";
    try {
      const res = await fetch("/zip-selected", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Requested-With": "fetch",
          Accept: "application/json",
        },
        body: JSON.stringify({ files }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || `ZIP download fail hua (${res.status})`);
      }
      const blob = await res.blob();
      let filename = `reels_selected_${files.length}.zip`;
      const cd = res.headers.get("Content-Disposition") || "";
      const match = cd.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
      if (match && match[1]) {
        try {
          filename = decodeURIComponent(match[1]);
        } catch {
          filename = match[1];
        }
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      showToast(`${files.length} reels ka ZIP download shuru ho gaya`);
    } catch (err) {
      showToast(err.message || "ZIP download fail hua");
    } finally {
      updateSelectionState();
    }
  });
}

if (deleteAllBtn) {
  deleteAllBtn.addEventListener("click", () => {
    openConfirm(
      "Saari Reels Delete Karein?",
      "Gallery ki sabhi generated shorts permanently delete ho jayengi.",
      async () => {
        try {
          const res = await fetch("/delete-all", {
            method: "POST",
            headers: { "X-Requested-With": "fetch", Accept: "application/json" },
          });
          if (!res.ok) throw new Error("Clear all fail hua");
          showToast("Saari reels delete ho gayi");
          window.location.reload();
        } catch (err) {
          showToast(err.message || "Error aaya");
        }
      }
    );
  });
}
