"""httpoke 命令行入口。

::

    httpoke GET https://api.example.com/zen -H "Accept: text/plain"
    httpoke POST http://127.0.0.1:8000/echo -d '{"name":"测试"}' --json
    httpoke GET http://example.com --body-only
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .core.client import decode_body, request
from .core.render import render_response


def _parse_headers(raw: list) -> list:
    headers = []
    for item in raw or []:
        name, sep, value = item.partition(":")
        if not sep or not name.strip():
            raise ValueError(f'请求头格式应为 "名称: 值":{item!r}')
        headers.append((name.strip(), value.strip()))
    return headers


def cmd_request(args) -> int:
    try:
        headers = _parse_headers(args.header)
    except ValueError as exc:
        print(f"错误:{exc}", file=sys.stderr)
        return 1

    resp = request(args.method, args.url, headers=headers, body=args.data,
                   timeout=args.timeout, follow=args.follow)

    if args.json:
        print(json.dumps({
            "method": resp.method,
            "url": resp.url,
            "status": resp.status,
            "reason": resp.reason,
            "error": resp.error,
            "headers": dict(resp.headers),
            "timing": None if resp.timing is None else {
                "connect": round(resp.timing.connect, 6),
                "ttfb": round(resp.timing.ttfb, 6),
                "total": round(resp.timing.total, 6),
            },
            "hops": [vars(hop) for hop in resp.hops],
            "body": decode_body(resp) if resp.status is not None else None,
        }, ensure_ascii=False, indent=2))
        return 1 if resp.error else 0

    if args.body_only:
        if resp.error:
            print(f"请求失败:{resp.error}", file=sys.stderr)
            return 1
        sys.stdout.write(decode_body(resp))
        if not resp.body.endswith(b"\n"):
            sys.stdout.write("\n")
        return 0

    # 网络失败时把错误报告写往 stderr,正常报告走 stdout
    report = render_response(resp, body_max=args.body_max)
    print(report, file=sys.stderr if resp.error else sys.stdout)
    return 1 if resp.error else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="httpoke",
        description="httpoke —— 零依赖的 HTTP 接口调试工具:计时分解 / 响应头表格 / 重定向链",
    )
    parser.add_argument("--version", action="version", version=f"httpoke {__version__}")
    parser.add_argument("method", help="HTTP 方法,如 GET / POST / PUT / DELETE")
    parser.add_argument("url", help="目标 URL(仅支持 http/https)")
    parser.add_argument("-H", "--header", action="append", default=None,
                        metavar='"名称: 值"', help="附加请求头,可重复")
    parser.add_argument("-d", "--data", default=None, metavar="数据",
                        help="请求体(str 自动 UTF-8 编码)")
    parser.add_argument("-t", "--timeout", type=float, default=10.0,
                        help="超时秒数(默认 10)")
    parser.add_argument("-L", "--follow", action="store_true",
                        help="跟随重定向(303 及 301/302 的写方法降级为 GET)")
    parser.add_argument("--body-only", action="store_true", help="只输出响应体(管道友好)")
    parser.add_argument("--body-max", type=int, default=800,
                        help="报告模式响应体预览的显示宽度预算(默认 800)")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出完整结果")
    return parser


def _configure_standard_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def main(argv=None) -> int:
    _configure_standard_streams()
    parser = build_parser()
    args = parser.parse_args(argv)
    if len(args.method.split()) != 1 or not args.method.strip():
        print(f"错误:HTTP 方法不能含空格:{args.method!r}", file=sys.stderr)
        return 1
    try:
        return cmd_request(args)
    except KeyboardInterrupt:
        print("\n已取消。")
        return 130
    except BrokenPipeError:
        return 0
    except (ValueError, TypeError, OSError) as exc:
        print(f"错误:{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
