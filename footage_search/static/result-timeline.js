"use strict";

(() => {
  const observers = new WeakMap();

  function node(tag, className, text) {
    const item = document.createElement(tag);
    item.className = className;
    if (text !== undefined) item.textContent = text;
    return item;
  }

  // Positions are relative to the rendered line, after reserving space for
  // half a button at each end. Never discard a card when times coincide.
  function groupPoints(points, start, end, width, spacing) {
    const groups = [];
    for (const point of points) {
      const fraction = end === start ? .5 : (point.time - start) / (end - start);
      const last = groups.at(-1);
      if (last && (fraction - last.center) * width < spacing) {
        last.items.push(point);
        last.center += (fraction - last.center) / last.items.length;
      } else {
        groups.push({center: fraction, items: [point]});
      }
    }
    return groups;
  }

  function clipTimeline(points, onSelect) {
    points.sort((a, b) => a.time - b.time || a.index - b.index);
    const row = points[0].row;
    const duration = row.duration_ms;
    const first = points[0].time;
    const last = points.at(-1).time;
    const known = Number.isFinite(duration) && duration > 0 && duration >= last;
    const start = known ? 0 : first;
    const end = known ? duration : last;
    const name = row.live && row.camera && row.clip_label === "Live " + row.camera
      ? row.camera : [row.camera, row.clip_label].filter(Boolean).join(" · ");
    const group = node("section", "time-source");
    const heading = node("div", "time-heading");
    const range = start === end ? offsetTime(start) : offsetTime(start) + " – " + offsetTime(end);
    heading.append(node("strong", "time-name", name),
      node("span", "time-range", (known ? "Video" : "Mốc kết quả") + " · " + range));
    const bar = node("div", "time-line");
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Mốc của " + name);
    if (start === end) bar.classList.add("time-single");
    const choices = node("div", "time-choices");
    choices.hidden = true;
    group.append(heading, bar, choices);
    let expanded = null;
    let priorWidth = null;

    function selectLabel(point) {
      const result = point.row;
      const score = result.condition_count > 0 ? " · " + result.matched_count + "/" + result.condition_count + " khớp" : "";
      return offsetTime(point.time) + " · Kết quả " + (point.index + 1) + score;
    }

    function collapse() {
      expanded?.setAttribute("aria-expanded", "false");
      expanded = null;
      choices.hidden = true;
      choices.replaceChildren();
    }

    function expand(marker, items) {
      collapse();
      expanded = marker;
      marker.setAttribute("aria-expanded", "true");
      choices.hidden = false;
      for (const point of items) {
        const option = node("button", "time-choice", selectLabel(point));
        option.type = "button";
        option.dataset.index = point.index;
        option.addEventListener("click", () => onSelect(point.index));
        choices.append(option);
      }
    }

    group.addEventListener("keydown", event => {
      if (event.key !== "Escape" || !expanded) return;
      event.preventDefault();
      expanded.focus();
      collapse();
    });

    function draw() {
      const width = bar.clientWidth;
      if (!width || width === priorWidth) return;
      priorWidth = width;
      const focused = group.contains(document.activeElement) ? document.activeElement : null;
      const active = focused ? Number(focused.dataset.index) : null;
      const openIndex = expanded ? Number(expanded.dataset.index) : null;
      const hadChoiceFocus = focused && choices.contains(focused);
      const spacing = parseFloat(getComputedStyle(bar).getPropertyValue("--mark-width")) + 6;
      const groups = groupPoints(points, start, end, width, spacing);
      collapse();
      bar.replaceChildren();
      let restore;
      for (const {center, items} of groups) {
        const single = items.length === 1;
        const point = items[0];
        const marker = node("button", "time-marker", single ? offsetTime(point.time) : items.length + " mốc");
        marker.type = "button";
        marker.style.left = center * 100 + "%";
        marker.dataset.index = point.index;
        marker.title = single ? "Mở " + selectLabel(point)
          : "Chọn trong " + items.length + " mốc từ " + offsetTime(point.time) + " đến " + offsetTime(items.at(-1).time);
        marker.setAttribute("aria-label", marker.title);
        bar.append(marker);
        if (single) {
          marker.addEventListener("click", () => onSelect(point.index));
        } else {
          marker.setAttribute("aria-expanded", "false");
          marker.addEventListener("click", () => {
            if (expanded === marker) return collapse();
            expand(marker, items);
            choices.firstElementChild.focus();
          });
          // While resizing, keep the currently focused result reachable even
          // if it now belongs to a different group or a standalone marker.
          const anchor = hadChoiceFocus ? active : openIndex;
          if (items.some(item => item.index === anchor)) expand(marker, items);
        }
        if (items.some(item => item.index === active)) {
          restore = hadChoiceFocus && !single ? choices.querySelector('[data-index="' + active + '"]') : marker;
        }
      }
      restore?.focus({preventScroll: true});
    }

    return {group, draw};
  }

  window.renderResultTimeline = (container, rows, onSelect) => {
    observers.get(container)?.disconnect();
    observers.delete(container);
    container.replaceChildren();
    const sources = new Map();
    rows.forEach((row, index) => {
      if (!Number.isFinite(row.offset_ms) || row.offset_ms < 0) return;
      const source = row.source_key || [row.source_type, row.clip_id || row.session_id || index];
      const key = JSON.stringify([source, row.run_id]);
      if (!sources.has(key)) sources.set(key, []);
      sources.get(key).push({row, index, time: row.offset_ms});
    });
    if (!sources.size) return;
    const clips = Array.from(sources.values(), points => clipTimeline(points, onSelect));
    container.append(...clips.map(clip => clip.group));
    const draw = () => clips.forEach(clip => clip.draw());
    const observer = new ResizeObserver(draw);
    observer.observe(container);
    observers.set(container, observer);
    draw();
  };
})();
