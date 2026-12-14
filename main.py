"""XSA 入口：启动本地 Web 服务，自动打开浏览器；关闭命令行窗口时优雅退出。

占用解除策略：
  - 存档文件：全程不长期持有句柄（见 core/write.py、web/session.py）
  - 端口 8765：SO_REUSEADDR + 进程退出自动释放
  - 进程退出：捕获 CTRL_CLOSE_EVENT / SIGINT / atexit，主动关服务
"""
from __future__ import annotations

import atexit
import os
import sys
import threading
import webbrowser

from werkzeug.serving import make_server

from web.app import app

HOST = "127.0.0.1"
PORT = 8765

_server = None
_shutdown_requested = threading.Event()


class ReusableServer:
    """werkzeug server with SO_REUSEADDR."""
    def __init__(self, host, port, application):
        self.server = make_server(host, port, application, threaded=True)
        self.server.socket.setsockopt(os.SOL_SOCKET, os.SO_REUSEADDR, 1)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        try:
            self.server.shutdown()
        except Exception:
            pass


def request_shutdown():
    """供 Flask 路由调用：异步触发退出，避免在请求线程里关自己。"""
    _shutdown_requested.set()


def _cleanup():
    global _server
    if _server is not None:
        _server.stop()
        _server = None


def _install_handlers():
    atexit.register(_cleanup)
    # POSIX: Ctrl+C / SIGTERM
    try:
        import signal
        signal.signal(signal.SIGINT, lambda *_: request_shutdown())
        signal.signal(signal.SIGTERM, lambda *_: request_shutdown())
    except Exception:
        pass
    # Windows: 关闭命令行窗口触发 CTRL_CLOSE_EVENT
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32

            @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)
            def handler(ctrl_type):
                if ctrl_type in (0, 1, 2, 5):  # CLOSE/LOGOFF/SHUTDOWN
                    request_shutdown()
                    return True
                return False

            kernel32.SetConsoleCtrlHandler(handler, True)
        except Exception:
            pass


def main():
    global _server
    _install_handlers()
    _server = ReusableServer(HOST, PORT, app)
    try:
        _server.start()
    except OSError as e:
        print(f"[XSA] 端口 {PORT} 被占用或无法绑定：{e}", file=sys.stderr)
        sys.exit(1)

    url = f"http://{HOST}:{PORT}/"
    print(f"[XSA] 服务已启动：{url}")
    print("[XSA] 正在打开浏览器…（关闭此命令行窗口即可解除所有占用）")
    webbrowser.open(url)

    try:
        while not _shutdown_requested.wait(timeout=0.5):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        _cleanup()
        print("[XSA] 已退出，占用已解除。")


if __name__ == "__main__":
    main()
