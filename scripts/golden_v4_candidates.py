#!/usr/bin/env python3
"""Propose, but never confirm, gold-to-observation mappings for visual review."""
import argparse
import json
import sqlite3
import html
import os
from pathlib import Path


def iou(a, b):
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / union if union else 0


def candidates(gold, library):
    videos = {v['video_id']: v for v in gold['videos']}
    uri = (library / 'library.sqlite3').resolve().as_uri() + '?mode=ro'
    with sqlite3.connect(uri, uri=True) as db:
        db.row_factory = sqlite3.Row
        runs = {r['clip_id']: r['published_run'] for r in db.execute('select clip_id,published_run from clips')}
        observations = list(db.execute('select * from observations'))
    by_run = {}
    for row in observations:
        by_run.setdefault(row['run_id'], []).append(dict(row))
    tracks = {}
    result = []
    for j in gold['judgments']:
        video = videos[j['video_id']]
        run = runs.get(j['video_id'])
        item = {'judgment_id': j['judgment_id'], 'video_id': j['video_id'], 'status': 'unmapped', 'candidates': []}
        if run:
            if run not in tracks:
                tracks[run] = json.loads((library / 'runs' / run / 'tracks.json').read_text())
            for obs in by_run.get(run, []):
                delta = obs['offset_ms'] - j['offset_ms']
                if abs(delta) > 1000:
                    continue
                frame = next((f for f in tracks[run].get(obs['track_id'], []) if f[0] == obs['offset_ms']), None)
                if frame is None:
                    continue
                box = [frame[1] * video['width'], frame[2] * video['height'],
                       frame[3] * video['width'], frame[4] * video['height']]
                overlap = iou(j['bbox_xyxy'], box)
                if overlap >= 0.5:
                    item['candidates'].append({'run_id': run, 'track_id': obs['track_id'],
                        'evidence_id': obs['evidence_id'], 'offset_ms': obs['offset_ms'],
                        'delta_ms': delta, 'iou': round(overlap, 4)})
            item['candidates'].sort(key=lambda c: (abs(c['delta_ms']), -c['iou']))
            if item['candidates']:
                item['status'] = 'needs_review'
        result.append(item)
    return result


def write_review(items, gold, library, source_root, output):
    judgments = {j['judgment_id']: j for j in gold['judgments']}
    queries = {q['query_id']: q for q in gold['queries']}
    panels = []
    for item in sorted(items, key=lambda x: not any(c['delta_ms'] == 0 for c in x['candidates'])):
        if not item['candidates']:
            continue
        j = judgments[item['judgment_id']]
        src = os.path.relpath(source_root / j['evidence_image'], output.parent)
        cards = []
        for c in item['candidates']:
            crop = os.path.relpath(library / 'runs' / c['run_id'] / (c['evidence_id'] + '.jpg'), output.parent)
            preview = os.path.relpath(library / 'runs' / c['run_id'] / (c['evidence_id'] + '.preview.jpg'), output.parent)
            payload = html.escape(json.dumps({'judgment_id': j['judgment_id'], 'video_id': j['video_id'],
                'status': 'confirmed', 'reviewed_by': 'human', **{k: c[k] for k in ('run_id', 'track_id', 'evidence_id', 'offset_ms')}}, ensure_ascii=False), quote=True)
            action = ('<button type="button" class="yes" onclick="choose(this,\'confirmed\')">✓ Cùng người, đúng mốc</button>'
                      if c['delta_ms'] == 0 else
                      '<button type="button" class="later" onclick="choose(this,\'different_time\')">Cùng người, nhưng khác mốc</button>')
            cards.append(f'<div class="candidate" data-payload="{payload}"><strong>Ảnh hệ thống</strong><br>'
                         f'<img src="{html.escape(crop, quote=True)}" alt="Crop hệ thống"><p>'
                         f'{"Cùng mốc" if c["delta_ms"] == 0 else "Lệch mốc " + str(c["delta_ms"]) + " ms"} · IoU {c["iou"]}</p>{action}'
                         '<button type="button" onclick="choose(this,\'rejected\')">✕ Không cùng người</button>'
                         '<button type="button" onclick="choose(this,\'uncertain\')">? Chưa chắc</button>'
                         f'<details><summary>Xem toàn cảnh và khung phát hiện</summary><img src="{html.escape(preview, quote=True)}" alt="Toàn cảnh khung phát hiện"></details></div>')
        panels.append(f'<section data-id="{html.escape(j["judgment_id"])}"><h2>{html.escape(j["judgment_id"])} · {html.escape(queries[j["query_id"]]["query"])}</h2>'
                      f'<p>{html.escape(j["video_id"])} · {j["offset_ms"]} ms · nhãn {html.escape(j["overall_status"])}</p>'
                      f'<p class="state">Chưa chọn</p><div class="grid"><div class="reference"><strong>Ảnh gold</strong><br><img src="{html.escape(src, quote=True)}" alt="Ảnh tham chiếu"></div>{"".join(cards)}</div></section>')
    output.write_text('''<!doctype html><html lang="vi"><meta charset="utf-8"><title>Duyệt ánh xạ golden v4</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{font:17px/1.5 system-ui;color:#142634;background:#f3f6f8;margin:0}main{max-width:1180px;margin:auto;padding:20px}header{background:white;position:sticky;top:0;z-index:2;padding:12px 20px;border-bottom:1px solid #ccd7de;display:flex;gap:16px;align-items:center;flex-wrap:wrap}section{background:white;border:1px solid #d2dfe6;border-radius:12px;margin:20px 0;padding:20px}.grid{display:flex;gap:18px;flex-wrap:wrap;align-items:start}.candidate,.reference{border:1px solid #cad8e0;border-radius:10px;padding:14px;max-width:420px;flex:1 1 280px}.candidate.selected{border:3px solid #146a54}img{max-width:100%;max-height:350px;object-fit:contain}button{display:block;width:100%;min-height:48px;margin:8px 0;padding:10px 16px;font:inherit;font-weight:650;border:2px solid #315b71;border-radius:8px;background:#fff;color:#173c50;cursor:pointer}button:hover,button:focus-visible{background:#deeff6;outline:3px solid #e3b533}.yes{background:#116f55;color:white;border-color:#116f55}.later{background:#fff2d1;border-color:#9b6612}header button{width:auto;margin:0}.state{font-weight:700;color:#146a54}textarea{width:100%;height:160px}details{margin:16px 0}</style>
<header><strong id="count">Đã chọn 0</strong><button class="yes" type="button" onclick="save()">Tải kết quả duyệt</button><a href="#huong-dan">Hướng dẫn</a></header><main><h1>Duyệt ánh xạ ảnh</h1><div id="huong-dan"><p>So sánh ảnh gold với ảnh hệ thống, rồi bấm một nút lớn dưới ảnh hệ thống. Bạn có thể đổi lựa chọn bằng cách bấm lại. Trang lưu tiến độ trong trình duyệt này.</p><p><strong>Cùng mốc:</strong> chỉ xác nhận khi chắc chắn cùng người. <strong>Lệch mốc:</strong> vẫn có thể đánh dấu cùng người hoặc chưa chắc; trường hợp này chưa được dùng làm nhãn tại mốc mới.</p><p>Cuối cùng bấm <strong>Tải kết quả duyệt</strong>. Nếu trình duyệt không tải được, mở phần sao chép bên dưới và gửi nội dung đó.</p></div><details><summary>Không tải được? Xem và sao chép JSON</summary><textarea id="export" readonly aria-label="Kết quả JSON"></textarea><button type="button" onclick="copyResult()">Sao chép kết quả</button></details>''' + ''.join(panels) + '''</main>
<script>
const key='golden-v4-mapping-review-v2';let choices={};try{choices=JSON.parse(localStorage.getItem(key)||'{}')}catch(e){}
function refresh(){let n=0;document.querySelectorAll('section[data-id]').forEach(s=>{const c=choices[s.dataset.id];s.querySelectorAll('.candidate').forEach(x=>x.classList.toggle('selected',!!c&&JSON.parse(x.dataset.payload).evidence_id===c.evidence_id));s.querySelector('.state').textContent=c?({confirmed:'Đã chọn: cùng người, đúng mốc',different_time:'Đã chọn: cùng người nhưng lệch mốc',rejected:'Đã chọn: không cùng người',uncertain:'Đã chọn: chưa chắc'}[c.status]):'Chưa chọn';if(c)n++});document.getElementById('count').textContent='Đã chọn '+n+' / '+document.querySelectorAll('section[data-id]').length;document.getElementById('export').value=JSON.stringify(Object.values(choices),null,2)}
function choose(button,status){const card=button.closest('.candidate'), item=JSON.parse(card.dataset.payload);item.status=status;choices[item.judgment_id]=item;try{localStorage.setItem(key,JSON.stringify(choices))}catch(e){}refresh()}
function save(){refresh();const u=URL.createObjectURL(new Blob([document.getElementById('export').value],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='mappings-reviewed.json';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),10000)}
async function copyResult(){refresh();const t=document.getElementById('export');t.focus();t.select();try{await navigator.clipboard.writeText(t.value)}catch(e){document.execCommand('copy')}}refresh();</script></html>''', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('gold', type=Path)
    parser.add_argument('library', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--review-html', type=Path)
    parser.add_argument('--source-root', type=Path)
    args = parser.parse_args()
    gold = json.loads(args.gold.read_text())
    items = candidates(gold, args.library)
    args.output.write_text(json.dumps(items,
                                      ensure_ascii=False, indent=2) + '\n')
    if args.review_html:
        if not args.source_root:
            parser.error('--review-html requires --source-root')
        write_review(items, gold, args.library, args.source_root, args.review_html)
