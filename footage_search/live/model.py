"""Live-only Ollama adapter with bounded requests; archive defaults stay unchanged."""
from __future__ import annotations

import json
import os
from time import monotonic
from urllib.error import URLError
from urllib.request import Request, urlopen

from footage_search.models import ModelError, Ollama
from footage_search.tracing import record_model


class LiveOllama(Ollama):
    def __init__(self, timeout=None):
        super().__init__()
        self.timeout=float(timeout if timeout is not None else os.environ.get("LIVE_MODEL_TIMEOUT_SECONDS","30"))

    def chat(self, system, prompt, schema, images=(), *, raw=False):
        body={"model":self.model if images else self.text_model,"stream":False,"think":False,
              "options":{"temperature":0,"num_ctx":4096},
              "messages":[{"role":"system","content":system},
                          {"role":"user","content":prompt,**({"images":list(images)} if images else {})}]}
        if schema is None:
            # A live free-text caption is at most three short sentences.
            # Bound repeated output so one crop cannot stall the camera queue.
            body["options"]["num_predict"]=96 if images and not raw else 160
        else:
            body["format"]=schema
            if images and "target_confirmed" in schema.get("properties", {}):
                # A short verdict must fit in one answer. Malformed or
                # truncated JSON is handled as unavailable, never a match.
                body["options"]["num_predict"]=128
        request=Request(self.url+"/api/chat",data=json.dumps(body).encode(),
                        headers={"Content-Type":"application/json"})
        started=monotonic(); reply=None; failed=False
        try:
            with urlopen(request,timeout=self.timeout) as response:
                reply=json.load(response)
            message=reply["message"]["content"]
            if raw and isinstance(message,str):
                return message
            if schema is None and isinstance(message,str):
                if reply.get("done_reason")=="length" and "." in message:
                    message=message.rsplit(".",1)[0]+"."
                return message
            result=json.loads(message)
            if not isinstance(result,dict):
                raise ValueError("Expected JSON object")
            return result
        except (URLError,OSError,ValueError,KeyError) as exc:
            failed=True
            raise ModelError(f"Live model request timed out or failed ({self.timeout:g}s).") from exc
        finally:
            record_model(body["model"],reply,monotonic()-started,failed=failed)
