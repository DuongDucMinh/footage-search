"""Review garment facts for one live observation, dry-run unless --apply."""
from __future__ import annotations

import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from footage_search.garment_review import fact_key, garment_fact
from footage_search.live.local import LiveRemote
from footage_search.models import Ollama
from footage_search.worker import _encode_marked_scene


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session',required=True)
    parser.add_argument('--evidence',required=True)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    import cv2
    import numpy as np
    remote=LiveRemote(os.environ.get('LIVE_BACKEND_URL','http://127.0.0.1:8771'),token=os.environ.get('LIVE_BACKEND_TOKEN'))
    prefix=f'/api/live/sessions/{args.session}'
    evidence=remote.request('GET',prefix+f'/evidence/{args.evidence}')
    box=next(row['bbox'] for row in evidence['track'] if row['evidence_id']==args.evidence)
    crop=bytes(remote.request('GET',prefix+f'/images/{args.evidence}/crop'))
    scene=bytes(remote.request('GET',prefix+f'/images/{args.evidence}/scene'))
    frame=cv2.imdecode(np.frombuffer(scene,dtype=np.uint8),cv2.IMREAD_COLOR)
    if frame is None or not box:raise ValueError('scene or target bbox unavailable')
    height,width=frame.shape[:2]
    marked=_encode_marked_scene(frame,(box[0]*width,box[1]*height,box[2]*width,box[3]*height),cv2)
    if not marked:raise ValueError('could not mark scene')
    model=Ollama()
    for fact in evidence.get('facts') or []:
        if not garment_fact(fact):continue
        review=model.review_garment(marked,base64.b64encode(crop).decode(),fact['description'])
        payload={'fact_key':fact_key(fact),'status':review['status'],'reason':review['reason'],
                 'model':model.model,'crop_sha256':sha256(crop).hexdigest(),'scene_sha256':sha256(scene).hexdigest()}
        if args.apply:
            payload['publication']=remote.request('POST',f'/internal/live/sessions/{args.session}/evidence/{args.evidence}/garment-review',payload)
        print(json.dumps({'evidence':args.evidence,'fact':fact['description'],**payload},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
