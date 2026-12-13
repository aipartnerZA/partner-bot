#!/usr/bin/env python3
"""Deterministic MCP stdio server used by the computer-use unit tests.

It implements just enough of cua-driver's surface to exercise the real MCP client,
driver adapter, service, policy, verifier, and audit layers without a desktop.
"""

from __future__ import annotations

import json
import os
import sys
import time

WINDOWS = [
    {
        "pid": 100,
        "window_id": 10,
        "title": "Fake Editor",
        "app_name": "fake-editor",
        "bounds": {"x": 0, "y": 0, "width": 400, "height": 300},
    }
]

ELEMENTS = [
    {
        "element_index": 0,
        "element_token": "e0",
        "role": "text",
        "label": "Name",
        "value": "",
        "actions": ["set-value"],
        "enabled": True,
    },
    {
        "element_index": 1,
        "element_token": "e1",
        "role": "button",
        "label": "Save",
        "value": None,
        "actions": ["click"],
        "enabled": True,
    },
    {
        "element_index": 2,
        "element_token": "bg-fail",
        "role": "button",
        "label": "Unstable",
        "value": None,
        "actions": ["click"],
        "enabled": True,
    },
]

STATE = {
    "snapshot": 0,
    "clicked": [],
    "keys": [],
    "launched": [],
}


def ok(data: dict) -> dict:
    return {
        "content": [{"type": "text", "text": json.dumps(data)}],
        "structuredContent": data,
        "isError": False,
    }


def error(text: str) -> dict:
    return {
        "content": [{"type": "text", "text": text}],
        "isError": True,
    }


def current_elements(snapshot_id: str) -> list[dict]:
    out = []
    for i, element in enumerate(ELEMENTS):
        item = dict(element)
        # ``bg-fail`` is a stable sentinel used to exercise the driver's
        # background-refusal mapping; everything else gets a per-snapshot token.
        if item["element_token"] != "bg-fail":
            item["element_token"] = f"{snapshot_id}:{i}"
        item["element_index"] = i
        out.append(item)
    return out


def call_tool(name: str, arguments: dict):
    if name == "list_windows":
        return ok({"windows": WINDOWS})
    if name == "list_apps":
        return ok({"apps": [{"name": "fake-editor", "running": True}]})
    if name == "get_window_state":
        if not WINDOWS:
            return error("no windows")
        STATE["snapshot"] += 1
        snapshot_id = f"s{STATE['snapshot']:08x}"
        elements = current_elements(snapshot_id)
        query = str(arguments.get("query") or "").lower()
        if query:
            elements = [
                e
                for e in elements
                if query in str(e.get("label", "")).lower()
                or query in str(e.get("value", "")).lower()
            ]
        return ok(
            {
                "pid": arguments.get("pid", WINDOWS[0]["pid"]),
                "window_id": arguments.get("window_id", WINDOWS[0]["window_id"]),
                "window_title": WINDOWS[0]["title"],
                "app_name": WINDOWS[0]["app_name"],
                "elements": elements,
                "elements_complete": True,
                "truncated": False,
                "snapshot_id": snapshot_id,
            }
        )
    if name == "click":
        token = str(arguments.get("element_token") or "")
        if token == "bg-fail":
            return error("background_unavailable: toolkit refused synthetic background input")
        STATE["clicked"].append(token)
        for e in ELEMENTS:
            if e["element_token"] == "e1" or e["role"] == "button":
                if token.endswith(":1") or token == "e1":
                    e["label"] = "Saved"
        return ok({"clicked": token, "delivery": arguments.get("delivery_mode", "background")})
    if name == "set_value":
        token = str(arguments.get("element_token") or "")
        value = str(arguments.get("value") or "")
        for i, e in enumerate(ELEMENTS):
            if e["role"] == "text" and (token.endswith(f":{i}") or token == e["element_token"]):
                e["value"] = value
                e["label"] = value
                return ok({"element_token": token, "value": value})
        return error(f"element {token!r} not found")
    if name == "type_text":
        token = str(arguments.get("element_token") or "")
        text = str(arguments.get("text") or "")
        for i, e in enumerate(ELEMENTS):
            if e["role"] == "text" and (token.endswith(f":{i}") or token == e["element_token"]):
                e["value"] = (e.get("value") or "") + text
                e["label"] = e["value"]
                return ok({"element_token": token, "value": e["value"]})
        return error(f"element {token!r} not found")
    if name == "press_key":
        STATE["keys"].append(arguments)
        return ok({"key": arguments.get("key", "")})
    if name == "scroll":
        return ok({"direction": arguments.get("direction", "down")})
    if name == "launch_app":
        app = str(arguments.get("name") or "app")
        pid = 200 + len(STATE["launched"])
        window = {
            "pid": pid,
            "window_id": 20 + len(STATE["launched"]),
            "title": f"{app} window",
            "app_name": app,
        }
        STATE["launched"].append(app)
        WINDOWS.append(window)
        return ok({"launched": app, "pid": pid})
    if name == "kill_app":
        pid = int(arguments.get("pid") or 0)
        WINDOWS[:] = [w for w in WINDOWS if w["pid"] != pid]
        return ok({"killed": pid})
    if name == "health_report":
        return ok({"status": "ok"})
    if name == "__crash__":
        os._exit(3)
    if name == "__sleep__":
        time.sleep(float(arguments.get("seconds") or 1))
        return ok({"slept": True})
    return error(f"unknown tool {name!r}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        method = message.get("method")
        request_id = message.get("id")
        if method == "initialize":
            response = {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fake-cua-driver", "version": "0.0.1"},
            }
        elif method == "tools/list":
            response = {
                "tools": [
                    {"name": name, "description": name, "inputSchema": {}}
                    for name in (
                        "list_windows",
                        "list_apps",
                        "get_window_state",
                        "click",
                        "set_value",
                        "type_text",
                        "press_key",
                        "scroll",
                        "launch_app",
                        "kill_app",
                        "health_report",
                    )
                ]
            }
        elif method == "tools/call":
            params = message.get("params") or {}
            response = call_tool(
                str(params.get("name") or ""),
                params.get("arguments") or {},
            )
        elif method == "notifications/initialized":
            continue
        else:
            response = {"error": {"code": -32601, "message": f"unknown method {method}"}}

        if request_id is None:
            continue
        out = {"jsonrpc": "2.0", "id": request_id, "result": response}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
