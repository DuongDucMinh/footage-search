"""Re-run local detector on a stopped live session into a separate tracking revision."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from footage_search.live.local import LiveRemote
from footage_search.worker import detector_device


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session',required=True)
    parser.add_argument('--evidence-json',required=True,help='local JSON list of published evidence IDs')
    parser.add_argument('--rate',type=float,default=5)
    args=parser.parse_args()
    if not 3 <= args.rate <= 6:raise ValueError('rate must be between 3 and 6 Hz')
    import cv2
    import numpy as np
    from imageio_ffmpeg import get_ffmpeg_exe
    from ultralytics import YOLO
    remote=LiveRemote(os.environ.get('LIVE_BACKEND_URL','http://127.0.0.1:18771'),token=os.environ.get('LIVE_BACKEND_TOKEN'),timeout=120)
    prefix=f'/api/live/sessions/{args.session}'
    status=remote.request('GET',prefix)
    if status['status'] not in {'stopped','stopped_partial'}:raise ValueError('session must be stopped')
    manifest=remote.request('GET',prefix+'/video/manifest',timeout=120)
    generation=uuid4().hex
    print(json.dumps({'session':args.session,'generation':generation,'phase':'download'},ensure_ascii=False),flush=True)
    with tempfile.TemporaryDirectory(prefix='footage-tracking-backfill-') as temp:
        path=Path(temp)/'source.mp4'
        response=remote.open_video(manifest['url'])
        try:
            with path.open('wb') as out:
                while block:=response.read(1024*1024):out.write(block)
        finally:response.close()
        if path.stat().st_size!=manifest['size']:raise ValueError('downloaded snapshot has wrong size')
        video=cv2.VideoCapture(str(path))
        if not video.isOpened():raise ValueError('cannot read video')
        width=int(video.get(cv2.CAP_PROP_FRAME_WIDTH));height=int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
        video.release()
        if width<=0 or height<=0:raise ValueError('cannot determine video dimensions')
        # Decode at a fixed time-based rate. Some legacy MP4 segments report
        # 1000 FPS despite real frames being irregularly timed.
        decoder=subprocess.Popen([get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-i',str(path),
                                  '-vf',f'fps={args.rate}','-f','rawvideo','-pix_fmt','bgr24','pipe:1'],
                                 stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        model=YOLO(os.environ.get('FOOTAGE_DETECTOR','models/yolo11n.pt'))
        device=detector_device();index=0;seq=0;pending=None
        def send(batch,final=False):
            batch.update(generation_id=generation,batch_seq=batch['seq'],kind='backfill',final=final)
            batch.pop('seq')
            return remote.request('POST',f'/internal/live/sessions/{args.session}/track-batches',batch,timeout=120)
        try:
            while True:
                raw=decoder.stdout.read(width*height*3)
                if not raw:break
                if len(raw)!=width*height*3:raise ValueError('partial decoded frame')
                frame=np.frombuffer(raw,dtype=np.uint8).reshape(height,width,3)
                timestamp=round(index*1000/args.rate);index+=1
                bucket=timestamp//1000*1000
                if pending is not None and pending['start_ms']!=bucket:
                    send(pending);seq+=1;pending=None
                if pending is None:pending={'seq':seq,'start_ms':bucket,'through_ms':timestamp,'samples':[]}
                pending['through_ms']=timestamp
                result=model.track(frame,persist=True,tracker='bytetrack.yaml',classes=[0],device=device,verbose=False)[0]
                if result.boxes.id is None:continue
                h,w=frame.shape[:2]
                ids=result.boxes.id.int().cpu().tolist();boxes=result.boxes.xyxy.cpu().tolist()
                for raw,box in sorted(zip(ids,boxes)):
                    x1,y1,x2,y2=box
                    coords=[round(max(0,min(1,v/s))*65535) for v,s in zip((x1,y1,x2,y2),(w,h,w,h))]
                    if coords[2]>coords[0] and coords[3]>coords[1]:pending['samples'].append([timestamp,int(raw),*coords])
                if index%150==0:print(json.dumps({'phase':'detect','offset_ms':timestamp}),flush=True)
            decoder.wait(timeout=15)
            if decoder.returncode != 0:raise ValueError('video decode failed before end')
            if pending is None:raise ValueError('no sampled frames')
            final=send(pending,True)
        finally:
            decoder.stdout.close()
            if decoder.poll() is None:decoder.terminate()
            decoder.wait(timeout=15)
        evidence_ids=json.loads(Path(args.evidence_json).read_text())
        mapping=remote.request('POST',f'/internal/live/sessions/{args.session}/tracking-backfill-map',
                               {'generation_id':generation,'evidence_ids':evidence_ids,'legacy_recheck':True},timeout=120)
        print(json.dumps({'phase':'complete','session':args.session,'generation':generation,
                          'track_version':final.get('track_version'),'mapping':mapping,
                          'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest()},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
