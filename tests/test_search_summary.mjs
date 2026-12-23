import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {runInNewContext} from "node:vm";

const source = readFileSync(new URL("../footage_search/static/app.js", import.meta.url), "utf8");
function summary(data, sources = []) {
  const nodes = {};
  function element(tag, text = "", className) {
    return {
      tag, textContent: text, className, children: [], style: {setProperty() {}}, setAttribute() {},
      append(...items) { this.children.push(...items); },
      replaceChildren(...items) { this.children = items; },
      get childElementCount() { return this.children.length; },
    };
  }
  const get = id => nodes[id] ??= element("div");
  const context = {get, element, catalogItems: [], offsetTime: ms => ms + "ms"};
  runInNewContext(source.slice(source.indexOf("function durationLabel("), source.indexOf("function renderCards(")), context);
  get("method-process").open = true;
  context.renderMethod(data, sources, Object.entries(data.as_of_versions || {}));
  const details = get("method-details");
  const text = node => [node.textContent, ...node.children.map(text)].join(" ");
  const byClass = name => details.children.filter(node => node.className === name);
  return {get, text, byClass};
}

test("collapsed search keeps scope totals, distinct camera snapshots and measured timing only", () => {
  const result = summary({
    coverage: {searched: 2, selected: 3},
    source_coverage: {live: {selected: 3, searched: 2, available: false},
      "live:a": {searched: 1, as_of_ms: 0, counts: {observations_scoped: 7, shortlist: 2, garment_image_calls: 1}},
      "live:b": {searched: 1, counts: {observations_scoped: 5, shortlist: 3}},
      "live:c": {available: false, searched: 0, as_of_ms: 300}},
    timings_ms: {parse: 0, live: 2000},
    as_of_versions: {"live:a": 0, "live:b": {as_of_version: 2, as_of_ms: 150}},
    results: [{live: true}, {live: false}],
  }, ["a","b","c"].map(id => ({source_key: "live:" + id, camera: "C1", clip_id: id})));
  assert.equal(result.get("method-process").open, false);
  assert.equal(result.get("method-coverage").textContent, "2/3 nguồn");
  const branch = result.text(result.byClass("method-branch")[0]);
  assert.match(branch, /12\s+Mốc có mô tả\s+5\s+Mốc để đối chiếu\s+1\s+Thẻ kết quả/);
  assert.doesNotMatch(branch, /lượt AI/);
  assert.match(branch, /Chưa đủ dữ liệu/);
  const list = result.byClass("method-sources")[0];
  assert.equal(list.children.length, 4);
  assert.match(result.text(list.children[1]), /Dữ liệu dùng để tìm đến 0ms/);
  assert.match(result.text(list.children[2]), /Dữ liệu dùng để tìm đến 150ms/);
  assert.match(result.text(list.children[3]), /Chưa tra cứu được/);
  assert.doesNotMatch(result.text(list), /v[0-9]|300ms/);
  const times = result.text(result.byClass("method-times")[0]);
  assert.match(times, /0 ms/);
  assert.match(times, /Tìm trong video thu từ camera/);
  assert.doesNotMatch(times, /Chọn nguồn|Video đã nạp/);
});

test("empty region keeps real zero counts, without timing or invented live results", () => {
  const result = summary({coverage: {roi: {total: 8, inside: 0, outside: 6, unknown: 2}},
    trace: {counts: {shortlist: 0, result_tracks: 0}}});
  assert.equal(result.byClass("method-times").length, 0);
  assert.equal(result.byClass("method-branch").length, 1);
  const text = result.text(result.get("method-details"));
  assert.match(text, /8\s+Mốc có mô tả\s+0\s+Trong vùng/);
  assert.match(text, /2 thiếu tọa độ/);
  assert.match(text, /Không có mốc/);
});
