"use strict";

const get = id => document.getElementById(id);
const query = get("query");
const area = get("area");
const camera = get("camera");
const clip = get("clip");
const timeZone = get("search-time-zone");
const dialog = get("evidence-dialog");
const stage = dialog.querySelector(".video-stage");
const playerBox = stage.querySelector(".player-box");
const zoomCanvas = get("zoom-canvas");
const zoomContext = zoomCanvas.getContext("2d");
const statusLabels = {match: "Khớp", mismatch: "Không khớp", unknown: "Chưa xác minh"};
let clips = [];
let catalogItems = [];
let cameraSources = new Map();
let libraryFingerprint = null;
let libraryRequest = 0;
let libraryLoading = false;
let activeSearch = 0;
let pendingSearch = null;
let searchedFields = null;
let submittedSearch = null;
let evidence = null;
let sourceButton = null;
let video = null;
let track = [];
let trackGap = 500;
let activeFrame = null;
let playbackOffset = 0;
let liveSegmentStartMs = 0;
let frameRequest = null;
let liveSession = null;
let liveSearchState = null;
let liveStream = null;
let liveRecorder = null;
let liveStartedAt = 0;
let liveFrameOriginMs = 0;
let liveChunkSeq = 0;
let liveChunkQueue = [];
let liveQueuedBytes = 0;
let liveUploadWorker = null;
let liveFrameInFlight = false;
let liveFinalizePending = false;
let liveStopping = false;
let livePollTimer = null;
let liveFrameTimer = null;
let liveFrameCallback = null;
let sourceTypes = ["upload", "live"];
let libraryAvailability = {upload:{available:true},live:{available:false,configured:false}};
let timelineReturnFocus = null;
let timelineRequest = 0;
let timelineStatusBase = "";
const searchRegion = createSearchRegion(key => {
  const item = catalogItems.find(row => row.source_key === key);
  if (item) {
    selectLibrarySource(item, "upload");
  } else {
    area.value = camera.value = clip.value = "";
    fillFilters();
    markChanged();
  }
}, markChanged);

function resetSearchRegion() {
  searchRegion.clear();
  markChanged();
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function notice(id, text) {
  const node = get(id);
  node.textContent = text;
  node.hidden = !text;
}

function liveAvailabilityMessage() {
  const code = libraryAvailability.live?.error_code;
  if (code === "not_configured") return "Thu camera chưa được cấu hình trên máy này. Có thể tiếp tục nạp và tra video có sẵn.";
  if (code === "spool_unavailable" || code === "quota") return "Kho tạm camera chưa sẵn sàng hoặc gần đầy. Kiểm tra dung lượng ổ đĩa; video đã nạp vẫn dùng được.";
  return "Chưa kết nối được dịch vụ camera. Kiểm tra mạng và cấu hình local live proxy; video đã nạp vẫn dùng được.";
}

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail;
    const message = typeof detail === "string" ? detail : detail && typeof detail === "object"
      ? detail.message || detail.error || detail.reason || detail.code
      : null;
    const error = new Error(message || `Yêu cầu chưa hoàn tất (HTTP ${response.status}). Kiểm tra kết nối rồi thử lại.`);
    error.status = response.status;
    throw error;
  }
  return data;
}

function uploadClip(form) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const progress = get("upload-progress");
    request.open("POST", "/api/clips");
    request.responseType = "json";
    request.upload.addEventListener("progress", event => {
      if (event.lengthComputable && event.total > 0) {
        progress.value = Math.floor(100 * event.loaded / event.total);
        notice("upload-status", `Đang tải tệp lên · ${progress.value}%`);
      }
    });
    request.upload.addEventListener("load", () => {
      progress.value = 100;
      notice("upload-status", "Đã tải lên 100% · Đang lưu tệp…");
    });
    request.addEventListener("load", () => {
      if (request.status === 202) resolve();
      else reject(new Error(typeof request.response?.detail === "string"
        ? request.response.detail : "Không nạp được clip."));
    });
    request.addEventListener("error", () => reject(new Error("Mất kết nối khi nạp clip.")));
    request.send(new FormData(form));
  });
}

function thumbnail(url, fallbackText, className) {
  const frame = element("span", undefined, className);
  const fallback = element("span", fallbackText, "image-fallback");
  const image = element("img");
  image.alt = "";
  image.loading = "lazy";
  image.decoding = "async";
  image.addEventListener("load", () => { fallback.hidden = true; });
  image.addEventListener("error", () => image.remove());
  if (url) image.src = url;
  frame.append(fallback);
  if (url) frame.append(image);
  return frame;
}

function options(select, choices, first) {
  const prior = select.value;
  if (select.options.length === choices.length + 1 &&
      select.options[0].text === first &&
      choices.every(([value, label], i) => select.options[i + 1].value === value &&
        select.options[i + 1].text === label)) return;
  select.replaceChildren(new Option(first, ""), ...choices.map(([value, label]) => new Option(label, value)));
  if (choices.some(([value]) => value === prior)) select.value = prior;
}

function cameraLabel(item) {
  return item.camera + (item.camera_name ? " · " + item.camera_name : "");
}

function fillFilters() {
  const single = values => [...new Set(values)].map(value => [value, value]);
  const available = catalogItems.filter(item => sourceTypes.includes(item.source_type));
  options(area, single(available.map(item => item.area).filter(Boolean)), "Tất cả khu vực");
  const areaClips = available.filter(item => !area.value || item.area === area.value);
  const previousCamera = cameraSources.get(camera.value);
  const sources = new Map();
  const regionsByCamera = new Map();
  for (const item of areaClips) {
    const key = JSON.stringify([item.area, item.camera]);
    if (!sources.has(key) || item.camera_name) sources.set(key, item);
    if (!regionsByCamera.has(item.camera)) regionsByCamera.set(item.camera, new Set());
    regionsByCamera.get(item.camera).add(item.area);
  }
  cameraSources = new Map();
  const cameraChoices = [];
  for (const [key, item] of sources) {
    const ambiguous = regionsByCamera.get(item.camera).size > 1;
    const value = ambiguous ? key : item.camera;
    const label = item.camera_name ? cameraLabel(item) : item.camera + " · Chưa đặt tên";
    cameraSources.set(value, item);
    cameraChoices.push([value, ambiguous ? label + " (" + item.area + ")" : label]);
  }
  options(camera, cameraChoices, "Tất cả camera");
  if (previousCamera) {
    const replacement = [...cameraSources].find(([, item]) =>
      item.area === previousCamera.area && item.camera === previousCamera.camera);
    camera.value = replacement?.[0] || "";
  }
  const selectedCamera = cameraSources.get(camera.value);
  const cameraClips = areaClips.filter(item => !selectedCamera ||
    (selectedCamera.area === item.area && selectedCamera.camera === item.camera));
  options(clip, cameraClips.map(item => [item.source_key, item.area + " · " + cameraLabel(item) + " · " + item.label]), "Tất cả video và phiên");
}

function fillTimeZones() {
  const offsets = new Set(["+00:00"]);
  for (const item of catalogItems) {
    const offset = item.recorded_at?.match(/(?:[+-]\d{2}:\d{2}|Z)$/)?.[0];
    if (offset) offsets.add(offset === "Z" ? "+00:00" : offset);
  }
  const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone || "Giờ địa phương";
  options(timeZone, [...offsets].sort().map(offset => [offset, "UTC" + offset]), "Giờ thiết bị (" + localZone + ")");
}

function cameraNameHint() {
  const item = clips.find(row => row.area === get("upload-area").value.trim() &&
    row.camera === get("upload-camera").value.trim() && row.camera_name);
  get("upload-camera-name").placeholder = item?.camera_name || "Ví dụ: Sảnh tầng 1";
}

function fillSuggestions() {
  const suggestions = (id, items) => get(id).replaceChildren(...[...new Set(items)].map(value => new Option(value)));
  suggestions("areas", clips.map(item => item.area));
  const cameraOptions = new Map();
  for (const item of clips) {
    if (get("upload-area").value && item.area !== get("upload-area").value) continue;
    if (!cameraOptions.has(item.camera) || item.camera_name) cameraOptions.set(item.camera, item.camera_name);
  }
  get("cameras").replaceChildren(...[...cameraOptions].map(([code, label]) => new Option(label || code, code)));
  cameraNameHint();
}

const landingPage = get("landing-page");
let exampleRequested = false;

function openShirtExample() {
  exampleRequested = true;
  location.hash = "#tra-cuu";
}

async function prepareExample() {
  resetSearchRegion();
  query.value = "Người mặc áo trắng";
  for (const side of ["from", "to"]) {
    get("search-" + side + "-date").value = "";
    get("search-" + side + "-time").value = "";
    clearTimeError(side);
  }
  get("source-upload").checked = true;
  get("source-live").checked = false;
  area.value = camera.value = clip.value = "";
  updateSourceSelection();
  fillFilters();
  get("roi-panel").open = true;
  query.focus({preventScroll: true});
  const original = JSON.stringify(fields());
  await refreshLibrary();
  // A slow catalog must not undo edits the operator has already made.
  if (location.hash !== "#tra-cuu" || original !== JSON.stringify(fields())) return;
  const samples = catalogItems.filter(item => item.source_type === "upload" &&
    item.label === "MOT17-04.mp4" && item.camera === "M004" && item.published_run && item.has_tracking);
  if (samples.length === 1) selectLibrarySource(samples[0], "upload");
}

function showPage(event) {
  const fromHome = !landingPage.hidden;
  const home = (!location.hash || location.hash === "#gioi-thieu") && landingPage.hasChildNodes();
  const library = location.hash === "#kho-video";
  const search = !home && !library;
  const example = search && exampleRequested;
  exampleRequested = false;
  if (!search && dialog.open) dialog.close();
  if (!library && get("timeline-dialog").open) get("timeline-dialog").close();
  landingPage.hidden = !home;
  get("workspace").hidden = home;
  document.querySelector(".sidebar").hidden = home;
  document.querySelector(".skip-link").hidden = home;
  get("library-page").hidden = !library;
  get("search-page").hidden = !search;
  get("nav-library").removeAttribute("aria-current");
  get("nav-search").removeAttribute("aria-current");
  if (!home) get(library ? "nav-library" : "nav-search").setAttribute("aria-current", "page");
  document.title = home ? "Tra cứu video theo mô tả" : library ? "Kho video" : "Tra cứu video";
  if (event) {
    window.scrollTo(0, 0);
    (home ? landingPage : get("workspace")).focus({preventScroll: true});
  }
  if (home) return;
  updateSourceSelection();
  if (example) prepareExample();
  else if (library || libraryFingerprint === null || fromHome || liveRecorder?.state === "recording") refreshLibrary();
}

function setLibraryPanel(panel) {
  for (const [name, id] of [["upload", "upload-form"], ["live", "live-panel"]]) {
    get(id).hidden = panel !== name;
    get(`show-${name}`).setAttribute("aria-expanded", String(panel === name));
  }
}
get("show-live").addEventListener("click", () => {
  const opening = get("live-panel").hidden;
  setLibraryPanel(opening ? "live" : null);
  if (opening) get("live-area").focus();
});

function updateSourceSelection() {
  sourceTypes = [get("source-upload").checked ? "upload" : null, get("source-live").checked ? "live" : null].filter(Boolean);
  get("source-validation").hidden = sourceTypes.length > 0;
  query.placeholder = "Ví dụ: Tìm người áo đỏ ở camera G421 hôm qua, từ 9h đến 10h";
  get("search-filters").hidden = false;
  const sessionLocked = (!!liveRecorder && liveRecorder.state === "recording") || liveFinalizePending;
  get("live-session-select").disabled = sessionLocked;
  const recording = liveRecorder?.state === "recording";
  if (get("landing-recording")) get("landing-recording").hidden = !recording;
  renderSearchLivePreview();
  markChanged();
}

function renderSearchLivePreview() {
  const recording = liveRecorder?.state === "recording" &&
    liveStream?.getVideoTracks().some(track => track.readyState === "live");
  const show = recording && !get("search-page").hidden;
  get("search-live-preview").hidden = !show;
  // The recorder and frame sampler already reference this video. Move it so
  // frame callbacks can run on the visible preview and keep the same timebase.
  const video = get("camera-preview");
  const host = get(show ? "search-live-video" : "library-live-video");
  if (video.parentElement !== host) {
    host.append(video);
    if (recording && video.paused) void video.play().catch(() => {});
  }
  if (!show) return;
  const state = liveSearchState;
  const name = "Đang thu · " + (state?.camera || get("live-camera").value || "Camera");
  const status = state?.unavailable ? "Chưa cập nhật được trạng thái tra cứu."
    : state?.published > 0 ? "Có thể tra cứu đến " + offsetTime(state.published) + " trong phiên."
      : "Đang xử lý dữ liệu đầu tiên để tra cứu.";
  if (get("search-live-title").textContent !== name) get("search-live-title").textContent = name;
  if (get("search-live-status").textContent !== status) get("search-live-status").textContent = status;
}

get("search-live-select").addEventListener("click", async () => {
  const id = liveSession?.session_id;
  if (!id || liveRecorder?.state !== "recording") return;
  const key = "live:" + id;
  const find = () => catalogItems.find(item => item.source_key === key);
  if (!find()) await refreshLibrary();
  if (liveSession?.session_id !== id || liveRecorder?.state !== "recording" || get("search-page").hidden) return;
  const item = find();
  if (!item) {
    notice("result-notice", "Phiên đang thu chưa xuất hiện trong kho. Hãy thử chọn lại sau khi trạng thái camera cập nhật.");
    return;
  }
  resetSearchRegion();
  selectLibrarySource(item, "live");
  query.focus();
});

function setLiveStatus(text, coverage) {
  get("live-status").textContent = text;
  if (coverage) get("live-coverage").textContent = coverage;
}

function stopLocalStream() {
  if (liveStream) liveStream.getTracks().forEach(track => track.stop());
  liveStream = null;
  get("camera-preview").srcObject = null;
  get("camera-preview").hidden = true;
}

async function uploadLiveChunk(blob, seq) {
  const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  const hash = [...new Uint8Array(digest)].map(value => value.toString(16).padStart(2, "0")).join("");
  const template = liveSession.chunk_url || liveSession.upload_url || `/api/live/sessions/${encodeURIComponent(liveSession.session_id)}/chunks/{seq}`;
  const url = template.replace("{seq}", String(seq));
  const response = await fetch(url, {
    method: "PUT", headers: {"Content-Type": blob.type || "application/octet-stream", "X-Content-SHA256": hash}, body: blob,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "Không tải được đoạn video đã thu.");
    if (response.status === 507) error.stopCapture = true;
    throw error;
  }
  return data;
}

function queueLiveChunk(blob, seq) {
  const maxQueueBytes = Math.min(liveSession?.spool_limit_bytes || 32*1024*1024, 32*1024*1024);
  const overLimit = liveQueuedBytes + blob.size > maxQueueBytes;
  liveChunkQueue.push({blob,seq});
  liveQueuedBytes += blob.size;
  if (!liveUploadWorker) liveUploadWorker = drainLiveChunks().finally(() => { liveUploadWorker=null; });
  if (overLimit) {
    notice("live-error", "Đường truyền không theo kịp camera. Đang dừng thu để bảo toàn dữ liệu đã nhận.");
    stopLiveCapture();
  }
}

async function drainLiveChunks() {
  let quotaStopMessage = "";
  while (liveChunkQueue.length) {
    const item = liveChunkQueue[0];
    let sent = false;
    let stopCaptureMessage = "";
    for (let attempt=0; attempt<3 && !sent; attempt++) {
      try {
        const ack = await uploadLiveChunk(item.blob,item.seq);
        sent=true;
        if (ack.stop_capture) quotaStopMessage = ack.error || "Đã chạm giới hạn dung lượng. Thu camera đã dừng; dữ liệu đã nhận được giữ trên máy.";
      }
      catch (error) {
        if (error.stopCapture) {
          stopCaptureMessage = error.message || "Kho tạm đã hết dung lượng. Thu camera đã dừng.";
          break;
        }
        if (attempt===2) {
          notice("live-error", `${error.message} Đoạn video đang chờ; thử lại hoặc dừng thu.`);
          if (liveRecorder?.state === "recording") liveRecorder.stop();
          return;
        }
        await new Promise(resolve=>setTimeout(resolve,500*(attempt+1)));
      }
    }
    if (sent) { liveChunkQueue.shift(); liveQueuedBytes -= item.blob.size; }
    if (stopCaptureMessage && !sent) {
      quotaStopMessage = stopCaptureMessage;
      break;
    }
  }
  if (quotaStopMessage) {
    notice("live-error", quotaStopMessage);
    setTimeout(() => stopLiveCapture(), 0);
  }
}

async function refreshLiveStatus() {
  if (!liveSession) return;
  const id = liveSession.session_id;
  try {
    const state = await api(`/api/live/sessions/${encodeURIComponent(id)}`, {cache:"no-store"});
    if (liveSession?.session_id !== id) return;
    const recorded = state.capture?.recorded_until_ms ?? 0;
    const published = state.cloud?.published_through_ms ?? state.cloud?.published_until_ms ?? 0;
    const uploaded = state.cloud?.uploaded_until_ms ?? 0;
    liveSearchState = {camera: state.camera, published};
    renderSearchLivePreview();
    const running = ["recording", "running"].includes(state.status);
    const stats = state.stats;
    const captions = stats ? ` · Mô tả xong ${stats.completed ?? 0}, đang chờ ${stats.pending ?? 0}, đã bỏ qua ${stats.skipped ?? 0}` : "";
    setLiveStatus(`${running ? "Đang thu" : "Đã dừng thu"} · ${offsetTime(recorded)} đã ghi`,
      `Sẵn sàng đến ${offsetTime(published)} · Đã tải ${offsetTime(uploaded)}${captions}`);
    const cameraActive = liveRecorder?.state === "recording" &&
      liveStream?.getVideoTracks().some(track => track.readyState === "live");
    if (state.shutdown_requested === true && cameraActive && !liveStopping) {
      setLiveStatus("Đang dừng camera theo lệnh tắt demo…", "Đang hoàn tất");
      void stopLiveCapture();
    }
  } catch {
    if (liveSession?.session_id !== id) return;
    liveSearchState = {unavailable: true};
    renderSearchLivePreview();
    notice("live-error", "Không cập nhật được trạng thái phiên. Kiểm tra kết nối mạng/local live proxy; video đã nhận vẫn được giữ. Có thể tiếp tục tra các nguồn upload.");
  }
}

async function refreshLiveSessions() {
  try {
    const data = await api("/api/live/sessions", {cache:"no-store"});
    const rows = data.sessions || data;
    const select = get("live-session-select");
    const chosen = liveSession?.session_id || select.value;
    select.replaceChildren(new Option("Chọn phiên camera", ""), ...rows.map(item => new Option(
      `${item.camera || "Camera"} · ${item.recorded_at || item.status || item.session_id}`, item.session_id)));
    if (chosen && rows.some(item => item.session_id === chosen)) select.value = chosen;
    const sessionLocked = (!!liveRecorder && liveRecorder.state === "recording") || liveFinalizePending;
    select.disabled = sessionLocked;
  } catch {
    const select = get("live-session-select");
    if (!select.value) select.replaceChildren(new Option("Chưa tải được danh sách phiên", ""));
    if (!libraryAvailability.live.available) notice("live-error", liveAvailabilityMessage());
  }
}

async function startLiveCapture() {
  const start = get("camera-start");
  start.disabled = true;
  notice("live-error", "");
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Trình duyệt này không hỗ trợ camera. Hãy dùng Chrome trên localhost hoặc HTTPS.");
    if (!get("live-area").value.trim() || !get("live-camera").value.trim()) throw new Error("Nhập khu vực và mã camera trước khi kết nối.");
    setLiveStatus("Đang xin quyền camera…", "Đang kết nối");
    liveStream = await navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280},height:{ideal:720},frameRate:{ideal:15}}, audio:false});
    liveStream.getVideoTracks().forEach(track => track.addEventListener("ended", () => {
      if (liveRecorder?.state === "recording") {
        notice("live-error", "Camera đã ngắt hoặc quyền truy cập bị thu hồi. Đang hoàn tất phần video đã thu.");
        stopLiveCapture();
      }
    }, {once:true}));
    const preview = get("camera-preview");
    preview.srcObject = liveStream;
    preview.hidden = false;
    await preview.play();
    if (typeof MediaRecorder === "undefined") throw new Error("Trình duyệt này không hỗ trợ ghi camera.");
    const mime = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"]
      .find(type => MediaRecorder.isTypeSupported(type));
    if (!mime) throw new Error("Không tìm thấy định dạng ghi video được hỗ trợ.");
    const created = await api("/api/live/sessions", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({area:get("live-area").value.trim(),camera:get("live-camera").value.trim(),recorded_at:localTimestamp(),video_mime_type:mime,chunk_duration_ms:2000})});
    liveSession = created;
    liveSearchState = null;
    get("live-session-select").replaceChildren(new Option(`${get("live-camera").value.trim()} · phiên hiện tại`, created.session_id));
    get("live-session-select").disabled = false;
    liveStartedAt = performance.now();
    liveFrameOriginMs = preview.currentTime * 1000;
    liveChunkSeq = 0;
    liveChunkQueue = [];
    liveQueuedBytes = 0;
    liveRecorder = new MediaRecorder(liveStream, {mimeType:mime, videoBitsPerSecond:1_500_000});
    liveRecorder.addEventListener("dataavailable", event => {
      if (!event.data.size || !liveSession) return;
      const seq = liveChunkSeq++;
      queueLiveChunk(event.data, seq);
    });
    liveRecorder.start(2000);
    get("camera-stop").disabled = false;
    start.disabled = true;
    setLiveStatus("Đang thu camera · quyền có thể thu hồi bằng Dừng thu.", "Đang xử lý dữ liệu");
    livePollTimer = setInterval(refreshLiveStatus, 2500);
    let frameSeq = 0;
    const captureFrame = captureMs => {
      if (liveFrameInFlight || preview.readyState < 2 || !preview.videoWidth) return;
      liveFrameInFlight = true;
      const canvas = document.createElement("canvas");
      const scale = Math.min(1,1920/preview.videoWidth);
      canvas.width = Math.round(preview.videoWidth*scale); canvas.height = Math.round(preview.videoHeight*scale);
      canvas.getContext("2d").drawImage(preview, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(async blob => {
        if (!blob || !liveSession) { liveFrameInFlight=false; return; }
        const sequence = frameSeq++;
        try {
          const response = await fetch(liveSession.frame_url || `/api/live/sessions/${encodeURIComponent(liveSession.session_id)}/frames`, {method:"POST",
            headers:{"Content-Type":"image/jpeg","X-Sequence":String(sequence),"X-Timestamp-Ms":String(captureMs)},body:blob});
          if (!response.ok && response.status !== 429) throw new Error("Không gửi được ảnh mẫu tới bộ phân tích.");
        } catch (error) { notice("live-error", error.message); }
        finally { liveFrameInFlight=false; }
      }, "image/jpeg", .72);
    };
    liveFrameTimer = setInterval(() => {
      if (liveSession?.session_id !== created.session_id || liveFrameInFlight ||
          preview.readyState < 2 || !preview.videoWidth || liveFrameCallback !== null) return;
      if (preview.requestVideoFrameCallback) {
        liveFrameCallback = preview.requestVideoFrameCallback((_, metadata) => {
          liveFrameCallback = null;
          if (liveRecorder?.state === "recording" && liveSession?.session_id === created.session_id) {
            captureFrame(Math.max(0, Math.round(metadata.mediaTime * 1000 - liveFrameOriginMs)));
          }
        });
      } else captureFrame(Math.max(0,Math.round(performance.now()-liveStartedAt)));
    }, created.sample_interval_ms || 200);
    refreshLiveStatus();
    updateSourceSelection();
    refreshLiveSessions();
    void refreshLibrary();
  } catch (error) {
    stopLocalStream();
    setLiveStatus("Camera chưa được kết nối.", "Chưa có phiên");
    const copy = error.name === "NotAllowedError" ? "Bạn chưa cấp quyền camera. Cho phép camera trong Chrome rồi thử lại."
      : /không hỗ trợ camera|không hỗ trợ ghi camera|định dạng ghi video/i.test(error.message || "") ? error.message
      : `Không bắt đầu được phiên camera. Kiểm tra mạng và local live proxy, rồi thử lại. Chi tiết: ${error.message || "lỗi chưa xác định"}`;
    notice("live-error", copy);
  } finally { start.disabled = liveRecorder?.state === "recording"; }
}

async function stopLiveCapture() {
  if (liveStopping) return;
  liveStopping = true;
  get("camera-stop").disabled = true;
  if (livePollTimer) clearInterval(livePollTimer);
  if (liveFrameTimer) clearInterval(liveFrameTimer);
  if (liveFrameCallback !== null) get("camera-preview").cancelVideoFrameCallback?.(liveFrameCallback);
  liveFrameCallback = null;
  livePollTimer = null;
  liveFrameTimer = null;
  if (liveRecorder?.state === "recording") await new Promise(resolve => {
    liveRecorder.addEventListener("stop", resolve, {once:true}); liveRecorder.stop();
  });
  stopLocalStream();
  try {
    if (liveChunkQueue.length && !liveUploadWorker) {
      liveUploadWorker = drainLiveChunks().finally(() => { liveUploadWorker=null; });
    }
    if (liveUploadWorker) await liveUploadWorker;
    if (liveChunkQueue.length) {
      liveFinalizePending = true;
      get("retry-live-uploads").hidden = false;
      get("camera-start").disabled = true;
      updateSourceSelection();
      setLiveStatus("Camera đã dừng; video đang chờ tải lên. Hãy thử lại để hoàn tất phiên.", "Cần tải lên");
      liveStopping = false;
      return;
    }
    if (liveSession) await api(`/api/live/sessions/${encodeURIComponent(liveSession.session_id)}/stop`, {method:"POST"});
    setLiveStatus("Đã dừng thu. Đang hoàn tất dữ liệu đã nhận…", "Đang hoàn tất");
    await refreshLiveStatus();
  } catch (error) { notice("live-error", error.message || "Không thể hoàn tất phiên thu."); }
  liveRecorder = null;
  liveFinalizePending = false;
  get("retry-live-uploads").hidden = true;
  get("camera-start").disabled = false;
  updateSourceSelection();
  refreshLiveSessions();
  liveStopping = false;
}

get("retry-live-uploads").addEventListener("click", async event=>{
  const button=event.currentTarget; button.disabled=true;
  try {
    if(liveChunkQueue.length) await drainLiveChunks();
    if(liveChunkQueue.length) throw new Error("Còn video chưa tải được; dữ liệu đang được giữ trong trang này.");
    if(liveFinalizePending && liveSession) {
      await api(`/api/live/sessions/${encodeURIComponent(liveSession.session_id)}/stop`,{method:"POST"});
      liveFinalizePending=false; liveRecorder=null; get("retry-live-uploads").hidden=true;
      get("camera-start").disabled=false;
      setLiveStatus("Đã dừng thu và tải đủ các đoạn đang chờ.","Đang hoàn tất");
      updateSourceSelection(); await refreshLiveStatus(); refreshLiveSessions();
    }
  } catch(error) { notice("live-error",error.message||"Không thể tải lại video đang chờ."); }
  finally { button.disabled=false; }
});

document.querySelectorAll("#source-upload,#source-live").forEach(input => input.addEventListener("change", () => {
  ++activeSearch;
  if (pendingSearch) get("result-status").textContent = "Đã đổi nguồn video. Gửi lại yêu cầu để tìm trên nguồn mới.";
  pendingSearch = null;
  get("cards").removeAttribute("aria-busy");
  updateSourceSelection();
  get("search-progress").hidden = true;
  fillFilters();
  markChanged();
}));
get("camera-start").addEventListener("click", startLiveCapture);
get("camera-stop").addEventListener("click", stopLiveCapture);
get("live-session-select").addEventListener("change", event => {
  const id = event.currentTarget.value;
  liveSession = id ? {session_id:id} : null;
  if (liveSession) refreshLiveStatus();
  updateSourceSelection();
});
async function openLiveTimeline(id, title, returnFocus) {
  if (!id) return;
  const request = ++timelineRequest;
  timelineReturnFocus = returnFocus;
  timelineStatusBase = "";
  get("timeline-title").textContent = "Video · " + title;
  get("timeline-status").textContent = "Đang tạo video xem liên tục…";
  get("timeline-dialog").showModal();
  get("close-timeline").focus();
  try {
    const rows = await api(`/api/live/sessions/${encodeURIComponent(id)}/timeline`, {cache:"no-store"});
    if (!get("timeline-dialog").open || request !== timelineRequest) return;
    const ordered = [...rows].sort((a,b) => a.start_ms - b.start_ms || a.seq - b.seq);
    if (!ordered.length || ordered[0].start_ms > 1) {
      get("timeline-status").textContent = "Chưa có video liên tục từ đầu phiên. Mở lại sau khi có thêm đoạn đã lưu.";
      return;
    }
    let throughMs = ordered[0].end_ms;
    for (const row of ordered.slice(1)) {
      if (row.start_ms > throughMs + 1) break;
      throughMs = Math.max(throughMs, row.end_ms);
    }
    if (!(throughMs > 0)) {
      get("timeline-status").textContent = "Chưa có video sẵn sàng trong phiên này.";
      return;
    }
    const manifest = await api(`/api/live/sessions/${encodeURIComponent(id)}/video/manifest?through_ms=${throughMs}`, {cache:"no-store"});
    if (!get("timeline-dialog").open || request !== timelineRequest) return;
    if (!manifest.url || manifest.through_ms !== throughMs) throw new Error("Snapshot video không khớp mốc dữ liệu liên tục đã chọn.");
    const player = get("timeline-video");
    player.pause();
    player.src = manifest.url;
    player.load();
    timelineStatusBase = `Video liên tục đến ${offsetTime(manifest.through_ms)} · snapshot v${manifest.media_version ?? "?"}`;
    get("timeline-status").textContent = timelineStatusBase;
  } catch (error) {
    if (request === timelineRequest && get("timeline-dialog").open) get("timeline-status").textContent = error.message || "Không tải được video phiên.";
  }
}
function openClipVideo(item, returnFocus) {
  timelineReturnFocus = returnFocus;
  timelineStatusBase = `${item.area} · ${item.camera}`;
  get("timeline-title").textContent = "Video · " + item.label;
  get("timeline-status").textContent = `${item.area} · ${item.camera}`;
  const player = get("timeline-video");
  player.src = `/media/video/${encodeURIComponent(item.published_run)}`;
  player.load();
  get("timeline-dialog").showModal();
  get("close-timeline").focus();
}
get("close-timeline").addEventListener("click",()=>get("timeline-dialog").close());
get("timeline-dialog").addEventListener("close",()=>{
  timelineRequest++;
  const player=get("timeline-video"); player.pause(); player.removeAttribute("src"); player.load();
  if (timelineReturnFocus?.isConnected) timelineReturnFocus.focus();
});
get("timeline-video").addEventListener("error", () => {
  if (get("timeline-dialog").open) get("timeline-status").textContent = "Không phát được video. Kiểm tra kết nối hoặc tệp video.";
});
get("timeline-video").addEventListener("timeupdate",event=>{
  const player = event.currentTarget;
  if (Number.isFinite(player.currentTime)) {
    const offset = offsetTime(Math.round(player.currentTime * 1000));
    const origin = timelineStatusBase.startsWith("Video liên tục") ? "Mốc phiên" : "Mốc video";
    get("timeline-status").textContent = `${timelineStatusBase} · ${origin} ${offset}`;
  }
});
window.addEventListener("beforeunload",event=>{
  if (liveRecorder?.state === "recording" || liveChunkQueue.length || liveFinalizePending) {
    event.preventDefault();
    event.returnValue="";
  }
});
function showUpload() {
  fillSuggestions();
  setLibraryPanel("upload");
  get("upload-area").focus();
}

get("show-upload").addEventListener("click", () => {
  if (get("upload-form").hidden) showUpload();
  else setLibraryPanel(null);
});
document.querySelector(".skip-link").addEventListener("click", event => {
  event.preventDefault();
  get("workspace").focus();
  get("workspace").scrollIntoView();
});
get("cancel-upload").addEventListener("click", () => {
  setLibraryPanel(null);
  get("show-upload").focus();
});
get("upload-area").addEventListener("input", fillSuggestions);
get("upload-camera").addEventListener("input", cameraNameHint);
window.addEventListener("hashchange", showPage);

get("upload-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("[type=submit]");
  const cancel = get("cancel-upload");
  const progress = get("upload-progress");
  submit.disabled = cancel.disabled = true;
  progress.value = 0;
  progress.hidden = false;
  notice("upload-status", "Đang tải tệp lên · 0%");
  try {
    await uploadClip(form);
    form.reset();
    if (!form.hidden) setLibraryPanel(null);
    get("show-upload").focus();
    notice("upload-status", "");
    await refreshLibrary();
  } catch (error) {
    notice("upload-status", error.message || "Không nạp được clip.");
  } finally {
    progress.hidden = true;
    submit.disabled = cancel.disabled = false;
  }
});

function makeLibraryCardPlayable(row, label, open) {
  row.classList.add("library-row-playable");
  row.tabIndex = 0;
  row.setAttribute("aria-label", `Xem video ${label}. Nhấn Enter hoặc phím cách để mở.`);
  row.addEventListener("click", event => {
    if (event.target.closest("button, a, input, select, textarea")) return;
    open(row);
  });
  row.addEventListener("keydown", event => {
    if (event.target !== row || !["Enter", " "].includes(event.key)) return;
    event.preventDefault();
    open(row);
  });
}

function deleteLibraryButton(item, type, disabled) {
  const button = element("button", "Xóa", "secondary delete-video");
  button.type = "button";
  button.disabled = disabled;
  button.setAttribute("aria-label", `Xóa video ${item.label || item.camera || "camera"}`);
  if (disabled) button.title = type === "live" ? "Dừng thu và đợi hoàn tất trước khi xóa." : "Đợi video xử lý xong trước khi xóa.";
  button.addEventListener("click", async () => {
    if (!confirm(`Xóa ${item.label || "video này"} cùng dữ liệu tra cứu? Thao tác không thể hoàn tác.`)) return;
    button.disabled = true;
    try {
      const path = type === "live" ? `/api/live/sessions/${encodeURIComponent(item.session_id)}` : `/api/clips/${encodeURIComponent(item.clip_id)}`;
      await api(path, {method: "DELETE"});
      if (type === "live" && liveSession?.session_id === item.session_id) liveSession = null;
      notice("library-status", "");
      await refreshLibrary();
      if (type === "live") await refreshLiveSessions();
    } catch (error) {
      notice("library-status", error.message || "Không xóa được video.");
      button.disabled = false;
    }
  });
  return button;
}

function libraryRow(item) {
  const row = element("article", undefined, "library-row");
  const name = element("strong", item.label, "library-name");
  if (item.published_run) name.textContent = item.label;
  const state = element("div", undefined, "library-state");
  const taskActive = item.status === "queued" || item.status === "running";
  const label = item.published_run ? (taskActive ? "Sẵn sàng · Đang xử lý lại" : "Sẵn sàng")
    : taskActive ? "Đang xử lý" : "Lỗi";
  const status = element("strong", label, "clip-status");
  status.dataset.state = item.published_run ? "ready" : taskActive ? "working" : "error";

  if (taskActive) {
    const percent = ({normalize: 5, analyze: 10 + Math.floor(84 * (item.analysis_percent ?? 0) / 100),
      index: 95})[item.stage] ?? 0;
    const step = item.status === "queued" ? "Đang chờ tới lượt" : ({
      normalize: "Đang chuẩn hóa video",
      analyze: "Đang phân tích khung hình",
      index: "Đang lập chỉ mục",
    })[item.stage] || "Đang khởi động xử lý";
    state.append(element("p", `${step} · ${percent}%`, "clip-step"));
    const progress = element("progress", undefined, "clip-progress");
    progress.max = 100;
    progress.value = percent;
    progress.setAttribute("aria-label", "Tiến độ xử lý " + item.label);
    state.append(progress);
  } else if (item.status === "ready") {
    state.append(element("p", "Đã xử lý 100%", "clip-step"));
  }
  if (item.status === "error") {
    state.append(element("p", item.error || "Không xử lý được clip."));
  }
  if (item.status === "error" || (item.published_run && !item.has_tracking && !taskActive)) {
    const retry = element("button", item.status === "error" ? "Thử lại" : "Tạo khung theo dõi", "secondary");
    retry.type = "button";
    retry.addEventListener("click", async () => {
      retry.disabled = true;
      try {
        await api("/api/clips/" + item.clip_id + "/retry", {method: "POST"});
        await refreshLibrary();
      } catch (error) {
        notice("library-status", error.message);
        retry.disabled = false;
      }
    });
    state.append(retry);
  }
  const info = element("div", undefined, "library-info");
  const source = element("p", item.area + " · " + item.camera, "library-source");
  const badges = element("div", undefined, "library-badges");
  badges.append(element("span", "Video đã nạp", "source-badge"), status);
  info.append(name, source, badges);
  if (item.recorded_at) info.append(element("span", item.recorded_at, "library-time"));
  {
    const actions = element("div", undefined, "library-actions");
    if (item.published_run) {
    const search = element("button", "Tra cứu", "secondary");
    search.type = "button";
    search.addEventListener("click", () => selectLibrarySource(item, "upload"));
    const watch = element("button", "Xem video", "secondary");
    watch.type = "button";
    watch.addEventListener("click", () => openClipVideo(item, watch));
    actions.append(watch, search);
    }
    actions.append(deleteLibraryButton(item, "upload", taskActive && item.status === "running"));
    state.append(actions);
  }
  row.append(thumbnail(item.preview_url, "Chưa có ảnh xem trước", "library-thumb"), info, state);
  if (item.published_run) makeLibraryCardPlayable(row, item.label, focus => openClipVideo(item, focus));
  return row;
}

function selectLibrarySource(item, type) {
  get("source-upload").checked = type === "upload";
  get("source-live").checked = type === "live";
  if (!get("source-upload").checked && !get("source-live").checked) get("source-upload").checked = true;
  updateSourceSelection();
  fillFilters();
  area.value = item.area || "";
  fillFilters();
  const cameraOption = [...camera.options].find(option => {
    const source = cameraSources.get(option.value);
    return source?.area === item.area && source?.camera === item.camera;
  });
  camera.value = cameraOption?.value || "";
  fillFilters();
  clip.value = item.source_key;
  location.hash = "#tra-cuu";
  markChanged();
}

function liveLibraryRow(item) {
  const row = element("article", undefined, "library-row");
  const state = element("div", undefined, "library-state");
  const currentSession = liveSession?.session_id === item.session_id && liveRecorder?.state === "recording";
  const offlineStale = !libraryAvailability.live.available && ["recording", "finalizing"].includes(item.status) && !currentSession;
  const ongoing = currentSession || (item.status === "finalizing" && libraryAvailability.live.available);
  const label = offlineStale ? "Chưa kết nối · phiên có thể đã gián đoạn"
    : ongoing ? (currentSession ? "Đang thu" : "Đang hoàn tất")
    : item.status === "stopped_partial" ? "Đã dừng · cần kiểm tra" : item.status === "stopped" ? "Đã lưu" : item.status || "Chưa rõ trạng thái";
  const status = element("strong", label, "clip-status");
  status.dataset.state = ongoing ? "working" : item.status === "stopped" ? "ready" : "error";

  const duration = item.available_until_ms ?? item.published_through_ms;
  if (Number.isFinite(duration)) state.append(element("p", `Video đã lưu đến ${offsetTime(duration)} · Có thể tra cứu đến ${offsetTime(item.published_through_ms || 0)}`, "clip-step"));
  const info = element("div", undefined, "library-info");
  info.append(element("strong", item.label || item.camera_name || `Phiên ${item.session_id || "camera"}`, "library-name"),
    element("p", `${item.area || "Khu vực chưa đặt tên"} · ${item.camera_name || item.camera || "Camera"}`, "library-source"));
  const badges = element("div", undefined, "library-badges");
  badges.append(element("span", "Video thu trực tiếp", "source-badge"), status);
  info.append(badges);
  if (item.recorded_at) info.append(element("span", displayRecordingTime(item.recorded_at), "library-time"));
  const actions = element("div", undefined, "library-actions");
  const search = element("button", "Tra cứu", "secondary");
  search.type = "button";
  search.addEventListener("click", () => selectLibrarySource(item, "live"));
  const watch = element("button", "Xem video", "secondary");
  watch.type = "button";
  watch.addEventListener("click", () => openLiveTimeline(item.session_id, item.label || item.camera || "phiên camera", watch));
  actions.append(watch, search, deleteLibraryButton(item, "live", ["recording", "finalizing"].includes(item.status) || currentSession || (liveFinalizePending && liveSession?.session_id === item.session_id)));
  state.append(actions);
  const preview = thumbnail(item.preview_url, "Chưa có ảnh xem trước", "library-thumb");
  if (!item.preview_url && libraryAvailability.live.available) window.liveThumbnails?.attach(item, preview);
  row.append(preview, info, state);
  makeLibraryCardPlayable(row, item.label || item.camera || "phiên camera", focus => openLiveTimeline(item.session_id, item.label || item.camera || "phiên camera", focus));
  return row;
}

function renderLibrary() {
  window.liveThumbnails?.sync(catalogItems, libraryAvailability.live.available);
  const filter = get("library-source-filter").value;
  const visible = catalogItems.filter(item => filter === "all" || item.source_type === filter);
  if (!visible.length) {
    const message = catalogItems.length ? "Không có video thuộc nguồn đã chọn." : "Chưa có video hoặc phiên camera. Chọn một trong hai thao tác phía trên để bắt đầu.";
    get("library-list").replaceChildren(element("p", message, "empty"));
    return;
  }
  get("library-list").replaceChildren(...visible.map(item => item.source_type === "live" ? liveLibraryRow(item) : libraryRow(item)));
}
get("library-source-filter").addEventListener("change", renderLibrary);

async function refreshLibrary() {
  const request = ++libraryRequest;
  libraryLoading = true;
  try {
    const [catalogResult, clipsResult] = await Promise.allSettled([
      api("/api/library", {cache:"no-store"}), api("/api/clips", {cache:"no-store"}),
    ]);
    const catalog = catalogResult.status === "fulfilled" ? catalogResult.value : null;
    const libraryUploads = catalog?.items?.filter(item => item.source_type === "upload") || [];
    const current = clipsResult.status === "fulfilled" ? clipsResult.value : libraryUploads;
    if (request !== libraryRequest) return;
    clips = current.filter(item => item.clip_id);
    const uploadById = new Map(libraryUploads.map(item => [item.clip_id,item]));
    catalogItems = [...current.map(item => ({...uploadById.get(item.clip_id),...item,source_type:"upload",source_key:item.source_key || `upload:${item.clip_id}`})),
      ...(catalog?.items?.filter(item => item.source_type === "live") || [])];
    libraryAvailability = catalog?.availability || libraryAvailability;
    const fingerprint = JSON.stringify([current,catalogItems,libraryAvailability]);
    if (libraryFingerprint === fingerprint) return;
    libraryFingerprint = fingerprint;
    fillFilters();
    fillTimeZones();
    fillSuggestions();
    notice("library-status", clipsResult.status === "rejected" ? "Không tải được danh sách video đã nạp. Kiểm tra ứng dụng rồi thử lại."
      : catalog?.warnings?.length && !libraryAvailability.live.available ? liveAvailabilityMessage() : "");
    if (!libraryAvailability.live.available && liveRecorder?.state !== "recording") {
      notice("live-error", liveAvailabilityMessage());
    }
    if (!catalogItems.length) {
      renderLibrary();
      if (!submittedSearch) {
        const link = element("a", "Mở Kho video");
        link.href = "#kho-video";
        link.addEventListener("click", () => setTimeout(showUpload, 0));
        get("empty-results").replaceChildren("Chưa có clip để tra cứu. ", link);
        get("empty-results").hidden = false;
      }
      markChanged();
      return;
    }
    if (!submittedSearch) get("empty-results").hidden = true;
    renderLibrary();
    refreshLiveSessions();
    markChanged();
  } catch {
    if (request === libraryRequest) notice("library-status", "Không tải được kho video.");
  } finally {
    if (request === libraryRequest) libraryLoading = false;
  }
}

function fields() {
  const selectedCamera = cameraSources.get(camera.value);
  return {
    query: query.value.trim(), area: area.value || selectedCamera?.area || null, camera: selectedCamera?.camera || null,
    clip_id: null, source_types: sourceTypes.slice(), source_keys: clip.value ? [clip.value] : null,
    interpret: true, roi: searchRegion.value(),
    fromDate: get("search-from-date").value, fromTime: get("search-from-time").value,
    toDate: get("search-to-date").value, toTime: get("search-to-time").value,
    zone: timeZone.value,
  };
}

function markChanged() {
  searchRegion.sync(catalogItems, clip.value, sourceTypes);
  const current = JSON.stringify(fields());
  const changed = searchedFields !== null && current !== searchedFields;
  get("pending-filters").hidden = !changed && !(pendingSearch && searchedFields);
  if (get("relax-region")) get("relax-region").disabled = changed || !!pendingSearch;
  const pending = current === pendingSearch;
  const button = get("search-button");
  button.disabled = !sourceTypes.length || !catalogItems.some(item => sourceTypes.includes(item.source_type)) || !query.value.trim() || !!pending;
  button.querySelector(".search-spinner").hidden = !pending;
  get("search-button-label").textContent = pending ? "Đang tìm…" : "Gửi yêu cầu";
}

function clearTimeError(side) {
  get("search-" + side + "-date").removeAttribute("aria-invalid");
  get("search-" + side + "-time").removeAttribute("aria-invalid");
  notice("search-" + side + "-error", "");
}

function timeError(side, control, message) {
  const input = get("search-" + side + "-" + control);
  notice("search-" + side + "-error", message);
  input.setAttribute("aria-invalid", "true");
  get("search-form").querySelector(".search-filters").open = true;
  input.focus();
}

function recordingBound(day, clock, zone, side) {
  const dateInput = get("search-" + side + "-date");
  const timeInput = get("search-" + side + "-time");
  if (!dateInput.validity.valid || (clock && !day)) {
    timeError(side, "date", "Chọn ngày hợp lệ cho mốc này.");
    return undefined;
  }
  if (!timeInput.validity.valid) {
    timeError(side, "time", "Chọn giờ và phút hợp lệ.");
    return undefined;
  }
  if (!day) return null;
  const ending = side === "to";
  const time = clock ? clock.slice(0, 5) : ending ? "23:59" : "00:00";
  const suffix = ending ? ":59.999" : ":00.000";
  if (zone) return day + "T" + time + suffix + zone;

  const [year, month, date] = day.split("-").map(Number);
  const [hours, minutes] = time.split(":").map(Number);
  const local = new Date(0);
  local.setFullYear(year, month - 1, date);
  local.setHours(hours, minutes, ending ? 59 : 0, ending ? 999 : 0);
  if (local.getFullYear() !== year || local.getMonth() !== month - 1 || local.getDate() !== date ||
      local.getHours() !== hours || local.getMinutes() !== minutes) {
    timeError(side, "time", "Giờ này không tồn tại trong múi giờ thiết bị vào ngày đã chọn.");
    return undefined;
  }
  return localTimestamp(local);
}

function searchFormChanged(event) {
  if (event.target === area || event.target === camera) fillFilters();
  if (event.target.id.startsWith("search-from-") || event.target === timeZone) clearTimeError("from");
  if (event.target.id.startsWith("search-to-") || event.target === timeZone) clearTimeError("to");
  markChanged();
}

get("search-form").addEventListener("input", searchFormChanged);
get("search-form").addEventListener("change", searchFormChanged);
get("search-form").addEventListener("submit", event => {
  event.preventDefault();
  if (!get("source-upload").checked && !get("source-live").checked) {
    notice("result-notice", "Chọn ít nhất một nguồn video để tra cứu.");
    get("source-upload").focus();
    return;
  }
  if (!query.value.trim()) {
    notice("result-notice", "Hãy nhập yêu cầu tra cứu.");
    query.focus();
    return;
  }
  clearTimeError("from");
  clearTimeError("to");
  const filters = fields();
  const start = recordingBound(filters.fromDate, filters.fromTime, filters.zone, "from");
  if (start === undefined) return;
  const end = recordingBound(filters.toDate, filters.toTime, filters.zone, "to");
  if (end === undefined) return;
  if (start && end && Date.parse(start) > Date.parse(end)) {
    timeError("to", "date", "Mốc đến phải bằng hoặc sau mốc từ.");
    return;
  }
  runSearch(filters, {start, end});
});

function localTimestamp(now = new Date()) {
  const minutes = -now.getTimezoneOffset();
  const local = new Date(now.getTime() + minutes * 60000).toISOString().slice(0, -1);
  const offset = [Math.floor(Math.abs(minutes) / 60), Math.abs(minutes) % 60]
    .map(value => String(value).padStart(2, "0")).join(":");
  return local + (minutes < 0 ? "-" : "+") + offset;
}

const searchStages = {
  scope: "Đang xác định phạm vi",
  parse: "Đang đọc yêu cầu",
  live: "Đang đối chiếu bằng chứng camera",
  retrieve: "Đang tìm mốc ứng viên",
  verify: "Đang xác minh bằng chứng",
  rank: "Đang xếp kết quả",
};

async function pollSearchProgress(id, request) {
  try {
    const state = await api("/api/search/progress/" + id, {cache: "no-store"});
    if (request !== activeSearch || !pendingSearch) return;
    if (state) {
      get("search-progress").value = state.percent;
      get("result-status").textContent = `${searchStages[state.stage] || "Đang tìm"}${state.camera ? " " + state.camera : ""} · ${state.percent}%`;
    }
  } catch {
    // The search request still returns the result or reports its own error.
  }
  if (request === activeSearch && pendingSearch) {
    setTimeout(() => {
      if (request === activeSearch && pendingSearch) pollSearchProgress(id, request);
    }, 400);
  }
}

async function runSearch(filters, bounds) {
  const requestedFields = JSON.stringify(filters);
  if (requestedFields === pendingSearch) return;
  const request = ++activeSearch;
  pendingSearch = requestedFields;
  submittedSearch = filters;
  notice("result-notice", "");
  dismissEvidence();
  const progressId = crypto.randomUUID();
  const progress = get("search-progress");
  get("result-status").textContent = "Đang xác định phạm vi · 0%";
  progress.value = 0;
  progress.hidden = false;
  get("cards").setAttribute("aria-busy", "true");
  markChanged();
  try {
    const {query, area, camera, clip_id, source_types, source_keys, interpret, roi} = filters;
    const response = api("/api/search", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({query, area, camera, clip_id, source_types, ...(source_keys ? {source_keys} : {}),
        ...(roi ? {roi} : {}), interpret, ...bounds, local_time: localTimestamp(), progress_id: progressId}),
    });
    pollSearchProgress(progressId, request);
    const data = await response;
    if (request !== activeSearch) return;
    if (roi && (!data.scope?.roi || !data.coverage?.roi)) {
      throw new Error("Máy chủ chưa hỗ trợ khoanh vùng. Hãy cập nhật máy chủ rồi thử lại.");
    }
    if (data.results) data.results = data.results.map(row => {
      const source = catalogItems.find(item => item.source_key === row.source_key) || {};
      const live = row.source_type === "live" || String(row.source_key || "").startsWith("live:");
      const conditions = (row.conditions || []).map((item,index)=>({...item,
        label:item.label || item.criterion || `Đặc điểm ${index+1}`, reason:item.reason || item.evidence}));
      return {...row, conditions, live, roi: data.scope?.roi,
        duration_ms: !live && source.published_run === row.run_id ? source.duration_ms : null,
        session_id:row.session_id || (live ? row.source_key?.slice(5) : null),
        area:row.area || source.area || "", camera:row.camera || source.camera || "",
        clip_label:row.clip_label || row.label || source.label || (live ? "Phiên trực tiếp" : "Clip video"),
        clip_id:row.clip_id || source.clip_id || null,
        matched_count:row.matched_count ?? row.conditions?.filter(c=>["match","true"].includes(c.status)).length ?? 0,
        condition_count:row.condition_count ?? row.conditions?.length ?? 0,
        thumbnail_url:row.preview_url || row.thumbnail_url, media_url:row.segment?.url || row.media_url};
    });
    progress.value = 100;
    searchedFields = requestedFields;
    renderResults(data);
    if (requestedFields === JSON.stringify(fields()) && !get("search-page").hidden) {
      get("results").scrollIntoView({block: "start"});
    }
    progress.hidden = true;
  } catch (error) {
    if (request !== activeSearch) return;
    progress.hidden = true;
    get("result-status").textContent = "Tra cứu chưa hoàn tất";
    if (roi && error.status === 409) {
      notice("result-notice", error.message);
      await refreshLibrary();
      if (request === activeSearch && !get("search-page").hidden) get("roi-panel").open = true;
      return;
    }
    const retry = element("button", "Thử tìm lại", "secondary");
    retry.type = "button";
    retry.addEventListener("click", () => get("search-form").requestSubmit());
    get("result-notice").replaceChildren(error.message + " ", retry);
    get("result-notice").hidden = false;
  } finally {
    if (request === activeSearch) {
      pendingSearch = null;
      get("cards").removeAttribute("aria-busy");
      markChanged();
    }
  }
}

function clockTime(milliseconds) {
  const seconds = Math.floor(milliseconds / 1000);
  return String(Math.floor(seconds / 60)).padStart(2, "0") + ":" + String(seconds % 60).padStart(2, "0");
}

function offsetTime(milliseconds) {
  const fraction = milliseconds % 1000;
  return clockTime(milliseconds) + (fraction ? "." + String(fraction).padStart(3, "0") : "");
}

function card(result) {
  const button = element("button", undefined, "card");
  button.type = "button";
  button.setAttribute("aria-label", "Mở đoạn camera " + result.camera + " tại " + offsetTime(result.offset_ms) +
    " · " + result.matched_count + "/" + result.condition_count + " đặc điểm khớp");
  const thumb = thumbnail(result.thumbnail_url, "Chưa có ảnh bằng chứng", "thumb");
  thumb.append(element("span", offsetTime(result.offset_ms), "frame-time"));
  const body = element("span", undefined, "card-body");
  const needsReview = !result.matched_count && result.conditions.some(condition => condition.possible);
  const score = element("span", needsReview ? "Cần kiểm tra ảnh" :
    Math.round(result.matched_count / result.condition_count * 100) + "% ", "score");
  if (!needsReview) score.append(element("small", "· " + result.matched_count + "/" + result.condition_count + " khớp"));
  const meta = element("span", undefined, "card-meta");
  meta.append(element("span", result.area + " · " + result.camera, "source"),
    element("span", result.live ? "Video thu trực tiếp" : "Video đã nạp", "source-badge"), score);
  body.append(meta);
  for (const [status, label] of Object.entries(statusLabels)) {
    const relevant = result.conditions.filter(condition => condition.status === status);
    if (!relevant.length) continue;
    const line = element("span", undefined, "reason-group");
    line.dataset.status = status;
    line.append(element("strong", label + " · "),
      relevant.slice(0, 3).map(condition => condition.possible ?
        condition.label + " (áo nhìn gần đen)" : condition.label).join(", "),
      relevant.length > 3 ? " +" + (relevant.length - 3) : "");
    body.append(line);
  }
  button.append(thumb, body);
  button.addEventListener("click", () => openEvidence(result, button));
  return button;
}

function displayRecordingTime(value) {
  const match = value.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/);
  if (!match) return value;
  const [, year, month, day, clock, offset] = match;
  return day + "/" + month + "/" + year + " " + clock + " (UTC" + (offset === "Z" ? "+00:00" : offset) + ")";
}

function durationLabel(value) {
  return value >= 1000 ? (value / 1000).toLocaleString("vi-VN", {maximumFractionDigits: 2}) + " giây"
    : value.toLocaleString("vi-VN") + " ms";
}

function renderMethod(data, sources, versions) {
  const coverage = data.coverage || {};
  const searched = coverage.searched ?? coverage.available;
  const selected = coverage.selected ?? coverage.total;
  get("method-coverage").textContent = Number.isFinite(searched) && Number.isFinite(selected)
    ? searched + "/" + selected + " nguồn" : "";
  get("method-process").open = false;
  const details = get("method-details");
  details.replaceChildren();

  function branch(label, source, metrics, extra) {
    const section = element("section", undefined, "method-branch");
    const heading = element("h3", label);
    if (source?.selected) heading.append(element("span", source.searched + "/" + source.selected + " đã tra"));
    section.append(heading);
    const flow = element("ol", undefined, "method-flow");
    for (const [value, name] of metrics) {
      if (!Number.isFinite(value)) continue;
      const step = element("li");
      step.append(element("strong", value.toLocaleString("vi-VN")), element("span", name));
      flow.append(step);
    }
    if (flow.childElementCount) section.append(flow);
    if (extra.length) section.append(element("p", extra.join(" · ")));
    details.append(section);
  }

  // The trace belongs only to the archive. Live counts are per searched session.
  const counts = data.trace?.counts || {};
  const roi = coverage.roi;
  const archive = data.source_coverage?.upload;
  if (data.trace || archive?.selected) {
    const methods = {bm25: "BM25", dense: "Ngữ nghĩa", hybrid: "BM25 và ngữ nghĩa", exhaustive: "Duyệt toàn bộ"};
    const extra = [];
    if (roi) extra.push(roi.outside + " ngoài vùng", roi.unknown + " thiếu tọa độ");
    const method = methods[data.trace?.settings?.method];
    if (method) extra.push("Cách tìm · " + method);
    branch("Video đã nạp", archive, [
      [roi?.total ?? counts.observations_scoped, "Mốc có mô tả"], [roi?.inside, "Trong vùng"],
      [counts.shortlist, "Mốc để đối chiếu"], [counts.result_tracks, "Thẻ kết quả"],
    ], extra);
  }
  const live = data.source_coverage?.live;
  if (live && (live.selected || live.available === false || !archive?.selected)) {
    const summaries = Object.entries(data.source_coverage).filter(([key, item]) =>
      key.startsWith("live:") && item.searched).map(([, item]) => item.counts);
    const sum = key => summaries.length && summaries.every(row => Number.isFinite(row?.[key]))
      ? summaries.reduce((total, row) => total + row[key], 0) : undefined;
    const extra = [];
    if (live.available === false) extra.push(live.selected ? "Chưa đủ dữ liệu" : "Chưa kết nối được nguồn");
    else if (!live.selected) extra.push("Không có phiên phù hợp");
    const calls = sum("garment_image_calls");
    if (Number.isFinite(calls)) extra.push(calls + " lượt AI kiểm tra lại trang phục trên ảnh");
    branch("Video thu từ camera", live, [
      [sum("observations_scoped"), "Mốc có mô tả"], [sum("shortlist"), "Mốc để đối chiếu"],
      [live.searched ? (data.results || []).filter(row => row.live).length : undefined, "Thẻ kết quả"],
    ], extra);
  }
  if (roi && !roi.inside) {
    details.append(element("p", "Không có mốc xác định được vị trí trong vùng."));
  } else if (coverage.searched) {
    details.append(element("p", "Một người có thể có mô tả ở nhiều mốc. Hệ thống chọn các mốc để đối chiếu với yêu cầu, rồi giữ mốc phù hợp nhất cho mỗi lượt theo dõi."));
  } else if (!data.criteria?.length) {
    details.append(element("p", "Chưa có nguồn phù hợp để tách và kiểm tra đặc điểm."));
  }

  function timings(title, values, labels, note) {
    const rows = Object.entries(labels).filter(([key]) => Number.isFinite(values[key]));
    if (!rows.length) return;
    const total = rows.reduce((sum, [key]) => sum + values[key], 0);
    const section = element("section", undefined, "method-times");
    section.append(element("h3", title));
    for (const [key, label] of rows) {
      const row = element("div", undefined, "timing-row");
      const bar = element("span", undefined, "timing-bar");
      bar.setAttribute("aria-hidden", "true");
      bar.style.setProperty("--share", (total ? 100 * values[key] / total : 0) + "%");
      row.append(element("span", label), bar, element("strong", durationLabel(values[key])));
      section.append(row);
    }
    if (note) section.append(element("p", note));
    details.append(section);
  }
  const totals = data.timings_ms || {};
  timings("Thời gian tra cứu", totals, {scope: "Chọn nguồn", parse: "Đọc yêu cầu",
    upload: "Tìm trong video đã nạp", live: "Tìm trong video thu từ camera"},
    Number.isFinite(totals.live) ? "Thời gian tìm trong video thu từ camera gồm cả thời gian chờ máy chủ camera trả kết quả cho truy vấn này." : "");
  if (!Number.isFinite(totals.upload)) {
    timings("Thời gian trên video đã nạp", data.trace?.stages_ms || {},
      {scope: "Lọc", bm25: "BM25", dense: "Vector", fusion: "Kết hợp", verify: "Xác minh", rank_results: "Xếp hạng"});
  }
  if (sources.length > 1 || versions.length) {
    const list = element("section", undefined, "method-sources");
    list.append(element("h3", "Nguồn đã chọn"));
    // Keep the cutoff with its own session, even when several share a camera.
    const byKey = new Map(sources.map(source => [source.source_key || source.clip_id, source]));
    for (const [key] of versions) if (!byKey.has(key)) byKey.set(key, {});
    for (const [key, source] of byKey) {
      const item = catalogItems.find(row => row.source_key === key);
      const cameraName = item ? cameraLabel(item) : source.camera;
      const label = item?.label || source.clip_id || key;
      const name = [source.area || item?.area, cameraName].filter(Boolean);
      if (label !== "Live " + (source.camera || item?.camera) || !name.length) name.push(label);
      const value = data.as_of_versions?.[key];
      const sourceStatus = data.source_coverage?.[key];
      const time = value?.as_of_ms ?? sourceStatus?.as_of_ms;
      const row = element("p");
      row.append(element("strong", name.join(" · ")));
      if (sourceStatus?.available === false) {
        row.append(element("span", "Chưa tra cứu được"));
      } else if (Number.isFinite(time)) {
        row.append(element("span", "Dữ liệu dùng để tìm đến " + offsetTime(time)));
      }
      list.append(row);
    }
    details.append(list);
  }
  get("result-method").hidden = false;
}

function renderCards(results) {
  dismissEvidence();
  const group = get("result-filters");
  const cards = get("cards");
  const timeline = get("result-timeline");
  timeline.open = false;
  function display(rows) {
    cards.replaceChildren(...rows.map(card));
    timeline.hidden = !rows.length || !window.renderResultTimeline;
    window.renderResultTimeline?.(get("result-timeline-body"), rows, index => cards.children[index]?.click());
  }
  const complete = row => row.condition_count > 0 && row.matched_count === row.condition_count;
  const full = results.filter(complete);
  const partial = results.filter(row => !complete(row));
  group.hidden = !partial.length;
  group.replaceChildren();
  const buttons = [["Tất cả", results], ["Khớp đủ", full], ["Cần kiểm tra", partial]];
  for (const [label, rows] of buttons) {
    const control = element("button", label + " · " + rows.length);
    control.type = "button";
    control.disabled = !rows.length;
    control.setAttribute("aria-pressed", String(rows === results));
    control.addEventListener("click", () => {
      if (control.getAttribute("aria-pressed") === "true") return;
      dismissEvidence();
      for (const item of group.children) item.setAttribute("aria-pressed", String(item === control));
      display(rows);
    });
    group.append(control);
  }
  display(results);
}

function renderResults(data) {
  const coverage = data.coverage || {};
  const results = data.results || [];
  const unknown = data.unknown;
  const scope = data.scope || {};
  const interpreted = [];
  const sourceNames = [];
  // scope.sources can also include uploads outside the area/camera filters.
  // Use the submitted values, never controls edited while the search ran.
  const sources = (scope.sources || []).filter(source =>
    (!submittedSearch.area || source.area === submittedSearch.area) &&
    (!submittedSearch.camera || source.camera === submittedSearch.camera));
  const cameras = new Map();
  for (const source of sources) {
    const key = JSON.stringify([source.area, source.camera]);
    const item = catalogItems.find(clip => source.source_key
      ? clip.source_key === source.source_key : clip.clip_id === source.clip_id);
    if (!cameras.has(key)) cameras.set(key, {source, item});
  }
  for (const {source, item} of cameras.values()) {
    sourceNames.push([source.area, item ? cameraLabel(item) : source.camera].filter(Boolean).join(" · "));
  }
  if (cameras.size > 3) {
    interpreted.push(cameras.size + " camera");
  } else if (cameras.size > 1) {
    const codes = [...cameras.values()].map(({source}) => source.camera);
    interpreted.push(...(new Set(codes).size === codes.length ? codes : sourceNames));
  } else if (cameras.size) {
    interpreted.push(sourceNames[0]);
  } else {
    const locationLabels = [scope.area || submittedSearch.area, scope.camera || submittedSearch.camera].filter(Boolean);
    interpreted.push(locationLabels.join(" · ") || (coverage.selected === 0 ? "Không có nguồn phù hợp" : "Tất cả camera"));
  }
  const single = sources.length === 1 ? sources[0] : null;
  const selectedKey = scope.source_key || single?.source_key || submittedSearch.source_keys?.[0];
  if (selectedKey || scope.clip_id) {
    const selected = catalogItems.find(item => selectedKey
      ? item.source_key === selectedKey : item.clip_id === scope.clip_id && item.source_type === "upload");
    const type = selectedKey?.startsWith("live:") ? "Phiên " : "Video ";
    if (!single?.camera || selected?.label !== "Live " + single.camera) {
      interpreted.push(type + (selected?.label || scope.clip_id || selectedKey));
    }
  }
  if (scope.start) interpreted.push("Từ " + displayRecordingTime(scope.start));
  if (scope.end) interpreted.push("Đến " + displayRecordingTime(scope.end));
  if (scope.roi && coverage.roi) interpreted.push(`Trong vùng · ${coverage.roi.inside}/${coverage.roi.total} quan sát`);
  const versionEntries = Object.entries(data.as_of_versions || {});
  get("scope-chips").replaceChildren(...interpreted.map(text => element("span", text, "scope-chip")));
  const criteria = get("criterion-chips");
  criteria.replaceChildren(...(data.criteria || []).map(text => element("span", text, "criterion-chip")));
  if (!criteria.childElementCount) criteria.textContent = "Chưa có đặc điểm được tách.";
  renderMethod(data, sources, versionEntries);
  const status = get("result-status");
  status.replaceChildren(element("strong", results.length + " lần xuất hiện"));
  if (Number.isFinite(data.elapsed_ms)) status.append(element("span", durationLabel(data.elapsed_ms), "search-time"));
  const notes = [
    [coverage.pending, "chưa xử lý xong"], [coverage.failed, "xử lý lỗi"],
    [coverage.missing_time, "thiếu giờ ghi"], [coverage.outside_time, "ngoài khoảng giờ"],
    [coverage.partial, "chỉ được phân tích một phần"],
  ].filter(([count]) => count).map(([count, label]) => count + " nguồn " + label);
  const sourceCoverage = Object.values(data.source_coverage || data.coverage_by_source || {});
  const waitingForCamera = sourceCoverage.some(item => item.state === "waiting_for_evidence");
  if (waitingForCamera && (coverage.searched || results.length)) {
    notes.push("Có phiên đang thu chưa có bằng chứng sẵn sàng.");
  }
  const incomplete = new Set((data.incomplete_sources || []).map(item =>
    typeof item === "string" ? item : item.source_key || item.source_type));
  const wantsLive = submittedSearch.source_types.includes("live") &&
    !submittedSearch.source_keys?.[0]?.startsWith("upload:");
  const liveMissing = incomplete.delete("live") ||
    (wantsLive && !libraryAvailability.live.available && !versionEntries.length);
  if (incomplete.size) {
    const names = [...incomplete].map(key => catalogItems.find(item => item.source_key === key)?.label || key);
    notes.push("Chưa tra cứu đầy đủ " + names.join(", ") + ". Xem trạng thái trong Kho video.");
  } else if (liveMissing || sourceCoverage.some(item => item.available === false || item.error)) {
    notes.push("Chưa tra cứu đủ nguồn camera trực tiếp. Xem trạng thái trong Kho video.");
  }
  if (coverage.verification_partial) notes.push("Chỉ xác minh các mốc trong giới hạn truy xuất.");
  if (data.source_coverage?.live?.state === "partial") {
    notes.push("Camera lấy mẫu nên có thể bỏ sót người.");
  }
  if (coverage.roi?.unknown) notes.push(coverage.roi.unknown + " quan sát thiếu tọa độ, chưa thể xác minh vị trí.");
  notice("result-notice", notes.length ? notes.join(" · ") : "");
  const empty = get("empty-results");
  empty.hidden = !!results.length;
  empty.textContent = waitingForCamera && !coverage.searched
    ? "Phiên đang thu chưa có bằng chứng sẵn sàng. Tìm lại khi mốc tra cứu trên ô camera cập nhật."
    : !coverage.searched && !coverage.available ? "Chưa có nguồn khả dụng trong phạm vi đã chọn."
    : unknown || coverage.partial ? "Chưa tìm được kết quả có bằng chứng trong phạm vi đã tra cứu."
    : "Không tìm thấy trong phạm vi nguồn đã tra cứu.";
  if (!results.length && scope.roi) {
    const relax = element("button", "Tìm lại toàn cảnh", "secondary");
    relax.type = "button";
    relax.id = "relax-region";
    relax.addEventListener("click", () => {
      if (pendingSearch || JSON.stringify(fields()) !== searchedFields) return;
      resetSearchRegion();
      get("search-form").requestSubmit();
    });
    empty.append(" ", relax);
  }
  renderCards(results);
}

function disposeVideo() {
  get("video-point").hidden = get("video-region").hidden = true;
  get("roi-evidence-note").hidden = true;
  if (!video) return;
  const prior = video;
  video = null;
  if (frameRequest !== null) prior.cancelVideoFrameCallback?.(frameRequest);
  frameRequest = null;
  prior.pause();
  prior.removeAttribute("src");
  prior.load();
  prior.remove();
  playerBox.hidden = true;
}

function trackingBox(offset) {
  const isolated = evidence?.isolatedSample;
  if (isolated && Math.abs(isolated[0] - offset) <= 40) return isolated.slice(1);
  let low = 0;
  let high = track.length;
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if (track[middle][0] < offset) low = middle + 1;
    else high = middle;
  }
  const before = track[low - 1];
  const after = track[low];
  if (before && after && after[0] - before[0] <= trackGap) {
    const progress = (offset - before[0]) / (after[0] - before[0]);
    return before.slice(1).map((value, index) => value + (after[index + 1] - value) * progress);
  }
  const tolerance = track.length === 1 && evidence?.live ? 40 : 180;
  const nearest = [before, after].find(sample => sample && Math.abs(sample[0] - offset) <= tolerance);
  return nearest ? nearest.slice(1) : null;
}

function normalizedTrackSamples(samples, {objectSamples = false, trackId = null} = {}) {
  const byOffset = new Map();
  for (const sample of samples || []) {
    if (objectSamples && trackId && sample.track_id != null && String(sample.track_id) !== String(trackId)) continue;
    const offset = objectSamples ? sample.offset_ms : sample?.[0];
    const bbox = objectSamples ? sample.bbox : sample?.slice(1);
    if (!Number.isFinite(offset) || !Array.isArray(bbox) || bbox.length !== 4 ||
        !bbox.every(value => Number.isFinite(value) && value >= 0 && value <= 1) ||
        bbox[0] >= bbox[2] || bbox[1] >= bbox[3]) continue;
    byOffset.set(offset, [offset, ...bbox]);
  }
  return [...byOffset.values()].sort((a, b) => a[0] - b[0]);
}

function trackingIntervals(samples, maxGap = trackGap) {
  const intervals = [];
  for (const [offset] of samples) {
    if (!intervals.length || offset - intervals.at(-1).end_ms > maxGap) {
      intervals.push({start_ms: offset, end_ms: offset});
    } else {
      intervals.at(-1).end_ms = offset;
    }
  }
  return intervals;
}

function renderTrackIntervals(intervals) {
  get("track-intervals").replaceChildren(...intervals.map(({start_ms, end_ms}) => {
    const label = start_ms === end_ms ? offsetTime(start_ms) : offsetTime(start_ms) + "–" + offsetTime(end_ms);
    const button = element("button", label, "secondary track-interval");
    button.type = "button";
    button.setAttribute("aria-label", "Mở đoạn người xuất hiện " + label);
    button.addEventListener("click", () => seekTracking(start_ms, true));
    return button;
  }));
}

function drawZoom(media, [left, top, right, bottom]) {
  const {videoWidth: width, videoHeight: height} = media;
  const ratio = zoomCanvas.width / zoomCanvas.height;
  const cropHeight = Math.min(height, Math.max((bottom - top) * height * 1.5, 96));
  const cropWidth = Math.min(width, Math.max(cropHeight * ratio, (right - left) * width * 1.5));
  const x = Math.max(0, Math.min(width - cropWidth, ((left + right) * width - cropWidth) / 2));
  const y = Math.max(0, Math.min(height - cropHeight, ((top + bottom) * height - cropHeight) / 2));
  const scale = Math.min(zoomCanvas.width / cropWidth, zoomCanvas.height / cropHeight);
  zoomContext.clearRect(0, 0, zoomCanvas.width, zoomCanvas.height);
  zoomContext.drawImage(media, x, y, cropWidth, cropHeight,
    (zoomCanvas.width - cropWidth * scale) / 2, (zoomCanvas.height - cropHeight * scale) / 2,
    cropWidth * scale, cropHeight * scale);
}

function drawTracking(timestamp) {
  const media = video;
  const ready = media && !media.seeking && media.readyState >= 2 && media.videoWidth > 0;
  const offset = ready ? (timestamp ?? media.currentTime) * 1000 + (evidence?.live ? liveSegmentStartMs : 0) : null;
  const box = ready ? trackingBox(offset) : null;
  playerBox.hidden = !box || !get("show-box").checked;
  const region = get("video-region");
  const point = get("video-point");
  region.hidden = !ready || !evidence?.roi;
  point.hidden = region.hidden || !evidence?.roi_point || Math.abs(offset - evidence.offset_ms) > 1;
  const note = get("roi-evidence-note");
  note.hidden = region.hidden;
  if (!region.hidden) {
    const label = point.hidden ? "Đang xem ngữ cảnh. Kết luận thuộc mốc " + offsetTime(evidence.offset_ms) + "."
      : "Chấm vàng là vị trí xét tại mốc " + offsetTime(evidence.offset_ms) + ".";
    if (note.textContent !== label) note.textContent = label;
  }
  if (!playerBox.hidden || !region.hidden) {
    const fit = Math.min(media.clientWidth / media.videoWidth, media.clientHeight / media.videoHeight);
    const width = media.videoWidth * fit;
    const height = media.videoHeight * fit;
    const x = (media.clientWidth - width) / 2;
    const y = (media.clientHeight - height) / 2;
    if (!playerBox.hidden) {
      const [left, top, right, bottom] = box;
      placeRegion(playerBox, {left, top, right, bottom}, width, height, x, y);
    }
    if (!region.hidden) placeRegion(region, evidence.roi, width, height, x, y);
    if (!point.hidden) {
      point.style.left = x + width * evidence.roi_point[0] + "px";
      point.style.top = y + height * evidence.roi_point[1] + "px";
    }
  }
  const zoomed = get("show-zoom").checked;
  get("zoom-pane").hidden = !zoomed;
  get("zoom-empty").hidden = Boolean(box);
  zoomCanvas.hidden = !box;
  if (zoomed && box) drawZoom(media, box);
  const gap = get("tracking-playback-status");
  gap.hidden = !ready || Boolean(box) || !track.length || (!zoomed && !get("show-box").checked);
  if (!gap.hidden && !gap.textContent) {
    gap.textContent = "Không có khung đáng tin cậy tại thời điểm này. Chọn một mốc theo dõi phía trên để quay lại.";
  }
}

function queueTrackingFrame(media) {
  if (video !== media || media.paused || frameRequest !== null || !media.requestVideoFrameCallback) return;
  frameRequest = media.requestVideoFrameCallback((_, metadata) => {
    frameRequest = null;
    if (video === media) {
      drawTracking(metadata.mediaTime);
      queueTrackingFrame(media);
    }
  });
}

// Store a single session-relative time. Convert only at the media boundary.
function mediaSeconds(offset) {
  return Math.max(0, offset - (evidence?.live ? liveSegmentStartMs : 0)) / 1000;
}

function seekTracking(offset, reveal = false) {
  playbackOffset = offset;
  const target = mediaSeconds(offset);
  if (video && video.readyState >= 1 && target < video.duration) {
    video.pause();
    if (!video.seeking && video.readyState >= 2 && Math.abs(video.currentTime - target) < .01) {
      get("video-status").textContent = "Đã mở tại " + offsetTime(offset);
    } else {
      get("video-status").textContent = "Đang mở video tại " + offsetTime(offset) + "…";
      video.currentTime = target;
    }
  }
  if (reveal) get("tracking-section").scrollIntoView({block: "start"});
}

function selectFrame(frame, seek = true) {
  const previewChanged = activeFrame?.evidence_id !== frame.evidence_id ||
    activeFrame?.preview_url !== frame.preview_url || activeFrame?.bbox !== frame.bbox;
  activeFrame = frame;
  if (previewChanged) {
    const picture = thumbnail(frame.preview_url || frame.thumbnail_url, "Ảnh bằng chứng", "selected-evidence-image");
    if (frame.bbox) {
      // SVG's default aspect fit mirrors object-fit: contain, including letterboxing.
      const image = picture.querySelector("img");
      image?.addEventListener("load", () => {
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("class", "scene-marker");
        const w = image.naturalWidth, h = image.naturalHeight;
        svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
        const rect = document.createElementNS(svg.namespaceURI, "rect");
        const [left, top, right, bottom] = frame.bbox;
        for (const [key, value] of Object.entries({x:left*w, y:top*h, width:(right-left)*w, height:(bottom-top)*h})) {
          rect.setAttribute(key, value);
        }
        svg.append(rect);
        picture.append(svg);
      }, {once:true});
    }
    picture.append(element("span", offsetTime(frame.offset_ms), "frame-time"));
    get("selected-frame").replaceChildren(picture);
  }
  for (const button of get("evidence-frames").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", button.dataset.evidence === frame.evidence_id);
  }
  get("scene-link").href = frame.url;
  get("scene-link").hidden = false;
  notice("frame-context", frame.evidence_id !== evidence.evidence_id
    ? "Ảnh ngữ cảnh từ cùng đường theo dõi. Kết luận vẫn thuộc mốc " + offsetTime(evidence.offset_ms) + "." : "");
  get("watch-frame").textContent = "Xem mốc " + offsetTime(frame.offset_ms) + " trong video";
  if (seek) seekTracking(frame.offset_ms);
}

function liveTrackRequest(selected, sourceTrackId, version) {
  if (sourceTrackId == null || version == null) return null;
  const params = new URLSearchParams({track_id: sourceTrackId, evidence_id: selected.evidence_id, track_version: version});
  return api(`/api/live/sessions/${encodeURIComponent(selected.session_id)}/tracking?${params}`).catch(() => null);
}

function liveEvidenceSample(selected, data) {
  if (data.session_id !== selected.session_id || data.evidence_id !== selected.evidence_id ||
      data.offset_ms !== selected.offset_ms) return null;
  const own = (data.track || []).filter(sample =>
    sample.evidence_id === selected.evidence_id && sample.offset_ms === selected.offset_ms);
  return normalizedTrackSamples(own, {objectSamples:true, trackId:data.source_track_id})[0] || null;
}

function liveSamples(selected, tracking, original) {
  const pinned = tracking && tracking.track_version === selected.track_version &&
    tracking.source_track_id === selected.source_track_id &&
    (!selected.track_generation || tracking.generation_id === selected.track_generation) &&
    (!tracking.anchor || tracking.anchor.evidence_id === selected.evidence_id);
  const samples = pinned ? normalizedTrackSamples(tracking.samples,
    {objectSamples:true, trackId:tracking.track_id}) : [];
  // Never interpolate an unlinked legacy box into another person's trajectory.
  if (!samples.length) return original ? [original] : [];
  return samples;
}

async function loadTrack(selected) {
  if (selected.live) {
    try {
      const pending = liveTrackRequest(selected, selected.source_track_id, selected.track_version);
      const data = await api(selected.evidence_url || `/api/live/sessions/${encodeURIComponent(selected.session_id)}/evidence/${encodeURIComponent(selected.evidence_id)}`);
      if (evidence !== selected || !dialog.open) return;
      if (data.session_id !== selected.session_id || data.evidence_id !== selected.evidence_id ||
          data.offset_ms !== selected.offset_ms ||
          (selected.source_track_id != null && selected.source_track_id !== data.source_track_id)) {
        throw new Error("Mốc bằng chứng đã thay đổi.");
      }
      selected.source_track_id ??= data.source_track_id;
      selected.track_version ??= data.track_version;
      selected.track_generation ??= data.track_generation;
      const original = liveEvidenceSample(selected, data);
      const full = data.full_video_url || selected.full_video_url;
      const useFull = full && (data.video_through_ms == null || selected.offset_ms < data.video_through_ms);
      liveSegmentStartMs = useFull ? 0 : (data.segment_start_ms ?? 0);
      selected.media_url = useFull ? full : data.segment_url;
      selected.video_through_ms = data.video_through_ms ?? selected.video_through_ms;
      selectFrame({evidence_id:data.evidence_id, offset_ms:data.offset_ms,
        preview_url:data.scene_url || data.preview_url, url:data.scene_url || data.crop_url,
        bbox:data.scene_url && original ? original.slice(1) : null}, false);
      if (original) track = [original];
      if (selected.media_url) loadEvidence();
      else get("video-status").textContent = "Chưa có video tại mốc này.";
      const tracking = await (pending || liveTrackRequest(selected, selected.source_track_id, selected.track_version));
      if (evidence !== selected || !dialog.open) return;
      track = liveSamples(selected, tracking, original);
      if (!useFull) track = track.filter(([offset]) => offset >= liveSegmentStartMs &&
        (data.segment_end_ms == null || offset < data.segment_end_ms));
      trackGap = Number.isFinite(tracking?.max_gap_ms) ? Math.min(500, Math.max(0, tracking.max_gap_ms)) : 500;
      if (!trackingBox(selected.offset_ms) && original) {
        // A gap in the dense track may still have an exact detector observation.
        selected.isolatedSample = original;
      }
      const intervals = trackingIntervals(track);
      if (selected.isolatedSample) {
        intervals.push({start_ms:selected.offset_ms, end_ms:selected.offset_ms});
        intervals.sort((a,b) => a.start_ms - b.start_ms);
      }
      renderTrackIntervals(intervals);
      get("show-box").disabled = get("show-zoom").disabled = !intervals.length;
      get("track-status").textContent = !intervals.length
        ? "Thiếu dữ liệu vị trí tại mốc này. Bạn vẫn có thể xem video."
        : track.length < 2 || selected.isolatedSample
          ? "Chỉ có khung tại mốc bằng chứng này. Chưa đủ dữ liệu để bám theo liên tục."
          : "";
      drawTracking();
    } catch {
      if (evidence === selected && dialog.open) {
        get("track-status").textContent = "Không tải được bằng chứng của phiên.";
        get("video-status").textContent = "";
      }
    }
    return;
  }
  try {
    const data = await api("/api/evidence/" + encodeURIComponent(selected.run_id) + "/" +
      encodeURIComponent(selected.evidence_id));
    if (evidence !== selected || !dialog.open) return;
    trackGap = Number.isFinite(data.max_gap_ms) && data.max_gap_ms >= 0 ? data.max_gap_ms : 500;
    track = normalizedTrackSamples(data.samples);
    // Older uploads may reuse a tracker ID after a long gap. Keep the
    // original evidence even when the corresponding tracking data is lost.
    const interval = (data.intervals || trackingIntervals(track)).find(part =>
      part.start_ms <= selected.offset_ms && selected.offset_ms <= part.end_ms);
    const inSegment = offset => interval && interval.start_ms <= offset && offset <= interval.end_ms;
    track = track.filter(([offset]) => inSegment(offset));
    const frames = data.frames.filter(frame =>
      frame.evidence_id === selected.evidence_id || inSegment(frame.offset_ms));
    get("show-box").disabled = get("show-zoom").disabled = !track.length;
    get("track-status").textContent = track.length ? "" : "Không có khung theo dõi tại mốc này.";
    renderTrackIntervals(interval ? [interval] : []);
    get("evidence-frames").replaceChildren(...frames.map(frame => {
      const button = element("button", undefined, "frame-item");
      button.type = "button";
      button.dataset.evidence = frame.evidence_id;
      button.setAttribute("aria-label", "Mở frame tại " + offsetTime(frame.offset_ms));
      button.append(thumbnail(frame.preview_url, "Ảnh bằng chứng", "frame-image"),
        element("span", offsetTime(frame.offset_ms), "frame-time"));
      button.addEventListener("click", () => selectFrame(frame));
      return button;
    }));
    const frame = frames.find(frame => frame.evidence_id === selected.evidence_id);
    if (frame) selectFrame(frame, false);
    drawTracking();
  } catch {
    if (evidence === selected && dialog.open) get("track-status").textContent = "Không tải được các frame theo track.";
  }
}

function loadEvidence() {
  disposeVideo();
  const selected = evidence;
  const media = element("video");
  video = media;
  media.controls = true;
  if (stage.requestFullscreen) media.controlsList?.add("nofullscreen");
  media.preload = "auto";
  media.poster = selected.thumbnail_url;
  media.playsInline = true;
  get("retry-video").hidden = true;
  get("video-status").textContent = "Đang mở video tại " + offsetTime(playbackOffset) + "…";

  function fail(text) {
    if (video !== media) return;
    get("video-status").textContent = text;
    get("retry-video").hidden = false;
  }

  function confirmSeek() {
    const target = mediaSeconds(playbackOffset);
    if (video !== media || media.seeking || target >= media.duration ||
        Math.abs(media.currentTime - target) > 0.1) return;
    if (media.readyState >= 2) media.removeAttribute("poster");
    get("video-status").textContent = "Đã mở tại " + offsetTime(playbackOffset);
  }

  media.addEventListener("loadedmetadata", () => {
    if (video !== media) return;
    const target = mediaSeconds(playbackOffset);
    if (target < 0 || !Number.isFinite(media.duration) || target >= media.duration) {
      fail("Mốc bằng chứng nằm ngoài video.");
      return;
    }
    media.pause();
    if (Math.abs(media.currentTime - target) < 0.01) confirmSeek();
    else media.currentTime = target;
  }, {once: true});
  media.addEventListener("loadeddata", confirmSeek, {once: true});
  media.addEventListener("seeked", confirmSeek);
  for (const event of ["loadeddata", "seeking", "seeked", "timeupdate", "pause", "ended"]) {
    media.addEventListener(event, () => { if (video === media) drawTracking(); });
  }
  media.addEventListener("playing", () => queueTrackingFrame(media));
  media.addEventListener("error", () => fail("Không mở được video tại mốc này."));
  media.src = selected.media_url;
  stage.prepend(media);
}

// Keep one player and one set of media controls across both layouts.
const splitView = window.matchMedia("(min-width: 1024px)");
splitView.addEventListener("change", () => {
  if (dialog.open) dialog.close();
});

function dismissEvidence() {
  if (!dialog.open) return;
  sourceButton?.removeAttribute("aria-current");
  sourceButton = null;
  dialog.close();
}

function openEvidence(result, button) {
  disposeVideo();
  // A fresh object per open also rejects late responses after cycling A → B → A.
  evidence = {...result};
  track = [];
  trackGap = 500;
  activeFrame = null;
  liveSegmentStartMs = 0;
  playbackOffset = result.offset_ms;
  get("show-box").checked = true;
  get("show-zoom").checked = false;
  get("show-zoom").disabled = get("show-box").disabled = true;
  get("evidence-frames").replaceChildren();
  get("track-intervals").replaceChildren();
  get("track-status").textContent = "";
  get("video-status").textContent = "Đang mở bằng chứng…";
  get("retry-video").hidden = true;
  get("tracking-playback-status").hidden = true;
  selectFrame({...result, url: result.live ? (result.scene_url || result.preview_url) : "/media/scene/" + result.run_id + "/" + result.evidence_id}, false);
  get("zoom-pane").hidden = true;
  sourceButton?.removeAttribute("aria-current");
  sourceButton = button;
  button.setAttribute("aria-current", "true");
  get("dialog-title").textContent = result.camera + " · " + result.clip_label;
  get("dialog-offset").textContent = "Mốc " + offsetTime(result.offset_ms) +
    (result.recorded_at ? " · Giờ ghi " + result.recorded_at : "");
  get("dialog-score").textContent = result.matched_count + " trong " + result.condition_count +
    " đặc điểm có bằng chứng tại mốc " + offsetTime(result.offset_ms);
  const details = result.conditions.map(condition => {
    const row = element("div", undefined, "condition");
    const why = element("dd");
    why.append(element("strong", statusLabels[condition.status], "detail-status"));
    if (condition.reason) why.append(" · ", condition.reason);
    row.append(element("dt", condition.label), why);
    return row;
  });
  get("condition-details").replaceChildren(...details);
  if (splitView.matches) {
    if (!dialog.open) dialog.show();
    get("close-dialog").focus({preventScroll: true});
    get("review-grid").scrollIntoView({block: "start"});
    button.scrollIntoView({block: "nearest"});
  } else {
    dialog.showModal();
    get("close-dialog").focus();
  }
  dialog.scrollTop = 0;
  if (!result.live) loadEvidence();
  loadTrack(evidence);
}

document.addEventListener("keydown", event => {
  if (event.key === "Escape" && splitView.matches && dialog.open && !document.fullscreenElement &&
      !event.defaultPrevented) dialog.close();
});
get("close-dialog").addEventListener("click", () => dialog.close());
get("retry-video").addEventListener("click", loadEvidence);
get("watch-frame").addEventListener("click", () => { if (activeFrame) seekTracking(activeFrame.offset_ms, true); });
get("fullscreen-video").hidden = !document.fullscreenEnabled || !stage.requestFullscreen;
get("fullscreen-video").addEventListener("click", () => {
  const pending = document.fullscreenElement === stage ? document.exitFullscreen() : stage.requestFullscreen();
  pending?.catch(() => { get("video-status").textContent = "Trình duyệt không mở được chế độ toàn màn hình."; });
});
get("show-box").addEventListener("change", () => drawTracking());
get("show-zoom").addEventListener("change", () => drawTracking());
new ResizeObserver(() => drawTracking()).observe(stage);
document.addEventListener("fullscreenchange", () => drawTracking());
dialog.addEventListener("close", () => {
  if (dialog.open) return;
  disposeVideo();
  evidence = null;
  sourceButton?.removeAttribute("aria-current");
  if (sourceButton && !get("search-page").hidden) {
    (sourceButton.isConnected ? sourceButton : get("results-title")).focus();
  }
  sourceButton = null;
});

window.initLanding?.(landingPage, openShirtExample);
showPage();
setInterval(() => {
  if (!libraryLoading && landingPage.hidden && (!get("library-page").hidden || clips.some(item => item.status === "running" || item.status === "queued"))) {
    refreshLibrary();
  }
}, 2500);
