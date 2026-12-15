"""CI：编译一方 Python 源码，离线验证关键入口及调用契约。"""

import inspect
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import create_autospec, patch, sentinel

ROOT = Path(__file__).resolve().parents[1]


def check_syntax():
    # 包含默认导入冒烟未覆盖的 campaign、工具和测试，不执行这些模块。
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "*.py", "*.pyi", ":(exclude)licenses/**"], cwd=ROOT,
    ).split(b"\0")
    paths = [os.fsdecode(path) for path in tracked if path]
    for path in paths:
        compile((ROOT / path).read_bytes(), path, "exec", dont_inherit=True)
    print(f"Python syntax: {len(paths)} tracked files")


def check_runtime_contracts():
    # 只在此 CI 进程禁用 I/O。即使被导入代码吞掉异常，也让检查失败。
    blocked = []
    denied = {
        "socket.bind", "socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
        "socket.gethostbyaddr", "socket.getnameinfo", "socket.sendto", "socket.sendmsg",
        "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork", "sqlite3.connect",
    }

    def reject_io(event, _args):
        if event in denied:
            blocked.append(event)
            raise RuntimeError(f"CI smoke attempted prohibited I/O: {event}")

    sys.addaudithook(reject_io)
    os.environ["AZURPILOT_NTP_DISABLE"] = "1"

    try:
        # urllib3 导入时会用本地 socket 探测 IPv6；此检查不需要探测网络能力。
        with patch("socket.has_ipv6", False):
            from module.api.router import Router
            from module.api.update_service import UpdateService
            from module.scheduler.engine import simulate
            from module.scheduler.models import CardNode, ProgramDocument

        router = Router(None, None)
        for name, route in router.methods.items():
            # dispatch 总是把一个已经校验过的 params 对象传给 handler。
            try:
                inspect.signature(route.handler).bind(object())
            except (TypeError, ValueError) as exc:
                raise AssertionError(f"{name}: 无法用一个参数调用路由处理函数") from exc

        # 真实 dispatcher 与适配器，只有数据库/联网更新端是替身。
        update = create_autospec(UpdateService, instance=True, spec_set=True)
        update.status.return_value = sentinel.update_status
        with (
            patch("module.persistence.database.get_database", return_value=SimpleNamespace(directory=ROOT)),
            patch.object(Router, "updates", update),
        ):
            assert router.dispatch("system.ping", {}) == {"pong": True}
            assert router.dispatch("launcher.status", {}, local=True)["connected"] is False
            assert router.dispatch("updater.status", {"localOnly": True}) is sentinel.update_status
            update.status.assert_called_once_with(local_only=True)

        document = ProgramDocument(entry="start", nodes=[CardNode(id="start", type="entry")])
        result = simulate(document, {"now": "2026-01-01 00:00:00"}, steps=2)
        assert result["effects"][-1]["kind"] == "end"
    finally:
        if blocked:
            raise AssertionError(f"CI smoke exceeded offline scope: {', '.join(blocked)}")

    print(f"Runtime contracts: {len(router.methods)} route signatures; local dispatcher and scheduler simulation")


if __name__ == "__main__":
    check_syntax()
    check_runtime_contracts()
