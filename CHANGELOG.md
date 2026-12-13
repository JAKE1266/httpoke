# 更新日志

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 格式,
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。
## [1.0.3] - 2026-12-13

### 修复
- 内嵌的 cjktable 移入 `httpoke._vendor`,安装时不再往环境里装顶层 `cjktable` 包。
  此前与真正的 cjktable(0.2.0)或其他同样内嵌它的系列工具一起安装时会互相覆盖:
  cjktable 被静默降级为 0.1.0、`wrap` 不可用
- 内嵌的 cjktable 副本随包附带 MIT 许可证
- 测试用的本地服务器在应答前读完请求体,消除 Windows 上偶发的
  ConnectionAbortedError(此前约 6% 的请求会随机失败;只影响测试稳定性)

### 变更
- 新增源码布局回归测试,共 28 个用例
- sdist 包含更新日志与全部测试文件

## [1.0.2] - 2026-11-30

### 修复
- 跟随重定向时,跨源(协议、主机或有效端口变化)移除 `Authorization`、
  `Cookie`、`Proxy-Authorization` 与显式 `Host`,避免凭据泄露和错误路由
- 同源重定向继续保留自定义请求头;跨源后由 `http.client` 按目标重建 `Host`
- CI 使用当前 Actions 运行时,并增加版本标签触发与真实 wheel 安装验证

### 测试
- 新增同源保留、跨源剥离、Host 重建及有效端口/协议判定回归测试

## [1.0.1] - 2026-11-26

### 修复
- 移除重复的 `cjktable` VCS 依赖,保留已内嵌实现,发布包零运行时依赖
- CI 改为构建并离线安装真实 wheel,再运行测试与干净环境 CLI 冒烟
- 修复 src 布局冒烟缺少导入路径、Windows 管道掩盖命令失败的问题
- Ubuntu 固定为 24.04,确保 Python 3.9 在 CI 可用
- Windows 旧代码页环境下强制 UTF-8 标准输出,避免中文报告崩溃
- 修正 README 的安装命令、开发测试命令与测试数量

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
