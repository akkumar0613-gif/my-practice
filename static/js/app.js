const form = document.getElementById("uploadForm");
const submitBtn = document.getElementById("submitBtn");
const resultArea = document.getElementById("resultArea");
const fileSection = document.getElementById("fileSection");
const urlSection = document.getElementById("urlSection");
const autoSection = document.getElementById("autoSection");
const singleSection = document.getElementById("singleSection");
const videoFile = document.getElementById("videoFile");
const videoUrl = document.getElementById("videoUrl");

let pollingInterval = null;

function getRadio(name) {
  return document.querySelector(`input[name="${name}"]:checked`);
}

function refreshActiveStates() {
  document.querySelectorAll(".seg-item").forEach((label) => {
    const input = label.querySelector("input");
    label.classList.toggle("active", !!(input && input.checked));
  });
  document.querySelectorAll(".mode-card").forEach((label) => {
    const input = label.querySelector("input");
    label.classList.toggle("active", !!(input && input.checked));
  });
  document.querySelectorAll(".pill").forEach((label) => {
    const input = label.querySelector("input");
    label.classList.toggle("active", !!(input && input.checked));
  });
}

function toggleUploadType() {
  const isUrl = getRadio("upload_type")?.value === "url";
  if (isUrl) {
    fileSection.style.display = "none";
    urlSection.style.display = "block";
    videoFile.required = false;
    videoUrl.required = true;
  } else {
    fileSection.style.display = "block";
    urlSection.style.display = "none";
    videoFile.required = true;
    videoUrl.required = false;
  }
}

function toggleMode() {
  const isAuto = getRadio("mode")?.value === "auto";
  autoSection.style.display = isAuto ? "block" : "none";
  singleSection.style.display = isAuto ? "none" : "block";
  if (!submitBtn.disabled) {
    submitBtn.innerText = isAuto ? "✂️ Auto Shorts Banaye" : "🚀 Reel Banaye";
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

videoFile.addEventListener("change", () => {
  const nameEl = document.getElementById("fileLabel");
  if (nameEl) {
    nameEl.textContent = videoFile.files.length
      ? videoFile.files[0].name
      : "Video file select karein";
  }
});

onAnyChange();

function showResult(html) {
  resultArea.innerHTML = html;
  resultArea.classList.remove("hidden");
}

function hideResult() {
  resultArea.classList.add("hidden");
  resultArea.innerHTML = "";
}

function setLoading(loading) {
  submitBtn.disabled = loading;
  if (loading) {
    submitBtn.innerText = "⏳ Process ho raha hai...";
  } else {
    toggleMode();
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

function renderReels(job, jobId) {
  const reels =
    (job.reels && job.reels.length ? job.reels : null) ||
    (job.output_file
      ? [
          {
            file: job.output_file,
            url: `/preview/${job.output_file}`,
            download_url: `/reels/${job.output_file}`,
            duration: job.duration || 0,
            start: 0,
            index: 1,
          },
        ]
      : []);

  if (!reels.length) return "";

  const cards = reels
    .map(
      (r) => `
      <div class="reel-card">
        <video class="reel-video" src="${r.url}" controls playsinline preload="metadata"></video>
        <div class="reel-card-info">
          <div class="reel-card-title">Short #${r.index}${r.duration ? ` • ${Math.round(r.duration)}s` : ""}</div>
          <div class="reel-meta">${r.start ? `Video ke ${Math.round(r.start)}s se cut` : "Shuru se"}</div>
          <a href="${r.download_url}" download class="btn btn-sm btn-primary">⬇️ Download</a>
        </div>
      </div>`
    )
    .join("");

  const zipBtn =
    reels.length > 1 && jobId
      ? `<a href="/job/${jobId}/zip" class="btn btn-primary btn-sm" style="margin-top:0.8rem;">📦 Sab Shorts Download Karein (ZIP)</a>`
      : "";

  return `
    <div class="result-box">
      <h3>🎉 ${reels.length > 1 ? reels.length + " Shorts Taiyar Hain!" : "Reel Taiyar Hai!"}</h3>
      <p>${escapeHtml(job.message || "")}</p>
      <div class="reel-list">${cards}</div>
      <div style="display:flex; flex-wrap:wrap; gap:0.5rem; justify-content:center; margin-top:0.8rem;">
        ${zipBtn}
        <a href="/gallery" class="btn btn-outline btn-sm">📁 Gallery Dekhein</a>
      </div>
    </div>
  `;
}

function startPolling(jobId) {
  if (pollingInterval) clearInterval(pollingInterval);

  pollingInterval = setInterval(async () => {
    try {
      const res = await fetch(`/job/${jobId}`);
      const job = await res.json();

      if (job.status === "done") {
        clearInterval(pollingInterval);
        pollingInterval = null;
        showResult(renderReels(job, jobId));
        setLoading(false);
        return;
      }

      if (job.status === "error") {
        clearInterval(pollingInterval);
        pollingInterval = null;
        showResult(`
          <div class="result-box error-box">
            <h3>❌ Error</h3>
            <p>${escapeHtml(job.error || "Koi error aaya")}</p>
          </div>
        `);
        setLoading(false);
        return;
      }

      const pct = Math.max(0, Math.min(100, Number(job.progress) || 0));
      showResult(`
        <div class="status-text">
          <span>${escapeHtml(job.message || "Processing...")}</span>
          <span>${pct}%</span>
        </div>
        <div class="progress-container">
          <div class="progress-bar" style="width: ${pct}%"></div>
        </div>
      `);
    } catch (e) {
      console.error(e);
    }
  }, 1500);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideResult();
  setLoading(true);

  const isUrlMode = getRadio("upload_type")?.value === "url";
  const mode = getRadio("mode")?.value || "single";
  const numClips = getRadio("num_clips")?.value || "3";
  const clipLen = getRadio("clip_len")?.value || "30";

  try {
    const fd = new FormData();
    fd.append("mode", mode);
    fd.append("title", document.getElementById("title").value.trim());
    fd.append("add_blur", document.getElementById("add_blur").checked ? "true" : "false");

    if (mode === "auto") {
      fd.append("num_clips", numClips);
      fd.append("clip_len", clipLen);
    } else {
      fd.append("duration", document.getElementById("duration").value.trim());
    }

    if (isUrlMode) {
      const url = videoUrl.value.trim();
      if (!url) throw new Error("Pehle YouTube ya video ka link daalo");
      fd.append("video_url", url);
    } else {
      if (!videoFile.files.length) throw new Error("Pehle video file select karo");
      fd.append("video", videoFile.files[0]);
    }

    const res = await fetch("/upload", { method: "POST", body: fd });
    const data = await res.json();

    if (!res.ok || data.error) {
      throw new Error(data.error || "Request fail hui");
    }

    showResult(`
      <div class="status-text"><span>Job queue mein hai...</span><span>0%</span></div>
      <div class="progress-container"><div class="progress-bar" style="width: 2%"></div></div>
    `);
    startPolling(data.job_id);
  } catch (err) {
    setLoading(false);
    showResult(`
      <div class="result-box error-box">
        <h3>❌ Error</h3>
        <p>${escapeHtml(err.message)}</p>
      </div>
    `);
  }
});
