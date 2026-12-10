#!/usr/bin/env python3
"""Read-only live startup checks: no camera, VM start, inference or writes."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import socket
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def probe(url, *, timeout=4, opener=urlopen):
    try:
        request = Request(url, headers={"Accept": "application/json"})
        with opener(request, timeout=timeout) as response:
            return json.load(response), None
    except HTTPError as exc:
        if exc.code == 404:
            return None, "Cổng có phản hồi nhưng thiếu API; kiểm tra đúng backend và bản source đã triển khai."
        if exc.code in (401, 403):
            return None, "Backend từ chối truy cập; kiểm tra LIVE_BACKEND_TOKEN ở hai phía."
        return None, f"Dịch vụ trả HTTP {exc.code}; kiểm tra log của dịch vụ tương ứng."
    except (TimeoutError, socket.timeout):
        return None, "Kết nối hết thời gian chờ; kiểm tra trạng thái VPS và mở lại tunnel nếu cần."
    except URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return None, "Kết nối hết thời gian chờ; kiểm tra trạng thái VPS và mở lại tunnel nếu cần."
        if isinstance(exc.reason, ConnectionRefusedError):
            return None, "Cổng chưa lắng nghe; kiểm tra tunnel và tiến trình dịch vụ đã được mở thủ công."
        return None, "Không kết nối được; kiểm tra URL, mạng và tunnel của dịch vụ."
    except (ValueError, UnicodeError):
        return None, "Phản hồi không phải JSON hợp lệ; kiểm tra đúng cổng dịch vụ."
    except OSError:
        return None, "Không mở được kết nối; kiểm tra quyền truy cập mạng và tunnel."


def check_backend(url, *, timeout=4, opener=urlopen, token=None):
    if not url:
        return False, "Chưa đặt LIVE_BACKEND_URL. Upload vẫn có thể dùng khi tắt nguồn live."
    if token:
        def authenticated(request, **kwargs):
            request.add_header("Authorization", f"Bearer {token}")
            return opener(request, **kwargs)
        backend_opener = authenticated
    else:
        backend_opener = opener
    data, error = probe(url.rstrip("/") + "/api/live/config", timeout=timeout, opener=backend_opener)
    if error:
        return False, error
    if not isinstance(data, dict) or data.get("role") != "cloud":
        return False, "URL không trỏ tới backend live profile cloud; kiểm tra forward tới cổng 8771."
    if not data.get("enabled"):
        return False, "Backend live đang bị tắt trong cấu hình."
    if data.get("protocol_version") != 2:
        return False, "Backend live cần cập nhật source để hỗ trợ Kho video và tra cứu đa nguồn; làm lại bước đồng bộ trong docs/live-startup.md."
    if data.get("free_bytes", float("inf")) < data.get("min_free_bytes", 0):
        return False, "Kho cloud đã chạm ngưỡng dung lượng dự phòng; chưa nên bắt đầu thu."
    return True, "Backend live có phản hồi, cấu hình cloud hợp lệ."


def check_model(url, model, *, timeout=4, opener=urlopen):
    data, error = probe(url.rstrip("/") + "/api/tags", timeout=timeout, opener=opener)
    if error:
        return False, error
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        return False, "Cổng model không trả danh sách Ollama hợp lệ."
    tags = {item.get("name") for item in data["models"] if isinstance(item, dict)}
    if model not in tags:
        return False, f"Ollama có phản hồi nhưng chưa có tag {model}."
    return True, f"Ollama có tag {model}; chưa gọi inference hoặc kiểm tra chất lượng model."


def main(argv=None):
    parser = argparse.ArgumentParser(description="Kiểm tra live chỉ đọc; không tự bật VM, app, tunnel hoặc camera.")
    parser.add_argument("--backend-url", default=os.environ.get("LIVE_BACKEND_URL"))
    parser.add_argument("--ollama-url", default=os.environ.get("FOOTAGE_OLLAMA_URL", "http://127.0.0.1:11435"))
    parser.add_argument("--model", default=os.environ.get("FOOTAGE_MODEL", "qwen3-vl:2b-instruct"))
    parser.add_argument("--timeout", type=float, default=4)
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout cần lớn hơn 0")
    with ThreadPoolExecutor(max_workers=2) as pool:
        backend = pool.submit(check_backend, args.backend_url, timeout=args.timeout,
                              token=os.environ.get("LIVE_BACKEND_TOKEN"))
        model = pool.submit(check_model, args.ollama_url, args.model, timeout=args.timeout)
        results = [("Live backend", backend.result()), ("Qwen/Ollama", model.result())]
    for label, (ok, message) in results:
        print(f"{'OK' if ok else 'ERROR'} · {label}: {message}")
    print("Chỉ kiểm tra kết nối hiện tại; không có dịch vụ nào được khởi động hoặc dừng.")
    return 0 if all(value[0] for _, value in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
