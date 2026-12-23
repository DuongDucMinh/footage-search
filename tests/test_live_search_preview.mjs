import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {runInNewContext} from "node:vm";

const script = readFileSync(new URL("../footage_search/static/app.js", import.meta.url), "utf8");
test("the same capture video moves to and from search with the published cutoff", () => {
  const nodes = Object.fromEntries(["search-page", "search-live-preview", "search-live-video",
    "library-live-video", "search-live-title", "search-live-status", "live-camera"]
    .map(id => [id, {textContent: "", hidden: false}]));
  nodes["camera-preview"] = {parentElement: nodes["library-live-video"], paused: false};
  for (const id of ["search-live-video", "library-live-video"]) {
    nodes[id].append = video => { video.parentElement = nodes[id]; };
  }
  const sandbox = {get: id => nodes[id], liveRecorder: {state: "recording"},
    liveStream: {getVideoTracks: () => [{readyState: "live"}]}, liveSearchState: {camera: "CF2", published: 0},
    offsetTime: ms => String(ms)};
  runInNewContext(script.slice(script.indexOf("function renderSearchLivePreview("),
    script.indexOf('get("search-live-select").addEventListener')), sandbox);
  sandbox.renderSearchLivePreview();
  assert.equal(nodes["camera-preview"].parentElement, nodes["search-live-video"]);
  assert.match(nodes["search-live-status"].textContent, /Đang xử lý dữ liệu đầu tiên/);
  sandbox.liveSearchState.published = 5000;
  sandbox.renderSearchLivePreview();
  assert.match(nodes["search-live-status"].textContent, /Có thể tra cứu đến 5000/);
  nodes["search-page"].hidden = true;
  sandbox.renderSearchLivePreview();
  assert.equal(nodes["camera-preview"].parentElement, nodes["library-live-video"]);
  assert.equal(nodes["search-live-preview"].hidden, true);
});
