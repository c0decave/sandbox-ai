#!/usr/bin/env python3
"""Minimal MCP test server (stdio, standard library only).

Tools:
  list_directory(path="/work")  entries with type and size
  version()                     server version and the environment it runs in,
                                showing that it is confined in its own sandbox

Started by `--mcp demo`; useful to check the MCP plumbing end to end.
"""
import json
import os
from pathlib import Path
import platform
import socket
import sys

VERSION = "1.0.0"
SERVER_INFO = {"name": "sandbox-ai-demo", "version": VERSION}
# The MCP revisions this server answers (docs/design/mcp-protocol-2026.md): the handshake era (initialize: the
# client's version when it is one of these, else the newest) and 2026-07-28, stateless (the version and the client's
# capabilities in each request's params._meta; server/discover). The same lines in mcp_demo.py, agent_mcp.py,
# team_board.py, bridge.py and browser_mcp.py (each runs alone; tests/test_mcp_own_servers_revisions.py holds them
# equal).
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MODERN = ("2026-07-28",)
PROTOCOL = LEGACY[0]
META = "io.modelcontextprotocol/"


def negotiated(params):
    """The version of an initialize with PARAMS: the client's when this server knows it, else its newest."""
    asked = params.get("protocolVersion")
    return asked if asked in LEGACY else PROTOCOL


def modern_request(method, params):
    """Whether a request is of 2026-07-28 or later: its version in params._meta (server/discover always is)."""
    meta = params.get("_meta")
    return method == "server/discover" or (method != "initialize" and isinstance(meta, dict)
                                           and META + "protocolVersion" in meta)


def modern_error(params):
    """The JSON-RPC error for a 2026-07-28 request this server cannot serve, or None: its _meta must name the version
    and the client's capabilities (-32602), the version one this server speaks (-32022, with the versions it does)."""
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    version = meta.get(META + "protocolVersion")
    if not isinstance(version, str) or not isinstance(meta.get(META + "clientCapabilities"), dict):
        return {"code": -32602, "message": "Invalid params: a request of MCP 2026-07-28 names its protocolVersion and "
                                           "clientCapabilities in params._meta"}
    if version not in MODERN:
        return {"code": -32022, "message": "Unsupported protocol version",
                "data": {"supported": [*MODERN, *LEGACY], "requested": version[:40]}}
    return None


def modern_result(method, result, server_info, ttl_ms):
    """RESULT of a 2026-07-28 request: its resultType, the server's identity in _meta, the caching hints of a list."""
    result = {"resultType": "complete", **result, "_meta": {META + "serverInfo": server_info}}
    if method in ("tools/list", "server/discover"):
        result.update(ttlMs=ttl_ms, cacheScope="private")
    return result


TOOLS = [
    {"name": "list_directory", "description": "List a directory inside the MCP server's sandbox.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "description": "Default: /work"}}}},
    {"name": "version", "description": "Server version and the sandbox environment it runs in.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def list_directory(path):
    entries = []
    for entry in sorted(os.scandir(path), key=lambda e: e.name):
        if entry.is_symlink():
            kind, size = "symlink", None
        elif entry.is_dir():
            kind, size = "directory", None
        else:
            kind, size = "file", entry.stat().st_size
        entries.append({"name": entry.name, "type": kind, "size": size})
    return {"path": str(path), "entries": entries}


def status_field(name):
    for line in Path("/proc/self/status").read_text().splitlines():
        key, _, value = line.partition(":")
        if key == name:
            return value.strip()
    return None


def version():
    return {"server": "sandbox-ai-demo", "version": VERSION, "protocol": PROTOCOL, "protocols": [*MODERN, *LEGACY],
            "python": platform.python_version(), "hostname": socket.gethostname(),
            "kernel": platform.release(), "pid_namespace": os.readlink("/proc/self/ns/pid"),
            "uid": os.getuid(), "container": Path("/run/.containerenv").exists(),
            "seccomp": status_field("Seccomp"), "cwd": os.getcwd()}


def call(name, arguments):
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be an object")
    if name == "list_directory":
        path = arguments.get("path") or "/work"
        if not isinstance(path, str):  # an integer would be taken as a file descriptor
            raise ValueError("path must be a string")
        return list_directory(path)
    if name == "version":
        return version()
    raise ValueError(f"Unknown tool: {name}")


def handle(message):
    """One JSON-RPC message in, the reply (or None for notifications) out."""
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    params = message.get("params")
    params = params if isinstance(params, dict) else {}
    modern = modern_request(method, params)
    if modern and modern_error(params):
        return {"jsonrpc": "2.0", "id": ident, "error": modern_error(params)}
    if method == "initialize":
        result = {"protocolVersion": negotiated(params), "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
    elif method == "server/discover":
        result = {"supportedVersions": [*MODERN, *LEGACY], "capabilities": {"tools": {}}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            text, failed = json.dumps(call(params.get("name"), params.get("arguments") or {}), indent=2), False
        except (OSError, ValueError) as exc:
            text, failed = str(exc), True
        result = {"content": [{"type": "text", "text": text}], "isError": failed}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": modern_result(method, result, SERVER_INFO, 3600000)
            if modern else result}


def serve(stdin=sys.stdin, stdout=sys.stdout):
    # stdio transport: one JSON-RPC message per line.
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = handle(message) if isinstance(message, dict) else {
                "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve()
