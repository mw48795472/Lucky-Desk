"""Luck Bunny MCP server over stdio. One active public event per session."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import Request, build_opener

import agent_tools as ai
import collect
import desk
import destinations
import discovery
import event_agent
import mcp_web as web
import official_forms

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
FOCUS = ("campaign", "form", "post")
TOOLS = [
    dict(name="list_events", description="주최사나 행사명으로 현재 미응모 공개 공지의 번호를 찾습니다.",
         inputSchema=dict(type="object", additionalProperties=False, required=["keyword"],
                          properties=dict(keyword=dict(type="string", maxLength=60)))),
    dict(name="web_search", description="한 공지의 주최사와 행사명으로 웹을 검색합니다.",
         inputSchema=dict(type="object", additionalProperties=False, required=["event_id", "focus"],
                          properties=dict(event_id=dict(type="string", pattern="^[a-f0-9]{24}$"),
                                          focus=dict(type="string", enum=list(FOCUS))))),
    dict(name="follow_link", description="검색 결과 번호를 골라 경유지에서 최종 응모 폼이나 게시물을 찾습니다.",
         inputSchema=dict(type="object", additionalProperties=False, required=["ref"],
                          properties=dict(ref=dict(type="integer", minimum=0, maximum=5)))),
]


def load_event(path, event_id):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        row = db.execute("SELECT info FROM events WHERE id=? AND state='open'", (event_id,)).fetchone()
    if not row:
        raise ValueError
    event = json.loads(row[0])
    if (event.get("source") not in event_agent.LINK_SOURCES or not event.get("end")
            or desk.expired(event, collect.now())):
        raise ValueError
    return event


def list_events(path, keyword):
    # Only public listing fields. Do not surface personal notes, accounts or saved links.
    records = []
    now = collect.now()
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        for key, info in db.execute("SELECT id, info FROM events WHERE state='open' ORDER BY created DESC"):
            event = json.loads(info)
            if (event.get("source") not in event_agent.LINK_SOURCES or not event.get("end")
                    or desk.expired(event, now)):
                continue
            title = event_agent.subject(event)
            if keyword.casefold() in (event["host"]+" "+title+" "+event["title"]).casefold():
                records.append(dict(event_id=key, host=ai.clean(event["host"]), title=ai.clean(title), end=event["end"]))
                if len(records) == 10:
                    break
    return dict(events=records)


def duck_results(html):
    if re.search(r"anomaly-modal|challenge-form|bots use DuckDuckGo", html, re.I):
        raise ValueError("challenge")
    items = []
    for href, classes, label in web.Page(html).links:
        if "result__a" not in classes.split():
            continue
        p = urlsplit(urljoin("https://"+web.SEARCH, href))
        if p.hostname in ("duckduckgo.com", web.SEARCH) and p.path == "/l/":
            urls = parse_qs(p.query).get("uddg", [])
            if len(urls) != 1:
                continue
            href = urls[0]
        items.append(dict(link=href, title=label))
    if not items and "no-results" not in html:
        raise ValueError("search response")
    return items


def search(provider, creds, query):
    if provider == "naver":
        return ai.naver_items(query, *creds, "webkr")
    if provider == "tavily":
        req = Request("https://api.tavily.com/search",
                      data=json.dumps(dict(query=query, max_results=5, search_depth="basic")).encode(),
                      headers={"Content-Type": "application/json",
                               "Authorization": "Bearer " + os.environ["LUCKY_TAVILY_API_KEY"]})
        with build_opener(collect.NoRedirect).open(req, timeout=15) as res:
            results = json.loads(res.read(500_000))["results"]
        return [dict(title=r["title"], link=r["url"], description=r.get("content", "")) for r in results[:5]]
    if provider == "ollama":
        req = Request("https://ollama.com/api/web_search",
                      data=json.dumps(dict(query=query, max_results=5)).encode(),
                      headers={"Content-Type": "application/json",
                               "Authorization": "Bearer " + os.environ["LUCKY_OLLAMA_API_KEY"]})
        with build_opener(collect.NoRedirect).open(req, timeout=10) as res:
            results = json.loads(res.read(500_000))["results"]
        return [dict(title=r["title"], link=r["url"], description=r.get("content", "")) for r in results[:5]]
    url = "https://" + web.SEARCH + "/html/?" + urlencode({"q": query, "kl": "kr-kr"})
    if not collect.robots(url, detail=True).can_fetch(collect.AGENT, url):
        raise ValueError("robots")
    return duck_results(collect.fetch(url, detail=True))


class Session:
    def __init__(self, path):
        self.path = path
        self.refs = {}
        self.reader = web.Reader()

    def start(self, event_id, focus):
        event = load_event(self.path, event_id)
        return self.search_event(event, focus, event_agent.settings(SimpleNamespace(path=self.path)))

    def search_event(self, event, focus, config):
        self.refs.clear()
        self.scoped = False
        self.event = event
        self.reader = web.Reader()
        creds, _, state = config
        provider = event_agent.web_provider(state)
        # The original control is bound to the listing. Never synthesize a /go/ URL.
        original = "skip"
        if event["source"] == collect.HOUSE:
            self.refs[0] = event["url"]
        else:
            links = event.get("entryUrls") or ([event["entryUrl"]] if event.get("entryUrl") else [])
            original, detail = collect.TicketDetails().lookup(event)
            if original == "found":
                original, direct = destinations.choose_entry(event, detail)
                if direct and event_agent.candidate_url(event, direct):
                    return dict(provider=provider, status="official", direct=direct, hits=[], source=False)
                links = list(detail)
            if len(links) == 1 and original not in event_agent.CONFLICTS:
                self.refs[0] = links[0]
        self.scoped = bool(official_forms.scope(event)) and original not in event_agent.CONFLICTS
        phrase = discovery.lookup(event)["phrase"]
        extra = {"campaign": "", "form": " 응모 폼", "post": " " + ai.clean(event["platform"], 24)}[focus]
        hits, status = [], "ok"
        try:
            query = official_forms.search_query(event, focus) if self.scoped else phrase + extra
            items = search(provider, creds, query)
        except (web.NETWORK_ERRORS + (KeyError, TypeError, AttributeError)):
            items, status = [], "blocked"
        if self.scoped and not any(official_forms.allowed_page(event, item.get("link")) for item in items):
            # Do not retry the blocked provider. Check only the issuer's fixed public board.
            try:
                board = official_forms.board_search(event)
            except web.NETWORK_ERRORS:
                board = []
            if board:
                items, provider, status = board, "source", "ok"
        for item in items:
            link = item.get("link")
            try:
                host = web.checked(link).hostname
            except ValueError:
                continue
            if self.scoped and not official_forms.allowed_page(event, link):
                continue
            if link in self.refs.values():
                continue
            ref = len(hits)+1
            self.refs[ref] = link
            hits.append(dict(ref=ref, domain=host, title=ai.clean(item.get("title", ""), 100),
                             description=ai.clean(item.get("description", ""), 140)))
            if len(hits) == 5:
                break
        return dict(provider=provider, status=status, original=original, scoped=self.scoped,
                    source=0 in self.refs and not (self.scoped and hits), hits=hits)

    def call(self, name, args):
        if (name == "list_events" and set(args) == {"keyword"} and isinstance(args["keyword"], str)
                and len(args["keyword"]) <= 60):
            return list_events(self.path, args["keyword"])
        if (name == "web_search" and set(args) == {"event_id", "focus"} and args["focus"] in FOCUS
                and isinstance(args["event_id"], str) and re.fullmatch("[a-f0-9]{24}", args["event_id"])):
            return self.start(**args)
        if name == "follow_link" and set(args) == {"ref"} and type(args["ref"]) is int and args["ref"] in self.refs:
            start = self.refs.pop(args["ref"])
            try:
                if args["ref"] and self.scoped:
                    url = official_forms.verify(self.event, start)
                    if not url:
                        return dict(status="unresolved")
                    return dict(status="corroborated", url=url, hops=2, redirectsOnly=False)
                url, hops, redirects = web.walk(self.event, start, self.reader)
            except web.NETWORK_ERRORS:
                return dict(status="restricted")
            return dict(status="found" if url else "unresolved", url=url, hops=hops, redirectsOnly=redirects)
        raise ValueError("arguments")


class BoundClient:
    """In-memory tools for exactly one already-authorized public queue item.

    No list_events, database path, private snapshot, or model-supplied URL.
    The session's integer references remain scoped to this event.
    """
    tools = {tool["name"]: tool for tool in TOOLS if tool["name"] != "list_events"}

    def __init__(self, event, config):
        self.event, self.config = event, config
        self.session = Session(None)

    def call(self, name, **args):
        if (name == "web_search" and set(args) == {"event_id", "focus"}
                and args["event_id"] == self.event["id"] and args["focus"] in FOCUS):
            return self.session.search_event(self.event, args["focus"], self.config)
        if name == "follow_link":
            return self.session.call(name, args)
        raise ValueError("unavailable tool")


def serve(session, src, out):
    initialized = ready = False
    for line in src:
        ident = None
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                raise ValueError
            method = request.get("method")
            params = request.get("params", {})
            if "id" not in request:
                if method == "notifications/initialized" and initialized:
                    ready = True
                continue
            ident = request["id"]
            if not isinstance(params, dict):
                raise ValueError
            if method == "initialize":
                version = params.get("protocolVersion")
                result = dict(protocolVersion=version if version in VERSIONS else VERSIONS[0],
                              capabilities=dict(tools=dict(listChanged=False)),
                              serverInfo=dict(name="lucky-desk", version="1.0.0"))
                initialized = True
            elif method == "ping":
                result = {}
            elif ready and method == "tools/list":
                result = dict(tools=TOOLS)
            elif ready and method == "tools/call":
                if not isinstance(params.get("arguments"), dict):
                    raise ValueError
                data = session.call(params.get("name"), params["arguments"])
                result = dict(content=[dict(type="text", text=json.dumps(data, ensure_ascii=False))],
                              structuredContent=data, isError=False)
            else:
                raise LookupError
            response = dict(result=result)
        except json.JSONDecodeError:
            response = dict(error=dict(code=-32700, message="Invalid JSON"))
        except (KeyError, TypeError, ValueError, sqlite3.Error, OSError):
            response = dict(error=dict(code=-32602, message="Invalid arguments or unavailable event"))
        except LookupError:
            response = dict(error=dict(code=-32601, message="Unknown method or session not ready"))
        print(json.dumps(dict(jsonrpc="2.0", id=ident, **response), ensure_ascii=False), file=out, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=desk.DEFAULT_DB)
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    serve(Session(parser.parse_args().db), sys.stdin, sys.stdout)
