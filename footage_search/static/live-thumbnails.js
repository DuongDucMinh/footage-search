/* Each committed live segment is an independently playable MP4. Segment zero
   is immutable, even as a recording grows or a new search snapshot appears. */
(() => {
  const posters = new Map();
  const waiting = new WeakMap();
  const observer = typeof IntersectionObserver === "undefined" ? null :
    new IntersectionObserver(entries => {
      for (const {target, isIntersecting} of entries) {
        if (!isIntersecting || !target.isConnected) continue;
        observer.unobserve(target);
        waiting.get(target)?.();
        waiting.delete(target);
      }
    });

  function sessionKey(item) {
    if (item.source_type !== "live" || !/^[\w-]+$/.test(item.session_id || "") ||
        item.source_key !== "live:" + item.session_id ||
        !(item.available_until_ms > 0 || item.published_through_ms > 0)) return null;
    return JSON.stringify([item.source_key, item.started_at, item.recorded_at]);
  }

  function firstFrame(id) {
    return new Promise(resolve => {
      const video = document.createElement("video");
      const timer = setTimeout(() => finish(null), 12000);
      function finish(url) {
        clearTimeout(timer);
        video.onloadeddata = video.onerror = null;
        video.removeAttribute("src");
        video.load();
        resolve(url);
      }
      video.muted = true;
      video.playsInline = true;
      video.preload = "auto";
      video.onerror = () => finish(null);
      video.onloadeddata = () => {
        let url = null;
        try {
          const {videoWidth: w, videoHeight: h} = video;
          if (w && h) {
            const scale = Math.min(1, 480 / w, 320 / h);
            const canvas = document.createElement("canvas");
            canvas.width = Math.max(1, Math.round(w * scale));
            canvas.height = Math.max(1, Math.round(h * scale));
            canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
            url = canvas.toDataURL("image/jpeg", .8);
          }
        } catch {
          // Leave the card playable if this browser cannot draw the video.
        }
        finish(url);
      };
      video.src = "/api/live/sessions/" + encodeURIComponent(id) + "/segments/0";
    });
  }

  // The library may rebuild every 2.5s. Keep only an in-memory promise per
  // session, including failures, and detach observers for the old DOM.
  function sync(items, available) {
    observer?.disconnect();
    const retained = new Set(available ? items.map(sessionKey) : []);
    for (const key of posters.keys()) if (!retained.has(key)) posters.delete(key);
  }

  function attach(item, frame) {
    const key = sessionKey(item);
    if (!key) return;
    async function show() {
      if (!posters.has(key)) posters.set(key, firstFrame(item.session_id));
      const url = await posters.get(key);
      if (!url || !frame.isConnected) return;
      const image = document.createElement("img");
      image.alt = "";
      image.onload = () => frame.replaceChildren(image);
      image.src = url;
    }
    if (!observer || posters.has(key)) show();
    else {
      waiting.set(frame, show);
      observer.observe(frame);
    }
  }

  window.liveThumbnails = {sync, attach};
})();
