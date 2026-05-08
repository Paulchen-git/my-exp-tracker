import json
from typing import Any
from urllib import request

def send_request(tracker_url: str, method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        
        headers = {}
        data = None

        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        
        req = request.Request(
            f"{tracker_url}/{endpoint}",
            data=data,
            method=method,
            headers=headers,
        )
        with request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))