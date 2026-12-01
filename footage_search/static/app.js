"use strict";

const get = id => document.getElementById(id);
const query = get("query");
const area = get("area");
const camera = get("camera");
const clip = get("clip");
const dialog = get("evidence-dialog");
const stage = dialog.querySelector(".video-stage");
const playerBox = stage.querySelector(".player-box");
const zoomCanvas = get("zoom-canvas");
const zoomContext = zoomCanvas.getContext("2d");
const statusLabels = {match: "Khớp", mismatch: "Không khớp", unknown: "Chưa xác minh"};
let clips = [];
let libraryFingerprint = null;
let activeSearch = 0;
let pendingSearch = null;
let searchedFields = null;
let submittedSearch = null;
let evidence = null;
let sourceButton = null;
let video = null;
let track = [];
let activeFrame = null;
let frameRequest = null;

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

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Dữ liệu gửi chưa hợp lệ.");
  }
  return data;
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

function fillFilters() {
  const single = values => [...new Set(values)].map(value => [value, value]);
  options(area, single(clips.map(item => item.area)), "Chọn khu vực");
  if (!area.value && area.options.length === 2) area.selectedIndex = 1;
  const areaClips = clips.filter(item => item.area === area.value);
  options(camera, single(areaClips.map(item => item.camera)), "Tất cả camera");
  const cameraClips = areaClips.filter(item => !camera.value || camera.value === item.camera);
  options(clip, cameraClips.map(item => [item.clip_id, item.camera + " · " + item.label]), "Tất cả clip");
}

function fillSuggestions() {
  const suggestions = (id, items) => get(id).replaceChildren(...[...new Set(items)].map(value => new Option(value)));
  suggestions("areas", clips.map(item => item.area));
  suggestions("cameras", clips.filter(item => !get("upload-area").value ||
    item.area === get("upload-area").value).map(item => item.camera));
}

function showPage() {
  const library = location.hash === "#kho-video";
  get("library-page").hidden = !library;
  get("search-page").hidden = library;
  get(library ? "nav-library" : "nav-search").setAttribute("aria-current", "page");
  get(library ? "nav-search" : "nav-library").removeAttribute("aria-current");
  if (library) refreshLibrary();
}

function showUpload() {
  get("upload-form").hidden = false;
  get("upload-area").focus();
}

get("show-upload").addEventListener("click", showUpload);
document.querySelector(".skip-link").addEventListener("click", event => {
  event.preventDefault();
  get("workspace").focus();
  get("workspace").scrollIntoView();
});
get("cancel-upload").addEventListener("click", () => {
  get("upload-form").hidden = true;
  get("show-upload").focus();
});
get("upload-area").addEventListener("input", fillSuggestions);
window.addEventListener("hashchange", showPage);

get("upload-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("[type=submit]");
  submit.disabled = true;
  notice("upload-status", "Đang nạp video…");
  try {
    await api("/api/clips", {method: "POST", body: new FormData(form)});
    form.reset();
    form.hidden = true;
    get("show-upload").focus();
    notice("upload-status", "");
    await refreshLibrary();
  } catch (error) {
    notice("upload-status", error.message || "Không nạp được clip.");
  } finally {
    submit.disabled = false;
  }
});

function libraryRow(item) {
  const row = element("article", undefined, "library-row");
  const name = element("strong", item.label, "library-name");
  if (item.published_run) {
    const link = element("a", item.label);
    link.href = "#tra-cuu";
    link.addEventListener("click", () => {
      area.value = item.area;
      fillFilters();
      camera.value = item.camera;
      fillFilters();
      clip.value = item.clip_id;
      markChanged();
    });
    name.replaceChildren(link);
  }
  const state = element("div", undefined, "library-state");
  const taskActive = item.status === "queued" || item.status === "running";
  const label = item.published_run ? (taskActive ? "Sẵn sàng · Đang xử lý lại" : "Sẵn sàng")
    : taskActive ? "Đang xử lý" : "Lỗi";
  const status = element("strong", label, "clip-status");
  status.dataset.state = item.published_run ? "ready" : taskActive ? "working" : "error";
  state.append(status);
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
  info.append(name, source);
  if (item.recorded_at) info.append(element("span", item.recorded_at, "library-time"));
  row.append(thumbnail(item.preview_url, "Chưa có ảnh xem trước", "library-thumb"), info, state);
  return row;
}

async function refreshLibrary() {
  try {
    const current = await api("/api/clips");
    const fingerprint = JSON.stringify(current);
    if (libraryFingerprint === fingerprint) return;
    libraryFingerprint = fingerprint;
    clips = current;
    fillFilters();
    fillSuggestions();
    notice("library-status", "");
    if (!clips.length) {
      get("library-list").replaceChildren(element("p", "Chưa có clip. Chọn Nạp clip để bắt đầu.", "empty"));
      if (!submittedSearch) {
        const link = element("a", "Nạp clip");
        link.href = "#kho-video";
        link.addEventListener("click", () => setTimeout(showUpload, 0));
        get("empty-results").replaceChildren("Chưa có clip để tra cứu. ", link);
        get("empty-results").hidden = false;
      }
      markChanged();
      return;
    }
    if (!submittedSearch) get("empty-results").hidden = true;
    get("library-list").replaceChildren(...clips.map(libraryRow));
    markChanged();
  } catch {
    notice("library-status", "Không tải được kho video.");
  }
}

function fields() {
  return {
    query: query.value.trim(), area: area.value, camera: camera.value || null, clip_id: clip.value || null,
    start: get("search-from").value.trim() || null, end: get("search-to").value.trim() || null,
    method: get("search-method").value || null,
    representation: get("search-representation").value,
    dense_language: get("search-dense-language").value,
  };
}

function markChanged() {
  const current = JSON.stringify(fields());
  get("pending-filters").hidden = searchedFields === null || current === searchedFields;
  const pending = current === pendingSearch;
  const button = get("search-button");
  button.disabled = !clips.length || pending;
  button.querySelector(".search-spinner").hidden = !pending;
  get("search-button-label").textContent = pending ? "Đang tìm…" : "Tìm video";
}

get("search-form").addEventListener("input", () => {
  fillFilters();
  markChanged();
});
get("search-form").addEventListener("submit", event => {
  event.preventDefault();
  if (query.value.trim()) runSearch(fields());
  else {
    notice("result-notice", "Hãy nhập mô tả ngoại hình.");
    query.focus();
  }
});

async function runSearch(filters) {
  const requestedFields = JSON.stringify(filters);
  if (requestedFields === pendingSearch) return;
  const request = ++activeSearch;
  pendingSearch = requestedFields;
  submittedSearch = filters;
  notice("result-notice", "");
  notice("result-trace", "");
  get("result-status").textContent = "Đang tra cứu · " + filters.area;
  get("search-progress").hidden = false;
  get("cards").setAttribute("aria-busy", "true");
  markChanged();
  try {
    const data = await api("/api/search", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(filters),
    });
    if (request !== activeSearch) return;
    searchedFields = requestedFields;
    renderResults(data);
  } catch (error) {
    if (request !== activeSearch) return;
    get("result-status").textContent = "Tra cứu chưa hoàn tất";
    const retry = element("button", "Thử tìm lại", "secondary");
    retry.type = "button";
    retry.addEventListener("click", () => runSearch(filters));
    get("result-notice").replaceChildren(error.message + " ", retry);
    get("result-notice").hidden = false;
  } finally {
    if (request === activeSearch) {
      pendingSearch = null;
      get("search-progress").hidden = true;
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
  const score = element("span", Math.round(result.matched_count / result.condition_count * 100) + "% ", "score");
  score.append(element("small", "· " + result.matched_count + "/" + result.condition_count + " khớp"));
  const meta = element("span", undefined, "card-meta");
  meta.append(element("span", result.camera, "source"), score);
  body.append(meta);
  for (const [status, label] of Object.entries(statusLabels)) {
    const relevant = result.conditions.filter(condition => condition.status === status);
    if (!relevant.length) continue;
    const line = element("span", undefined, "reason-group");
    line.dataset.status = status;
    line.append(element("strong", label + " · "),
      relevant.slice(0, 3).map(condition => condition.label).join(", "),
      relevant.length > 3 ? " +" + (relevant.length - 3) : "");
    body.append(line);
  }
  button.append(thumb, body);
  button.addEventListener("click", () => openEvidence(result, button));
  return button;
}

function renderResults(data) {
  const {coverage, results, unknown} = data;
  get("result-status").textContent = results.length + " lần xuất hiện · Đã tra cứu " +
    coverage.searched + "/" + coverage.selected + " clip từ " + coverage.cameras + " camera";
  const notes = [
    [coverage.pending, "chưa xử lý xong"], [coverage.failed, "xử lý lỗi"],
    [coverage.missing_time, "thiếu giờ ghi"], [coverage.outside_time, "ngoài khoảng giờ"],
    [coverage.partial, "chỉ được phân tích một phần"],
  ].filter(([count]) => count).map(([count, label]) => count + " clip " + label);
  if (coverage.verification_partial) notes.push("Chỉ xác minh các mốc trong giới hạn truy xuất.");
  notice("result-notice", notes.length ? notes.join(" · ") : "");
  const trace = data.trace;
  if (submittedSearch?.method && trace) {
    notice("result-trace", "Thời gian " + (data.elapsed_ms / 1000).toFixed(2) +
      " giây · " + trace.model.calls + " lượt Qwen · Trace " + data.trace_id);
  }
  const empty = get("empty-results");
  empty.hidden = !!results.length;
  empty.textContent = !coverage.searched ? "Không có clip sẵn sàng trong phạm vi đã chọn."
    : unknown || coverage.partial ? "Chưa tìm được kết quả có bằng chứng trong phạm vi đã tra cứu."
    : "Không tìm thấy trong " + coverage.searched + " clip đã tra cứu.";
  get("cards").replaceChildren(...results.map(card));
}

function disposeVideo() {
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
  let low = 0;
  let high = track.length;
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if (track[middle][0] < offset) low = middle + 1;
    else high = middle;
  }
  const before = track[low - 1];
  const after = track[low];
  if (before && after && after[0] - before[0] <= 350) {
    const progress = (offset - before[0]) / (after[0] - before[0]);
    return before.slice(1).map((value, index) => value + (after[index + 1] - value) * progress);
  }
  const nearest = [before, after].find(sample => sample && Math.abs(sample[0] - offset) <= 120);
  return nearest ? nearest.slice(1) : null;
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
  const box = media && !media.seeking && media.readyState >= 2 && !media.ended
    ? trackingBox((timestamp ?? media.currentTime) * 1000) : null;
  playerBox.hidden = !box || !get("show-box").checked || Boolean(document.fullscreenElement);
  if (!playerBox.hidden) {
    const fit = Math.min(media.clientWidth / media.videoWidth, media.clientHeight / media.videoHeight);
    const width = media.videoWidth * fit;
    const height = media.videoHeight * fit;
    const [left, top, right, bottom] = box;
    Object.assign(playerBox.style, {
      left: (media.clientWidth - width) / 2 + left * width + "px",
      top: (media.clientHeight - height) / 2 + top * height + "px",
      width: (right - left) * width + "px",
      height: (bottom - top) * height + "px",
    });
  }
  const zoomed = get("show-zoom").checked;
  get("zoom-pane").hidden = !zoomed;
  get("zoom-empty").hidden = Boolean(box);
  zoomCanvas.hidden = !box;
  if (zoomed && box) drawZoom(media, box);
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

function selectFrame(frame, seek = true) {
  activeFrame = frame;
  for (const button of get("evidence-frames").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", button.dataset.evidence === frame.evidence_id);
  }
  get("scene-link").href = frame.url;
  get("scene-link").hidden = false;
  if (seek && video && video.readyState >= 1 && frame.offset_ms / 1000 < video.duration) {
    video.pause();
    video.currentTime = frame.offset_ms / 1000;
  }
}

async function loadTrack(selected) {
  try {
    const data = await api("/api/evidence/" + encodeURIComponent(selected.run_id) + "/" +
      encodeURIComponent(selected.evidence_id));
    if (evidence !== selected || !dialog.open) return;
    track = data.samples;
    get("show-box").disabled = get("show-zoom").disabled = !track.length;
    get("track-status").textContent = track.length ? "" : "Clip này chưa có khung theo dõi. Có thể tạo lại trong Kho video.";
    get("evidence-frames").replaceChildren(...data.frames.map(frame => {
      const button = element("button", undefined, "frame-item");
      button.type = "button";
      button.dataset.evidence = frame.evidence_id;
      button.setAttribute("aria-label", "Mở frame tại " + offsetTime(frame.offset_ms));
      button.append(thumbnail(frame.preview_url, "Ảnh bằng chứng", "frame-image"),
        element("span", offsetTime(frame.offset_ms), "frame-time"));
      button.addEventListener("click", () => selectFrame(frame));
      return button;
    }));
    const frame = data.frames.find(frame => frame.evidence_id === selected.evidence_id);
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
  media.preload = "auto";
  media.poster = selected.thumbnail_url;
  media.playsInline = true;
  get("retry-video").hidden = true;
  get("reset-video").disabled = true;
  get("video-status").textContent = "Đang mở video tại " + offsetTime(selected.offset_ms) + "…";

  function fail(text) {
    if (video !== media) return;
    get("video-status").textContent = text;
    get("reset-video").disabled = true;
    get("retry-video").hidden = false;
  }

  function confirmSeek() {
    const target = (activeFrame?.offset_ms ?? selected.offset_ms) / 1000;
    if (video !== media || media.seeking || target >= media.duration ||
        Math.abs(media.currentTime - target) > 0.1) return;
    if (media.readyState >= 2) media.removeAttribute("poster");
    get("video-status").textContent = "Đã mở tại " + offsetTime(activeFrame?.offset_ms ?? selected.offset_ms);
    get("reset-video").disabled = false;
  }

  media.addEventListener("loadedmetadata", () => {
    if (video !== media) return;
    const target = (activeFrame?.offset_ms ?? selected.offset_ms) / 1000;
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

function openEvidence(result, button) {
  evidence = result;
  track = [];
  activeFrame = null;
  get("show-zoom").checked = false;
  get("show-zoom").disabled = get("show-box").disabled = true;
  get("evidence-frames").replaceChildren(thumbnail(result.thumbnail_url, "Ảnh bằng chứng", "frame-image"));
  get("track-status").textContent = "";
  get("scene-link").hidden = true;
  get("zoom-pane").hidden = true;
  sourceButton = button;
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
  dialog.showModal();
  get("close-dialog").focus();
  loadEvidence();
  loadTrack(result);
}

get("close-dialog").addEventListener("click", () => dialog.close());
get("retry-video").addEventListener("click", loadEvidence);
get("reset-video").addEventListener("click", () => {
  if (!video || !evidence) return;
  selectFrame({...evidence, url: "/media/scene/" + evidence.run_id + "/" + evidence.evidence_id});
});
get("show-box").addEventListener("change", () => drawTracking());
get("show-zoom").addEventListener("change", () => drawTracking());
new ResizeObserver(() => drawTracking()).observe(stage);
document.addEventListener("fullscreenchange", () => drawTracking());
dialog.addEventListener("close", () => {
  if (dialog.open) return;
  disposeVideo();
  evidence = null;
  (sourceButton?.isConnected ? sourceButton : get("results-title")).focus();
  sourceButton = null;
});

showPage();
refreshLibrary();
setInterval(() => {
  if (!get("library-page").hidden || clips.some(item => item.status === "running" || item.status === "queued")) {
    refreshLibrary();
  }
}, 2500);
