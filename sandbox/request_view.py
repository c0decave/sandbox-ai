#!/usr/bin/env python3
"""How a recorded request is shown: as recorded, as the agent sent it, or as the proxy forwarded it upstream.

A record of the connection log (connections-*.jsonl) or of the LLM traffic log (llm-traffic-*.jsonl) holds the request
as it went on - the body after the proxy's own steps (the --llm server's sampling parameters, the budget's
stream_options.include_usage, OpenRouter's usage.include, the loop guard's edits) - and sandbox-ai's own fields (run,
rule, verdict, timing, guard decision, ...). Two views leave the rest out:

  sent      the agent's own request: its headers (the logins masked only with redaction on), its body with every change of the proxy
            taken back, and none of sandbox-ai's own fields (VIEW_FIELDS keeps the few that say which request it is)
  upstream  what went on: the body as forwarded, with the proxy's changes named beside it ("proxy_changes") and the
            headers it added or replaced ("proxy_headers": the names and what they did, never a login's value)

The records keep the minimal difference the proxy applied (request.changes, request.header_changes; the traffic
log's "changes") and never a secret value (what the proxy adds is masked in every line a log writes). A record
written before sandbox-ai 0.2.76 keeps none for the connection log: its view says so ("note").

  sandbox-ai logs DIR --connections [--as-sent | --upstream]
  sandbox-ai llm traffic ... --as-sent | --upstream

Pure functions on JSON values: the app and the web interface call them on the records they read.
"""
import copy
import json

MODES = ("recorded", "sent", "upstream")
DEFAULT_MODE = "recorded"
# The fields of a record that say which request it is, kept in the views that leave sandbox-ai's own fields out.
VIEW_FIELDS = ("time", "method", "url", "host_header", "host", "api", "model", "endpoint", "n")
# What in a record of the connection log shows the proxy had a hand in the request (a record without "changes" that
# has one of them cannot say which: an older sandbox-ai, or a change too large to keep).
PROXY_MARKS = ("spend_include_usage", "llm_params", "llm_boost", "llm_params_skipped", "llm_loop", "llm_tools", "llm",
               "llm_translate",
               "api_keys", "token_added")


def check_mode(mode):
    """MODE (None: as recorded) or ValueError."""
    if mode is None:
        return DEFAULT_MODE
    if mode not in MODES:
        raise ValueError(f"the view is one of {', '.join(MODES)}")
    return mode


def split_path(path):
    return str(path).split(".")


def undo(document, changes):
    """A copy of DOCUMENT (a request body as forwarded) with every change of CHANGES ({"field", "from", "to"}: the
    proxy's) taken back: a field it set to its old value ("from"), one it added removed, one it removed put back."""
    result = copy.deepcopy(document)
    for change in reversed([c for c in changes or [] if isinstance(c, dict) and isinstance(c.get("field"), str)]):
        if "from" not in change and "to" not in change:
            continue  # (a note: nothing to take back)
        if change["field"] == "(body)":
            if "from" in change:
                result = copy.deepcopy(change["from"])
            continue
        keys, node = split_path(change["field"]), result
        for key in keys[:-1]:
            nxt = node.get(key) if isinstance(node, dict) else None
            if not isinstance(nxt, dict):
                node = None
                break
            node = nxt
        if not isinstance(node, dict):
            continue
        if "from" in change:
            node[keys[-1]] = copy.deepcopy(change["from"])
        else:
            node.pop(keys[-1], None)
    return result


def body_json(body):
    """(document, key) of a connection record's request "body" whose text is JSON ("text" or the base64 of it), else
    (None, None). A body cut at the log's limit is no JSON: (None, None)."""
    if not isinstance(body, dict) or body.get("truncated") or body.get("same_as"):
        return None, None
    text = body.get("text")
    if not isinstance(text, str):
        return None, None
    try:
        document = json.loads(text)
    except (ValueError, RecursionError):
        return None, None
    return (document, "text") if isinstance(document, dict) else (None, None)


def sent_body(body, changes):
    """BODY (a connection record's request body, as forwarded) as the agent sent it, with CHANGES taken back; the
    second: a note when it could not be."""
    document, key = body_json(body)
    if document is None:
        return body, ("the body is not shown whole (cut, binary or not JSON): the proxy's changes are not taken back"
                      if changes else None)
    text = json.dumps(undo(document, changes), ensure_ascii=False, separators=(",", ":"))
    return {**body, key: text, "size": len(text.encode("utf-8"))}, None


def connection_view(record, mode):
    """A connection record (the proxy's log) as MODE shows it. "recorded": as it is."""
    mode = check_mode(mode)
    if mode == "recorded" or not isinstance(record, dict):
        return record
    request = record.get("request") if isinstance(record.get("request"), dict) else {}
    changes = request.get("changes") if isinstance(request.get("changes"), list) else []
    view = {key: record[key] for key in VIEW_FIELDS if key in record}
    notes = []
    if not changes and any(record.get(key) for key in PROXY_MARKS) and request.get("body") and \
            not request.get("header_changes"):
        notes.append("this record keeps no changes of the proxy (written by a sandbox-ai before 0.2.76, or the body "
                     "was too large to keep): its body is as forwarded")
    shown = {"headers": request.get("headers", [])}
    if request.get("body") is not None:
        if mode == "sent":
            body, why = sent_body(request["body"], changes)
            shown["body"] = body
            if why:
                notes.append(why)
        else:
            shown["body"] = request["body"]
    view["request"] = shown
    if mode == "upstream":
        if changes:
            view["proxy_changes"] = changes
        if request.get("header_changes"):
            view["proxy_headers"] = request["header_changes"]
    if notes:
        view["note"] = "; ".join(notes)
    view["view"] = mode
    return view


def traffic_view(record, mode):
    """A record of the LLM traffic log as MODE shows it: its request as the agent sent it, or as it went on with
    "proxy_changes". A record written as a delta ("delta") or of an unread request ("unread") is shown as it is."""
    mode = check_mode(mode)
    if mode == "recorded" or not isinstance(record, dict):
        return record
    request = record.get("request")
    changes = record.get("changes") if isinstance(record.get("changes"), list) else []
    view = {key: record[key] for key in VIEW_FIELDS if key in record}
    if isinstance(request, dict) and not record.get("delta") and "unread" not in request:
        view["request"] = undo(request, changes) if mode == "sent" else request
    else:
        view["request"] = request
        view["note"] = "this record is a delta of an earlier request: shown as it is" if record.get("delta") \
            else "the request was not read: shown as it is"
    if mode == "upstream" and changes:
        view["proxy_changes"] = changes
    view["view"] = mode
    return view


def view(record, mode):
    """RECORD of either log as MODE shows it (a record of the LLM traffic log has an "api" and its request as the
    document; one of the connection log an "event" or a "request" with "headers")."""
    if not isinstance(record, dict):
        return record
    if "api" in record and isinstance(record.get("request"), dict) and "headers" not in record["request"]:
        return traffic_view(record, mode)
    return connection_view(record, mode)
