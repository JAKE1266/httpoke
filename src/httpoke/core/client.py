"""HTTP 请求执行与计时(标准库 http.client,零第三方依赖)。

- 计时三段:建连(含 DNS/TLS)→ 首字节 → 总耗时;
- 默认不跟随重定向(调试工具应让你看见 301/302);``follow=True`` 时最多
  ``max_hops`` 跳,303 与 301/302 的写方法会按惯例降级为 GET;
- 网络层错误(OSError/HTTPException)封装为 ``Response.error``,不抛异常;
  URL 格式问题仍以 ``ValueError`` 抛出(属于调用方用法错误)。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from urllib.parse import urljoin, urlsplit

_REDIRECT_STATUSES = (301, 302, 303, 307, 308)
_SENSITIVE_REDIRECT_HEADERS = {"authorization", "cookie", "proxy-authorization", "host"}
_CHARSET_RE = re.compile(r"charset=([\w\-]+)", re.IGNORECASE)


def _origin(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"仅支持 http/https URL:{url}")
    if not parts.hostname:
        raise ValueError(f"URL 缺少主机名:{url}")
    port = parts.port
    if port is None:
        port = 443 if scheme == "https" else 80
    return scheme, parts.hostname.lower(), port


@dataclass
class Timing:
    """三段耗时(秒):建连 → 收到响应头 → 读完响应体。"""

    connect: float = 0.0
    ttfb: float = 0.0
    total: float = 0.0


@dataclass
class Hop:
    """重定向链中的一跳。"""

    url: str
    status: int | None
    method: str
    total: float


@dataclass
class Response:
    """一次请求的完整结果(网络失败时 ``status`` 为 None 且带 ``error``)。"""

    method: str
    url: str
    status: int | None = None
    reason: str = ""
    headers: list = field(default_factory=list)  # [(名称, 值)],保持原始顺序
    body: bytes = b""
    timing: Timing | None = None
    hops: list = field(default_factory=list)     # 跟随重定向时记录每一跳
    error: str | None = None


def _header_value(headers: list, name: str) -> str | None:
    lowered = name.lower()
    for key, value in headers:
        if key.lower() == lowered:
            return value
    return None


def _charset(headers: list) -> str:
    content_type = _header_value(headers, "Content-Type") or ""
    match = _CHARSET_RE.search(content_type)
    return match.group(1) if match else "utf-8"


def decode_body(resp: Response) -> str:
    """按响应的 charset 解码响应体(无声明时回退 UTF-8,坏字节替换)。"""
    try:
        return resp.body.decode(_charset(resp.headers))
    except (LookupError, UnicodeDecodeError):
        return resp.body.decode("utf-8", errors="replace")


def _single_request(method: str, url: str, headers: list,
                    body: bytes | None, timeout: float) -> Response:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise ValueError(f"仅支持 http/https URL:{url}")
    if not parts.hostname:
        raise ValueError(f"URL 缺少主机名:{url}")

    https = parts.scheme == "https"
    port = parts.port
    if port is None:
        port = 443 if https else 80
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")

    start = time.perf_counter()
    conn = HTTPSConnection(parts.hostname, port=port, timeout=timeout) if https \
        else HTTPConnection(parts.hostname, port=port, timeout=timeout)
    try:
        conn.connect()  # 显式建连,单独计量 DNS/TCP/TLS
        connect_done = time.perf_counter()
        conn.request(method, target, body=body, headers=dict(headers))
        raw = conn.getresponse()
        ttfb_done = time.perf_counter()
        data = b"" if method == "HEAD" else raw.read()
        total_done = time.perf_counter()

        return Response(
            method=method, url=url, status=raw.status, reason=raw.reason,
            headers=raw.getheaders(), body=data,
            timing=Timing(connect=connect_done - start,
                          ttfb=ttfb_done - start,
                          total=total_done - start),
        )
    except (OSError, HTTPException) as exc:
        return Response(method=method, url=url,
                        error=f"{type(exc).__name__}: {exc}")
    finally:
        conn.close()


def request(method: str, url: str, *, headers=None, body=None,
            timeout: float = 10.0, follow: bool = False,
            max_hops: int = 5) -> Response:
    """执行一次 HTTP 请求。

    :param headers: ``[(名称, 值)]`` 或 ``{名称: 值}``;显式 Host 可覆盖默认值
    :param body: 请求体(str 自动 UTF-8 编码)
    :param follow: 跟随 301/302/303/307/308(303 与写方法降级为 GET)
    :param max_hops: 跟随重定向的最大跳数
    """
    method = method.upper()
    header_list = list(headers.items()) if isinstance(headers, dict) else list(headers or [])
    if body is not None and not isinstance(body, (str, bytes)):
        raise TypeError(f"body 必须是 str 或 bytes,得到:{type(body).__name__}")
    encoded_body = body.encode("utf-8") if isinstance(body, str) else body
    if not any(name.lower() == "user-agent" for name, _ in header_list):
        from httpoke import __version__  # 延迟导入避免循环依赖
        header_list.append(("User-Agent", f"httpoke/{__version__}"))

    current_url = url
    current_origin = _origin(url)
    current_method = method
    current_body = encoded_body
    hops: list = []
    resp: Response | None = None

    for hop_index in range(max_hops + 1):
        resp = _single_request(current_method, current_url, header_list,
                               current_body, timeout)
        hops.append(Hop(url=current_url, status=resp.status,
                        method=current_method,
                        total=resp.timing.total if resp.timing else 0.0))
        if resp.status not in _REDIRECT_STATUSES or not follow:
            break
        location = _header_value(resp.headers, "Location")
        if not location:
            break
        if resp.status == 303 or (resp.status in (301, 302)
                                  and current_method not in ("GET", "HEAD")):
            current_method, current_body = "GET", None
        next_url = urljoin(current_url, location)
        if hop_index == max_hops:
            resp.error = f"重定向超过 {max_hops} 跳仍未获得最终响应"
            break
        next_origin = _origin(next_url)
        if next_origin != current_origin:
            header_list = [(name, value) for name, value in header_list
                           if name.lower() not in _SENSITIVE_REDIRECT_HEADERS]
        current_url, current_origin = next_url, next_origin

    if resp.timing is not None and len(hops) > 1:
        resp.timing = Timing(connect=0.0,
                             ttfb=sum(h.total for h in hops[:-1]),
                             total=sum(h.total for h in hops))
    resp.hops = hops
    return resp
