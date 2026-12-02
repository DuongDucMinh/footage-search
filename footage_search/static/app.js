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
let cameraSources = new Map();
let libraryFingerprint = null;
let libraryRequest = 0;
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
  options(area, single(clips.map(item => item.area)), "Tất cả khu vực");
  const areaClips = clips.filter(item => !area.value || item.area === area.value);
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
  options(clip, cameraClips.map(item => [item.clip_id, item.area + " · " + cameraLabel(item) + " · " + item.label]), "Tất cả clip");
}

function fillTimeZones() {
  const offsets = new Set(["+00:00"]);
  for (const item of clips) {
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

function showPage() {
  const library = location.hash === "#kho-video";
  get("library-page").hidden = !library;
  get("search-page").hidden = library;
  get(library ? "nav-library" : "nav-search").setAttribute("aria-current", "page");
  get(library ? "nav-search" : "nav-library").removeAttribute("aria-current");
  if (library) refreshLibrary();
}

function showUpload() {
  fillSuggestions();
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
    form.hidden = true;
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
  info.append(name, source);
  if (item.recorded_at) info.append(element("span", item.recorded_at, "library-time"));
  row.append(thumbnail(item.preview_url, "Chưa có ảnh xem trước", "library-thumb"), info, state);
  return row;
}

async function refreshLibrary() {
  const request = ++libraryRequest;
  try {
    const current = await api("/api/clips");
    if (request !== libraryRequest) return;
    const fingerprint = JSON.stringify(current);
    if (libraryFingerprint === fingerprint) return;
    libraryFingerprint = fingerprint;
    clips = current;
    fillFilters();
    fillTimeZones();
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
    if (request === libraryRequest) notice("library-status", "Không tải được kho video.");
  }
}

function fields() {
  const selectedCamera = cameraSources.get(camera.value);
  return {
    query: query.value.trim(), area: area.value || selectedCamera?.area || null, camera: selectedCamera?.camera || null,
    clip_id: clip.value || null, interpret: true,
    fromDate: get("search-from-date").value, fromTime: get("search-from-time").value,
    toDate: get("search-to-date").value, toTime: get("search-to-time").value,
    zone: timeZone.value,
  };
}

function markChanged() {
  const current = JSON.stringify(fields());
  get("pending-filters").hidden = searchedFields === null || current === searchedFields;
  const pending = current === pendingSearch;
  const button = get("search-button");
  button.disabled = !clips.length || pending;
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
      get("result-status").textContent = `${searchStages[state.stage]} · ${state.percent}%`;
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
  notice("interpreted-request", "");
  const progressId = crypto.randomUUID();
  const progress = get("search-progress");
  get("result-status").textContent = "Đang xác định phạm vi · 0%";
  progress.value = 0;
  progress.hidden = false;
  get("cards").setAttribute("aria-busy", "true");
  markChanged();
  try {
    const {query, area, camera, clip_id, interpret} = filters;
    const response = api("/api/search", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({query, area, camera, clip_id, interpret, ...bounds, local_time: localTimestamp(), progress_id: progressId}),
    });
    pollSearchProgress(progressId, request);
    const data = await response;
    if (request !== activeSearch) return;
    progress.value = 100;
    searchedFields = requestedFields;
    renderResults(data);
    const status = get("result-status");
    status.textContent = "Hoàn tất 100% · " + status.textContent;
  } catch (error) {
    if (request !== activeSearch) return;
    progress.hidden = true;
    get("result-status").textContent = "Tra cứu chưa hoàn tất";
    const retry = element("button", "Thử tìm lại", "secondary");
    retry.type = "button";
    retry.addEventListener("click", () => runSearch(filters, bounds));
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
  const score = element("span", Math.round(result.matched_count / result.condition_count * 100) + "% ", "score");
  score.append(element("small", "· " + result.matched_count + "/" + result.condition_count + " khớp"));
  const meta = element("span", undefined, "card-meta");
  meta.append(element("span", result.area + " · " + result.camera, "source"), score);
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

function displayRecordingTime(value) {
  const match = value.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/);
  if (!match) return value;
  const [, year, month, day, clock, offset] = match;
  return day + "/" + month + "/" + year + " " + clock + " (UTC" + (offset === "Z" ? "+00:00" : offset) + ")";
}

function renderResults(data) {
  const {coverage, results, unknown} = data;
  const scope = data.scope;
  const scopedCamera = clips.find(item => item.camera === scope.camera && item.area === scope.area);
  const interpreted = [scope.area || "Tất cả khu vực", scopedCamera ? cameraLabel(scopedCamera) : scope.camera || "Tất cả camera"];
  if (scope.sources?.length) {
    const cameras = new Map();
    for (const source of scope.sources) {
      const key = JSON.stringify([source.area, source.camera]);
      const item = clips.find(clip => clip.clip_id === source.clip_id);
      if (!cameras.has(key)) cameras.set(key, {source, item, labels: []});
      cameras.get(key).labels.push(item?.label || source.clip_id);
    }
    interpreted.splice(0, 2, [...cameras.values()].map(({source, item, labels}) => {
      const total = clips.filter(clip => clip.area === source.area && clip.camera === source.camera).length;
      const caption = source.area + " · " + (item ? cameraLabel(item) : source.camera);
      return labels.length < total ? caption + " (" + labels.join(", ") + ")" : caption;
    }).join(" / "));
  }
  if (scope.clip_id) interpreted.push("Clip " + (clips.find(item => item.clip_id === scope.clip_id)?.label || scope.clip_id));
  if (scope.start) interpreted.push("Từ " + displayRecordingTime(scope.start));
  if (scope.end) interpreted.push("Đến " + displayRecordingTime(scope.end));
  if (data.criteria.length) interpreted.push("Đặc điểm: " + data.criteria.join(", "));
  notice("interpreted-request", interpreted.join(" · "));
  get("result-status").textContent = results.length + " lần xuất hiện · Đã tra cứu " +
    coverage.searched + "/" + coverage.selected + " clip từ " + coverage.cameras + " camera";
  const notes = [
    [coverage.pending, "chưa xử lý xong"], [coverage.failed, "xử lý lỗi"],
    [coverage.missing_time, "thiếu giờ ghi"], [coverage.outside_time, "ngoài khoảng giờ"],
    [coverage.partial, "chỉ được phân tích một phần"],
  ].filter(([count]) => count).map(([count, label]) => count + " clip " + label);
  if (coverage.verification_partial) notes.push("Chỉ xác minh các mốc trong giới hạn truy xuất.");
  notice("result-notice", notes.length ? notes.join(" · ") : "");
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
  if (before && after && after[0] - before[0] <= trackGap) {
    const progress = (offset - before[0]) / (after[0] - before[0]);
    return before.slice(1).map((value, index) => value + (after[index + 1] - value) * progress);
  }
  const nearest = [before, after].find(sample => sample && Math.abs(sample[0] - offset) <= 180);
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
  const ready = media && !media.seeking && media.readyState >= 2 && media.videoWidth > 0;
  const box = ready
    ? trackingBox((timestamp ?? media.currentTime) * 1000) : null;
  playerBox.hidden = !box || !get("show-box").checked;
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
  get("tracking-playback-status").hidden = !ready || Boolean(box) || !track.length;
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

function seekTracking(offset, reveal = false) {
  playbackOffset = offset;
  if (video && video.readyState >= 1 && offset / 1000 < video.duration) {
    video.pause();
    const target = offset / 1000;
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
  const previewChanged = activeFrame?.evidence_id !== frame.evidence_id;
  activeFrame = frame;
  if (previewChanged) {
    const picture = thumbnail(frame.preview_url || frame.thumbnail_url, "Ảnh bằng chứng", "selected-evidence-image");
    picture.append(element("span", offsetTime(frame.offset_ms), "frame-time"));
    get("selected-frame").replaceChildren(picture);
  }
  for (const button of get("evidence-frames").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", button.dataset.evidence === frame.evidence_id);
  }
  get("scene-link").href = frame.url;
  get("scene-link").hidden = false;
  get("watch-frame").textContent = "Xem mốc " + offsetTime(frame.offset_ms) + " trong video";
  if (seek) seekTracking(frame.offset_ms);
}

async function loadTrack(selected) {
  try {
    const data = await api("/api/evidence/" + encodeURIComponent(selected.run_id) + "/" +
      encodeURIComponent(selected.evidence_id));
    if (evidence !== selected || !dialog.open) return;
    track = data.samples;
    trackGap = data.max_gap_ms;
    get("show-box").disabled = get("show-zoom").disabled = !track.length;
    get("track-status").textContent = track.length ? "" : "Không có khung theo dõi tại mốc này.";
    get("track-intervals").replaceChildren(...data.intervals.map(({start_ms, end_ms}) => {
      const label = start_ms === end_ms ? offsetTime(start_ms) : offsetTime(start_ms) + "–" + offsetTime(end_ms);
      const button = element("button", label, "secondary track-interval");
      button.type = "button";
      button.setAttribute("aria-label", "Mở đoạn người xuất hiện " + label);
      button.addEventListener("click", () => seekTracking(start_ms, true));
      return button;
    }));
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
    const target = playbackOffset / 1000;
    if (video !== media || media.seeking || target >= media.duration ||
        Math.abs(media.currentTime - target) > 0.1) return;
    if (media.readyState >= 2) media.removeAttribute("poster");
    get("video-status").textContent = "Đã mở tại " + offsetTime(playbackOffset);
  }

  media.addEventListener("loadedmetadata", () => {
    if (video !== media) return;
    const target = playbackOffset / 1000;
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
  trackGap = 500;
  activeFrame = null;
  playbackOffset = result.offset_ms;
  get("show-box").checked = true;
  get("show-zoom").checked = false;
  get("show-zoom").disabled = get("show-box").disabled = true;
  get("evidence-frames").replaceChildren();
  get("track-intervals").replaceChildren();
  get("track-status").textContent = "";
  selectFrame({...result, url: "/media/scene/" + result.run_id + "/" + result.evidence_id}, false);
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
