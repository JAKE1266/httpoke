"""端到端测试:标准库 http.server 起真实本地服务,全链路验证。

测试期间不发任何外网请求,全部走 127.0.0.1 随机端口。
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pathlib import Path

from httpoke.cli import main
from httpoke.core.client import decode_body, request


class Handler(BaseHTTPRequestHandler):
    """根据路径模拟各种真实场景。"""

    def log_message(self, *args):  # 静默测试输出
        pass

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra or []):
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _route(self):
        # 先读完请求体再应答:带着未读数据关闭连接,Windows 会以 RST 断开,
        # 客户端偶发 ConnectionAbortedError(POST /seeother 这类不读请求体的路径最明显)
        length = int(self.headers.get("Content-Length") or 0)
        self.body = self.rfile.read(length) if length else b""
        path = self.path.split("?")[0]
        if path == "/get":
            body = json.dumps({"path": path, "ua": self.headers.get("User-Agent", "")}).encode()
            self._send(200, body, "application/json")
        elif path == "/echo":
            payload = self.body
            self._send(200, json.dumps({
                "echo": payload.decode("utf-8"),
                "ctype": self.headers.get("Content-Type", ""),
            }).encode(), "application/json")
        elif path == "/redirect":
            self._send(302, b"", extra=[("Location", "/target")])
        elif path == "/redirect-headers":
            self._send(302, b"", extra=[("Location", "/headers")])
        elif path == "/redirect-other":
            self._send(302, b"", extra=[("Location", self.server.redirect_target)])
        elif path == "/headers":
            body = json.dumps({name.lower(): value for name, value in self.headers.items()}).encode()
            self._send(200, body, "application/json")
        elif path == "/target":
            self._send(200, b"target reached")
        elif path == "/seeother":
            self._send(303, b"", extra=[("Location", "/echo-method")])
        elif path == "/loop":
            self._send(302, b"", extra=[("Location", "/loop")])
        elif path == "/slow":
            time.sleep(0.2)
            self._send(200, b"slow ok")
        elif path == "/nocharset":
            self._send(200, "中文内容".encode("utf-8"), "text/html")  # 无 charset 声明
        elif path == "/echo-method":
            self._send(200, self.command.encode())
        else:
            self._send(404, "not found".encode())

    do_GET = _route
    do_HEAD = _route
    do_POST = _route
    do_PUT = _route
    do_DELETE = _route


class ServerFixture(unittest.TestCase):
    """整类测试共享一个本地服务(端口随机,避免冲突)。"""

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}{path}"

    def run_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()


class ClientTest(ServerFixture):
    def test_get_200_and_timing(self):
        resp = request("GET", self.url("/get"))
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.error, None)
        body = json.loads(decode_body(resp))
        self.assertEqual(body["path"], "/get")
        # 计时不变式:总耗时 >= 首字节 >= 建连 >= 0
        self.assertGreaterEqual(resp.timing.ttfb, resp.timing.connect)
        self.assertGreaterEqual(resp.timing.total, resp.timing.ttfb)

    def test_default_user_agent(self):
        resp = request("GET", self.url("/get"))
        self.assertTrue(json.loads(decode_body(resp))["ua"].startswith("httpoke/"))

    def test_post_body_echo(self):
        resp = request("POST", self.url("/echo"),
                       headers=[("Content-Type", "application/json")],
                       body='{"name": "测试"}')
        self.assertEqual(resp.status, 200)
        echo = json.loads(decode_body(resp))
        self.assertEqual(echo["echo"], '{"name": "测试"}')
        self.assertEqual(echo["ctype"], "application/json")

    def test_custom_headers_reach_server(self):
        resp = request("GET", self.url("/get"), headers=[("User-Agent", "my-agent/9")])
        self.assertEqual(json.loads(decode_body(resp))["ua"], "my-agent/9")

    def test_head_no_body(self):
        resp = request("HEAD", self.url("/get"))
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.body, b"")
        self.assertEqual(_header_value(resp.headers, "Content-Type"), "application/json")

    def test_404(self):
        resp = request("GET", self.url("/ghost"))
        self.assertEqual(resp.status, 404)
        self.assertEqual(resp.reason, "Not Found")

    def test_redirect_no_follow(self):
        resp = request("GET", self.url("/redirect"))
        self.assertEqual(resp.status, 302)
        from httpoke.core.client import _header_value
        self.assertEqual(_header_value(resp.headers, "Location"), "/target")

    def test_redirect_follow(self):
        resp = request("GET", self.url("/redirect"), follow=True)
        self.assertEqual(resp.status, 200)
        self.assertEqual(decode_body(resp), "target reached")
        self.assertEqual(len(resp.hops), 2)
        self.assertEqual(resp.hops[0].status, 302)
        self.assertTrue(resp.hops[-1].url.endswith("/target"))

    def test_303_downgrades_post_to_get(self):
        resp = request("POST", self.url("/seeother"), body="data", follow=True)
        self.assertEqual(resp.status, 200)
        self.assertEqual(decode_body(resp), "GET")  # 目标端点回显收到的方法

    def test_redirect_loop_reports_error(self):
        resp = request("GET", self.url("/loop"), follow=True, max_hops=3)
        self.assertEqual(resp.status, 302)
        self.assertIn("重定向超过 3 跳", resp.error)
        self.assertEqual(len(resp.hops), 4)  # 初次 + 3 跳

    def test_slow_endpoint_timing(self):
        resp = request("GET", self.url("/slow"), timeout=5.0)
        self.assertEqual(resp.status, 200)
        self.assertGreaterEqual(resp.timing.ttfb, 0.2)

    def test_no_charset_falls_back_to_utf8(self):
        resp = request("GET", self.url("/nocharset"))
        self.assertEqual(decode_body(resp), "中文内容")

    def test_network_error_returns_error_response(self):
        # 端口 1 基本不会被占用,连接会被拒绝
        resp = request("GET", "http://127.0.0.1:1/get")
        self.assertIsNone(resp.status)
        self.assertIsNotNone(resp.error)

    def test_unknown_host(self):
        resp = request("GET", "http://no-such-host.invalid/")
        self.assertIsNone(resp.status)
        self.assertIsNotNone(resp.error)

    def test_bad_scheme_raises(self):
        with self.assertRaises(ValueError):
            request("GET", "ftp://example.com/file")
        with self.assertRaises(ValueError):
            request("GET", "http://")


class RedirectSecurityTest(ServerFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.other_server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.other_thread = threading.Thread(target=cls.other_server.serve_forever, daemon=True)
        cls.other_thread.start()
        cls.server.redirect_target = cls.other_url("/headers")

    @classmethod
    def tearDownClass(cls):
        cls.other_server.shutdown()
        cls.other_server.server_close()
        super().tearDownClass()

    @classmethod
    def other_url(cls, path: str) -> str:
        return f"http://127.0.0.1:{cls.other_server.server_address[1]}{path}"

    def sensitive_headers(self):
        return [
            ("aUtHoRiZaTiOn", "Bearer synthetic-secret"),
            ("cOoKiE", "session=synthetic-cookie"),
            ("pRoXy-AuThOrIzAtIoN", "Basic synthetic-proxy"),
            ("hOsT", "original.invalid"),
            ("X-Keep", "visible"),
        ]

    def test_origin_uses_effective_port_and_scheme(self):
        from httpoke.core.client import _origin

        self.assertEqual(_origin("http://example.test/one"),
                         _origin("http://example.test:80/two"))
        self.assertNotEqual(_origin("http://example.test/"),
                            _origin("https://example.test/"))
        self.assertNotEqual(_origin("http://example.test/"),
                            _origin("http://example.test:8080/"))

    def test_same_origin_redirect_keeps_headers(self):
        resp = request("GET", self.url("/redirect-headers"), follow=True,
                       headers=self.sensitive_headers())
        received = json.loads(decode_body(resp))
        self.assertEqual(received["authorization"], "Bearer synthetic-secret")
        self.assertEqual(received["cookie"], "session=synthetic-cookie")
        self.assertEqual(received["proxy-authorization"], "Basic synthetic-proxy")
        self.assertEqual(received["host"], "original.invalid")

    def test_cross_origin_redirect_strips_sensitive_headers(self):
        resp = request("GET", self.url("/redirect-other"), follow=True,
                       headers=self.sensitive_headers())
        received = json.loads(decode_body(resp))
        self.assertEqual(resp.status, 200)
        self.assertNotIn("authorization", received)
        self.assertNotIn("cookie", received)
        self.assertNotIn("proxy-authorization", received)
        self.assertEqual(received["host"],
                         f"127.0.0.1:{self.other_server.server_address[1]}")
        self.assertEqual(received["x-keep"], "visible")


class CliTest(ServerFixture):
    def test_human_report(self):
        code, out, err = self.run_cli("GET", self.url("/get"))
        self.assertEqual(code, 0, err)
        for marker in ("HTTP 200", "[OK]", "◆ 计时", "首字节", "◆ 响应头", "◆ 响应体"):
            self.assertIn(marker, out)

    def test_json_output(self):
        code, out, _ = self.run_cli("GET", self.url("/get"), "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["status"], 200)
        self.assertIn("timing", data)
        self.assertIn("body", data)

    def test_body_only(self):
        code, out, _ = self.run_cli("GET", self.url("/target"), "--body-only")
        self.assertEqual(code, 0)
        self.assertEqual(out, "target reached\n")

    def test_header_and_data(self):
        code, out, _ = self.run_cli(
            "POST", self.url("/echo"),
            "-H", "Content-Type: application/json",
            "-d", '{"k": 1}', "--json",
        )
        self.assertEqual(code, 0)
        echo = json.loads(json.loads(out)["body"])
        self.assertEqual(echo["echo"], '{"k": 1}')

    def test_network_error_exit_code(self):
        code, _, err = self.run_cli("GET", "http://127.0.0.1:1/get")
        self.assertEqual(code, 1)
        self.assertIn("请求失败", err)

    def test_malformed_header(self):
        code, _, err = self.run_cli("GET", self.url("/get"), "-H", "没有冒号")
        self.assertEqual(code, 1)
        self.assertIn("名称: 值", err)

    def test_follow_flag(self):
        code, out, _ = self.run_cli("GET", self.url("/redirect"), "-L")
        self.assertEqual(code, 0)
        self.assertIn("target reached", out)
        self.assertIn("↳", out)  # 重定向链展示

    def test_utf8_output_under_legacy_windows_encoding(self):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "cp1252"

        result = subprocess.run(
            [sys.executable, "-m", "httpoke", "GET", self.url("/nocharset")],
            capture_output=True,
            env=env,
        )

        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertIn("中文内容", result.stdout.decode("utf-8"))

    def test_404_shows_warning_mark(self):
        code, out, _ = self.run_cli("GET", self.url("/ghost"))
        self.assertEqual(code, 0)  # 4xx 是服务器的正常响应,不是工具错误
        self.assertIn("[!!]", out)
        self.assertIn("HTTP 404", out)


def _header_value(headers, name):
    for key, value in headers:
        if key.lower() == name.lower():
            return value
    return None


class VendoredLayoutTest(unittest.TestCase):
    def test_cjktable_lives_inside_the_package(self):
        """cjktable 只以私有副本内嵌在包内,不再以顶层包名随 wheel 安装(修复与 cjktable 库互相覆盖)。"""
        src = Path(__file__).resolve().parents[1] / "src"
        self.assertFalse((src / "cjktable").exists(), "cjktable 不应再占用顶层包名")
        self.assertTrue(
            (src / "httpoke" / "_vendor" / "cjktable" / "core.py").is_file(),
            "cjktable 应内嵌在 httpoke/_vendor 下",
        )


if __name__ == "__main__":
    unittest.main()
