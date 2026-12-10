#!/usr/bin/env python3
"""Prepare human review of paired query criteria and build controlled cases."""
import argparse
import html
import json
from pathlib import Path


def review_page(proposals, output):
    panels = []
    for q in proposals:
        if not q['parser_variants']:
            continue
        suggestion = json.dumps(q['parser_variants'][0]['criteria'], ensure_ascii=False, indent=2)
        panels.append(f'<section data-id="{html.escape(q["query_id"])}"><h2>{html.escape(q["query_id"])} · {html.escape(q["query"])}</h2>'
                      f'<p>Điều kiện tham khảo: {html.escape(", ".join(q["gold_conditions"]))}</p>'
                      f'<p>Đề xuất xử lý chưa duyệt: {html.escape(str(q.get("expected_handling_proposed") or "chưa phân loại"))}</p>'
                      '<label>Điều kiện Việt–Anh (mảng các cặp)<textarea>' + html.escape(suggestion) + '</textarea></label>'
                      '<div class="actions"><button onclick="choose(this,\'supported\')">Dùng các điều kiện này</button>'
                      '<button onclick="choose(this,\'needs_clarification\')">Cần làm rõ / không dùng</button></div><p class="state">Chưa duyệt</p></section>')
    output.write_text('''<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Duyệt điều kiện truy vấn</title>
<style>body{font:17px/1.5 system-ui;background:#f3f6f8;color:#142634;margin:0}header{position:sticky;top:0;background:white;border-bottom:1px solid #ccd7de;padding:12px;display:flex;gap:20px;align-items:center}main{max-width:1000px;margin:auto;padding:20px}section{background:white;border:1px solid #ccd7de;border-radius:12px;padding:20px;margin:20px 0}textarea{display:block;width:100%;min-height:110px;font:15px/1.5 monospace}button{min-height:48px;padding:10px 16px;font:inherit;border:2px solid #315b71;border-radius:8px;background:white;cursor:pointer}.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}.state{font-weight:bold;color:#146a54}</style>
<header><strong id="count"></strong><button onclick="save()">Tải kết quả duyệt</button></header><main><h1>Duyệt điều kiện Việt–Anh</h1><p>Mỗi cặp gồm điều kiện tiếng Việt và bản dịch tiếng Anh. Chỉ chọn “Dùng” nếu câu thực sự là tìm ngoại hình tại cùng một thời điểm và mọi cặp giữ đúng nghĩa. Có thể sửa chữ trong ô; giữ nguyên cú pháp JSON. Nếu cần phạm vi, hành động, quan hệ hay chưa chắc, chọn “Cần làm rõ / không dùng”.</p>
<details><summary>Không tải được? Sao chép JSON tại đây</summary><textarea id="export" readonly></textarea><button onclick="copyResult()">Sao chép</button></details>''' + ''.join(panels) + '''</main>
<script>const key='golden-v4-criteria-v1';let choices={};try{choices=JSON.parse(localStorage.getItem(key)||'{}')}catch(e){}
function refresh(){let n=0;document.querySelectorAll('section').forEach(s=>{const v=choices[s.dataset.id];s.querySelector('.state').textContent=v?'Đã duyệt: '+(v.handling==='supported'?'Dùng điều kiện':'Cần làm rõ / không dùng'):'Chưa duyệt';if(v){n++;s.querySelector('textarea').value=JSON.stringify(v.criteria,null,2)}});document.getElementById('count').textContent='Đã duyệt '+n+' / '+document.querySelectorAll('section').length;document.getElementById('export').value=JSON.stringify(Object.values(choices),null,2)}
function choose(b,handling){const s=b.closest('section');let criteria;try{criteria=JSON.parse(s.querySelector('textarea').value);if(!Array.isArray(criteria)||!criteria.length||criteria.some(x=>!Array.isArray(x)||x.length!==2||x.some(y=>typeof y!=='string'||!y.trim())))throw Error()}catch(e){alert('Vui lòng nhập JSON gồm ít nhất một cặp chuỗi Việt–Anh hợp lệ.');return}choices[s.dataset.id]={query_id:s.dataset.id,criteria,handling,reviewed_by:'human'};try{localStorage.setItem(key,JSON.stringify(choices))}catch(e){}refresh()}
function save(){const t=document.getElementById('export');const u=URL.createObjectURL(new Blob([t.value],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='criteria-reviewed.json';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),10000)}async function copyResult(){let t=document.getElementById('export');t.focus();t.select();try{await navigator.clipboard.writeText(t.value)}catch(e){document.execCommand('copy')}}refresh()</script></html>''', encoding='utf-8')


def controlled_manifest(manifest, reviewed):
    approved = {}
    for item in reviewed:
        if item['query_id'] in approved or not item.get('reviewed_by'):
            raise ValueError('Duplicate or unreviewed query')
        criteria = item.get('criteria')
        if not isinstance(criteria, list) or not criteria or any(not isinstance(pair, list) or len(pair) != 2 or any(not isinstance(s, str) or not s.strip() for s in pair) for pair in criteria):
            raise ValueError('Invalid paired criteria')
        if item['handling'] not in ('supported', 'needs_clarification'):
            raise ValueError('Invalid handling')
        approved[item['query_id']] = item
    return {'cases': [{**c, 'criteria': approved[c['id'].split('--', 1)[0]]['criteria']}
                      for c in manifest['cases'] if c['id'].split('--', 1)[0] in approved
                      and approved[c['id'].split('--', 1)[0]]['handling'] == 'supported']}


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('mode', choices=('review', 'manifest'))
    p.add_argument('input', type=Path); p.add_argument('output', type=Path); p.add_argument('--reviewed', type=Path)
    a = p.parse_args(); value = json.loads(a.input.read_text())
    if a.mode == 'review': review_page(value, a.output)
    else:
        if not a.reviewed: p.error('manifest mode requires --reviewed')
        a.output.write_text(json.dumps(controlled_manifest(value, json.loads(a.reviewed.read_text())), ensure_ascii=False, indent=2) + '\n')
