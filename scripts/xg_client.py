#!/usr/bin/env python3
"""Zero-dependency MCP client for the XGesture Android app service.

Only the Python 3 standard library is used: the transport is plain JSON-RPC
over Streamable HTTP, and responses may come back as JSON or as an SSE stream.

Configuration (environment variables):

    XG_URL    full endpoint, e.g. http://127.0.0.1:18765/mcp  (wins if set)
    XG_PORT   device-side port, used when XG_URL is not set (default 18765)
    XG_TOKEN  Bearer token printed by the XGesture MCP companion app

Typical use on the device loopback (the only reliable channel):

    export XG_PORT=18765
    export XG_TOKEN=...
    python3 xg_client.py status
"""

import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_PORT = "18765"
PROTOCOL_VERSION = "2024-11-05"


def endpoint() -> str:
    url = os.environ.get("XG_URL")
    if url:
        return url
    port = os.environ.get("XG_PORT", DEFAULT_PORT)
    return "http://127.0.0.1:%s/mcp" % port


def token() -> str:
    tok = os.environ.get("XG_TOKEN", "").strip()
    if not tok:
        sys.exit("XG_TOKEN is empty - copy it from the XGesture MCP app (it rotates on restart)")
    return tok


def _post(payload: dict, session_id: str = ""):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(endpoint(), data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json, text/event-stream")
    req.add_header("Authorization", "Bearer " + token())
    if session_id:
        req.add_header("Mcp-Session-Id", session_id)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8", "replace")
        sid = resp.headers.get("Mcp-Session-Id", "") or session_id

    raw = raw.strip()
    if not raw:
        raise RuntimeError("empty response (the service drops connections intermittently - retry)")
    if raw.startswith("{"):
        return json.loads(raw), sid
    # SSE: keep the last data: line that parses as JSON-RPC
    last = None
    for line in raw.splitlines():
        if line.startswith("data:"):
            chunk = line[5:].strip()
            if chunk and chunk != "[DONE]":
                try:
                    last = json.loads(chunk)
                except ValueError:
                    pass
    if last is None:
        raise RuntimeError("unparseable response: %s" % raw[:200])
    return last, sid


def call_tool(name: str, arguments: dict):
    _post({
        "jsonrpc": "2.0", "id": 0, "method": "initialize",
        "params": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                   "clientInfo": {"name": "xg_client", "version": "1"}},
    })
    resp, _ = _post({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    })
    if "error" in resp:
        raise RuntimeError(resp["error"].get("message", str(resp["error"])))
    result = resp.get("result", {})
    if result.get("isError"):
        text = " ".join(c.get("text", "") for c in result.get("content", []))
        raise RuntimeError(text.strip() or "tool error")
    return result.get("structuredContent", result)


USAGE = """\
usage: xg_client.py <command> [args]

  status                      version, accessibility link, session grants
  groups                      setting groups and their item counts
  schema [key ...]            raw schema, or the schema of the given keys
  get [key ...]               current values (no key = everything)
  set key=value [key=value]   patch settings / bindings (value NONE clears)
  actions                     list the 48 actions with labels + availability
  run ACTION_ID               fire one action
  call TOOL '{"json":1}'      call any tool with raw JSON arguments
"""


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(USAGE)
        return 0
    cmd, args = argv[1], argv[2:]

    if cmd == "status":
        data = call_tool("xgesture_status", {})
    elif cmd == "groups":
        data = call_tool("xgesture_list_setting_groups", {})
    elif cmd == "schema":
        data = call_tool("xgesture_settings_schema", {})
        if args:
            props = data.get("properties", {})
            data = {k: props.get(k) for k in args}
    elif cmd == "get":
        data = call_tool("xgesture_get_settings", {"keys": args} if args else {})
    elif cmd == "set":
        if not args:
            sys.exit("set needs at least one key=value")
        changes = {}
        for item in args:
            if "=" not in item:
                sys.exit("bad assignment: %s" % item)
            key, value = item.split("=", 1)
            if value in ("true", "false"):
                changes[key] = value == "true"
            else:
                try:
                    changes[key] = int(value)
                except ValueError:
                    try:
                        changes[key] = float(value)
                    except ValueError:
                        changes[key] = value
        data = call_tool("xgesture_update_settings", {"changes": changes})
    elif cmd == "actions":
        data = call_tool("xgesture_list_actions", {})
    elif cmd == "run":
        if not args:
            sys.exit("run needs an action id")
        data = call_tool("xgesture_run_action", {"action": args[0]})
    elif cmd == "call":
        if len(args) < 1:
            sys.exit("call needs a tool name")
        data = call_tool(args[0], json.loads(args[1]) if len(args) > 1 else {})
    else:
        sys.exit("unknown command: %s\n\n%s" % (cmd, USAGE))

    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            sys.exit("401: token rotated - copy the new one from the app")
        if exc.code == 403:
            sys.exit("403: Host header is not loopback - call it on the device, not through a tunnel")
        sys.exit("HTTP %s" % exc.code)
    except urllib.error.URLError as exc:
        sys.exit("cannot reach %s (%s) - is the MCP service enabled and the port current?"
                 % (endpoint(), exc.reason))
    except RuntimeError as exc:
        sys.exit(str(exc))
