"use strict";

// Convert pointer coordinates against the actual image, never the surrounding panel.
function imagePosition(bounds, x, y) {
  const limit = value => Math.max(0, Math.min(1, value));
  return [limit((x - bounds.left) / bounds.width), limit((y - bounds.top) / bounds.height)];
}

function regionCorners([x1, y1], [x2, y2]) {
  return {left: Math.min(x1, x2), top: Math.min(y1, y2), right: Math.max(x1, x2), bottom: Math.max(y1, y2)};
}

function placeRegion(node, box, width, height, x = 0, y = 0) {
  Object.assign(node.style, {
    left: x + box.left * width + "px", top: y + box.top * height + "px",
    width: (box.right - box.left) * width + "px", height: (box.bottom - box.top) * height + "px",
  });
}

function createSearchRegion(onChoose, onChange) {
  const panel = get("roi-panel");
  const gallery = get("roi-clips");
  const stage = get("roi-stage");
  const rect = get("roi-rect");
  const cross = get("roi-crosshair");
  const editor = get("roi-editor");
  const summary = get("roi-summary");
  const guide = get("roi-guide");
  const state = get("roi-state");
  let source = null;
  let preview = null;
  let current = null;
  let anchor = null;
  let pointer = null;
  let cursor = [.5, .5];
  let galleryKey = null;
  let priorItems;
  let priorKey;
  let priorTypes;

  function render() {
    const box = anchor ? regionCorners(anchor, cursor) : current;
    rect.hidden = !box;
    if (box) placeRegion(rect, box, stage.clientWidth, stage.clientHeight);
    cross.style.left = cursor[0] * 100 + "%";
    cross.style.top = cursor[1] * 100 + "%";
    summary.textContent = source ? source.camera + " · " + (current ? "Đã khoanh vùng" : "Toàn cảnh") : "";
    get("roi-redraw").disabled = !current && !anchor;
    get("roi-clear").disabled = !current && !anchor;
  }

  function cancel() {
    anchor = pointer = null;
    cross.hidden = true;
    state.textContent = current ? "Đã chọn vùng tìm kiếm." : "Đang tìm trên toàn cảnh.";
    render();
  }

  function clear(message) {
    current = null;
    cancel();
    notice("roi-notice", message || "");
  }

  function finish() {
    const box = regionCorners(anchor, cursor);
    if ((box.right - box.left) * stage.clientWidth < 3 || (box.bottom - box.top) * stage.clientHeight < 3) {
      cancel();
      state.textContent = "Vùng quá nhỏ. Kéo lại để chọn hai góc khác nhau.";
      return;
    }
    current = {...box, run_id: source.published_run};
    cancel();
    notice("roi-notice", "");
    onChange();
  }

  stage.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0 || !preview || editor.hidden) return;
    event.preventDefault();
    stage.focus({preventScroll: true});
    stage.setPointerCapture(event.pointerId);
    pointer = event.pointerId;
    anchor = cursor = imagePosition(stage.getBoundingClientRect(), event.clientX, event.clientY);
    cross.hidden = true;
    render();
  });
  for (const type of ["pointermove", "pointerup"]) {
    stage.addEventListener(type, event => {
      if (pointer !== event.pointerId) return;
      cursor = imagePosition(stage.getBoundingClientRect(), event.clientX, event.clientY);
      if (type === "pointerup") finish();
      else render();
    });
  }
  stage.addEventListener("lostpointercapture", event => {
    if (pointer === event.pointerId) cancel();
  });
  stage.addEventListener("blur", () => { if (pointer === null) cancel(); });
  stage.addEventListener("keydown", event => {
    if (pointer !== null) return;
    const steps = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
    if (event.key === "Escape") {
      event.preventDefault();
      cancel();
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (event.repeat) return;
      if (anchor) {
        finish();
        return;
      }
      anchor = cursor.slice();
    } else if (Object.hasOwn(steps, event.key)) {
      event.preventDefault();
      const delta = event.shiftKey ? .1 : .01;
      cursor = cursor.map((v, i) => Math.min(1, Math.max(0, v + steps[event.key][i] * delta)));
    } else return;
    cross.hidden = false;
    render();
    const position = cursor.map(v => Math.round(v * 100) + "%").join(", ");
    state.textContent = (anchor ? "Chọn góc thứ hai" : "Chọn góc thứ nhất") + " · " + position;
  });
  get("roi-redraw").addEventListener("click", () => {
    cancel();
    cursor = current ? [current.left, current.top] : [.5, .5];
    cross.hidden = false;
    render();
    state.textContent = "Vẽ vùng mới để thay vùng hiện tại.";
    stage.focus();
  });
  get("roi-clear").addEventListener("click", () => {
    clear();
    onChange();
    stage.focus();
  });
  get("roi-deselect").addEventListener("click", () => onChoose(null));
  new ResizeObserver(render).observe(stage);

  function showSelectedClip() {
    const chosen = gallery.querySelector('[aria-pressed="true"]');
    if (!chosen || !panel.open) return;
    const left = chosen.offsetLeft;
    const right = left + chosen.offsetWidth;
    if (left < gallery.scrollLeft || right > gallery.scrollLeft + gallery.clientWidth) {
      gallery.scrollLeft = left - (gallery.clientWidth - chosen.offsetWidth) / 2;
    }
  }

  function renderGallery(items, selection) {
    const uploads = items.filter(item => item.source_type === "upload" && item.published_run);
    const key = JSON.stringify(uploads.map(item => [
      item.source_key, item.published_run, item.camera, item.camera_name, item.area, item.label, item.preview_url,
    ]));
    if (galleryKey !== key) {
      galleryKey = key;
      gallery.replaceChildren(...uploads.map(item => {
        const button = element("button", undefined, "roi-clip");
        button.type = "button";
        button.dataset.key = item.source_key;
        button.title = item.area + " · " + cameraLabel(item) + " · " + item.label;
        button.append(thumbnail(item.preview_url, "Thiếu ảnh", "roi-thumb"),
          element("strong", cameraLabel(item)), element("span", item.label, "roi-label"));
        button.addEventListener("click", () => onChoose(item.source_key));
        return button;
      }));
    }
    gallery.hidden = uploads.length === 0;
    let changed = false;
    for (const button of gallery.children) {
      const selected = selection?.source_key === button.dataset.key;
      if (selected && button.getAttribute("aria-pressed") !== "true") changed = true;
      button.setAttribute("aria-pressed", String(selected));
    }
    if (changed) showSelectedClip();
  }

  function sync(items, key, types) {
    // The catalog is replaced on refresh. Editing the query shouldn't rebuild the strip.
    const typeKey = types.join(",");
    if (items === priorItems && key === priorKey && typeKey === priorTypes) return;
    priorItems = items;
    priorKey = key;
    priorTypes = typeKey;
    const item = items.find(row => row.source_key === key);
    const selected = item?.source_type === "upload" && types.length === 1 && types[0] === "upload" ? item : null;
    if (panel.open) renderGallery(items, selected);
    get("roi-deselect").hidden = !item;
    if (source === selected && source) return;
    if (source && selected && selected.source_key === source.source_key &&
        selected.published_run === source.published_run && selected.preview_url === source.preview_url &&
        selected.has_tracking === source.has_tracking) return;
    source = selected;
    if (current || anchor) clear("Đã bỏ vùng vì nguồn video hoặc phiên bản xử lý đã thay đổi.");
    editor.hidden = true;
    preview?.remove();
    preview = null;
    cursor = [.5, .5];
    render();
    if (!selected) {
      guide.textContent = !items.some(row => row.source_type === "upload" && row.published_run)
        ? "Cần một video đã nạp, có khung theo dõi. Bạn vẫn có thể tìm theo mô tả."
        : "Chọn ảnh để chỉ tìm trong một video từ camera cố định. Khoanh vùng chưa hỗ trợ phiên trực tiếp.";
      return;
    }
    if (!selected.has_tracking || !selected.published_run || !selected.preview_url) {
      guide.textContent = "Chưa có dữ liệu để khoanh vùng. Bạn có thể tìm toàn cảnh hoặc tạo khung theo dõi trong Kho video.";
      return;
    }
    guide.textContent = "Đang tải ảnh toàn cảnh…";
    const image = element("img");
    image.alt = "Toàn cảnh " + cameraLabel(selected);
    image.draggable = false;
    image.addEventListener("load", () => {
      if (preview !== image) return;
      // Preserve the image's intrinsic ratio so the drawing surface has no black margins.
      stage.style.maxWidth = (45 * image.naturalWidth / image.naturalHeight) + "vh";
      guide.textContent = selected.area + " · " + cameraLabel(selected) + " · " + selected.label;
      editor.hidden = false;
      cancel();
    });
    image.addEventListener("error", () => {
      if (preview !== image) return;
      guide.textContent = "Không tải được ảnh. Tải lại trang để cập nhật video hoặc tìm trên toàn cảnh.";
      editor.hidden = true;
    });
    preview = image;
    stage.prepend(image);
    image.src = selected.preview_url;
  }

  panel.addEventListener("toggle", () => {
    if (!panel.open) cancel();
    else {
      renderGallery(priorItems || [], source);
      render();
      showSelectedClip();
    }
  });
  return {sync, clear, value: () => current};
}
