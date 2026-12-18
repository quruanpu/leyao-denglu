# auth · 登录器目录

> 本目录集中存放**四个独立登录器**——每个单文件自包含、功能独立、不共享实现代码。
> 这里收纳的是"位置"，不是"实现共享"：四个登录器各自完整实现自己的登录机制，互不依赖。

## 四登录器

| 登录器 | 系统 | 登录机制 | 凭证落点 | CLI |
|---|---|---|---|---|
| `pms_0登录器.py` | PMS 业务系统 | 企微扫码 + 补公司/仓口径 | `%LOCALAPPDATA%\pms-operations-query\credential.json` | `--status` / `--reuse` / `--check` / `--no-remote` |
| `scm_0登录器.py` | SCM 商家平台 | 账密 + 人工验证码 → 按账号策略分流免扫码或企微二次验证 | `%LOCALAPPDATA%\scm-operations-query\credential.json` + `accounts/` 归档 | 同上 + `--account` / `--password` |
| `bi_0登录器.py` | 观远 BI | 企微扫码 + 反查账号信息 | `%LOCALAPPDATA%\bi-operations-query\credential.json` | `--status` / `--reuse` / `--check` / `--no-remote` |
| `ly_0登录器.py` | 云智库 | 企微扫码（helplook OAuth） | `%LOCALAPPDATA%\leyou-cloud\leyou_token.json` | 同上 + `--token-file` / `--wait` / `--quiet` / `--compact` |

## 统一契约（执行器核心依赖）

所有登录器必须保持两个对外契约——`数据查询/查询引擎/执行器核心.py` 的黑盒调度依赖它们：

1. `--status`：只读验证，**绝不弹窗**，stdout 输出含 token 的 JSON（有效则 token 非空）。
2. `--reuse`：凭证有效则复用，失效则弹**原生扫码窗**（tkinter），落库后退出。

执行器核心的 `auto_login()`：`--status` 验证 → 失效则 `Popen(--reuse)` → 每 2 秒轮询 `--status` → 拿到凭证 terminate → 重试原请求一次。Agent 不索要 token、不代扫码、不自写登录流程。

## 凭证边界

- 四系统凭证**逐系统独立**，落不同子目录，不得互推互传。
- SCM 特殊：一次登录双写主凭证 + `accounts/credential_<account>.json` 归档（带 `.lock` 文件锁），`--account` 可切换。
- 云智库凭证由本目录 `ly_0登录器.py` 自管，落 `%LOCALAPPDATA%\leyou-cloud\leyou_token.json`；

## 边界

- 本目录**只放登录实现**，不放业务逻辑、不放 API 契约。
- 业务口径知识查询走 `../../../默认信息库/`（默认信息库），其云智库登录器独立服务知识检索场景。
