#!/usr/bin/env python3
"""Create a blinded review pool from completed benchmark rows."""
import argparse
import html
import json
import os
import random
import sqlite3
from pathlib import Path


def build(rows, manifest, library, output, seed, top_k, full_only=False, excluded=None):
    cases = {c['id']: c for c in manifest['cases']}
    with sqlite3.connect((library / 'library.sqlite3').resolve().as_uri() + '?mode=ro', uri=True) as db:
        lookup = {e: r for e, r in db.execute('select evidence_id,run_id from observations')}
    unique = {}
    for row in rows:
        if row.get('error'):
            continue
        case = cases[row['case_id']]
        for card in row['results'][:top_k]:
            if full_only and (not card['condition_count'] or card['matched_count'] != card['condition_count']):
                continue
            key = (row['case_id'], card['evidence_id'])
            if excluded and key in excluded:
                continue
            unique[key] = {'case_id': row['case_id'], 'query': case['query'],
                           'clip_id': case['clip_id'], 'evidence_id': card['evidence_id'],
                           'offset_ms': card['offset_ms'], 'run_id': lookup[card['evidence_id']]}
    items = list(unique.values())
    random.Random(seed).shuffle(items)
    panels = []
    for n, item in enumerate(items, 1):
        base = library / 'runs' / item['run_id'] / item['evidence_id']
        crop = os.path.relpath(Path(str(base) + '.jpg'), output.parent)
        preview = os.path.relpath(Path(str(base) + '.preview.jpg'), output.parent)
        payload = html.escape(json.dumps({k: item[k] for k in ('case_id', 'clip_id', 'evidence_id', 'run_id', 'offset_ms')}), quote=True)
        options = ''.join(f'<button type="button" data-item="{payload}" onclick="choose(this,\'{v}\')">{label}</button> '
                          for v, label in [('match', 'Khớp đủ'), ('mismatch', 'Không khớp đủ'), ('unknown', 'Không rõ')])
        panels.append(f'<section data-key="{html.escape(item["case_id"] + "|" + item["evidence_id"], quote=True)}"><h2>Thẻ {n}</h2><p>{html.escape(item["query"])} · {html.escape(item["clip_id"])} · {item["offset_ms"]} ms</p>'
                      f'<div><img src="{html.escape(crop, quote=True)}"><img src="{html.escape(preview, quote=True)}"></div><p class="state">Chưa chấm</p><div class="buttons">{options}</div></section>')
    output.write_text('''<!doctype html><html lang="vi"><meta charset="utf-8"><title>Duyệt pool benchmark</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{font:17px/1.5 system-ui;color:#142634;background:#f3f6f8;margin:0}main{max-width:1100px;margin:auto;padding:20px}header{position:sticky;top:0;background:white;border-bottom:1px solid #ccd7de;padding:12px;display:flex;gap:20px;align-items:center}section{background:white;border:1px solid #ccd7de;border-radius:12px;padding:20px;margin:20px 0}img{max-width:46%;max-height:350px;margin-right:12px}button{min-height:48px;padding:12px 18px;font:inherit;font-weight:650;background:white;color:#173c50;border:2px solid #315b71;border-radius:8px;cursor:pointer}.buttons{display:flex;gap:10px;flex-wrap:wrap}button:hover,button:focus-visible{background:#deeff6;outline:3px solid #e3b533}.state{color:#146a54;font-weight:700}textarea{width:100%;height:160px}</style>
<header><strong id="count">Đã chấm 0</strong><button type="button" onclick="save()">Tải nhãn pool</button></header><main><h1>Duyệt pool kết quả</h1><p>Phương pháp được ẩn. Chấm theo ảnh tại đúng mốc và toàn bộ yêu cầu của câu; chọn không rõ nếu ảnh không đủ bằng chứng. Nếu câu yêu cầu hành động, quan hệ, diễn biến hoặc phạm vi không thể kiểm tra từ một ảnh, chọn không rõ. Có thể bỏ qua thẻ chưa chắc chắn; thẻ chưa chọn vẫn là unjudged. Tiến độ được lưu trong trình duyệt này.</p><details><summary>Không tải được? Xem và sao chép JSON</summary><textarea id="export" readonly></textarea><button onclick="copyResult()">Sao chép kết quả</button></details>''' + ''.join(panels) + '''</main>
<script>const key='golden-v4-pool-review-v1';let choices={};try{choices=JSON.parse(localStorage.getItem(key)||'{}')}catch(e){}
function refresh(){let n=0;document.querySelectorAll('section[data-key]').forEach(s=>{let x=choices[s.dataset.key];s.querySelector('.state').textContent=x?({match:'Đã chọn: khớp đủ',mismatch:'Đã chọn: không khớp đủ',unknown:'Đã chọn: không rõ'}[x.status]):'Chưa chấm';if(x)n++});document.getElementById('count').textContent='Đã chấm '+n+' / '+document.querySelectorAll('section[data-key]').length;document.getElementById('export').value=JSON.stringify(Object.values(choices),null,2)}
function choose(b,status){let x=JSON.parse(b.dataset.item);x.status=status;x.reviewed_by='human';choices[x.case_id+'|'+x.evidence_id]=x;try{localStorage.setItem(key,JSON.stringify(choices))}catch(e){}refresh()}
function save(){refresh();const u=URL.createObjectURL(new Blob([document.getElementById('export').value],{type:'application/json'}));const e=document.createElement('a');e.href=u;e.download='pool-reviewed.json';document.body.appendChild(e);e.click();e.remove();setTimeout(()=>URL.revokeObjectURL(u),10000)}async function copyResult(){refresh();let t=document.getElementById('export');t.focus();t.select();try{await navigator.clipboard.writeText(t.value)}catch(e){document.execCommand('copy')}}refresh()</script></html>''', encoding='utf-8')
    return len(items)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('rows', type=Path); parser.add_argument('manifest', type=Path)
    parser.add_argument('library', type=Path); parser.add_argument('output', type=Path)
    parser.add_argument('--seed', type=int, default=20261206); parser.add_argument('--top-k', type=int, default=5)
    parser.add_argument('--full-only', action='store_true', help='Prioritize cards ever reported as a full match')
    parser.add_argument('--exclude-reviewed', type=Path, help='Exclude query–evidence pairs already reviewed')
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.rows.read_text().splitlines() if line]
    excluded = {(x['case_id'], x['evidence_id']) for x in json.loads(args.exclude_reviewed.read_text())} if args.exclude_reviewed else set()
    print(build(rows, json.loads(args.manifest.read_text()), args.library, args.output, args.seed, args.top_k, args.full_only, excluded))
