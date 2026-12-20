"""Optional Cloudflare Workers AI backend in place of the local Ollama model.

Configured by LUCKY_CF_ACCOUNT_ID and LUCKY_CF_API_TOKEN (and optional
LUCKY_CF_MODEL), or by runtime/cloudflare.json with account_id, api_token and
model. Only the bounded prompt that would go to Ollama is sent.
"""
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

DEFAULT_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
CONFIG = Path(__file__).resolve().parent / "runtime" / "cloudflare.json"


def settings():
    """Return (account, token, model) or None. Never raises."""
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig")) if CONFIG.exists() else {}
        if not isinstance(cfg, dict):
            return None
    except (OSError, ValueError):
        return None
    account = os.getenv("LUCKY_CF_ACCOUNT_ID") or cfg.get("account_id")
    token = os.getenv("LUCKY_CF_API_TOKEN") or cfg.get("api_token")
    model = os.getenv("LUCKY_CF_MODEL") or cfg.get("model") or DEFAULT_MODEL
    if not (isinstance(account, str) and re.fullmatch(r"[0-9a-f]{32}", account)
            and isinstance(token, str) and re.fullmatch(r"[!-~]{20,256}", token)
            and isinstance(model, str) and re.fullmatch(r"@(cf|hf)/[\w.\-]+/[\w.\-]+", model)):
        return None
    return account, token, model


def configured():
    return settings() is not None


def _clean(text):
    return text.replace("/no_think", "").strip() if isinstance(text, str) else text


def request_body(body):
    """Translate an Ollama /api/chat body to a Workers AI run body."""
    options = body.get("options") or {}
    out = dict(messages=[dict(role=m["role"], content=_clean(m["content"])) for m in body["messages"]],
               max_tokens=max(64, int(options.get("num_predict") or 512)),
               temperature=options.get("temperature", 0))
    fmt = body.get("format")
    if isinstance(fmt, dict):
        out["response_format"] = dict(type="json_schema", json_schema=fmt)
    elif fmt == "json":
        out["response_format"] = dict(type="json_object")
    return out


def message(payload):
    """Return an Ollama-style message from a Workers AI response."""
    if not isinstance(payload, dict) or payload.get("success") is False:
        raise ValueError("Workers AI 응답을 확인할 수 없습니다.")
    result = payload.get("result", payload)
    content = result.get("response") if isinstance(result, dict) else None
    if isinstance(content, (dict, list)):
        content = json.dumps(content, ensure_ascii=False)
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Workers AI 응답이 비어 있습니다.")
    return dict(role="assistant", content=content)


def chat(body, timeout):
    found = settings()
    if not found:
        raise ValueError("Workers AI 설정이 없습니다.")
    account, token, model = found
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
    req = Request(url, data=json.dumps(request_body(body), ensure_ascii=False).encode(),
                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=min(timeout, 120)) as response:
            return message(json.loads(response.read(500_000)))
    except HTTPError as err:
        err.close()
        raise ValueError(f"Workers AI HTTP {err.code}") from None
