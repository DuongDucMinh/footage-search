"""Explicit maintenance review of one stored image pair; defaults to dry run."""
from __future__ import annotations

import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from footage_search.live.local import LiveRemote
from footage_search.models import Ollama
from footage_search.worker import _encode_marked_scene


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session",required=True)
    parser.add_argument("--evidence",required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    import cv2
    import numpy as np
    remote=LiveRemote(os.environ.get("LIVE_BACKEND_URL","http://127.0.0.1:8771"),
                      token=os.environ.get("LIVE_BACKEND_TOKEN"))
    prefix=f"/api/live/sessions/{args.session}"
    evidence=remote.request("GET",prefix+f"/evidence/{args.evidence}")
    # The evidence route includes the exact stored bbox at this offset.
    box=next(row["bbox"] for row in evidence["track"] if row["evidence_id"]==args.evidence)
    crop=bytes(remote.request("GET",prefix+f"/images/{args.evidence}/crop"))
    scene=bytes(remote.request("GET",prefix+f"/images/{args.evidence}/scene"))
    frame=cv2.imdecode(np.frombuffer(scene,dtype=np.uint8),cv2.IMREAD_COLOR)
    if frame is None or not box:
        raise ValueError("Stored scene or target bbox unavailable")
    height,width=frame.shape[:2]
    marked=_encode_marked_scene(frame,(box[0]*width,box[1]*height,box[2]*width,box[3]*height),cv2)
    if marked is None:
        raise ValueError("Could not mark target scene")
    model=Ollama()
    review=model.review_upper_body(marked,base64.b64encode(crop).decode())
    payload={**review,"model":model.model,"crop_sha256":sha256(crop).hexdigest(),"scene_sha256":sha256(scene).hexdigest()}
    result={"session":args.session,"evidence":args.evidence,"review":review,"applied":False}
    if args.apply:
        result.update(remote.request("POST",f"/internal/live/sessions/{args.session}/evidence/{args.evidence}/upper-body-review",payload))
        result["applied"]=True
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
