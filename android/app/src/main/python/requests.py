"""
Mini-implementação de ``requests`` baseada em urllib.

O app Android não depende do pacote ``requests`` completo: o motor só precisa
de GET/POST com JSON, timeout, cabeçalhos e acesso ao conteúdo da resposta.
"""

from __future__ import annotations

import json as json_module
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional


class RequestException(Exception):
    pass


class Timeout(RequestException):
    pass


class ConnectionError(RequestException):  # noqa: A001 - nome compatível
    pass


class HTTPError(RequestException):
    pass


class Response:
    def __init__(self, status_code: int, headers: Dict[str, str], content: bytes,
                 url: str = "") -> None:
        self.status_code = int(status_code)
        self.headers = {str(key).lower(): value for key, value in headers.items()}
        self.content = content
        self.url = url

    @property
    def text(self) -> str:
        content_type = self.headers.get("content-type", "")
        charset = "utf-8"
        for part in content_type.split(";"):
            part = part.strip()
            if part.lower().startswith("charset="):
                charset = part.split("=", 1)[1].strip().strip('"') or "utf-8"
        try:
            return self.content.decode(charset, errors="replace")
        except Exception:
            return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json_module.loads(self.text)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise HTTPError(f"HTTP {self.status_code}")


def request(method: str, url: str, headers: Optional[Dict[str, str]] = None,
            params: Optional[Dict[str, Any]] = None, json: Any = None,
            data: Any = None, timeout: int = 180, **_: Any) -> Response:
    if params:
        separator = "&" if "?" in url else "?"
        url = url + separator + urllib.parse.urlencode(params)

    request_headers = dict(headers or {})
    body: Optional[bytes] = None
    if json is not None:
        body = json_module.dumps(json, ensure_ascii=False).encode("utf-8")
        request_headers.setdefault("Content-Type", "application/json; charset=utf-8")
    elif data is not None:
        if isinstance(data, dict):
            body = urllib.parse.urlencode(data).encode("utf-8")
            request_headers.setdefault(
                "Content-Type", "application/x-www-form-urlencoded; charset=utf-8"
            )
        elif isinstance(data, str):
            body = data.encode("utf-8")
        else:
            body = bytes(data)

    req = urllib.request.Request(
        url,
        data=body,
        headers=request_headers,
        method=str(method or "GET").upper(),
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            content = response.read()
            return Response(
                getattr(response, "status", 200),
                dict(response.headers.items()),
                content,
                response.geturl(),
            )
    except urllib.error.HTTPError as exc:
        content = exc.read()
        return Response(exc.code, dict(exc.headers.items()), content, url)
    except socket.timeout as exc:
        raise Timeout(str(exc) or "Tempo esgotado") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, socket.timeout):
            raise Timeout(str(reason) or "Tempo esgotado") from exc
        raise ConnectionError(str(reason)) from exc
    except Exception as exc:
        raise ConnectionError(str(exc)) from exc


def get(url: str, **kwargs: Any) -> Response:
    return request("GET", url, **kwargs)


def post(url: str, **kwargs: Any) -> Response:
    return request("POST", url, **kwargs)


class exceptions:  # noqa: N801 - compatível com requests.exceptions
    RequestException = RequestException
    Timeout = Timeout
    ConnectionError = ConnectionError
    HTTPError = HTTPError
