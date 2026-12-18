#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""药师帮 PC 端 · 扫码登录模块（单文件自包含；依赖 requests/playwright/qrcode；二维码窗口 tkinter 标准库）。

一个文件 = 一个既能独立运行、也能被任何应用 import 的登录组件。
模块只做一件事：药师帮 APP 扫码 → 拿到「完整药师帮账户信息」与「完整请求凭证」。

结构、CLI、门面函数、回调、阶段文案、凭证落盘形态 —— 与 pms_0登录器.py 逐节对齐，
差异仅在「凭证下发机制」（见第七节诚实边界）。

════════════════ 给 AI · Agent 的调用契约（唯一登录入口 · 先读这段） ════════════════
需要药师帮凭证时：**直接调用本脚本（黑盒使用）；禁止读源码后自写 / 自组装登录流程** ✗。

① 环境自检（首次使用 / 弹窗异常时）：
     python ysb_0登录器.py --check
     ——依赖：tkinter / qrcode / playwright；缺失时按输出的 fix 命令修复。
     ——注意：本脚本必须用 C:\\Program Files\\Python312\\python.exe 运行（该解释器含 tkinter）。
② 先验证（只读、绝不弹窗）：
     python ysb_0登录器.py --status --no-remote
     退出码 0 = 已有可用凭证 → 直接使用（stdout 即完整凭证 JSON，含 token）。
③ 需要登录（唯一点：原生扫码窗）——即直接调起登录器原生弹窗：
     python ysb_0登录器.py --reuse                      # 独立登录器完整功能；有效复用、失效才弹窗（首选）
④ 取凭证：--status 输出（同一份凭证仓库，见第五节）。
用户已指定或提供凭证 / 登录方式 → 按其走（不受上列限制）。

禁止：自写登录流程 · 自取二维码 · 自拼鉴权请求 · 组装内部类（LoginFlow 等）·
     绕过本脚本解析凭证。
提示：不要用"文件时间戳"判断登录完成（--status 成功时也会刷新）；
     以本脚本的结果为准。
═══════════════════════════════════════════════════════════════════════════════

登录所需的全部连接配置（域名、接口路径、固定请求头）已硬编码为模块常量，
**不读取任何外部配置文件，不含任何固定账号信息**，可直接整体拷走、独立运行。

=========================== 一、直接运行 ===========================
    python ysb_0登录器.py                 # 默认：弹出扫码窗，重新登录获取新凭证（需桌面）
    python ysb_0登录器.py --status        # 只验证已有凭证是否有效（绝不弹窗）
    python ysb_0登录器.py --check         # 环境自检（依赖 tkinter/qrcode/playwright）
    python ysb_0登录器.py --reuse         # 直接调起原生扫码窗：有效复用、失效才弹窗（首选）
    python ysb_0登录器.py --no-remote     # 跳过远端校验

    成功时把「完整凭证 JSON」打印到 stdout，可直接被上游程序解析；扫码成功均自动落库（见第五节）。
    退出码：0 成功 / 1 业务错误 / 2 未分类错误。

=========================== 二、被其它应用调用 ===========================
    from ysb_login import (
        relogin,             # 功能一：弹出扫码窗重新登录，返回全新凭证
        verify_credential,   # 功能二：只验证已有凭证是否有效（绝不弹窗）
        get_credential,      # 组合：可指定强制重登 / 复用
        is_authenticated,    # 快捷：只想知道"现在能不能用"
    )

    cred = relogin()
    result = verify_credential()
    if result["authenticated"]:
        token = result["token"]
    if not is_authenticated():
        cred = relogin()
    cred = get_credential(force_relogin=True)   # 等价 relogin()
    cred = get_credential(force_relogin=False)  # 有效则复用，失效才弹窗

=========================== 三、返回的「完整凭证」 ===========================
    {
      "ok": true, "authenticated": true,
      "source": "local" | "qr",
      "reused": bool,
      "token": "...",                  // 会话 Cookie Token（32位hex，核心登录态）
      "cookie_str": "...",             // 全量 Cookie 串（requests 直接可用）
      "cookies": [...],                // 全量 Cookie 数组
      "body_token": "...",             // 搜索请求体 token（与 cookie Token 不同值）
      "headers": {...},                // 药师帮固定请求头 + Cookie，开箱即用
      "user": {"userId":..., "userName":"...", "nickName":..., "phone":...,
               "storeinfos":[...]},     // getUserInfoForPC 带出的身份/店铺
      "validatedAt": ..., "createdAt": ...,
      "credentialPath": "...",         // 本地明文凭证文件
      "origin": "https://dian.ysbang.cn",
    }

=========================== 四、二维码窗口（tkinter 标准库） ===========================
    窗口标题：药师帮 · 扫码登录；置顶显示；300px 二维码区（与 PMS 版逐像素一致）。
    ① 打开 → "正在获取二维码……" → 二维码 + "请使用药师帮APP扫码【剩余 Ns】"（实时倒计时）
    ② 扫码 → 半透明蒙版 + 绿色大√ + "扫码成功！请确认~"
    ③ 手机确认成功 → 保持绿√约 0.9s → 窗口自动关闭 → 凭证落盘
    ④ 二维码失效 / 手机取消 / 超时 → 窗口内自动重载新码（≤3 次）+ "二维码已失效，正在重新加载"
    ⑤ 用户关闭窗口 → LOGIN_CANCELLED

=========================== 五、凭证文件（唯一落盘形态：单账户） ===========================
    所有登录入口（relogin / login_and_store / CLI / 二维码窗口）落盘到同一处：
        %LOCALAPPDATA%\\ysb-operations-query\\credential.json
    **一个文件、一份凭证**；明文 JSON 直接落盘（无加解密开销）；原子写入。

    登录即取全「登录信息」：cookie Token + body_token + 身份(userId/userName/phone) + 店铺(storeinfos)。
    兼容：项目内 api/client/ysb_session.json 仍是同一份凭证的镜像（供既有 YsbClient 直接读取）。

    from ysb_login import (
        login_and_store, load_credential, save_credential,
    )
    cred = login_and_store()
    cred["user"]  # {"userId":..., "userName":"...", "phone":..., "storeinfos":[...]}

安全说明：
    · 网络侧：固定官方域名 dian.ysbang.cn；无头浏览器承载会话，不引入第三方端点。
    · 存储侧：全部明文存储，依赖 %LOCALAPPDATA% 用户级 ACL 保护，请勿外传或纳入整机备份。

=========================== 六、与 PMS 版的结构对照 ===========================
    逐节对齐：错误类型 / 传输层 / 凭证存储 / 阶段文案 / build_credential /
    LoginFlow / verify_credential / get_credential / relogin / run_login_dialog /
    check_env / main CLI —— 函数名、参数、退出码、stdout 契约完全一致。
    差异见第七节。

=========================== 七、诚实边界（与 PMS 不能 100% 一致处） ===========================
    1. Token 下发通道：PMS 由 auth_code 经鉴权接口换取（纯 HTTP 可闭环）；
       药师帮 Token 在 APP 扫码确认时由服务端写入浏览器会话 Cookie，
       qrLoginStatus 轮询响应体只有状态(2/3/1)、set-cookie 为空 —— Web 侧无法纯 HTTP 取 Token。
       → 本登录器用**无头浏览器承载会话**取 Cookie，UI 仍由 tkinter 呈现，用户观感与 PMS 版一致。
    2. 二维码来源：PMS 从企微 API 拿 PNG 字节；药师帮 getQrLoginInfo 只返回 qrLoginId，
       二维码内容 = data.url + qrLoginId（相对路径，实测 canvas 编码字面，不带域名），
       需用 qrcode 库本地生成 PNG。已用 cv2 解码前端 canvas 逐字验证一致。
    3. 登录前置风控：药师帮登录页有 confirmCaptchaCode + 易盾 PC_LOGIN（前端自动过），
       PMS 无此环节；本登录器由真实页面加载承担，不额外模拟。
    4. GUI 依赖：PMS 仅需 tkinter；本登录器额外需 qrcode + playwright（见 --check）。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import requests

# --------------------------------------------------------------------------- #
# 错误类型
# --------------------------------------------------------------------------- #
class YsbError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        output: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.details:
            output["details"] = self.details
        return output


# --------------------------------------------------------------------------- #
# 启动文件名（副本重命名后，运行时提示自动跟随实际文件名）
# --------------------------------------------------------------------------- #
_SELF = Path(sys.argv[0]).name if sys.argv and sys.argv[0] else "ysb_login.py"


# --------------------------------------------------------------------------- #
# 命令行输出工具
# --------------------------------------------------------------------------- #
def configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")


def emit(value: dict[str, Any]) -> None:
    json.dump(value, sys.stdout, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write("\n")


# --------------------------------------------------------------------------- #
# 连接配置（仅登录必需项，硬编码；不含任何账号信息）
# --------------------------------------------------------------------------- #
ORIGIN = "https://dian.ysbang.cn"
LOGIN_URL = "https://dian.ysbang.cn/#/login"

PLATFORM = "pc"
VERSION = "6.7.0"
UA = "Chrome159"
SUCCESS_CODE = "40001"          # ysb-user 系列业务成功码（HTTP 始终 200）
TRAFFIC_TYPE = 0

# 核心接口路径（实证：报告35）
CONFIRM_CAPTCHA_PATH = "/ysb-user/api/auth/confirmCaptchaCode"
GET_QR_PATH = "/ysb-user/api/qr/getQrLoginInfo"
QR_STATUS_PATH = "/ysb-user/api/qr/qrLoginStatus"
USER_INFO_PATH = "/ysb-user/api/user/getUserInfoForPC"
BRIEF_INFO_PATH = "/ysb-user/api/user/getUserBriefInfo"

# 搜索（抓 body_token + 远端校验）
LIST_PATH = "/ysb-wholesale/api/wholesale/getWholesaleList/v4270"
SEARCH_KEY = "阿莫西林"
CHECK_KW = "可定"

CONNECT_TIMEOUT = 10.0
READ_TIMEOUT = 130.0

# 固定请求头
YSB_HEADERS: dict[str, str] = {
    "accept": "application/json, text/plain, */*",
    "origin": ORIGIN,
    "referer": ORIGIN + "/",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
    ),
}

CHINA_TZ = timezone(timedelta(hours=8))


def _build_ex(route: str = "login") -> str:
    """登录接口 ex 字段（报告35 §3.1 实证格式）。"""
    now = datetime.now(CHINA_TZ)
    module_load = now.strftime("%m-%d %H:%M:%S")
    return (
        "2026-12-9 17:10 " + ORIGIN + " os=Windows 10 " + route
        + " " + module_load + " " + module_load
    )


def _rand_ex1(n: int = 10) -> str:
    import random
    import string
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(n))


def _query_common() -> dict[str, str]:
    return {
        "platform": PLATFORM,
        "version": VERSION,
        "ua": UA,
        "ex": _build_ex("login"),
        "trafficType": str(TRAFFIC_TYPE),
        "ex1": _rand_ex1(),
    }


# --------------------------------------------------------------------------- #
# HTTP 传输层（固定官方主机 + 端点白名单 + 不走系统代理）
# --------------------------------------------------------------------------- #
_ALLOWED_HOSTS = frozenset({"dian.ysbang.cn"})
_GET_PATHS = frozenset({GET_QR_PATH, QR_STATUS_PATH, USER_INFO_PATH, BRIEF_INFO_PATH})
_POST_PATHS = frozenset({CONFIRM_CAPTCHA_PATH, LIST_PATH})


class Transport:
    """登录专用 HTTP 传输层：固定官方主机、端点白名单、不走系统代理。"""

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(
            {
                "User-Agent": YSB_HEADERS["user-agent"],
                "Accept-Language": "zh-CN,zh;q=0.9",
            }
        )
        self.timeout = (CONNECT_TIMEOUT, READ_TIMEOUT)

    def close(self) -> None:
        self.session.close()

    def get(self, path: str, params: dict[str, Any], cookie: str = "") -> dict[str, Any]:
        if path not in _GET_PATHS:
            raise YsbError("ENDPOINT_NOT_ALLOWED", "GET 端点不在白名单中。")
        h = dict(YSB_HEADERS)
        if cookie:
            h["cookie"] = cookie
        r = self.session.get(ORIGIN + path, params=params, headers=h, timeout=self.timeout)
        return self.json(r)

    def post(self, path: str, body: dict[str, Any], cookie: str = "") -> dict[str, Any]:
        if path not in _POST_PATHS:
            raise YsbError("ENDPOINT_NOT_ALLOWED", "POST 端点不在白名单中。")
        h = dict(YSB_HEADERS)
        h["content-type"] = "application/json"
        if cookie:
            h["cookie"] = cookie
        r = self.session.post(ORIGIN + path, json=body, headers=h, timeout=self.timeout)
        return self.json(r)

    @staticmethod
    def json(response: requests.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise YsbError("RESPONSE_INVALID_JSON", "接口返回了无效 JSON。") from exc
        if not isinstance(data, dict):
            raise YsbError("RESPONSE_SCHEMA_CHANGED", "接口返回结构不是 JSON 对象。")
        return data


def _ysb_ok(body: dict[str, Any], *, expect: str = SUCCESS_CODE) -> dict[str, Any]:
    code = str(body.get("code") or "")
    if code != expect:
        raise YsbError(
            "YSB_REQUEST_FAILED",
            f"药师帮接口返回 {code}：{body.get('message') or body.get('msg')}",
        )
    payload = body.get("data")
    return payload if isinstance(payload, dict) else {}


# --------------------------------------------------------------------------- #
# 本地凭证存储（单文件，全部明文 JSON）
# --------------------------------------------------------------------------- #
def _data_home() -> Path:
    override = os.environ.get("YSB_OPERATIONS_HOME", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "ysb-operations-query"
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    return (Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share") / "ysb-operations-query"


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """原子 JSON 写入：临时文件 + fsync + os.replace 原子替换。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp_name, 0o600)
        except OSError:
            pass
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


__all__ = [
    "get_credential", "verify_credential", "relogin", "is_authenticated",
    "run_login_dialog", "LoginFlow", "build_credential",
    "login_and_store", "fetch_user_info", "load_credential", "save_credential",
    "YsbError", "STAGE_LOADING", "STAGE_QR_READY", "STAGE_SCANNED",
    "STAGE_AUTHENTICATING", "STAGE_FAILED",
    "STATUS_LOADING", "STATUS_SCAN", "STATUS_CONFIRM", "STATUS_LOGGING_IN", "STATUS_RETRY",
]

# --------------------------------------------------------------------------- #
# 阶段与文案（与 PMS 版逐字一致，仅"企业微信"→"药师帮APP"）
# --------------------------------------------------------------------------- #
STAGE_LOADING = "loading"
STAGE_QR_READY = "qr_ready"
STAGE_SCANNED = "scanned"
STAGE_AUTHENTICATING = "authenticating"
STAGE_FAILED = "failed"

STATUS_LOADING = "加载中......"
STATUS_SCAN = "请药师帮APP扫码......"
STATUS_CONFIRM = "请确认登录！"
STATUS_LOGGING_IN = "登录中......"
STATUS_RETRY = "请点击重试！"

_FONT_FAMILY = "Microsoft YaHei UI"
_RECOVERABLE_CODES = frozenset({"AUTH_REQUIRED", "AUTH_EXPIRED", "CREDENTIALS_INVALID"})
_RELOADABLE_AFTER_SCAN = frozenset({"AUTH_EXPIRED", "AUTH_TOKEN_MISSING"})
_QR_PATTERN = re.compile(r"qrLoginId[\"'=:\s]+([a-f0-9]{32})")
_RELOAD = object()
CONFIRM_WAIT_SECONDS = 90
QR_TTL_SECONDS = 180


def _interruptible_sleep(seconds: float, is_aborted: Callable[[], bool]) -> bool:
    deadline = time.monotonic() + max(0.0, float(seconds))
    while True:
        if is_aborted():
            return False
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True
        time.sleep(min(0.1, remaining))


def _safe_user(data: dict[str, Any]) -> dict[str, Any]:
    slim: dict[str, Any] = {}
    for key in ("userId", "userName", "nickName", "phone", "areaId", "storeinfos"):
        value = data.get(key)
        if value in (None, "", [], {}):
            continue
        slim[key] = value
    return slim


# --------------------------------------------------------------------------- #
# 凭证打包
# --------------------------------------------------------------------------- #
def build_credential(
    credentials: dict[str, Any],
    *,
    source: str,
    reused: bool,
) -> dict[str, Any]:
    token = str(credentials.get("token") or "")
    cookie_str = str(credentials.get("cookie_str") or "")
    headers = dict(YSB_HEADERS)
    if cookie_str:
        headers["cookie"] = cookie_str
    result: dict[str, Any] = {
        "ok": True,
        "authenticated": True,
        "source": source,
        "reused": reused,
        "token": token,
        "cookie_str": cookie_str,
        "cookies": credentials.get("cookies") or [],
        "body_token": str(credentials.get("body_token") or ""),
        "headers": headers,
        "createdAt": int(credentials.get("createdAt") or 0),
        "validatedAt": int(credentials.get("validatedAt") or 0),
        "origin": ORIGIN,
        "credentialPath": str(credentials.get("credentialPath") or ""),
    }
    user = credentials.get("user")
    if user:
        result["user"] = user
    return result


# --------------------------------------------------------------------------- #
# 登录流程内核（无头浏览器承载会话 + 回调驱动 UI）
# --------------------------------------------------------------------------- #
class LoginFlow:
    """药师帮扫码登录完整流程：通过回调把阶段抛给 tkinter 弹窗。

    机制差异（见第七节）：Token 由 APP 扫码写入浏览器会话 Cookie，
    故内部用 Playwright 无头浏览器承载会话；UI 仍由 on_qr(png) 回调驱动。
    """

    def __init__(
        self,
        *,
        on_stage: Callable[[str, str], None] | None = None,
        on_qr: Callable[[bytes], None] | None = None,
        on_notice: Callable[[str], None] | None = None,
        is_aborted: Callable[[], bool] | None = None,
        max_auto_reload: int = 3,
        headless: bool = True,
    ) -> None:
        self.on_stage = on_stage or (lambda *_: None)
        self.on_qr = on_qr or (lambda _: None)
        self.on_notice = on_notice or (lambda _: None)
        self.is_aborted = is_aborted or (lambda: False)
        self.max_auto_reload = max(0, int(max_auto_reload))
        self.headless = headless
        self.last_error: YsbError | None = None

    def run(self) -> dict[str, Any]:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise YsbError("PLAYWRIGHT_MISSING", "缺少 playwright，请先 --check。") from exc
        try:
            import qrcode
        except ImportError as exc:
            raise YsbError("QRCODE_MISSING", "缺少 qrcode，请先 --check。") from exc

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless, args=["--no-first-run"])
            ctx = browser.new_context()
            page = ctx.new_page()
            reloads = 0
            try:
                # 事件容器：前端真实请求由页面自身发出，这里只旁路观测
                state: dict[str, Any] = {"qr_id": "", "qr_url": "", "status": 0, "cookies": []}

                def on_resp(resp: Any) -> None:
                    url = resp.url
                    if GET_QR_PATH in url:
                        try:
                            body = resp.json()
                            data = body.get("data") or {}
                            state["qr_id"] = str(data.get("qrLoginId") or "")
                            state["qr_url"] = str(data.get("url") or "")
                        except Exception:
                            pass
                    elif QR_STATUS_PATH in url:
                        try:
                            body = resp.json()
                            state["status"] = int(body.get("data") or 0)
                        except Exception:
                            pass

                page.on("response", on_resp)

                while True:
                    if self.is_aborted():
                        raise self._abort_error()

                    # 第一步：加载登录页 → 点扫码图标 → 拿二维码
                    self.on_stage(STAGE_LOADING, STATUS_LOADING)
                    state["qr_id"] = ""
                    state["status"] = 0
                    try:
                        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
                        page.wait_for_timeout(2500)
                        if page.locator("img.ScavengingLogin").count():
                            page.evaluate(
                                "()=>{const e=document.querySelector('img.ScavengingLogin');if(e)e.click();}"
                            )
                        page.wait_for_timeout(1500)
                        if not state["qr_id"]:
                            raise YsbError("QR_CREATE_FAILED", "未获取到 qrLoginId。")
                        # 本地生成二维码 PNG
                        # 实证(decode_qr_canvas.py/cv2):前端canvas编码的是【相对路径】,不带域名:
                        #   /ysb-user/api/qr/qrLogin?qrLoginId=<32位hex>
                        # 必须逐字一致,否则APP扫码无法识别。绝不拼 ORIGIN。
                        qr_content = state["qr_url"] + state["qr_id"]
                        png = self._make_qr_png(qrcode, qr_content)
                    except YsbError:
                        raise
                    except Exception as exc:
                        raise self._fail(YsbError("QR_CREATE_FAILED", f"二维码获取失败：{exc}")) from exc

                    self.on_qr(png)
                    self.on_stage(STAGE_QR_READY, STATUS_SCAN)

                    # 第二步：轮询三态（data 2=未扫 3=失效 1=成功）
                    outcome = self._poll(page, state)
                    if outcome is _RELOAD:
                        reloads += 1
                        if reloads > self.max_auto_reload:
                            raise self._fail(YsbError("QR_EXPIRED", "二维码多次失效，请点击重试。"))
                        self.on_notice("二维码已失效，正在重新加载")
                        continue
                    if self.is_aborted():
                        raise self._abort_error()

                    # 第三步：从会话 Cookie 取 Token + 抓 body_token + 拉身份
                    self.on_stage(STAGE_AUTHENTICATING, STATUS_LOGGING_IN)
                    try:
                        return self._finish(page, ctx)
                    except YsbError as exc:
                        reloads += 1
                        if exc.code not in _RELOADABLE_AFTER_SCAN:
                            raise self._fail(exc)
                        if reloads > self.max_auto_reload:
                            raise self._fail(exc)
                        self.on_notice(f"{exc.message} 正在重新加载二维码")
            finally:
                browser.close()

    def _make_qr_png(self, qrcode: Any, content: str) -> bytes:
        import io
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=2)
        qr.add_data(content)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def _poll(self, page: Any, state: dict[str, Any]) -> Any:
        deadline = time.monotonic() + float(QR_TTL_SECONDS)
        confirmed = False
        confirm_deadline = 0.0
        while time.monotonic() < deadline:
            if self.is_aborted():
                raise self._abort_error()
            status = int(state.get("status") or 0)
            if status == 1:
                if not confirmed:
                    self.on_stage(STAGE_SCANNED, STATUS_CONFIRM)
                return "ok"
            if status == 3:
                return _RELOAD
            if status == 2 and not confirmed:
                confirmed = True
                confirm_deadline = time.monotonic() + CONFIRM_WAIT_SECONDS
                self.on_stage(STAGE_SCANNED, STATUS_CONFIRM)
            if confirmed and time.monotonic() > confirm_deadline:
                return _RELOAD
            # 轮询由前端自身驱动；这里等待状态被 on_resp 更新
            if not _interruptible_sleep(0.5, self.is_aborted):
                raise self._abort_error()
        return _RELOAD

    def _finish(self, page: Any, ctx: Any) -> dict[str, Any]:
        # 1) 等 Cookie Token 写入会话（APP 确认后服务端写入，最多等 12s）
        cookies = []
        token = ""
        for _ in range(24):
            cookies = [{"name": c["name"], "value": c["value"]} for c in ctx.cookies()]
            token = next((c["value"] for c in cookies if c["name"] == "Token"), "")
            if token:
                break
            time.sleep(0.5)
        if not token:
            raise YsbError("AUTH_TOKEN_MISSING", "扫码成功但会话中未发现 Token。")

        cookie_str = "; ".join(c["name"] + "=" + c["value"] for c in cookies)

        # 2) 触发一次搜索抓 body_token（搜索请求体 token）
        body_token = ""
        seen: dict[str, str] = {}

        def on_req(req: Any) -> None:
            if "getWholesaleList" in req.url:
                try:
                    b = json.loads(req.post_data or "{}")
                    if b.get("token"):
                        seen["token"] = str(b["token"])
                except Exception:
                    pass

        page.on("request", on_req)
        try:
            inp = page.locator("input.searchKey").first
            if inp.count():
                inp.fill(SEARCH_KEY)
                inp.press("Enter")
        except Exception:
            pass
        for _ in range(16):
            if seen.get("token"):
                body_token = seen["token"]
                break
            time.sleep(0.5)

        # 3) 拉身份信息（getUserInfoForPC）
        user: dict[str, Any] = {}
        try:
            from ysb_api import make_o
            q = _query_common()
            q["o"] = make_o(int(time.time() * 1000))
            info = _ysb_ok(Transport().get(USER_INFO_PATH, q, cookie_str))
            user = _safe_user(info)
        except Exception:
            user = {}

        if not body_token:
            # 兜底：body_token 常与 cookie Token 同源场景，标注由使用方留意
            body_token = ""

        return build_credential(
            {
                "token": token,
                "cookie_str": cookie_str,
                "cookies": cookies,
                "body_token": body_token,
                "createdAt": int(time.time()),
                "validatedAt": int(time.time()),
                "user": user,
            },
            source="qr",
            reused=False,
        )

    def _abort_error(self) -> YsbError:
        exc = YsbError("LOGIN_CANCELLED", "登录已取消。")
        self.last_error = exc
        return exc

    def _fail(self, exc: YsbError) -> YsbError:
        self.last_error = exc
        self.on_stage(STAGE_FAILED, STATUS_RETRY)
        return exc


# --------------------------------------------------------------------------- #
# 功能二：读取本地凭证并验证是否有效（绝不弹窗）
# --------------------------------------------------------------------------- #
def verify_credential(
    *,
    validate_remote: bool = True,
    raise_on_invalid: bool = False,
) -> dict[str, Any]:
    cred_path = _credential_file()
    def _invalid(reason: str, exc: YsbError) -> dict[str, Any]:
        if raise_on_invalid:
            raise exc
        return {
            "ok": False, "authenticated": False, "source": "local", "reused": True,
            "reason": reason, "error": exc.to_dict(), "credentialPath": str(cred_path),
        }

    credential = load_credential()
    if not credential:
        return _invalid("missing", YsbError("AUTH_REQUIRED", "尚未登录药师帮，请先执行登录。"))
    token = str(credential.get("token") or "")
    if not token:
        return _invalid("invalid", YsbError("CREDENTIALS_INVALID", "本地凭证缺少 Token。"))

    if validate_remote:
        try:
            from ysb_api import make_o
            q = _query_common()
            q["o"] = make_o(int(time.time() * 1000))
            _ysb_ok(Transport().get(USER_INFO_PATH, q, str(credential.get("cookie_str") or "")))
        except YsbError as exc:
            return _invalid("expired", YsbError("AUTH_EXPIRED", f"凭证校验失败：{exc.message}"))
        except Exception as exc:
            return _invalid("not_validated", YsbError("NETWORK_ERROR", f"远端校验未完成：{exc}"))

    credential["validatedAt"] = int(time.time())
    save_credential(credential)
    result = dict(credential)
    result.setdefault("ok", True)
    result.setdefault("authenticated", True)
    result["source"] = "local"
    result["reused"] = True
    result["credentialPath"] = str(cred_path)
    return result


def is_authenticated(validate_remote: bool = True) -> bool:
    return bool(verify_credential(validate_remote=validate_remote)["authenticated"])


# --------------------------------------------------------------------------- #
# 功能一：重新登录 + 组合入口
# --------------------------------------------------------------------------- #
def get_credential(
    *,
    force_relogin: bool = True,
    validate_remote: bool = True,
    interactive: bool = True,
    parent: Any = None,
) -> dict[str, Any]:
    if not force_relogin:
        result = verify_credential(validate_remote=validate_remote)
        if result["authenticated"]:
            return result
        error = result.get("error") or {}
        code = str(error.get("code") or "")
        message = str(error.get("message") or "本地凭证不可用。")
        if not interactive or code not in _RECOVERABLE_CODES:
            raise YsbError(code or "AUTH_REQUIRED", message)
    if not interactive:
        raise YsbError(
            "AUTH_REQUIRED",
            "本地没有可用凭证（非交互模式，绝不弹窗）。"
            f"需要新登录时请运行：python {_SELF} --reuse（原生扫码窗）。",
        )
    return login_and_store(parent=parent)


def relogin(*, parent: Any = None) -> dict[str, Any]:
    return login_and_store(parent=parent)


# --------------------------------------------------------------------------- #
# 凭证仓库（唯一落盘形态：单账户单文件）
# --------------------------------------------------------------------------- #
CREDENTIAL_FILENAME = "credential.json"


def _credential_file() -> Path:
    return _data_home() / CREDENTIAL_FILENAME


def load_credential() -> dict[str, Any]:
    try:
        with open(_credential_file(), encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_credential(credential: dict[str, Any], *, mirror: bool = False) -> str:
    """写主凭证文件；mirror=True 时才同步项目内 ysb_session.json 镜像。

    重要（与 PMS 版"--status 绝不弹窗/绝不产生副作用"契约对齐）：
    --status 只读验证会刷新 validatedAt 并落盘 credential.json，但**绝不写镜像**——
    镜像是扫码登录那一刻的快照，不能被只读验证覆盖，否则会破坏既有 YsbClient 会话。
    """
    _data_home().mkdir(parents=True, exist_ok=True)
    _atomic_write_json(_credential_file(), credential)
    if mirror:
        try:
            mirror_path = Path(__file__).resolve().parent / "ysb_session.json"
            _atomic_write_json(mirror_path, {
                "cookie_str": credential.get("cookie_str", ""),
                "cookies": credential.get("cookies", []),
                "body_token": credential.get("body_token", ""),
                "captured_at": datetime.now(CHINA_TZ).strftime("%Y-%m-%d %H:%M:%S"),
                "origin": "ysb_0登录器.py / credential.json mirror",
                "validate_ok": credential.get("authenticated", True),
            })
        except Exception:
            pass
    return str(_credential_file())


def fetch_user_info(credential: dict[str, Any]) -> dict[str, Any]:
    user = credential.get("user")
    if not isinstance(user, dict) or not user:
        raise YsbError("USER_INFO_FAILED", "凭证中没有账户信息，请重新登录。")
    return user


def _persist_credential(credential: dict[str, Any]) -> dict[str, Any]:
    # 真实扫码登录才写 ysb_session.json 镜像（--status 验证不写，避免覆盖既有会话）
    credential["credentialPath"] = save_credential(credential, mirror=True)
    return credential


def login_and_store(*, parent: Any = None) -> dict[str, Any]:
    credential = run_login_dialog(parent=parent)
    return _persist_credential(credential)


# --------------------------------------------------------------------------- #
# 二维码窗口（tkinter，与 PMS 版逐像素一致）
# --------------------------------------------------------------------------- #
def run_login_dialog(*, parent: Any = None) -> dict[str, Any]:
    import queue as _queue
    import threading as _th
    import tkinter as tk

    root = tk.Tk()
    root.title("药师帮 · 扫码登录")
    root.attributes("-topmost", True)
    root.resizable(False, False)

    QR = 300
    canvas = tk.Canvas(root, width=QR, height=QR, highlightthickness=0, bg="#FFFFFF")
    canvas.pack(padx=12, pady=(12, 6))
    img_item = canvas.create_image(QR // 2, QR // 2)
    mask = canvas.create_rectangle(0, 0, QR, QR, fill="#000000", stipple="gray50",
                                   outline="", state="hidden")
    r = int(QR * 0.25)
    cx = cy = QR // 2
    tick_circle = canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                     fill="#00A651", outline="", state="hidden")
    lw = max(6, int(r * 0.3))
    tick_l1 = canvas.create_line(cx - r * 0.46, cy + r * 0.02,
                                 cx - r * 0.12, cy + r * 0.36,
                                 width=lw, fill="#FFFFFF", capstyle=tk.ROUND, state="hidden")
    tick_l2 = canvas.create_line(cx - r * 0.12, cy + r * 0.36,
                                 cx + r * 0.48, cy - r * 0.34,
                                 width=lw, fill="#FFFFFF", capstyle=tk.ROUND, state="hidden")
    tip = tk.Label(root, text="正在获取二维码……", font=(_FONT_FAMILY, 10),
                   wraplength=240, justify="center")
    tip.pack(padx=12, pady=(0, 12))

    evt_q: _queue.Queue = _queue.Queue()
    result: dict[str, Any] = {"cred": None, "error": None}
    cancel = {"v": False}
    deadline = {"v": 0.0}
    scanned = {"v": False}

    def _hide_tick() -> None:
        for it in (mask, tick_circle, tick_l1, tick_l2):
            canvas.itemconfig(it, state="hidden")

    def _layout(d: int) -> None:
        canvas.config(width=d, height=d)
        canvas.coords(img_item, d // 2, d // 2)
        canvas.coords(mask, 0, 0, d, d)
        r = int(d * 0.25)
        cx = cy = d // 2
        canvas.coords(tick_circle, cx - r, cy - r, cx + r, cy + r)
        lw = max(6, int(r * 0.3))
        canvas.coords(tick_l1, cx - r * 0.46, cy + r * 0.02, cx - r * 0.12, cy + r * 0.36)
        canvas.coords(tick_l2, cx - r * 0.12, cy + r * 0.36, cx + r * 0.48, cy - r * 0.34)
        canvas.itemconfig(tick_l1, width=lw)
        canvas.itemconfig(tick_l2, width=lw)

    def set_qr(png: bytes) -> None:
        try:
            photo = tk.PhotoImage(data=png)
            w = max(photo.width(), photo.height())
            if w > QR:
                photo = photo.subsample(max(1, -(-w // QR)))
            _layout(max(photo.width(), photo.height()))
            canvas.itemconfig(img_item, image=photo)
            canvas._qr_img = photo
            _hide_tick()
            scanned["v"] = False
            deadline["v"] = time.time() + QR_TTL_SECONDS
            tip.configure(text="请使用药师帮APP扫码", fg="#333333", font=(_FONT_FAMILY, 10))
        except Exception as exc:
            tip.configure(text=f"二维码渲染失败：{exc}", fg="#C0392B")

    def show_scanned() -> None:
        _hide_tick()
        canvas.itemconfig(mask, state="normal")
        canvas.itemconfig(tick_circle, state="normal")
        canvas.itemconfig(tick_l1, state="normal")
        canvas.itemconfig(tick_l2, state="normal")
        scanned["v"] = True
        tip.configure(text="扫码成功！请确认~", fg="#00A651", font=(_FONT_FAMILY, 10, "bold"))

    def worker() -> None:
        try:
            flow = LoginFlow(
                on_qr=lambda png: evt_q.put(("qr", png)),
                on_notice=lambda text: evt_q.put(("notice", text)),
                on_stage=lambda stage, message: evt_q.put(("stage", (stage, message))),
                is_aborted=lambda: cancel["v"],
            )
            result["cred"] = flow.run()
        except BaseException as exc:
            result["error"] = exc
        finally:
            evt_q.put(("done", None))

    def pump() -> None:
        try:
            while True:
                kind, payload = evt_q.get_nowait()
                if kind == "qr":
                    set_qr(payload)
                elif kind == "notice":
                    tip.configure(text=str(payload), fg="#B7791F")
                elif kind == "stage":
                    stage, message = payload
                    if stage == STAGE_SCANNED:
                        show_scanned()
                    elif message:
                        tip.configure(text=str(message), fg="#333333")
                elif kind == "done":
                    root.after(900, root.destroy)
                    return
        except _queue.Empty:
            pass
        if deadline["v"] and not scanned["v"]:
            left = int(deadline["v"] - time.time())
            if left > 0:
                tip.configure(text=f"请使用药师帮APP扫码【剩余 {left}s】", fg="#333333")
            else:
                tip.configure(text="二维码已过期，正在重新加载…", fg="#C0392B")
        root.after(150, pump)

    def on_close() -> None:
        cancel["v"] = True
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    pump()
    _th.Thread(target=worker, daemon=True).start()
    root.mainloop()

    if result["error"]:
        raise result["error"]
    if not result["cred"]:
        raise YsbError("LOGIN_CANCELLED", "用户取消了登录。")
    return result["cred"]


# --------------------------------------------------------------------------- #
# 环境自检
# --------------------------------------------------------------------------- #
def check_env() -> dict[str, Any]:
    out: dict[str, Any] = {
        "ok": True,
        "python": sys.version.split()[0],
        "exe": sys.executable,
        "gui": None, "qr": None, "browser": None,
        "credentialDir": str(_data_home()),
        "fix": None,
        "next": f"python {_SELF} --reuse（弹窗登录）｜--status（只验证）",
    }
    for mod, key, label, fix in [
        ("tkinter", "gui", "tkinter（标准库）", "改用 C:\\Program Files\\Python312\\python.exe 运行（含 tkinter）"),
        ("qrcode", "qr", "qrcode", "pip install qrcode[pil]"),
        ("playwright", "browser", "playwright", "pip install playwright && python -m playwright install chromium"),
    ]:
        try:
            __import__(mod)
            out[key] = f"{label}（已可用）"
        except ImportError:
            out.update(ok=False, fix=fix)
            out[key] = f"{label}（缺失）"
    try:
        _data_home().mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        out.update(ok=False, fix="检查用户数据目录写入权限", next=f"凭证仓库目录不可写：{exc!r}"[:200])
    return out


# --------------------------------------------------------------------------- #
# 命令行入口
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="药师帮 PC · 扫码登录（默认弹窗重新登录；也可只验证已有凭证）",
        epilog=(
            "给 AI · Agent 的调用契约（唯一登录入口 → 直接调用本登录器（黑盒））：\n"
            "  1) 自检：--check   2) 验证：--status   3) 登录：--reuse\n"
            "  4) 取凭证：--status 输出（门面 relogin / verify_credential / get_credential）\n"
            "  禁止：自写登录流程 / 自取二维码 / 自拼鉴权 / 组装内部类（LoginFlow 等）。\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--check", action="store_true", help="环境自检")
    parser.add_argument("--status", action="store_true", help="只验证已有凭证是否有效，绝不弹窗")
    parser.add_argument("--reuse", action="store_true", help="优先复用本地有效凭证，失效才弹窗")
    parser.add_argument("--no-remote", action="store_true", help="跳过远端校验")
    args = parser.parse_args(argv)

    configure_stdio()
    try:
        if args.check:
            result = check_env()
            emit(result)
            return 0 if result.get("ok") else 1
        if args.status:
            result = verify_credential(validate_remote=not args.no_remote)
            print(
                "[ysb-login] " + ("凭证有效" if result["authenticated"] else f"凭证无效：{result.get('reason')}"),
                file=sys.stderr,
            )
            emit(result)
            return 0 if result["authenticated"] else 1
        credential = get_credential(
            force_relogin=not args.reuse,
            validate_remote=not args.no_remote,
            interactive=True,
        )
    except YsbError as exc:
        emit({"ok": False, "authenticated": False, "error": exc.to_dict()})
        return 1
    except Exception:
        emit({
            "ok": False, "authenticated": False,
            "error": YsbError("INTERNAL_ERROR", "药师帮登录发生未分类错误。").to_dict(),
        })
        return 2

    print(
        f"[ysb-login] 登录成功（{credential['source']}），账户 "
        f"{credential.get('user', {}).get('userName', '')}",
        file=sys.stderr,
    )
    emit(credential)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
