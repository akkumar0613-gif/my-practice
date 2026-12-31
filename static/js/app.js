const form = document.getElementById("uploadForm");
const submitBtn = document.getElementById("submitBtn");
const resultArea = document.getElementById("resultArea");
const fileSection = document.getElementById("fileSection");
const urlSection = document.getElementById("urlSection");
const autoSection = document.getElementById("autoSection");
const singleSection = document.getElementById("singleSection");
const rangeSection = document.getElementById("rangeSection");
const rangeStart = document.getElementById("rangeStart");
const rangeEnd = document.getElementById("rangeEnd");
const rangePreview = document.getElementById("rangePreview");
const videoFile = document.getElementById("videoFile");
const videoUrl = document.getElementById("videoUrl");
const fileDropZone = document.getElementById("fileDropZone");
const fileLabel = document.getElementById("fileLabel");
const fileMeta = document.getElementById("fileMeta");
const pasteUrlBtn = document.getElementById("pasteUrlBtn");
const clearUrlBtn = document.getElementById("clearUrlBtn");
const toastEl = document.getElementById("toast");
const removeWm = document.getElementById("remove_wm");
const removeAudio = document.getElementById("remove_audio");
const deepClean = document.getElementById("deep_clean");

// Watermark / handle naam browser mein save — next time link kholte hi auto-fill
const savedWmInput = document.getElementById("watermark");
const SAVED_WM_KEY = "reelmaker_watermark";
if (savedWmInput) {
  try {
    const savedWm = localStorage.getItem(SAVED_WM_KEY);
    if (savedWm && !savedWmInput.value) savedWmInput.value = savedWm;
    savedWmInput.addEventListener("input", () => {
      try {
        const val = savedWmInput.value.trim();
        if (val) localStorage.setItem(SAVED_WM_KEY, val);
        else localStorage.removeItem(SAVED_WM_KEY);
      } catch (_) {}
    });
  } catch (_) {}
}

const ACTIVE_JOB_KEY = "reelmaker_active_job";
const MAX_MB = Number(window.REELMAKER_MAX_MB || 500);
const MAX_POLL_ERRORS = 8;
const MAX_RANGE_CLIPS = 12;

let pollTimer = null;
let pollErrors = 0;
let currentJobId = null;

function showToast(msg) {
  if (!toastEl) return;
  toastEl.textContent = msg;
  toastEl.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => toastEl.classList.add("hidden"), 2500);
}

function getRadio(name) {
  return document.querySelector(`input[name="${name}"]:checked`);
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

function formatBytesMB(bytes) {
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function formatClock(totalSec) {
  const t = Math.max(0, Math.round(Number(totalSec) || 0));
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = t % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }
  return `${m}:${String(s).padStart(2, "0")}`;
}

// Same rules as backend parse_time_input:
// plain number = minutes, "mm:ss" or "hh:mm:ss" also accepted.
function parseRangeTime(raw) {
  let s = String(raw == null ? "" : raw).trim().toLowerCase().replace(",", ".");
  if (!s) return null;
  s = s.replace(/\s*(minutes?|mins?|mint|m)$/, "").trim();
  if (s.includes(":")) {
    const parts = s.split(":");
    if (parts.length < 2 || parts.length > 3) return null;
    const nums = parts.map((p) => Number(p));
    if (nums.some((n) => !Number.isFinite(n) || n < 0)) return null;
    if (nums.slice(1).some((n) => n >= 60)) return null;
    return parts.length === 2
      ? nums[0] * 60 + nums[1]
      : nums[0] * 3600 + nums[1] * 60 + nums[2];
  }
  const mins = Number(s);
  if (!Number.isFinite(mins) || mins < 0) return null;
  return mins * 60;
}

function updateRangePreview() {
  if (!rangePreview) return;
  const rawStart = rangeStart ? rangeStart.value.trim() : "";
  const rawEnd = rangeEnd ? rangeEnd.value.trim() : "";
  if (!rawStart && !rawEnd) {
    rangePreview.textContent = "";
    rangePreview.classList.remove("warn");
    return;
  }
  const startSec = parseRangeTime(rawStart);
  const endSec = parseRangeTime(rawEnd);
  if (startSec === null || endSec === null) {
    rangePreview.textContent = "⏱️ Start aur End dono bharo — jaise 29 aur 32, ya 29:30.";
    rangePreview.classList.remove("warn");
    return;
  }
  if (endSec <= startSec) {
    rangePreview.textContent = "⚠️ End time, Start time se bada hona chahiye.";
    rangePreview.classList.add("warn");
    return;
  }
  const span = endSec - startSec;
  const clipLen = Number(getRadio("range_clip_len")?.value || 60);
  const count = Math.max(1, Math.ceil(span / clipLen));
  const per = span / count;
  if (count > MAX_RANGE_CLIPS) {
    rangePreview.textContent =
      `⚠️ ${formatClock(startSec)} → ${formatClock(endSec)} = ${count} reels (max ${MAX_RANGE_CLIPS}). ` +
      "Range chhota karo ya lambi length select karo.";
    rangePreview.classList.add("warn");
    return;
  }
  rangePreview.classList.remove("warn");
  rangePreview.textContent =
    `⏱️ ${formatClock(startSec)} → ${formatClock(endSec)} (${Math.round(span)}s) = ` +
    `${count} reel${count > 1 ? "s" : ""} × ~${Math.round(per)}s`;
}

function refreshActiveStates() {
  document.querySelectorAll(".seg-item, .mode-card, .pill").forEach((label) => {
    const input = label.querySelector("input");
    label.classList.toggle("active", !!(input && input.checked));
  });
}

function toggleUploadType() {
  const isUrl = getRadio("upload_type")?.value === "url";
  fileSection.style.display = isUrl ? "none" : "block";
  urlSection.style.display = isUrl ? "block" : "none";
}

function toggleMode() {
  const mode = getRadio("mode")?.value || "auto";
  autoSection.style.display = mode === "auto" ? "block" : "none";
  singleSection.style.display = mode === "single" ? "block" : "none";
  if (rangeSection) rangeSection.style.display = mode === "range" ? "block" : "none";
  if (mode === "range") updateRangePreview();
  if (!submitBtn.disabled) {
    submitBtn.innerText =
      mode === "auto"
        ? "✂️ Auto Shorts Banaye"
        : mode === "range"
          ? "✂️ Time Range Cut Karein"
          : "🚀 Reel Banaye";
  }
}

function updateClearBtn() {
  if (!clearUrlBtn || !videoUrl) return;
  clearUrlBtn.classList.toggle("hidden", !videoUrl.value.trim());
}

function updateFileLabel() {
  if (!fileLabel) return;
  if (videoFile.files.length) {
    const f = videoFile.files[0];
    fileLabel.textContent = f.name;
    if (fileMeta) fileMeta.textContent = `${formatBytesMB(f.size)} • Ready to upload`;
  } else {
    fileLabel.textContent = "Video file select karein ya drag & drop karein";
    if (fileMeta) fileMeta.textContent = `MP4, MOV, MKV, AVI, WEBM — max ${MAX_MB} MB`;
  }
}

function onAnyChange() {
  refreshActiveStates();
  toggleUploadType();
  toggleMode();
}

form.querySelectorAll('input[type="radio"]').forEach((r) => {
  r.addEventListener("change", onAnyChange);
});

[rangeStart, rangeEnd].forEach((el) => {
  if (el) el.addEventListener("input", updateRangePreview);
});

videoFile.addEventListener("change", updateFileLabel);
if (videoUrl) {
  videoUrl.addEventListener("input", updateClearBtn);
  updateClearBtn();
}

if (pasteUrlBtn) {
  pasteUrlBtn.addEventListener("click", async () => {
    try {
      const txt = await navigator.clipboard.readText();
      if (txt) {
        videoUrl.value = txt.trim();
        updateClearBtn();
        videoUrl.focus();
        showToast("Link paste ho gaya");
      }
    } catch {
      showToast("Clipboard access nahi mila — manually paste karein");
      videoUrl.focus();
    }
  });
}

if (clearUrlBtn) {
  clearUrlBtn.addEventListener("click", () => {
    videoUrl.value = "";
    updateClearBtn();
    videoUrl.focus();
  });
}

// Drag & Drop support
if (fileDropZone) {
  ["dragenter", "dragover"].forEach((evt) => {
    fileDropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      fileDropZone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((evt) => {
    fileDropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      fileDropZone.classList.remove("dragover");
    });
  });
  fileDropZone.addEventListener("drop", (e) => {
    const dt = e.dataTransfer;
    if (dt && dt.files && dt.files.length) {
      videoFile.files = dt.files;
      updateFileLabel();
    }
  });
}

// Attach fallback on any video load error
function wireVideoFallbacks(root = document) {
  root.querySelectorAll("video").forEach((v) => {
    if (v.dataset.wired) return;
    v.dataset.wired = "1";
    v.addEventListener("error", () => {
      const wrap = v.parentElement;
      if (wrap && !wrap.querySelector(".video-err")) {
        const msg = document.createElement("div");
        msg.className = "video-err";
        msg.textContent = "Preview load nahi hua — Download try karein";
        wrap.appendChild(msg);
      }
    });
  });
}
wireVideoFallbacks();

onAnyChange();

function showResult(html, scroll = false) {
  resultArea.innerHTML = html;
  resultArea.classList.remove("hidden");
  wireVideoFallbacks(resultArea);
  if (scroll) {
    resultArea.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}

function hideResult() {
  resultArea.classList.add("hidden");
  resultArea.innerHTML = "";
}

function setLoading(loading, label) {
  submitBtn.disabled = loading;
  if (loading) {
    submitBtn.innerText = label || "⏳ Process ho raha hai...";
  } else {
    toggleMode();
  }
}

function saveActiveJob(jobId) {
  try {
    if (jobId) localStorage.setItem(ACTIVE_JOB_KEY, jobId);
    else localStorage.removeItem(ACTIVE_JOB_KEY);
  } catch {}
}

function getActiveJob() {
  try {
    return localStorage.getItem(ACTIVE_JOB_KEY);
  } catch {
    return null;
  }
}

function stopPolling() {
  if (pollTimer) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
}

function renderProgress(message, pct) {
  const safePct = Math.max(0, Math.min(100, Number(pct) || 0));
  return `
    <div class="status-text">
      <span>${escapeHtml(message || "Processing...")}</span>
      <span>${Math.round(safePct)}%</span>
    </div>
    <div class="progress-container">
      <div class="progress-bar" style="width: ${safePct}%"></div>
    </div>
  `;
}

function renderErrorBox(message) {
  return `
    <div class="result-box error-box">
      <h3>❌ Error</h3>
      <p>${escapeHtml(message || "Koi error aaya")}</p>
      <div class="result-actions">
        <button type="button" class="btn btn-outline btn-sm" id="resetResultBtn">↺ Dobara Try Karein</button>
        <a href="/gallery" class="btn btn-outline btn-sm">📁 Gallery</a>
      </div>
    </div>
  `;
}

function wireResetBtn() {
  const btn = document.getElementById("resetResultBtn");
  if (btn) {
    btn.addEventListener("click", () => {
      stopPolling();
      saveActiveJob(null);
      currentJobId = null;
      hideResult();
      setLoading(false);
    });
  }
}

function renderReels(job, jobId) {
  const reels =
    (job.reels && job.reels.length ? job.reels : null) ||
    (job.output_file
      ? [
          {
            file: job.output_file,
            title: job.title || "Single Reel",
            url: `/preview/${job.output_file}`,
            download_url: `/reels/${job.output_file}`,
            duration: job.duration || 0,
            start: 0,
            index: 1,
          },
        ]
      : []);

  if (!reels.length) return renderErrorBox("Koi reel generate nahi hui.");

  const isRange = job.mode === "range";
  const cards = reels
    .map((r) => {
      const safeTitle = escapeHtml(r.title || (isRange ? `Cut #${r.index}` : `Short #${r.index}`));
      const safeUrl = escapeHtml(r.url);
      const safeDl = escapeHtml(r.download_url);
      const durBadge = r.duration
        ? `<span class="dur-badge">${r.duration >= 60 ? formatClock(r.duration) : Math.round(r.duration) + "s"}</span>`
        : "";
      const meta = r.start ? `Video ke ${formatClock(r.start)} se cut` : "Shuru se";
      return `
      <div class="reel-card">
        <div class="video-wrap">
          <video class="reel-video" src="${safeUrl}" controls playsinline preload="metadata"></video>
          ${durBadge}
        </div>
        <div class="reel-card-info">
          <div class="reel-card-title" title="${safeTitle}">${safeTitle}</div>
          <div class="reel-meta">${escapeHtml(meta)}</div>
          <a href="${safeDl}" download class="btn btn-sm btn-primary">⬇️ Download</a>
        </div>
      </div>`;
    })
    .join("");

  const zipBtn =
    reels.length > 1 && jobId
      ? `<a href="/job/${escapeHtml(jobId)}/zip" class="btn btn-primary btn-sm">📦 ${isRange ? "Sab Cuts" : "Sab Shorts"} (ZIP)</a>`
      : "";

  const doneHeading = isRange
    ? reels.length > 1
      ? `${reels.length} Cuts Taiyar Hain!`
      : "Cut Taiyar Hai!"
    : reels.length > 1
      ? `${reels.length} Shorts Taiyar Hain!`
      : "Reel Taiyar Hai!";

  return `
    <div class="result-box">
      <h3>🎉 ${doneHeading}</h3>
      <p>${escapeHtml(job.message || "")}</p>
      <div class="reel-list">${cards}</div>
      <div class="result-actions">
        ${zipBtn}
        <a href="/gallery" class="btn btn-outline btn-sm">📁 Gallery Dekhein</a>
        <button type="button" class="btn btn-outline btn-sm" id="resetResultBtn">＋ Naya Banaye</button>
      </div>
    </div>
  `;
}

async function pollOnce(jobId) {
  if (currentJobId !== jobId) return;
  try {
    const res = await fetch(`/job/${encodeURIComponent(jobId)}`, {
      headers: { "X-Requested-With": "fetch" },
    });

    if (res.status === 404) {
      stopPolling();
      saveActiveJob(null);
      setLoading(false);
      showResult(renderErrorBox("Job expire ho gaya ya server restart hua. Gallery check karein ya naya job banayein."));
      wireResetBtn();
      return;
    }

    const ct = (res.headers.get("Content-Type") || "").toLowerCase();
    if (!res.ok || !ct.includes("application/json")) {
      throw new Error(`Server response error (${res.status})`);
    }

    const job = await res.json();
    pollErrors = 0;

    if (job.status === "done") {
      stopPolling();
      saveActiveJob(null);
      setLoading(false);
      showResult(renderReels(job, jobId), true);
      wireResetBtn();
      return;
    }

    if (job.status === "error") {
      stopPolling();
      saveActiveJob(null);
      setLoading(false);
      showResult(renderErrorBox(job.error || job.message || "Koi error aaya"), true);
      wireResetBtn();
      return;
    }

    showResult(renderProgress(job.message, job.progress));
    pollTimer = setTimeout(() => pollOnce(jobId), 1500);
  } catch (err) {
    pollErrors += 1;
    if (pollErrors >= MAX_POLL_ERRORS) {
      stopPolling();
      setLoading(false);
      showResult(renderErrorBox("Server se connection toot gaya. Page refresh karke check karein."));
      wireResetBtn();
      return;
    }
    pollTimer = setTimeout(() => pollOnce(jobId), 2500);
  }
}

function startPolling(jobId) {
  stopPolling();
  pollErrors = 0;
  currentJobId = jobId;
  saveActiveJob(jobId);
  pollOnce(jobId);
}

function uploadWithProgress(fd) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/upload");
    xhr.setRequestHeader("X-Requested-With", "fetch");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && e.total > 0) {
        const pct = Math.min(99, Math.round((e.loaded / e.total) * 100));
        showResult(renderProgress(`Video upload ho raha hai... (${formatBytesMB(e.loaded)} / ${formatBytesMB(e.total)})`, pct));
      }
    };
    xhr.onload = () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        return reject(new Error(`Upload failed (${xhr.status})`));
      }
      if (xhr.status < 200 || xhr.status >= 300 || (data && data.error)) {
        return reject(new Error((data && data.error) || "Request fail hui"));
      }
      resolve(data);
    };
    xhr.onerror = () => reject(new Error("Network error: upload fail ho gaya."));
    xhr.ontimeout = () => reject(new Error("Upload timeout ho gaya."));
    xhr.send(fd);
  });
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  stopPolling();
  hideResult();

  const isUrlMode = getRadio("upload_type")?.value === "url";
  const mode = getRadio("mode")?.value || "auto";
  const numClips = getRadio("num_clips")?.value || "3";

  try {
    const fd = new FormData();
    fd.append("mode", mode);
    fd.append("title", document.getElementById("title").value.trim());
    const watermarkEl = document.getElementById("watermark");
    fd.append("watermark", watermarkEl ? watermarkEl.value.trim() : "");
    fd.append("add_blur", document.getElementById("add_blur").checked ? "true" : "false");

    fd.append("remove_wm", removeWm ? removeWm.checked : false);
    fd.append("deep_clean", deepClean ? deepClean.checked : true);
    fd.append("remove_audio", removeAudio ? removeAudio.checked : false);

    if (mode === "auto") {
      fd.append("num_clips", numClips);
    } else if (mode === "range") {
      const rawStart = rangeStart ? rangeStart.value.trim() : "";
      const rawEnd = rangeEnd ? rangeEnd.value.trim() : "";
      if (!rawStart || !rawEnd) {
        throw new Error("Start aur End time dono bharo (jaise 29 aur 32).");
      }
      const startSec = parseRangeTime(rawStart);
      const endSec = parseRangeTime(rawEnd);
      if (startSec === null || endSec === null) {
        throw new Error("Time format galat hai — minute (29) ya mm:ss (29:30) likho.");
      }
      if (endSec <= startSec) {
        throw new Error("End time, Start time se bada hona chahiye.");
      }
      const rangeClipLen = Number(getRadio("range_clip_len")?.value || 60);
      const count = Math.max(1, Math.ceil((endSec - startSec) / rangeClipLen));
      if (count > MAX_RANGE_CLIPS) {
        throw new Error(
          `Ye range bahut lambi hai (${count} reels banenge, max ${MAX_RANGE_CLIPS}). ` +
            "Range chhota karo ya lambi clip length select karo."
        );
      }
      fd.append("range_start", rawStart);
      fd.append("range_end", rawEnd);
      fd.append("clip_len", String(rangeClipLen));
    } else {
      const dur = document.getElementById("duration").value.trim();
      const start = document.getElementById("startTime")?.value.trim() || "0";
      if (dur && (Number(dur) < 5 || Number(dur) > 180)) {
        throw new Error("Duration 5 se 180 second ke beech honi chahiye.");
      }
      if (Number(start) < 0) {
        throw new Error("Start time 0 ya usse zyada hona chahiye.");
      }
      fd.append("duration", dur);
      fd.append("start_time", start);
    }

    if (isUrlMode) {
      const url = videoUrl.value.trim();
      if (!url) throw new Error("Pehle YouTube ya video ka link daalo.");
      if (!/^https?:\/\//i.test(url)) {
        throw new Error("Link http:// ya https:// se shuru hona chahiye.");
      }
      fd.append("video_url", url);
      setLoading(true, "⏳ Job start ho raha hai...");
      showResult(renderProgress("Job queue mein bhej rahe hain...", 2), true);

      const res = await fetch("/upload", {
        method: "POST",
        body: fd,
        headers: { "X-Requested-With": "fetch" },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.error) throw new Error(data.error || "Request fail hui");
      startPolling(data.job_id);
    } else {
      if (!videoFile.files.length) throw new Error("Pehle video file select karo.");
      const f = videoFile.files[0];
      if (f.size > MAX_MB * 1024 * 1024) {
        throw new Error(`File size ${MAX_MB} MB limit se badi hai (${formatBytesMB(f.size)}).`);
      }
      fd.append("video", f);
      setLoading(true, "⬆️ Upload ho raha hai...");
      showResult(renderProgress("Video upload shuru ho raha hai...", 1), true);
      const data = await uploadWithProgress(fd);
      setLoading(true, "⏳ Process ho raha hai...");
      showResult(renderProgress("Job queue mein hai...", 5));
      startPolling(data.job_id);
    }
  } catch (err) {
    setLoading(false);
    showResult(renderErrorBox(err.message), true);
    wireResetBtn();
  }
});

// Resume unfinished job after page reload
const savedJob = getActiveJob();
if (savedJob) {
  setLoading(true, "⏳ Job resume ho raha hai...");
  showResult(renderProgress("Active job status check ho raha hai...", 5));
  startPolling(savedJob);
}
