// node --test tests/test_live_player.mjs
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {runInNewContext} from "node:vm";

const script = readFileSync(new URL("../footage_search/static/app.js", import.meta.url), "utf8");
const between = (start, end) => script.slice(script.indexOf(start), script.indexOf(end, script.indexOf(start)));
const selected = {session_id:"A", source_track_id:"A:3", evidence_id:"one", offset_ms:12345, live:true};
const sample = {evidence_id:"one", offset_ms:12345, bbox:[.1,.2,.4,.9]};
const data = {...selected, track:[sample,{...sample, evidence_id:"other", offset_ms:12500}]};
function player() {
  const context = {evidence:{...selected}, track:[], trackGap:500, liveSegmentStartMs:12000};
  runInNewContext(between("function trackingBox(", "function renderTrackIntervals(") +
    between("function mediaSeconds(", "function seekTracking(") +
    between("function liveEvidenceSample(", "async function loadTrack("), context);
  return context;
}

test("an unlinked legacy observation draws only its own frame, never neighbours", () => {
  const p=player();
  const original=p.liveEvidenceSample(selected,data);
  p.track=p.liveSamples(selected,null,original);
  assert.equal(p.track.length,1);
  assert.deepEqual([...p.trackingBox(12345)],sample.bbox);
  assert.equal(p.trackingBox(12500),null);
  for (const bad of [{session_id:"B"},{offset_ms:9},{evidence_id:"other"},{track:[]},
                     {track:[{...sample,bbox:[.9,0,.3,1]}]}]) {
    assert.equal(p.liveEvidenceSample(selected,{...data,...bad}),null);
  }
  assert.equal(p.mediaSeconds(12345),.345);
  p.evidence.live=false;
  assert.equal(p.mediaSeconds(12345),12.345);
});

test("only pinned tracks with a matching generation, source and anchor interpolate", () => {
  const p=player();
  const result={...selected,track_version:7,track_generation:"g1"};
  const tracking={track_version:7,generation_id:"g1",track_id:"A:g1:1",source_track_id:"A:3",
    anchor:{evidence_id:"one"},samples:[12000,12200,13200].map(offset_ms=>({...sample,offset_ms,track_id:"A:g1:1"}))};
  p.track=p.liveSamples(result,tracking,null);
  assert.equal(p.track.length,3);
  assert.ok(p.trackingBox(12100));
  assert.equal(p.trackingBox(12700),null);
  assert.equal(p.trackingIntervals(p.track).length,2);
  for (const bad of [{track_version:8},{generation_id:"g2"},{source_track_id:"A:1"},
                     {anchor:{evidence_id:"another"}},{samples:[]}]) {
    assert.equal(p.liveSamples(result,{...tracking,...bad},null).length,0);
  }
});
