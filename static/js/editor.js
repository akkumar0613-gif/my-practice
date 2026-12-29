/* ReelMaker CapCut-style Editor */
(() => {
  "use strict";

  const PX_PER_SEC = 28;
  const TRANSITION_SEC = 0.35;

  const $ = (id) => document.getElementById(id);
  const stage = $("stage");
  const previewVideo = $("previewVideo");
  const previewImage = $("previewImage");
  const stageEmpty = $("stageEmpty");
  const overlayLayer = $("textOverlayLayer");
  const playBtn = $("playBtn");
  const seekBar = $("seekBar");
  const timeLabel = $("timeLabel");
  const timelineScroll = $("timelineScroll");
  const timelineTrack = $("timelineTrack");
  const clipsTrack = $("clipsTrack");
  const playheadLine = $("playheadLine");
  const playheadHandle = $("playheadHandle");
  const clipEditor = $("clipEditor");
  const tlDuration = $("tlDuration");
  const assetList = $("assetList");
  const uploadProgress = $("uploadProgress");
  const mediaInput = $("mediaInput");
  const textList = $("textList");
  const addTextBtn = $("addTextBtn");
  const captionLines = $("captionLines");
  const captionStyle = $("captionStyle");
  const makeCaptionsBtn = $("makeCaptionsBtn");
  const musicSearchInput = $("musicSearchInput");
  const musicSearchBtn = $("musicSearchBtn");
  const musicQuickChips = $("musicQuickChips");
  const musicSearchResults = $("musicSearchResults");
  const filterChips = $("filterChips");
  const transitionChips = $("transitionChips");
  const blurBgToggle = $("blurBgToggle");
  const editTitle = $("editTitle");
  const musicInput = $("musicInput");
  const musicInfo = $("musicInfo");
  const musicControls = $("musicControls");
  const musicVolume = $("musicVolume");
  const musicVolumeVal = $("musicVolumeVal");
  const removeMusicBtn = $("removeMusicBtn");
  const muteOriginalToggle = $("muteOriginalToggle");
  const originalVolume = $("originalVolume");
  const originalVolumeVal = $("originalVolumeVal");
  const normalizeAudioToggle = $("normalizeAudioToggle");
  const aspectSelect = $("aspectSelect");
  const autoEditBtn = $("autoEditBtn");
  const exportBtn = $("exportBtn");
  const exportResult = $("exportResult");
  const autoStepsEl = $("autoSteps");
  const historyList = $("historyList");
  const historyCount = $("historyCount");
  const refreshHistoryBtn = $("refreshHistoryBtn");
  const newProjectBtn = $("newProjectBtn");
  const toastEl = $("toast");

  const previewMusic = new Audio();
  previewMusic.loop = true;
  previewMusic.preload = "auto";

  // Separate audio element for 30s iTunes previews in the search list
  const musicPreviewAudio = new Audio();
  musicPreviewAudio.preload = "none";

  const TEXT_STYLE_DEFAULT_COLORS = {
    subtle: "#ffffff",
    glass: "#ffffff",
    bold: "#ffffff",
    neon: "#7df9ff",
    highlight: "#ffe066",
  };
  const TEXT_STYLE_LABELS = {
    subtle: "Subtle",
    glass: "Glass",
    bold: "Bold",
    neon: "Neon",
    highlight: "Highlight",
  };

  let toastTimer = null;

  const state = {
    assets: [],
    clips: [], // {id, asset:{...}, kind, start, duration}
    texts: [], // {id, text, start, end, x, y, size, color, bold}
    filter: "none",
    transition: "none",
    aspect: "9:16",
    blur_bg: false,
    music: null, // {asset, volume}
    mute_original: false,
    original_volume: 1,
    normalize_audio: false,
    video_fade: false,
    audio_fade: false,
    selectedClipId: null,
    playhead: 0,
    playing: false,
    loadedClipId: null,
    playingClipId: null,
    mediaToken: 0,
    rafId: null,
    wallStart: 0,
    timeStart: 0,
    exportTimer: null,
    lastOverlayKey: "",
  };

  // ---------- Utilities ----------
  function uid() {
    return Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
  }

  function clamp(v, lo, hi) {
    return Math.min(hi, Math.max(lo, v));
  }

  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtTime(sec) {
    const t = Math.max(0, Math.round(Number(sec) || 0));
    const m = Math.floor(t / 60);
    const s = t % 60;
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function fmtDur(sec) {
    const n = Math.max(0, Number(sec) || 0);
    return `${n.toFixed(1)}s`;
  }

  function toast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.add("hidden"), 2600);
  }

  function totalDuration() {
    return state.clips.reduce((sum, c) => sum + c.duration, 0);
  }

  function exportDuration() {
    const total = totalDuration();
    if (state.clips.length > 1 && state.transition !== "none") {
      const minDur = Math.min(...state.clips.map((c) => c.duration));
      const td = Math.min(TRANSITION_SEC, minDur * 0.4);
      return Math.max(0.3, total - td * (state.clips.length - 1));
    }
    return total;
  }

  function clipStartTime(index) {
    let acc = 0;
    for (let i = 0; i < index; i++) acc += state.clips[i].duration;
    return acc;
  }

  function getActiveClip(time) {
    let acc = 0;
    for (let i = 0; i < state.clips.length; i++) {
      const c = state.clips[i];
      if (time < acc + c.duration || i === state.clips.length - 1) {
        return { clip: c, index: i, offset: clamp(time - acc, 0, c.duration) };
      }
      acc += c.duration;
    }
    return null;
  }

  function selectedClip() {
    return state.clips.find((c) => c.id === state.selectedClipId) || null;
  }

  // ---------- Preview media ----------
  function applyStageClasses() {
    stage.classList.remove("ratio-9x16", "ratio-1x1", "ratio-16x9");
    stage.classList.add(
      state.aspect === "1:1" ? "ratio-1x1" : state.aspect === "16:9" ? "ratio-16x9" : "ratio-9x16"
    );
    const filterClass = `f-${state.filter}`;
    [previewVideo, previewImage].forEach((el) => {
      el.classList.remove("f-none", "f-auto", "f-warm", "f-cool", "f-vivid", "f-cinematic", "f-bw", "f-vintage");
      el.classList.add(filterClass);
      el.classList.toggle("fit-contain", !!state.blur_bg);
    });
  }

  function hideStageMedia() {
    previewVideo.pause();
    previewVideo.classList.add("hidden");
    previewImage.classList.add("hidden");
    stageEmpty.classList.remove("hidden");
    state.loadedClipId = null;
  }

  // opts.autoplay: play video (only if state.playing); opts.forceSeek default true
  function syncPreviewMedia(time, opts = {}) {
    const autoplay = !!opts.autoplay;
    const forceSeek = opts.forceSeek !== false;
    previewVideo.volume = clamp(state.original_volume, 0, 1);
    previewVideo.muted = !!(state.mute_original || state.original_volume <= 0.001);
    const active = getActiveClip(time);
    if (!active) {
      hideStageMedia();
      return;
    }
    const { clip, offset } = active;
    stageEmpty.classList.add("hidden");
    applyStageClasses();

    if (clip.kind === "image") {
      previewVideo.pause();
      previewVideo.classList.add("hidden");
      previewImage.classList.remove("hidden");
      if (previewImage.getAttribute("src") !== clip.asset.url) previewImage.src = clip.asset.url;
      state.loadedClipId = clip.id;
      return;
    }

    previewImage.classList.add("hidden");
    previewVideo.classList.remove("hidden");

    if (state.loadedClipId !== clip.id || previewVideo.dataset.asset !== clip.asset.url) {
      state.loadedClipId = clip.id;
      previewVideo.dataset.asset = clip.asset.url;
      previewVideo.src = clip.asset.url;
      previewVideo.load();
      const token = ++state.mediaToken;
      previewVideo.addEventListener(
        "loadedmetadata",
        () => {
          if (token !== state.mediaToken) return;
          try {
            previewVideo.currentTime = clip.start + offset;
          } catch (e) {}
          if (autoplay && state.playing) previewVideo.play().catch(() => {});
        },
        { once: true }
      );
      return;
    }

    if (forceSeek) {
      try {
        previewVideo.currentTime = clip.start + offset;
      } catch (e) {}
    }
    if (autoplay && state.playing) previewVideo.play().catch(() => {});
    else previewVideo.pause();
  }

  // ---------- Text overlay ----------
  function renderTextOverlay(time = state.playhead, force = false) {
    const active = state.texts.filter((t) => time >= t.start - 0.001 && time <= t.end + 0.001);
    const stageW = stage.clientWidth || 300;
    const key =
      active
        .map((t) => `${t.id}:${t.text}:${t.x}:${t.y}:${t.size}:${t.color}:${t.bold}:${t.style || "subtle"}`)
        .join("|") + `::${Math.round(stageW)}`;
    if (!force && key === state.lastOverlayKey) return;
    state.lastOverlayKey = key;

    overlayLayer.innerHTML = "";
    active.forEach((t) => {
      const style = t.style || "subtle";
      const el = document.createElement("div");
      el.className = `preview-text style-${style}`;
      el.textContent = t.text;
      el.style.left = `${t.x * 100}%`;
      el.style.top = `${t.y * 100}%`;
      el.style.fontSize = `${Math.max(6, (t.size * stageW) / 1080)}px`;
      if (style === "highlight") {
        el.style.background = t.color;
        el.style.color = "#0b1024";
      } else {
        el.style.color = t.color;
      }
      el.style.fontWeight = (t.bold || style === "bold" || style === "highlight") ? "700" : "500";
      overlayLayer.appendChild(el);
    });
  }

  // ---------- Playback ----------
  function updatePlayheadUI() {
    const total = totalDuration();
    const t = clamp(state.playhead, 0, total);
    const leftPx = t * PX_PER_SEC;
    playheadLine.style.left = `calc(0.5rem + ${leftPx}px)`;
    playheadHandle.style.left = `calc(0.5rem + ${leftPx}px)`;
    seekBar.max = String(total || 0);
    seekBar.value = String(t);
    timeLabel.textContent = `${fmtTime(t)} / ${fmtTime(total)}`;
    tlDuration.textContent = fmtDur(exportDuration());

    if (state.playing && total > 0) {
      const viewLeft = timelineScroll.scrollLeft;
      const viewRight = viewLeft + timelineScroll.clientWidth;
      const marker = leftPx + 8;
      if (marker < viewLeft + 24 || marker > viewRight - 24) {
        timelineScroll.scrollLeft = Math.max(0, marker - timelineScroll.clientWidth / 2);
      }
    }
  }

  function startMusicPreview() {
    if (!state.music) return;
    previewMusic.src = state.music.asset.url;
    previewMusic.volume = clamp(state.music.volume, 0, 1);
    try {
      if (Number.isFinite(previewMusic.duration) && previewMusic.duration > 0) {
        previewMusic.currentTime = state.playhead % previewMusic.duration;
      } else {
        previewMusic.currentTime = 0;
      }
    } catch (e) {}
    previewMusic.play().catch(() => {});
  }

  function pauseMusicPreview() {
    previewMusic.pause();
  }

  function play() {
    if (!state.clips.length) {
      toast("Pehle timeline me koi clip add karo.");
      return;
    }
    const total = totalDuration();
    if (state.playhead >= total - 0.02) state.playhead = 0;
    state.playing = true;
    playBtn.textContent = "⏸";
    state.wallStart = performance.now();
    state.timeStart = state.playhead;
    state.playingClipId = null;
    state.loadedClipId = null;
    const active = getActiveClip(state.playhead);
    if (active) {
      state.playingClipId = active.clip.id;
      syncPreviewMedia(state.playhead, { autoplay: true, forceSeek: true });
    }
    startMusicPreview();
    cancelAnimationFrame(state.rafId);
    state.rafId = requestAnimationFrame(tick);
  }

  function pause() {
    if (!state.playing) return;
    state.playing = false;
    playBtn.textContent = "▶";
    cancelAnimationFrame(state.rafId);
    previewVideo.pause();
    pauseMusicPreview();
    syncPreviewMedia(state.playhead, { autoplay: false, forceSeek: true });
    renderTextOverlay(state.playhead, true);
    updatePlayheadUI();
  }

  function tick() {
    if (!state.playing) return;
    const elapsed = (performance.now() - state.wallStart) / 1000;
    let t = state.timeStart + elapsed;
    const total = totalDuration();
    if (t >= total) {
      state.playhead = total;
      state.playing = false;
      playBtn.textContent = "▶";
      previewVideo.pause();
      pauseMusicPreview();
      updatePlayheadUI();
      renderTextOverlay(total, true);
      const last = getActiveClip(total);
      if (last) {
        state.loadedClipId = null;
        syncPreviewMedia(total, { autoplay: false, forceSeek: true });
      }
      return;
    }
    state.playhead = t;
    updatePlayheadUI();
    const active = getActiveClip(t);
    if (active && state.playingClipId !== active.clip.id) {
      state.playingClipId = active.clip.id;
      state.loadedClipId = null;
      syncPreviewMedia(t, { autoplay: true, forceSeek: true });
    }
    renderTextOverlay(t);
    state.rafId = requestAnimationFrame(tick);
  }

  function seekTo(t) {
    const total = totalDuration();
    state.playhead = clamp(Number(t) || 0, 0, total);
    updatePlayheadUI();
    renderTextOverlay(state.playhead, true);
    if (state.playing) {
      state.wallStart = performance.now();
      state.timeStart = state.playhead;
      const active = getActiveClip(state.playhead);
      state.playingClipId = active ? active.clip.id : null;
      state.loadedClipId = null;
      syncPreviewMedia(state.playhead, { autoplay: true, forceSeek: true });
    } else {
      syncPreviewMedia(state.playhead, { autoplay: false, forceSeek: true });
    }
  }

  // ---------- Media upload ----------
  async function uploadOne(file) {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/editor/upload", { method: "POST", body: fd });
    let data = {};
    try {
      data = await res.json();
    } catch (e) {}
    if (!res.ok) throw new Error(data.error || `Upload fail: ${file.name}`);
    return data;
  }

  async function handleMediaUpload(files) {
    const list = Array.from(files || []);
    if (!list.length) return;
    uploadProgress.classList.remove("hidden");
    let okCount = 0;
    for (let i = 0; i < list.length; i++) {
      uploadProgress.textContent = `⏳ Upload ho raha hai ${i + 1}/${list.length}: ${list[i].name}`;
      try {
        const asset = await uploadOne(list[i]);
        state.assets.push(asset);
        okCount++;
        if (state.clips.length === 0 && asset.kind !== "audio") {
          addClipFromAsset(asset, true);
        }
      } catch (e) {
        toast(e.message || "Upload fail ho gaya");
      }
    }
    uploadProgress.classList.add("hidden");
    renderAssetList();
    if (okCount) toast(`${okCount} file upload ho gayi ✅`);
    mediaInput.value = "";
  }

  function renderAssetList() {
    scheduleSaveDraft();
    if (!state.assets.length) {
      assetList.innerHTML =
        '<div class="empty-note">Abhi koi media nahi — upar se upload karo, phir clip par ➕ Timeline dabao.</div>';
      return;
    }
    assetList.innerHTML = "";
    state.assets.forEach((asset) => {
      const row = document.createElement("div");
      row.className = "asset-item";

      const thumb = document.createElement("div");
      thumb.className = "asset-thumb";
      if (asset.kind === "video") {
        const v = document.createElement("video");
        v.src = `${asset.url}#t=0.1`;
        v.muted = true;
        v.playsInline = true;
        v.preload = "metadata";
        thumb.appendChild(v);
      } else if (asset.kind === "image") {
        const img = document.createElement("img");
        img.src = asset.url;
        img.alt = "";
        thumb.appendChild(img);
      } else {
        thumb.textContent = "🎵";
      }

      const info = document.createElement("div");
      info.className = "asset-info";
      const nameEl = document.createElement("div");
      nameEl.className = "asset-name";
      nameEl.textContent = asset.name;
      const metaEl = document.createElement("div");
      metaEl.className = "asset-meta";
      metaEl.textContent =
        asset.kind === "image"
          ? "Photo"
          : `${asset.kind === "audio" ? "Audio" : "Video"} · ${fmtDur(asset.duration)}`;
      info.appendChild(nameEl);
      info.appendChild(metaEl);

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "asset-add-btn";
      btn.textContent = asset.kind === "audio" ? "🎵 Music" : "＋ Timeline";
      btn.addEventListener("click", () => {
        if (asset.kind === "audio") {
          setMusic(asset);
          toast("Music set ho gaya 🎵");
        } else {
          addClipFromAsset(asset);
        }
      });

      row.appendChild(thumb);
      row.appendChild(info);
      row.appendChild(btn);
      assetList.appendChild(row);
    });
  }

  function addClipFromAsset(asset, silent = false) {
    if (asset.kind === "audio") {
      setMusic(asset);
      return;
    }
    if (state.clips.length >= 30) {
      toast("Max 30 clips ek project me aa sakte hain.");
      return;
    }
    const duration =
      asset.kind === "image" ? 3 : clamp(asset.duration || 5, 0.3, 1800);
    const clip = {
      id: uid(),
      asset,
      kind: asset.kind,
      start: 0,
      duration: Number(duration.toFixed(2)),
    };
    state.clips.push(clip);
    state.selectedClipId = clip.id;
    if (!silent) toast("Clip timeline me add ho gaya ✂️");
    renderTimeline();
    state.loadedClipId = null;
    pauseIfPlayingAt(0);
    seekTo(clipStartTime(state.clips.length - 1));
  }

  function pauseIfPlayingAt() {
    if (state.playing) pause();
  }

  // ---------- Music ----------
  function setMusic(asset) {
    state.music = { asset, volume: 0.3 };
    musicVolume.value = "0.3";
    musicVolumeVal.textContent = "30%";
    musicInfo.textContent = `🎵 ${asset.name}`;
    musicInfo.classList.remove("hidden");
    musicControls.classList.remove("hidden");
    pulsePreviewMusic();
    scheduleSaveDraft();
  }

  function clearMusic() {
    state.music = null;
    previewMusic.pause();
    previewMusic.removeAttribute("src");
    musicInfo.classList.add("hidden");
    musicControls.classList.add("hidden");
    musicInput.value = "";
    scheduleSaveDraft();
  }

  function pulsePreviewMusic() {
    if (!state.music) return;
    previewMusic.src = state.music.asset.url;
    previewMusic.volume = clamp(state.music.volume, 0, 1);
    previewMusic.pause();
  }

  // ---------- Timeline ----------
  function renderTimeline() {
    scheduleSaveDraft();
    clipsTrack.innerHTML = "";
    if (!state.clips.length) {
      const empty = document.createElement("div");
      empty.className = "tl-empty";
      empty.textContent = "Timeline khali hai — Media tab se video/photo add karo";
      clipsTrack.appendChild(empty);
      tlDuration.textContent = fmtDur(0);
      updatePlayheadUI();
      renderClipEditor();
      return;
    }
    state.clips.forEach((clip, index) => {
      const block = document.createElement("div");
      block.className = "tl-clip" + (clip.id === state.selectedClipId ? " selected" : "");
      block.style.width = `${Math.max(50, clip.duration * PX_PER_SEC)}px`;
      block.title = clip.asset.name;
      const label = document.createElement("div");
      label.className = "tl-clip-label";
      label.textContent = `${clip.kind === "image" ? "🖼️" : "🎬"} ${clip.asset.name}`;
      const dur = document.createElement("div");
      dur.className = "tl-clip-dur";
      dur.textContent = `${index + 1} · ${fmtDur(clip.duration)}`;
      block.appendChild(label);
      block.appendChild(dur);
      block.addEventListener("click", () => {
        if (state.playing) pause();
        state.selectedClipId = clip.id;
        renderTimeline();
        seekTo(clipStartTime(index));
      });
      clipsTrack.appendChild(block);
    });
    // ensure track wide enough for playhead
    const widthPx = 16 + totalDuration() * PX_PER_SEC + 20;
    clipsTrack.style.minWidth = `${widthPx}px`;
    timelineTrack.style.width = `${Math.max(widthPx, timelineScroll.clientWidth)}px`;
    updatePlayheadUI();
    renderClipEditor();
    seekBar.max = String(totalDuration());
  }

  function renderClipEditor() {
    const clip = selectedClip();
    if (!clip) {
      clipEditor.classList.add("hidden");
      clipEditor.innerHTML = "";
      return;
    }
    const index = state.clips.findIndex((c) => c.id === clip.id);
    const assetDur = assetMaxDuration(clip);
    clipEditor.classList.remove("hidden");
    clipEditor.innerHTML = `
      <div class="clip-editor-head">
        <span class="clip-editor-name">Clip ${index + 1} · ${esc(clip.asset.name)}</span>
        <span style="color:var(--muted);font-weight:500;font-size:0.7rem;">Max ${fmtDur(assetDur)}</span>
      </div>
      <div class="clip-editor-row">
        <label>Start (s)
          <input type="number" id="clipStartInput" min="0" max="${Math.max(0, assetDur - 0.1).toFixed(2)}" step="0.1" value="${clip.start.toFixed(1)}" ${clip.kind === "image" ? "disabled" : ""}>
        </label>
        <label>Length (s)
          <input type="number" id="clipDurInput" min="0.3" max="${assetDur.toFixed(2)}" step="0.1" value="${clip.duration.toFixed(1)}">
        </label>
      </div>
      <div class="clip-editor-actions">
        <button type="button" class="btn btn-sm btn-primary" id="splitClipBtn">✂️ Split at Playhead</button>
        <button type="button" class="btn btn-sm btn-ghost" id="moveClipLeftBtn" ${index === 0 ? "disabled" : ""}>◀</button>
        <button type="button" class="btn btn-sm btn-ghost" id="moveClipRightBtn" ${index === state.clips.length - 1 ? "disabled" : ""}>▶</button>
        <button type="button" class="btn btn-sm btn-ghost" id="dupClipBtn">⧉ Duplicate</button>
        <button type="button" class="btn btn-sm btn-danger" id="deleteClipBtn">🗑 Delete</button>
      </div>
    `;

    const startInput = $("clipStartInput");
    const durInput = $("clipDurInput");

    if (startInput) {
      startInput.addEventListener("change", () => {
        let v = parseFloat(startInput.value);
        if (!Number.isFinite(v) || v < 0) v = 0;
        const maxStart = Math.max(0, assetDur - 0.3);
        v = Math.min(v, maxStart);
        clip.start = Number(v.toFixed(2));
        const maxDur = Math.max(0.3, assetDur - clip.start);
        if (clip.duration > maxDur) clip.duration = Number(maxDur.toFixed(2));
        afterClipEdit();
      });
    }
    if (durInput) {
      durInput.addEventListener("change", () => {
        let v = parseFloat(durInput.value);
        if (!Number.isFinite(v) || v < 0.3) v = 0.3;
        const maxDur = Math.max(0.3, assetDur - clip.start);
        v = Math.min(v, maxDur);
        clip.duration = Number(v.toFixed(2));
        afterClipEdit();
      });
    }

    const splitBtn = $("splitClipBtn");
    if (splitBtn) {
      splitBtn.addEventListener("click", () => {
        const idx = state.clips.findIndex((c) => c.id === clip.id);
        if (idx < 0) return;
        const offset = state.playhead - clipStartTime(idx);
        if (offset <= 0.3 || offset >= clip.duration - 0.3) {
          toast("Playhead ko clip ke beech me rakho, phir Split karo.");
          return;
        }
        const first = { ...clip, duration: Number(offset.toFixed(2)) };
        const second = {
          ...clip,
          id: uid(),
          start: Number((clip.start + offset).toFixed(2)),
          duration: Number((clip.duration - offset).toFixed(2)),
        };
        state.clips.splice(idx, 1, first, second);
        afterClipEdit();
        toast("Clip split ho gaya ✂️");
      });
    }

    const leftBtn = $("moveClipLeftBtn");
    if (leftBtn) {
      leftBtn.addEventListener("click", () => moveClip(-1));
    }
    const rightBtn = $("moveClipRightBtn");
    if (rightBtn) {
      rightBtn.addEventListener("click", () => moveClip(1));
    }
    const dupBtn = $("dupClipBtn");
    if (dupBtn) {
      dupBtn.addEventListener("click", () => {
        const idx = state.clips.findIndex((c) => c.id === clip.id);
        if (idx < 0 || state.clips.length >= 30) return;
        const copy = { ...clip, id: uid() };
        state.clips.splice(idx + 1, 0, copy);
        state.selectedClipId = copy.id;
        afterClipEdit();
        toast("Clip duplicate ho gaya ⧉");
      });
    }
    const delBtn = $("deleteClipBtn");
    if (delBtn) {
      delBtn.addEventListener("click", () => {
        const idx = state.clips.findIndex((c) => c.id === clip.id);
        if (idx < 0) return;
        state.clips.splice(idx, 1);
        state.selectedClipId = state.clips[Math.min(idx, state.clips.length - 1)]?.id || null;
        afterClipEdit();
        toast("Clip delete ho gaya");
      });
    }
  }

  function assetMaxDuration(clip) {
    if (clip.kind === "image") return 1800;
    return Math.max(0.3, clip.asset.duration || 600);
  }

  function moveClip(dir) {
    const clip = selectedClip();
    if (!clip) return;
    const idx = state.clips.findIndex((c) => c.id === clip.id);
    const swap = idx + dir;
    if (swap < 0 || swap >= state.clips.length) return;
    const tmp = state.clips[idx];
    state.clips[idx] = state.clips[swap];
    state.clips[swap] = tmp;
    afterClipEdit();
  }

  function afterClipEdit() {
    const total = totalDuration();
    if (state.playhead > total) state.playhead = total;
    renderTimeline();
    state.loadedClipId = null;
    syncPreviewMedia(state.playhead, { autoplay: state.playing, forceSeek: true });
    renderTextOverlay(state.playhead, true);
  }

  // ---------- Text layers ----------
  function addTextLayer() {
    if (state.texts.length >= 20) {
      toast("Max 20 text layers aa sakte hain.");
      return;
    }
    const start = Math.max(0, Math.round(state.playhead * 10) / 10);
    const total = Math.max(totalDuration(), start + 3);
    const end = Math.min(total, start + 3);
    const layer = {
      id: uid(),
      text: "New Text",
      start,
      end: Math.max(start + 1, end),
      x: 0.5,
      y: 0.8,
      size: 48,
      color: "#ffffff",
      bold: true,
      style: "subtle",
    };
    state.texts.push(layer);
    renderTextList();
    renderTextOverlay(state.playhead, true);
  }

  function positionName(y) {
    if (y <= 0.3) return "top";
    if (y >= 0.65) return "bottom";
    return "middle";
  }

  function renderTextList() {
    scheduleSaveDraft();
    if (!state.texts.length) {
      textList.innerHTML =
        '<div class="empty-note">Koi text nahi. "Text add karo" dabao — playhead wale time par text aayega.</div>';
      return;
    }
    textList.innerHTML = "";
    state.texts.forEach((t) => {
      const card = document.createElement("div");
      card.className = "text-card";
      card.dataset.id = t.id;
      card.innerHTML = `
        <div class="text-card-top">
          <input type="text" class="txt-content" maxlength="200" value="${esc(t.text)}" placeholder="Text likho...">
          <button type="button" class="icon-btn danger txt-del" title="Delete text">🗑</button>
        </div>
        <div class="text-time-row">
          <span>Start</span><input type="number" class="txt-start" min="0" step="0.1" value="${t.start.toFixed(1)}">
          <span>End</span><input type="number" class="txt-end" min="0" step="0.1" value="${t.end.toFixed(1)}">
          <span>Size</span><input type="number" class="txt-size" min="18" max="160" step="1" value="${t.size}">
          <input type="color" class="txt-color" value="${t.color}" title="Text color">
          <select class="txt-pos" title="Position">
            <option value="top" ${positionName(t.y) === "top" ? "selected" : ""}>Top</option>
            <option value="middle" ${positionName(t.y) === "middle" ? "selected" : ""}>Center</option>
            <option value="bottom" ${positionName(t.y) === "bottom" ? "selected" : ""}>Bottom</option>
          </select>
        </div>
        <div class="text-time-row">
          <span>Style</span>
          <select class="txt-style" title="Text style">
            ${Object.keys(TEXT_STYLE_LABELS)
              .map(
                (k) =>
                  `<option value="${k}" ${(t.style || "subtle") === k ? "selected" : ""}>${TEXT_STYLE_LABELS[k]}</option>`
              )
              .join("")}
          </select>
        </div>
      `;
      const content = card.querySelector(".txt-content");
      const startEl = card.querySelector(".txt-start");
      const endEl = card.querySelector(".txt-end");
      const sizeEl = card.querySelector(".txt-size");
      const colorEl = card.querySelector(".txt-color");
      const posEl = card.querySelector(".txt-pos");
      const styleEl = card.querySelector(".txt-style");
      const delBtn = card.querySelector(".txt-del");

      content.addEventListener("input", () => {
        t.text = content.value;
        renderTextOverlay(state.playhead, true);
      });
      startEl.addEventListener("change", () => {
        let v = parseFloat(startEl.value);
        if (!Number.isFinite(v) || v < 0) v = 0;
        t.start = Number(v.toFixed(2));
        if (t.end <= t.start) t.end = Number((t.start + 1).toFixed(2));
        endEl.value = t.end.toFixed(1);
        renderTextOverlay(state.playhead, true);
      });
      endEl.addEventListener("change", () => {
        let v = parseFloat(endEl.value);
        if (!Number.isFinite(v) || v <= t.start) v = t.start + 0.5;
        t.end = Number(v.toFixed(2));
        renderTextOverlay(state.playhead, true);
      });
      sizeEl.addEventListener("input", () => {
        let v = parseInt(sizeEl.value, 10);
        if (!Number.isFinite(v)) v = 48;
        t.size = clamp(v, 18, 160);
        renderTextOverlay(state.playhead, true);
      });
      colorEl.addEventListener("input", () => {
        t.color = colorEl.value;
        t.colorTouched = true;
        renderTextOverlay(state.playhead, true);
      });
      posEl.addEventListener("change", () => {
        t.x = 0.5;
        t.y = posEl.value === "top" ? 0.12 : posEl.value === "middle" ? 0.5 : 0.82;
        renderTextOverlay(state.playhead, true);
      });
      styleEl.addEventListener("change", () => {
        t.style = styleEl.value;
        if (!t.colorTouched) {
          t.color = TEXT_STYLE_DEFAULT_COLORS[t.style] || "#ffffff";
          colorEl.value = t.color;
        }
        t.bold = t.style === "bold" || t.style === "highlight" || t.style === "subtle" ? true : t.bold;
        renderTextOverlay(state.playhead, true);
      });
      delBtn.addEventListener("click", () => {
        state.texts = state.texts.filter((x) => x.id !== t.id);
        renderTextList();
        renderTextOverlay(state.playhead, true);
      });
      textList.appendChild(card);
    });
  }

  // ---------- Auto captions ----------
  function makeAutoCaptions() {
    const raw = (captionLines.value || "")
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (!raw.length) {
      toast("Pehle captions ki lines likho (har line alag row me).");
      return;
    }
    const lines = raw.slice(0, 20);
    if (raw.length > 20) toast("Max 20 captions — extra lines skip kar di.");
    const style = captionStyle.value || "subtle";
    const total = Math.max(1, exportDuration() || totalDuration() || 3);
    const slot = total / lines.length;
    const minSlot = Math.min(slot, 1.2);
    state.texts = lines.map((line, i) => {
      const start = Number((i * slot).toFixed(2));
      const end = Number(Math.min(total, (i + 1) * slot + (i === lines.length - 1 ? 0 : 0.04)).toFixed(2));
      return {
        id: uid(),
        text: line,
        start,
        end: Math.max(start + Math.min(minSlot, 0.5), end),
        x: 0.5,
        y: 0.82,
        size: style === "highlight" ? 54 : 50,
        color: TEXT_STYLE_DEFAULT_COLORS[style] || "#ffffff",
        bold: true,
        style,
      };
    });
    renderTextList();
    renderTextOverlay(state.playhead, true);
    toast(`${state.texts.length} captions add ho gaye ✨`);
  }

  // ---------- Online music search ----------
  let musicSearchLoadedOnce = false;
  let musicSearchSeq = 0;
  let musicPreviewBtn = null;

  function setMusicPreviewBtn(btn) {
    if (musicPreviewBtn && musicPreviewBtn !== btn) {
      musicPreviewBtn.textContent = "▶";
    }
    musicPreviewBtn = btn;
    if (btn) btn.textContent = musicPreviewAudio.paused ? "▶" : "⏸";
  }

  musicPreviewAudio.addEventListener("ended", () => setMusicPreviewBtn(null));
  musicPreviewAudio.addEventListener("pause", () => {
    if (musicPreviewBtn) musicPreviewBtn.textContent = "▶";
  });
  musicPreviewAudio.addEventListener("play", () => {
    if (musicPreviewBtn) musicPreviewBtn.textContent = "⏸";
  });

  function toggleMusicPreview(url, btn) {
    if (musicPreviewBtn === btn && !musicPreviewAudio.paused) {
      musicPreviewAudio.pause();
      return;
    }
    if (state.playing) pause();
    musicPreviewAudio.pause();
    musicPreviewAudio.src = url;
    musicPreviewAudio.currentTime = 0;
    setMusicPreviewBtn(btn);
    musicPreviewAudio.play().catch(() => {
      toast("Preview play nahi hua — dobara try karo.");
      setMusicPreviewBtn(null);
    });
  }

  function renderMusicResults(results) {
    if (!musicSearchResults) return;
    if (!results || !results.length) {
      musicSearchResults.innerHTML =
        '<div class="music-note">Koi song nahi mila — dusra naam ya artist try karo.</div>';
      return;
    }
    musicSearchResults.innerHTML = "";
    results.forEach((item) => {
      const row = document.createElement("div");
      row.className = "music-result";

      const cover = document.createElement("img");
      cover.className = "music-cover";
      cover.loading = "lazy";
      cover.alt = "";
      if (item.artwork) cover.src = item.artwork;

      const meta = document.createElement("div");
      meta.className = "music-meta";
      const titleEl = document.createElement("div");
      titleEl.className = "music-title";
      titleEl.textContent = item.title || "Unknown";
      const artistEl = document.createElement("div");
      artistEl.className = "music-artist";
      artistEl.textContent = item.artist || "";
      meta.appendChild(titleEl);
      meta.appendChild(artistEl);

      const actions = document.createElement("div");
      actions.className = "music-actions";

      const playBtn = document.createElement("button");
      playBtn.type = "button";
      playBtn.className = "music-play-btn";
      playBtn.title = "30 sec preview";
      playBtn.textContent = "▶";
      playBtn.addEventListener("click", () => {
        if (!item.preview_url) return;
        toggleMusicPreview(item.preview_url, playBtn);
      });

      const useBtn = document.createElement("button");
      useBtn.type = "button";
      useBtn.className = "music-use-btn";
      useBtn.textContent = "+ Use";
      useBtn.addEventListener("click", async () => {
        if (useBtn.disabled) return;
        useBtn.disabled = true;
        useBtn.textContent = "Adding...";
        try {
          const res = await fetch("/editor/music/add", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              preview_url: item.preview_url,
              title: item.title,
              artist: item.artist,
            }),
          });
          let data = {};
          try {
            data = await res.json();
          } catch (e) {}
          if (!res.ok) throw new Error(data.error || "Music add nahi hua");
          if (musicPreviewBtn === playBtn) {
            musicPreviewAudio.pause();
            setMusicPreviewBtn(null);
          }
          if (!state.assets.some((a) => a.asset === data.asset)) {
            state.assets.push(data);
            renderAssetList();
          }
          setMusic(data);
          useBtn.textContent = "✓ Added";
          toast("Music timeline me lag gaya 🎵");
        } catch (e) {
          useBtn.disabled = false;
          useBtn.textContent = "+ Use";
          toast(e.message || "Music add fail");
        }
      });

      actions.appendChild(playBtn);
      actions.appendChild(useBtn);
      row.appendChild(cover);
      row.appendChild(meta);
      row.appendChild(actions);
      musicSearchResults.appendChild(row);
    });
  }

  async function runMusicSearch(query) {
    if (!musicSearchResults) return;
    if (musicPreviewBtn) {
      musicPreviewAudio.pause();
      setMusicPreviewBtn(null);
    }
    const seq = ++musicSearchSeq;
    musicSearchResults.innerHTML = '<div class="music-note">🔎 Songs dhoondh rahe hain...</div>';
    try {
      const params = new URLSearchParams({ q: query || "trending", limit: "12" });
      const res = await fetch(`/editor/music/search?${params.toString()}`);
      const data = await res.json();
      if (seq !== musicSearchSeq) return;
      if (!res.ok) throw new Error(data.error || "Search fail ho gaya");
      renderMusicResults(data.results || []);
    } catch (e) {
      if (seq !== musicSearchSeq) return;
      musicSearchResults.innerHTML = `<div class="music-note">⚠️ ${esc(
        e.message || "Search fail ho gaya. Internet check karo."
      )}</div>`;
    }
  }

  function loadTrendingOnce() {
    if (musicSearchLoadedOnce) return;
    musicSearchLoadedOnce = true;
    runMusicSearch("trending");
  }

  // ---------- Export ----------
  function buildPayload() {
    return {
      title: (editTitle.value || "CapCut Edit").trim() || "CapCut Edit",
      clips: state.clips.map((c) => ({
        asset: c.asset.asset,
        start: c.start,
        duration: c.duration,
      })),
      texts: state.texts.map((t) => ({
        text: t.text,
        start: t.start,
        end: t.end,
        x: t.x,
        y: t.y,
        size: t.size,
        color: t.color,
        bold: t.bold,
        style: t.style || "subtle",
      })),
      filter: state.filter,
      transition: state.transition,
      aspect: state.aspect,
      blur_bg: state.blur_bg,
      music: state.music ? { asset: state.music.asset.asset, volume: state.music.volume } : null,
      mute_original: state.mute_original,
      original_volume: state.original_volume,
      normalize_audio: state.normalize_audio,
      video_fade: state.video_fade,
      audio_fade: state.audio_fade,
    };
  }

  function showExportProgress(progress, message) {
    exportResult.classList.remove("hidden");
    exportResult.innerHTML = `
      <div class="export-result-head">⬆️ Export chal raha hai...</div>
      <div class="export-progress-bar"><div class="export-progress-fill" style="width:${clamp(progress, 0, 100)}%"></div></div>
      <div class="export-msg">${esc(message || "")}</div>
    `;
  }

  function showExportError(message) {
    exportResult.classList.remove("hidden");
    exportResult.innerHTML = `
      <div class="export-result-head">❌ Export fail</div>
      <div class="export-error">${esc(message || "Kuch galat ho gaya")}</div>
    `;
  }

  function showExportDone(reel) {
    exportResult.classList.remove("hidden");
    exportResult.innerHTML = `
      <div class="export-result-head">🎉 Edit taiyar hai!</div>
      <video class="export-video" src="${esc(reel.preview_url)}" controls playsinline></video>
      <div class="export-actions">
        <a class="btn btn-sm btn-primary" href="${esc(reel.download_url)}" download>⬇️ Download</a>
        <a class="btn btn-sm btn-ghost" href="/gallery">📁 Gallery</a>
      </div>
    `;
  }

  async function pollExport(jobId) {
    try {
      const res = await fetch(`/job/${jobId}`);
      const job = await res.json();
      if (!res.ok) throw new Error(job.error || "Job nahi mila");
      if (job.status === "done") {
        exportBtn.disabled = false;
        if (autoEditBtn) autoEditBtn.disabled = false;
        const reel = (job.reels && job.reels[0]) || {};
        if (reel.preview_url) showExportDone(reel);
        else showExportError("Output file ka data nahi mila");
        loadHistory();
        return;
      }
      if (job.status === "error") {
        exportBtn.disabled = false;
        if (autoEditBtn) autoEditBtn.disabled = false;
        showExportError(job.error || job.message || "Render fail ho gaya");
        return;
      }
      showExportProgress(job.progress || 20, job.message || "Render ho raha hai...");
      state.exportTimer = setTimeout(() => pollExport(jobId), 1000);
    } catch (e) {
      exportBtn.disabled = false;
      if (autoEditBtn) autoEditBtn.disabled = false;
      showExportError(e.message || "Polling fail");
    }
  }

  async function startExport() {
    if (!state.clips.length) {
      toast("Timeline khali hai — pehle clip add karo.");
      return;
    }
    if (state.playing) pause();
    clearTimeout(state.exportTimer);
    exportBtn.disabled = true;
    if (autoEditBtn) autoEditBtn.disabled = true;
    showExportProgress(2, "Export queue mein bhej rahe hain...");
    try {
      const res = await fetch("/editor/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Export start nahi hua");
      pollExport(data.job_id);
    } catch (e) {
      exportBtn.disabled = false;
      if (autoEditBtn) autoEditBtn.disabled = false;
      showExportError(e.message || "Export fail ho gaya");
    }
  }

  // ---------- Draft auto-save / restore ----------
  const DRAFT_KEY = "reelmaker_editor_draft";
  let draftTimer = null;

  function serializeDraft() {
    return {
      v: 1,
      assets: state.assets,
      clips: state.clips.map((c) => ({
        id: c.id, asset: c.asset, kind: c.kind, start: c.start, duration: c.duration,
      })),
      texts: state.texts,
      filter: state.filter,
      transition: state.transition,
      aspect: state.aspect,
      blur_bg: state.blur_bg,
      music: state.music,
      mute_original: state.mute_original,
      original_volume: state.original_volume,
      normalize_audio: state.normalize_audio,
      video_fade: state.video_fade,
      audio_fade: state.audio_fade,
      title: editTitle ? editTitle.value : "",
    };
  }

  function saveDraftNow() {
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify(serializeDraft()));
    } catch (e) {}
  }

  function scheduleSaveDraft() {
    clearTimeout(draftTimer);
    draftTimer = setTimeout(saveDraftNow, 450);
  }

  function restoreDraft() {
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (!raw) return false;
      const d = JSON.parse(raw);
      if (!d || !Array.isArray(d.clips) || !d.clips.length) return false;
      const assets = Array.isArray(d.assets) ? d.assets.filter((a) => a && a.asset) : [];
      const assetByFile = new Map(assets.map((a) => [a.asset, a]));
      const clips = d.clips
        .filter((c) => c && c.asset && c.asset.asset)
        .map((c) => ({
          id: c.id || uid(),
          asset: c.asset,
          kind: c.kind || c.asset.kind || "video",
          start: Math.max(0, Number(c.start) || 0),
          duration: Math.max(0.3, Number(c.duration) || 3),
        }));
      if (!clips.length) return false;
      state.assets = assets;
      state.clips = clips;
      state.texts = Array.isArray(d.texts)
        ? d.texts.filter((t) => t && t.text).map((t) => ({ ...t, id: t.id || uid() }))
        : [];
      state.filter = d.filter || "none";
      state.transition = d.transition || "none";
      state.aspect = d.aspect || "9:16";
      state.blur_bg = !!d.blur_bg;
      let music = null;
      if (d.music && d.music.asset) {
        const file = d.music.asset.asset || d.music.asset;
        const asset = assetByFile.get(file) || d.music.asset;
        music = { asset, volume: clamp(Number(d.music.volume ?? 0.3), 0, 1) };
      }
      state.music = music;
      state.mute_original = !!d.mute_original;
      const ov = Number(d.original_volume);
      state.original_volume = clamp(Number.isFinite(ov) ? ov : 1, 0, 2);
      state.normalize_audio = !!d.normalize_audio;
      state.video_fade = !!d.video_fade;
      state.audio_fade = !!d.audio_fade;
      state.selectedClipId = clips[0].id;
      if (editTitle) editTitle.value = d.title || "";
      return true;
    } catch (e) {
      return false;
    }
  }

  // ---------- UI sync from state ----------
  function syncUiFromState() {
    filterChips.querySelectorAll(".fx-chip").forEach((b) =>
      b.classList.toggle("active", b.dataset.filter === state.filter)
    );
    transitionChips.querySelectorAll(".fx-chip").forEach((b) =>
      b.classList.toggle("active", b.dataset.transition === state.transition)
    );
    aspectSelect.value = state.aspect;
    blurBgToggle.checked = !!state.blur_bg;
    muteOriginalToggle.checked = !!state.mute_original;
    normalizeAudioToggle.checked = !!state.normalize_audio;
    originalVolume.value = String(state.original_volume);
    originalVolumeVal.textContent = `${Math.round(state.original_volume * 100)}%`;
    previewVideo.volume = clamp(state.original_volume, 0, 1);
    previewVideo.muted = !!(state.mute_original || state.original_volume <= 0.001);
    if (state.music && state.music.asset) {
      musicInfo.textContent = `🎵 ${state.music.asset.name || "Music"}`;
      musicInfo.classList.remove("hidden");
      musicControls.classList.remove("hidden");
      const mv = clamp(Number(state.music.volume ?? 0.3), 0, 1);
      musicVolume.value = String(mv);
      musicVolumeVal.textContent = `${Math.round(mv * 100)}%`;
      previewMusic.src = state.music.asset.url;
      previewMusic.volume = mv;
      previewMusic.pause();
    } else {
      state.music = null;
      musicInfo.classList.add("hidden");
      musicControls.classList.add("hidden");
      previewMusic.pause();
      previewMusic.removeAttribute("src");
    }
    applyStageClasses();
  }

  function loadProjectIntoState(project, assetsMap) {
    const metaMap = new Map(Object.entries(assetsMap || {}));
    const mergedAssets = [];
    const assetFor = (file, kindHint) => {
      let meta = metaMap.get(file) || state.assets.find((a) => a.asset === file);
      if (!meta) {
        meta = {
          asset: file,
          name: file,
          kind: kindHint || "video",
          duration: 0,
          width: 0,
          height: 0,
          url: `/editor/asset/${encodeURIComponent(file)}`,
        };
      }
      if (!mergedAssets.some((a) => a.asset === meta.asset)) mergedAssets.push(meta);
      return meta;
    };
    const clips = (project.clips || []).map((c) => {
      const asset = assetFor(c.asset, c.kind);
      return {
        id: uid(),
        asset,
        kind: c.kind || asset.kind || "video",
        start: Math.max(0, Number(c.start) || 0),
        duration: Math.max(0.3, Number(c.duration) || 3),
      };
    });
    let music = null;
    if (project.music && project.music.asset) {
      const mAsset = assetFor(project.music.asset, "audio");
      music = { asset: mAsset, volume: clamp(Number(project.music.volume ?? 0.3), 0, 1) };
    }
    // keep previously uploaded assets in the Media list as well
    state.assets.forEach((a) => {
      if (a && a.asset && !mergedAssets.some((m) => m.asset === a.asset)) mergedAssets.push(a);
    });
    if (state.playing) pause();
    state.assets = mergedAssets;
    state.clips = clips;
    state.selectedClipId = clips[0] ? clips[0].id : null;
    state.texts = (project.texts || []).map((t) => ({ ...t, id: uid() }));
    state.filter = project.filter || "none";
    state.transition = project.transition || "none";
    state.aspect = project.aspect || "9:16";
    state.blur_bg = !!project.blur_bg;
    state.music = music;
    state.mute_original = !!project.mute_original;
    state.original_volume = clamp(Number(project.original_volume ?? 1), 0, 2);
    state.normalize_audio = !!project.normalize_audio;
    state.video_fade = !!project.video_fade;
    state.audio_fade = !!project.audio_fade;
    editTitle.value = project.title || "CapCut Edit";
    state.playhead = 0;
    state.loadedClipId = null;
    state.playingClipId = null;
    syncUiFromState();
    renderAssetList();
    renderTimeline();
    renderTextList();
    updatePlayheadUI();
    syncPreviewMedia(0, { autoplay: false, forceSeek: true });
    renderTextOverlay(0, true);
    saveDraftNow();
  }

  function resetProject() {
    if (state.playing) pause();
    state.assets = [];
    state.clips = [];
    state.texts = [];
    state.filter = "none";
    state.transition = "none";
    state.aspect = "9:16";
    state.blur_bg = false;
    state.music = null;
    state.mute_original = false;
    state.original_volume = 1;
    state.normalize_audio = false;
    state.video_fade = false;
    state.audio_fade = false;
    state.selectedClipId = null;
    state.playhead = 0;
    state.loadedClipId = null;
    editTitle.value = "";
    if (autoStepsEl) autoStepsEl.classList.add("hidden");
    exportResult.classList.add("hidden");
    try {
      localStorage.removeItem(DRAFT_KEY);
    } catch (e) {}
    syncUiFromState();
    renderAssetList();
    renderTimeline();
    renderTextList();
    hideStageMedia();
    updatePlayheadUI();
    renderTextOverlay(0, true);
    toast("Naya project ready ✨");
  }

  // ---------- Auto Edit (12 automatic steps) ----------
  function renderAutoSteps(steps) {
    if (!autoStepsEl) return;
    autoStepsEl.innerHTML = `
      <div class="auto-steps-head">⚡ Auto Edit — ${steps.length} automatic steps</div>
      <ol>${steps.map((st) => `<li>${esc(st)}</li>`).join("")}</ol>
    `;
    autoStepsEl.classList.remove("hidden");
  }

  function applyAutoProject(project, musicMeta) {
    const map = {};
    state.assets.forEach((a) => {
      if (a && a.asset) map[a.asset] = a;
    });
    if (musicMeta && musicMeta.asset) map[musicMeta.asset] = musicMeta;
    loadProjectIntoState(project, map);
  }

  async function runAutoEdit() {
    if (!state.clips.length) {
      toast("Pehle timeline me clip add karo.");
      return;
    }
    if (state.playing) pause();
    clearTimeout(state.exportTimer);
    autoEditBtn.disabled = true;
    exportBtn.disabled = true;
    showExportProgress(8, "⚡ Auto Edit chal raha hai — 12 automatic steps apply ho rahe hain...");
    try {
      let handle = "";
      try {
        handle = localStorage.getItem("reelmaker_watermark") || "";
      } catch (e) {}
      const res = await fetch("/editor/auto", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...buildPayload(), watermark: handle, add_music: !state.music }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Auto Edit fail ho gaya");
      applyAutoProject(data.project, data.music_meta);
      renderAutoSteps(data.steps || []);
      autoEditBtn.disabled = false;
      await startExport();
    } catch (e) {
      autoEditBtn.disabled = false;
      exportBtn.disabled = false;
      showExportError(e.message || "Auto Edit fail ho gaya");
    }
  }

  // ---------- History ----------
  let historyItems = [];

  function renderHistory() {
    if (!historyList) return;
    if (historyCount) {
      historyCount.textContent = historyItems.length ? `(${historyItems.length})` : "";
    }
    if (!historyItems.length) {
      historyList.innerHTML =
        '<div class="empty-note">Abhi koi export nahi — video edit karke export karo, yahan history mein dikhega.</div>';
      return;
    }
    historyList.innerHTML = "";
    historyItems.forEach((item) => {
      const row = document.createElement("div");
      row.className = "history-item";
      const dur = item.duration ? fmtTime(item.duration) : "—";
      row.innerHTML = `
        <div class="history-item-title">${esc(item.title || "Edit")}</div>
        <div class="history-item-meta">${esc(item.created_at || "")} · ${esc(dur)} · ${Number(item.size_mb || 0)} MB</div>
        <div class="history-actions">
          <button type="button" class="btn btn-sm btn-ghost" data-act="preview">▶ Preview</button>
          <a class="btn btn-sm btn-primary" href="${esc(item.download_url)}" download>⬇️ Download</a>
          ${item.has_project ? '<button type="button" class="btn btn-sm btn-ghost" data-act="reopen">✏️ Edit again</button>' : ""}
          <button type="button" class="btn btn-sm btn-ghost" data-act="reuse">➕ Timeline</button>
          <button type="button" class="btn btn-sm btn-ghost" data-act="remove" title="History se hatao">✕</button>
        </div>
        <div class="history-preview hidden"></div>
      `;
      row.querySelector('[data-act="preview"]').addEventListener("click", () => toggleHistoryPreview(row, item));
      const reopenBtn = row.querySelector('[data-act="reopen"]');
      if (reopenBtn) reopenBtn.addEventListener("click", () => reopenProject(item.job_id));
      row.querySelector('[data-act="reuse"]').addEventListener("click", () => reuseHistory(item.job_id));
      row.querySelector('[data-act="remove"]').addEventListener("click", () => removeHistory(item.job_id));
      historyList.appendChild(row);
    });
  }

  function toggleHistoryPreview(row, item) {
    const box = row.querySelector(".history-preview");
    if (!box) return;
    if (!box.classList.contains("hidden")) {
      const v = box.querySelector("video");
      if (v) v.pause();
      box.classList.add("hidden");
      return;
    }
    historyList.querySelectorAll(".history-preview").forEach((p) => {
      const v = p.querySelector("video");
      if (v) v.pause();
      p.classList.add("hidden");
    });
    if (!box.querySelector("video")) {
      const v = document.createElement("video");
      v.src = item.preview_url;
      v.controls = true;
      v.playsInline = true;
      v.preload = "metadata";
      box.appendChild(v);
    }
    box.classList.remove("hidden");
  }

  async function reopenProject(jobId) {
    try {
      const res = await fetch(`/editor/history/${encodeURIComponent(jobId)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Project load fail");
      if (!data.project) {
        toast("Is export ka project save nahi hai — sirf video available hai.");
        return;
      }
      loadProjectIntoState(data.project, data.assets || {});
      toast("Project editor me load ho gaya ✏️");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      toast(e.message || "Project load fail");
    }
  }

  async function reuseHistory(jobId) {
    try {
      const res = await fetch(`/editor/history/${encodeURIComponent(jobId)}/reuse`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Reuse fail");
      if (!state.assets.some((a) => a.asset === data.asset)) state.assets.push(data);
      renderAssetList();
      addClipFromAsset(data);
      toast("Export timeline me add ho gaya ✂️");
    } catch (e) {
      toast(e.message || "Reuse fail");
    }
  }

  async function removeHistory(jobId) {
    try {
      const res = await fetch(`/editor/history/${encodeURIComponent(jobId)}`, { method: "DELETE" });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || "Remove fail");
      }
      loadHistory();
      toast("History se hata diya");
    } catch (e) {
      toast(e.message || "Remove fail");
    }
  }

  async function loadHistory() {
    if (!historyList) return;
    try {
      const res = await fetch("/editor/history");
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "History load fail");
      historyItems = data.items || [];
      renderHistory();
    } catch (e) {
      historyList.innerHTML = '<div class="empty-note">History load nahi hui — Refresh dabao.</div>';
    }
  }

  // ---------- Event wiring ----------
  mediaInput.addEventListener("change", () => handleMediaUpload(mediaInput.files));

  musicInput.addEventListener("change", async () => {
    const file = musicInput.files && musicInput.files[0];
    if (!file) return;
    try {
      const asset = await uploadOne(file);
      if (asset.kind !== "audio") throw new Error("Ye audio file nahi hai.");
      state.assets.push(asset);
      renderAssetList();
      setMusic(asset);
      toast("Music upload ho gaya 🎵");
    } catch (e) {
      toast(e.message || "Music upload fail");
    }
    musicInput.value = "";
  });

  musicVolume.addEventListener("input", () => {
    const v = parseFloat(musicVolume.value) || 0;
    musicVolumeVal.textContent = `${Math.round(v * 100)}%`;
    if (state.music) {
      state.music.volume = v;
      previewMusic.volume = v;
    }
  });

  removeMusicBtn.addEventListener("click", () => {
    clearMusic();
    toast("Music hata diya");
  });

  muteOriginalToggle.addEventListener("change", () => {
    state.mute_original = muteOriginalToggle.checked;
    previewVideo.muted = !!(state.mute_original || state.original_volume <= 0.001);
    scheduleSaveDraft();
  });

  if (normalizeAudioToggle) {
    normalizeAudioToggle.addEventListener("change", () => {
      state.normalize_audio = normalizeAudioToggle.checked;
      scheduleSaveDraft();
    });
  }

  if (originalVolume) {
    originalVolume.addEventListener("input", () => {
      let v = parseFloat(originalVolume.value);
      if (!Number.isFinite(v)) v = 1;
      state.original_volume = clamp(v, 0, 2);
      originalVolumeVal.textContent = `${Math.round(state.original_volume * 100)}%`;
      previewVideo.volume = clamp(state.original_volume, 0, 1);
      previewVideo.muted = !!(state.mute_original || state.original_volume <= 0.001);
      scheduleSaveDraft();
    });
  }

  blurBgToggle.addEventListener("change", () => {
    state.blur_bg = blurBgToggle.checked;
    applyStageClasses();
  });

  aspectSelect.addEventListener("change", () => {
    state.aspect = aspectSelect.value;
    applyStageClasses();
    renderTextOverlay(state.playhead, true);
  });

  filterChips.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-filter]");
    if (!btn) return;
    state.filter = btn.dataset.filter;
    filterChips.querySelectorAll(".fx-chip").forEach((b) =>
      b.classList.toggle("active", b === btn)
    );
    applyStageClasses();
    scheduleSaveDraft();
  });

  transitionChips.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-transition]");
    if (!btn) return;
    state.transition = btn.dataset.transition;
    transitionChips.querySelectorAll(".fx-chip").forEach((b) =>
      b.classList.toggle("active", b === btn)
    );
    updatePlayheadUI();
    scheduleSaveDraft();
  });

  // Tabs
  document.querySelectorAll(".tool-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const name = tab.dataset.tab;
      document.querySelectorAll(".tool-tab").forEach((t) =>
        t.classList.toggle("active", t === tab)
      );
      document.querySelectorAll(".tool-panel").forEach((p) => {
        p.classList.toggle("active", p.id === `tab-${name}`);
      });
      if (name === "audio") loadTrendingOnce();
    });
  });

  // Auto captions
  if (makeCaptionsBtn) makeCaptionsBtn.addEventListener("click", makeAutoCaptions);

  // Music search
  if (musicSearchBtn) {
    musicSearchBtn.addEventListener("click", () => {
      const q = (musicSearchInput.value || "").trim() || "trending";
      musicQuickChips.querySelectorAll(".fx-chip").forEach((c) => c.classList.remove("active"));
      runMusicSearch(q);
    });
  }
  if (musicSearchInput) {
    musicSearchInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const q = (musicSearchInput.value || "").trim() || "trending";
        musicQuickChips.querySelectorAll(".fx-chip").forEach((c) => c.classList.remove("active"));
        runMusicSearch(q);
      }
    });
  }
  if (musicQuickChips) {
    musicQuickChips.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-q]");
      if (!btn) return;
      musicQuickChips.querySelectorAll(".fx-chip").forEach((c) =>
        c.classList.toggle("active", c === btn)
      );
      const q = btn.dataset.q || "trending";
      if (musicSearchInput) musicSearchInput.value = q === "trending" ? "" : q;
      runMusicSearch(q);
    });
  }

  playBtn.addEventListener("click", () => {
    if (state.playing) pause();
    else play();
  });

  seekBar.addEventListener("input", () => {
    if (state.playing) pause();
    seekTo(parseFloat(seekBar.value));
  });

  previewVideo.addEventListener("click", () => {
    if (state.playing) pause();
    else play();
  });

  stage.addEventListener("click", (e) => {
    if (e.target === stage || e.target === previewImage) {
      if (state.playing) pause();
      else play();
    }
  });

  addTextBtn.addEventListener("click", addTextLayer);
  exportBtn.addEventListener("click", startExport);
  if (autoEditBtn) autoEditBtn.addEventListener("click", runAutoEdit);
  if (refreshHistoryBtn) refreshHistoryBtn.addEventListener("click", loadHistory);
  if (newProjectBtn) {
    newProjectBtn.addEventListener("click", () => {
      if (!state.clips.length && !state.assets.length) {
        resetProject();
        return;
      }
      if (window.confirm("Naya project shuru karein? Current timeline hat jayega (History safe rahegi).")) {
        resetProject();
      }
    });
  }

  document.addEventListener("input", (e) => {
    if (e.target && e.target.closest && e.target.closest(".editor-shell")) scheduleSaveDraft();
  });
  document.addEventListener("change", (e) => {
    if (e.target && e.target.closest && e.target.closest(".editor-shell")) scheduleSaveDraft();
  });

  window.addEventListener("resize", () => renderTextOverlay(state.playhead, true));

  // ---------- Init ----------
  function init() {
    const restored = restoreDraft();
    syncUiFromState();
    renderAssetList();
    renderTimeline();
    renderTextList();
    updatePlayheadUI();
    state.lastOverlayKey = "";
    renderTextOverlay(0, true);
    if (restored) {
      syncPreviewMedia(0, { autoplay: false, forceSeek: true });
      toast("Draft restore ho gaya ✏️");
    }
    loadHistory();
  }

  init();
})();
