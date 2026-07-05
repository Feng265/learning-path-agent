from __future__ import annotations

import platform
import shutil
import subprocess


class Notifier:
    def __init__(self, title: str) -> None:
        self.title = title

    def send(self, message: str) -> None:
        self._print_banner(message)
        system = platform.system().lower()
        if "windows" in system:
            self._send_windows(message)
        elif "darwin" in system:
            self._send_macos(message)

    def _print_banner(self, message: str) -> None:
        line = "=" * 56
        print(f"\n{line}\n🔔 复习提醒！\n{message}\n{line}\n", flush=True)

    def _send_windows(self, message: str) -> None:
        try:
            from win10toast import ToastNotifier

            ToastNotifier().show_toast(self.title, message, duration=8, threaded=True)
        except Exception:
            pass

    def _send_macos(self, message: str) -> None:
        if not shutil.which("terminal-notifier"):
            return
        try:
            subprocess.run(
                ["terminal-notifier", "-title", self.title, "-message", message],
                check=False,
                capture_output=True,
                text=True,
            )
        except Exception:
            pass
