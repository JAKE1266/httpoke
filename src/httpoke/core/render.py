"""结果渲染:状态行、计时、响应头表格、响应体预览(排版原语来自 cjktable)。"""

from __future__ import annotations

from httpoke._vendor.cjktable import table as cjk_table
from httpoke._vendor.cjktable import truncate

from httpoke.core.client import Response, decode_body

_BODY_BUDGET = 800


def _status_mark(status: int | None) -> str:
    if status is None:
        return "[错误]"
    if status < 300:
        return "[OK]"
    if status < 400:
        return "[跳转]"
    return "[!!]"


def render_response(resp: Response, body_max: int = _BODY_BUDGET) -> str:
    """渲染一次请求的完整报告。"""
    if resp.error:
        return f"✘ {resp.method} {resp.url}\n  请求失败:{resp.error}"

    lines = [f"{resp.method} {resp.url}",
             f"{_status_mark(resp.status)} HTTP {resp.status} {resp.reason}"]

    if resp.timing is not None:
        lines.append("")
        lines.append("◆ 计时")
        lines.append(f"  建连 {resp.timing.connect:.3f} s | "
                     f"首字节 {resp.timing.ttfb:.3f} s | "
                     f"总耗时 {resp.timing.total:.3f} s")
        for hop in resp.hops[:-1]:  # 最终一跳即上面的主结果
            lines.append(f"  ↳ {hop.method} {hop.status} {hop.url} ({hop.total:.3f} s)")

    if resp.headers:
        lines.append("")
        lines.append(f"◆ 响应头({len(resp.headers)} 个)")
        lines.append(cjk_table(["响应头", "值"],
                               [[name, truncate(value, 60)] for name, value in resp.headers],
                               aligns=["left", "left"], max_col_width=64))

    body_text = decode_body(resp)
    lines.append("")
    lines.append(f"◆ 响应体({len(resp.body)} B)")
    if resp.body:
        preview = truncate(body_text.strip(), body_max)
        lines.append(preview)
        if len(body_text) > body_max:
            lines.append(f"  (预览截断,完整长度 {len(body_text)} 字符)")
    return "\n".join(lines)
