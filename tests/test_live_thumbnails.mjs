// node --test tests/test_live_thumbnails.mjs
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {runInNewContext} from "node:vm";

const script = readFileSync(new URL("../footage_search/static/live-thumbnails.js", import.meta.url), "utf8");
const session = id => ({source_type:"live", session_id:id, source_key:"live:" + id, available_until_ms:2000});
const flush = () => new Promise(resolve => setImmediate(resolve));

function fixture() {
  const window = {}, requests = [], observed = new Set();
  let intersect;
  class IntersectionObserver {
    constructor(callback) { intersect = callback; }
    observe(frame) { observed.add(frame); }
    unobserve(frame) { observed.delete(frame); }
    disconnect() { observed.clear(); }
  }
  const document = {
    createElement(tag) {
      if (tag === "video") {
        const video = {
          videoWidth: 1280, videoHeight: 720,
          removeAttribute(key) { assert.equal(key, "src"); this.removed = true; },
          load() { assert.ok(this.removed); this.released = true; }
        };
        requests.push(video);
        return video;
      }
      if (tag === "canvas") return {
        getContext() { return {drawImage: source => { this.frame = source.src; }}; },
        toDataURL(type) {
          assert.equal(type, "image/jpeg");
          assert.equal(this.width, 480);
          assert.equal(this.height, 270);
          return "poster:" + this.frame;
        }
      };
      assert.equal(tag, "img");
      return {set src(url) { this.url = url; this.onload(); }};
    }
  };
  runInNewContext(script, {window, document, IntersectionObserver, setTimeout, clearTimeout});
  function mount(item) {
    const frame = {isConnected:true, replaceChildren(img) { this.preview = img.url; }};
    window.liveThumbnails.attach(item, frame);
    return frame;
  }
  function reveal() { intersect([...observed].map(target => ({target, isIntersecting:true}))); }
  return {requests, reveal, mount, sync:window.liveThumbnails.sync};
}

test("load only visible committed live rows and never fetch a full timeline", async () => {
  const {requests, reveal, mount} = fixture();
  const row = session("a");
  mount({...row, available_until_ms:0});
  mount({...row, source_type:"upload"});
  mount({...row, source_key:"live:b"});
  mount(session("../other"));
  const a = mount(row), b = mount(session("b"));
  assert.equal(requests.length, 0);
  reveal();
  assert.deepEqual(requests.map(video => video.src),
    ["/api/live/sessions/a/segments/0", "/api/live/sessions/b/segments/0"]);
  requests[1].onloadeddata();
  requests[0].onloadeddata();
  await flush();
  assert.equal(a.preview, "poster:" + requests[0].src);
  assert.equal(b.preview, "poster:" + requests[1].src);
  assert.ok(requests.every(video => video.released));
});

test("a pending preview survives catalog refresh and clears after session removal", async () => {
  const {requests, reveal, mount, sync} = fixture();
  const row = session("a");
  const old = mount(row);
  reveal();
  old.isConnected = false;
  sync([row], true);
  const fresh = mount({...row, available_until_ms:8000, version:4});
  reveal();
  requests[0].onloadeddata();
  await flush();
  assert.equal(requests.length, 1);
  assert.ok(!old.preview);
  assert.ok(fresh.preview);
  sync([], true);
  mount(row);
  reveal();
  assert.equal(requests.length, 2);
  requests[1].onerror();
});

test("decoder failure retains the fallback without a request storm and allows reconnect", async () => {
  const {requests, reveal, mount, sync} = fixture();
  const row = session("a");
  const frame = mount(row);
  reveal();
  requests[0].onerror();
  await flush();
  assert.ok(requests[0].released);
  assert.ok(!frame.preview);
  sync([row], true);
  mount(row);
  reveal();
  assert.equal(requests.length, 1);
  sync([row], false);
  sync([row], true);
  mount(row);
  reveal();
  assert.equal(requests.length, 2);
  requests[1].onerror();
});
