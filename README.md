# httpoke

> 零依赖的 HTTP 接口调试命令行工具:计时分解、响应头表格、重定向链。
> `curl` 的中文答案——运行时仅用 Python 标准库,零第三方依赖。

![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Dependencies](https://img.shields.io/badge/dependencies-0-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

## ✨ 特性

- ⏱ **计时三段分解**:建连(含 DNS/TLS)→ 首字节 → 总耗时,慢接口一眼定位慢在哪
- 📋 **响应头表格**:基于 cjktable 的对齐表格,重复头(如 Set-Cookie)完整保留
- 🔀 **重定向链**:默认不跟随(调试就该看见 301/302);`-L` 跟随并打印每一跳,
  303 与 301/302 的写方法自动降级 GET,环路超限明确报错;跨源自动剥离
  `Authorization`、`Cookie`、`Proxy-Authorization` 与显式 `Host`
- 🈶 **编码处理**:响应体按 Content-Type 的 charset 解码,缺省回退 UTF-8
- 📤 **管道友好**:`--body-only` 只输出响应体,`--json` 输出完整结构化结果
- 🛡 **错误即结果**:连接拒绝、超时等网络错误封装进结果对象并写入 stderr,
  退出码 1——方便脚本判断
- 🧪 **真端到端测试**:28 个用例,测试用标准库 `http.server` 起真实本地服务,
  全程不发外网请求;CI 会构建并离线安装 wheel,再验证已安装的 CLI

## 📦 安装

```bash
git clone https://github.com/JAKE1266/httpoke.git
cd httpoke
python -m pip install .
httpoke --help
```

`cjktable` 排版库以私有副本内嵌在 `src/httpoke/_vendor/`,不安装为顶层包
(可与真正的 [cjktable](https://github.com/JAKE1266/cjktable) 库共存),安装过程不会从 Git 仓库拉取依赖。

## 🚀 快速上手

```bash
# GET 一个接口
httpoke GET http://127.0.0.1:8000/api/items

# POST JSON
httpoke POST http://127.0.0.1:8000/echo -H "Content-Type: application/json" -d '{"name":"测试"}'

# 跟随重定向并只看最终响应体
httpoke GET https://example.com -L --body-only

# JSON 输出给脚本用
httpoke GET http://127.0.0.1:8000/api --json
```

### 效果预览

```
GET http://127.0.0.1:51510/redirect
[跳转] HTTP 302 Found

◆ 计时
  建连 0.001 s | 首字节 0.006 s | 总耗时 0.023 s
  ↳ GET 302 http://127.0.0.1:51510/redirect (0.006 s)

◆ 响应头(4 个)
响应头          值
--------------  ---------------------------
Server          BaseHTTP/0.6 Python/3.11.9
Location        /target

◆ 响应体(0 B)
```

## 🧰 参数一览

```
httpoke <方法> <URL> [选项]
  -H "名称: 值"   附加请求头(可重复)
  -d 数据         请求体(str 自动 UTF-8 编码)
  -t 秒           超时(默认 10)
  -L              跟随重定向
  --body-only     只输出响应体
  --body-max N    报告模式响应体预览预算(默认 800)
  --json          JSON 输出(含计时与每一跳)
```

退出码:`0` 成功;`1` 网络失败(如连接拒绝、超时);`2` 用法错误。

## ❓ 常见问题

**Q: 为什么默认不跟随重定向?**
调试工具的本职是让你看见服务器的真实行为。加 `-L` 才会跟随,
且每一跳的方法、状态码、耗时都会打印。

**Q: 跟随重定向会泄露凭据吗?**
不会跨源转发 `Authorization`、`Cookie`、`Proxy-Authorization` 或显式 `Host`。
协议、主机或有效端口变化后,这些头会被移除,并由 `http.client` 按目标重建 `Host`;
同源重定向仍保留自定义请求头。

**Q: 计时准吗?**
用 `time.perf_counter` 分段计量:显式 `connect()` 后开始发请求,
首字节 = 收到响应头,总耗时 = 读完全部响应体。

**Q: 会发外网请求吗?**
只有你命令里明确指定的 URL。测试套件全部走 127.0.0.1 随机端口。

**Q: 想发布到 PyPI?**
`httpoke` 是占位名,发布前请在 `pyproject.toml` 换一个未被占用的名字。

## 📁 项目结构

```
httpoke/
├── .github/workflows/ci.yml   # CI:三系统 × Python 3.9-3.13
├── src/httpoke/
│   ├── core/
│   │   ├── client.py          # 请求执行、计时、重定向、错误封装
│   │   └── render.py          # 报告渲染(排版来自私有内嵌的 cjktable)
│   ├── _vendor/cjktable/      # 私有内嵌的 CJK 终端排版库(不安装为顶层包)
│   └── cli.py                 # 命令行入口
├── tests/                     # 28 个端到端测试与 wheel 安装冒烟
└── pyproject.toml
```

## 🧪 开发与测试

```bash
python -m pip install .
python -m pip install build
python -m unittest discover -s tests -v
python -m build
python tests/smoke_installed.py
```

## 🗺 路线图

- [ ] `--download 文件名` 响应体落盘
- [ ] 请求重放与 `-r` 计时统计(N 次取中位数)
- [ ] Cookie 会话保持

## 📄 许可证

[MIT](LICENSE) —— 可自由使用、修改与分发。

---

*同系列项目:[PyToolBox](https://github.com/JAKE1266/py-toolbox) 多功能工具箱 · [CashBook](https://github.com/JAKE1266/cashbook) 命令行记账本 · [gitdash](https://github.com/JAKE1266/gitdash) Git 终端仪表盘 · [DevBox](https://github.com/JAKE1266/devbox) 前端开发工具箱 · [csvq](https://github.com/JAKE1266/csvq) SQL 查 CSV · [cjktable](https://github.com/JAKE1266/cjktable) CJK 排版微库 · [duviz](https://github.com/JAKE1266/duviz) 磁盘占用可视化 · [mdown](https://github.com/JAKE1266/mdown) Markdown→HTML · [msite](https://github.com/JAKE1266/msite) 静态文档站 · [crony](https://github.com/JAKE1266/crony) cron 表达式解析 · [pomo](https://github.com/JAKE1266/pomo) 番茄钟 · [termplot](https://github.com/JAKE1266/termplot) 终端数据图表 · [filewatch](https://github.com/JAKE1266/filewatch) 目录变更监控 · [packpeek](https://github.com/JAKE1266/packpeek) 压缩包检查与安全解压 · [statline](https://github.com/JAKE1266/statline) 统计摘要 · [difftool](https://github.com/JAKE1266/difftool) 文本差异 · [wordfreq](https://github.com/JAKE1266/wordfreq) 词频统计 · [hexview](https://github.com/JAKE1266/hexview) 十六进制查看器 · [quicktodo](https://github.com/JAKE1266/quicktodo) 待办清单 · [envcheck](https://github.com/JAKE1266/envcheck) .env 校验 · [ipcalc](https://github.com/JAKE1266/ipcalc) 子网计算器 · [quickjournal](https://github.com/JAKE1266/quickjournal) 速记日志 · [csv2md](https://github.com/JAKE1266/csv2md) CSV→Markdown · [namecase](https://github.com/JAKE1266/namecase) 命名风格转换 · [dirsinc](https://github.com/JAKE1266/dirsinc) 目录增量同步 · [stopwatch](https://github.com/JAKE1266/stopwatch) 正计时秒表 · [wordwrap](https://github.com/JAKE1266/wordwrap) 按显示宽度换行 · [mdtoc](https://github.com/JAKE1266/mdtoc) Markdown 目录生成 · [checksum](https://github.com/JAKE1266/checksum) 批量校验和 · [gitignore-gen](https://github.com/JAKE1266/gitignore-gen) .gitignore 模板 · [filefind](https://github.com/JAKE1266/filefind) 文件搜索 · [filedupe](https://github.com/JAKE1266/filedupe) 重复文件查找 · [passgen](https://github.com/JAKE1266/passgen) 密码/口令生成 · [logparse](https://github.com/JAKE1266/logparse) 访问日志分析 · [batchrename](https://github.com/JAKE1266/batchrename) 批量重命名 · [srttool](https://github.com/JAKE1266/srttool) SRT 字幕工具 · [unitconv](https://github.com/JAKE1266/unitconv) 单位换算 · [csvlint](https://github.com/JAKE1266/csvlint) CSV 数据校验 · [datecalc](https://github.com/JAKE1266/datecalc) 日期计算 · [jsonfmt](https://github.com/JAKE1266/jsonfmt) JSON 格式化 · [colortool](https://github.com/JAKE1266/colortool) 颜色换算与对比度 · [codec](https://github.com/JAKE1266/codec) 编解码工具 · [emoji](https://github.com/JAKE1266/emoji) emoji 处理*
