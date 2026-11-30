"""httpoke —— 零依赖的 HTTP 接口调试命令行工具(标准库 http.client)。

::

    from httpoke import request, decode_body

    resp = request("GET", "http://127.0.0.1:8000/api")
    print(resp.status, resp.timing.total)
"""

from httpoke.core.client import Timing, Response, decode_body, request
from httpoke.core.render import render_response

__version__ = "1.0.2"

__all__ = [
    "Response",
    "Timing",
    "decode_body",
    "render_response",
    "request",
    "__version__",
]
