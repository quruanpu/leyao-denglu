# 登录器合集

本目录是一组**独立的通用登录工具**，每个都是单文件、自包含、可独立运行。

**本合集是通用工具包，不隶属于任何特定技能、系统或项目。** 任何需要对接这些系统的程序、脚本或 Agent 都可以调用，调用方只需按下方契约使用，不需要了解内部实现。

---

## 包含哪些登录器

| 登录器文件 | 对接系统 | 登录机制 | 凭证落点 |
|---|---|---|---|
| `pms_0登录器.py` | PMS 业务系统 | 企微扫码 + 补公司/仓口径 | `%LOCALAPPDATA%\pms-operations-query\credential.json` |
| `scm_0登录器.py` | SCM 商家平台 | 账密 + 人工验证码 → 按账号策略分流免扫码或企微二次验证 | `%LOCALAPPDATA%\scm-operations-query\credential.json`（另含 `accounts/` 归档）|
| `bi_0登录器.py` | 观远 BI | 企微扫码 + 反查账号信息 | `%LOCALAPPDATA%\bi-operations-query\credential.json` |
| `ly_0登录器.py` | 云智库（helplook 知识库）| 企微扫码（OAuth）| `%LOCALAPPDATA%\leyou-cloud\leyou_token.json` |
| `ysb_0登录器.py` | 药师帮 PC | PC 扫码登录（取二维码 → 轮询状态 → 取用户信息）| `%LOCALAPPDATA%\ysb-operations-query\credential.json` |

> 凭证落点为 Windows 路径；Linux/Mac 使用对应的 `$XDG_DATA_HOME` 或 `~/.local/share` 目录（以各登录器 `--help` 说明为准）。

---

## 通用调用契约

所有登录器遵循同一套命令行接口，调用方据此实现"检测 → 登录 → 取凭证"流程：

```bash
# 环境自检（首次使用，检查依赖与凭证目录）
python <登录器>.py --check

# 只读验证已有凭证（绝不弹窗）
python <登录器>.py --status

# 登录：凭证有效则复用，失效才弹二维码窗
python <登录器>.py --reuse
```

- `--status`：stdout 输出 JSON。凭证有效时 `authenticated=true` 且含 token；未登录返回 `authenticated=false`（退出码非 0）。
- `--reuse`：凭证有效直接返回；失效则弹出原生扫码窗（tkinter），用户扫码确认后凭证落盘并退出。
- `--check`：检查环境（如 tkinter、凭证目录可写），异常时给出修复指引。

**典型调用流程**（任何调用方通用）：
```
1. 运行 --status
2. 若 authenticated=true → 从凭证文件读取 token，直接使用
3. 若失效 → 运行 --reuse，提示用户扫码，等待落盘
4. 落盘后重新 --status 确认，再读取凭证
```

**纪律**：调用方不索要 token、不代用户扫码、不自行实现登录协议、不绕过鉴权；token 只在内存使用，不打印、不记录、不回显。

---

## 各登录器补充说明

### pms_0登录器.py
企微扫码登录 PMS 业务系统，登录后补充公司/仓口径信息。凭证落 `pms-operations-query` 目录。

### scm_0登录器.py
SCM 商家平台登录：账密 + 人工验证码，按账号策略分流（免扫码或企微二次验证）。
- 额外参数：`--account <账号>` / `--password <密码>` 可指定账号。
- 特殊：一次登录双写主凭证 + `accounts/credential_<账号>.json` 归档（带文件锁）。

### bi_0登录器.py
企微扫码登录观远 BI，登录后反查账号信息。凭证落 `bi-operations-query` 目录。

### ly_0登录器.py
企微扫码登录云智库（helplook 知识库，OAuth 流程）。
- 额外参数：`--token-file <路径>` / `--wait <秒>` / `--quiet` / `--compact`。
- 凭证落 `leyou-cloud` 目录，字段含 `token`、`uuid`、`login_at`、`expires_at`、`watermark`。

### ysb_0登录器.py
药师帮 PC 扫码登录：取二维码 → 轮询扫码状态 → 取用户信息 → 落凭证。
- 凭证落 `ysb-operations-query` 目录；项目内 `ysb_session.json` 是同一份凭证的镜像（供既有客户端读取）。
- 凭证为明文存储，依赖用户级目录 ACL 保护，请勿外传。

---

## 依赖与边界

- **依赖**：Python 3；`ly_0登录器.py` 与 `ysb_0登录器.py` 需要 `requests` 库，其余主要用标准库。二维码弹窗需要 `tkinter`（Python 标准库，安装时勾选 tcl/tk）。
- **凭证隔离**：五个系统的凭证各自独立、落不同目录，不可互推互传。
- **职责边界**：本合集**只提供登录能力**——不提供业务 API 契约、不提供数据查询逻辑、不提供口径知识。调用方负责各自的业务请求。
- **通用性**：本合集可被任何程序、脚本或 Agent 调用，不绑定任何特定使用方。
