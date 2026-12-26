const form = document.getElementById("uploadForm");
const submitBtn = document.getElementById("submitBtn");
const resultArea = document.getElementById("resultArea");

let pollingInterval = null;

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
  submitBtn.innerText = loading ? "⏳ Process ho raha hai..." : "🚀 Reel Banaye";
}

function startPolling(jobId) {
  if (pollingInterval) clearInterval(pollingInterval);

  pollingInterval = setInterval(async () => {
    try {
      const res = await fetch(`/job/${jobId}`);
      const job = await res.json();

      const progressHtml = `
        <div class="status-text">${job.message || "Processing..."}</div>
        <div class="progress-container">
          <div class="progress-bar" style="width: ${job.progress || 0}%"></div>
        </div>
      `;

      if (job.status === "done") {
        clearInterval(pollingInterval);
        pollingInterval = null;
        showResult(`
          <div class="result-box">
            <h3>✅ Reel Taiyar Hai!</h3>
            <p>${job.message}</p>
            <a href="/reels/${job.output_file}" download class="btn btn-primary mt-2">⬇️ Reel Download Karein</a>
            <a href="/gallery" class="btn btn-outline mt-2" style="margin-left:0.5rem;">📁 Gallery Dekhein</a>
          </div>
        `);
        setLoading(false);
        return;
      }

      if (job.status === "error") {
        clearInterval(pollingInterval);
        pollingInterval = null;
        showResult(`
          <div class="result-box" style="background:#7f1d1d; border-color:#ef4444;">
            <h3 style="color:#fecaca;">❌ Error</h3>
            <p style="color:#fca5a5;">${job.error || "Koi error aaya"}</p>
          </div>
        `);
        setLoading(false);
        return;
      }

      showResult(progressHtml);
    } catch (e) {
      console.error(e);
    }
  }, 1500);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideResult();
  setLoading(true);

  const formData = new FormData(form);

  try {
    const res = await fetch("/upload", {
      method: "POST",
      body: formData,
    });

    const data = await res.json();

    if (!res.ok || data.error) {
      throw new Error(data.error || "Upload fail hua");
    }

    startPolling(data.job_id);
  } catch (err) {
    setLoading(false);
    showResult(`
      <div class="result-box" style="background:#7f1d1d; border-color:#ef4444;">
        <h3 style="color:#fecaca;">❌ Upload Error</h3>
        <p style="color:#fca5a5;">${err.message}</p>
      </div>
    `);
  }
});
