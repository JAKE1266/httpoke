# 更新日志

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 格式,
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.0.0] - 2026-11-21

### 新增
- 任意 HTTP 方法与自定义请求头 / 请求体(标准库 `http.client`,支持 https)
- 计时三段分解:建连(含 DNS/TLS)→ 首字节 → 总耗时
- 重定向:默认不跟随(让你看见 301/302);`-L` 跟随并展示每一跳,
  303 与 301/302 的写方法自动降级为 GET,环路超限报错
- 响应头对齐表格;响应体按 charset 解码(缺省回退 UTF-8),预览超宽截断
- `--json` 结构化输出;`--body-only` 管道友好;`-H` 可重复
- 网络错误封装为结果对象(不抛异常),stderr 输出、退出码 1
- 23 个端到端测试:标准库 http.server 起真实本地服务,不发外网请求;
  GitHub Actions 三系统 × 三 Python 版本 CI
