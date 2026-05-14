import json
from typing import Any
from urllib import parse, request

def send_request(tracker_url: str, method: str, endpoint: str, payload: dict | None = None, api_token: str | None = None) -> dict[str, Any]:
        
        headers = {}
        data = None
        url = f"{tracker_url}/{endpoint}"

        # Add authentication token if provided
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"

        if method == "GET" and payload is not None:
            # For GET requests, add parameters to URL as query string
            query_string = parse.urlencode(payload)
            url = f"{url}?{query_string}"
        elif payload is not None:
            # For other methods (POST, PUT, etc.), send payload in body
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        
        req = request.Request(
            url,
            data=data,
            method=method,
            headers=headers,
        )
        with request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))