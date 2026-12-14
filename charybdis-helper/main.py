"""Charybdis Helper — Windows Desktop Companion for Charybdis Mini MOD 42-Key.
System tray dual-battery monitor, 3-month history graph, trackball dynamic acceleration,
and BRM timing tuner.
"""

from __future__ import annotations
import sys
import threading
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import config_mgr
from core.telemetry import telemetry
from core.tray_icon import TrayManager
from ui.main_window import MainWindow


class CharybdisApp:
    """Coordinates GUI, system tray, and background telemetry."""

    def __init__(self) -> None:
        self.app = MainWindow()
        self._last_warn_time = 0.0

        # Initialize System Tray
        self.tray = TrayManager(
            on_open_callback=self._on_tray_open,
            on_exit_callback=self._on_tray_exit,
        )

        # Wire hardware telemetry to system tray
        telemetry.register_listener(self._on_telemetry_tray_update)

    def _on_tray_open(self) -> None:
        # CustomTkinter calls must be executed on Tk thread
        self.app.after(0, self.app.show)

    def _on_tray_exit(self) -> None:
        def _cleanup():
            telemetry.stop()
            self.tray.stop()
            self.app.destroy()
            sys.exit(0)

        self.app.after(0, _cleanup)

    def _on_telemetry_tray_update(self, state: dict) -> None:
        lvl_l = state["left"].get("level", 85)
        lvl_r = state["right"].get("level", 80)
        conn = state["dongle"].get("connected", False)

        self.tray.update(lvl_l, lvl_r, connected=conn)

        # Check low battery notification
        notify_enabled = config_mgr.get("app", "notify_low_battery", True)
        threshold = config_mgr.get("app", "low_battery_threshold", 15)

        if notify_enabled and conn:
            import time
            now = time.time()
            if (now - self._last_warn_time) > 7200:  # at most once every 2 hours
                if lvl_l <= threshold or lvl_r <= threshold:
                    half_str = "Левая" if lvl_l <= threshold else "Правая"
                    self.tray.notify(
                        title="Низкий заряд Charybdis!",
                        message=f"{half_str} половина разряжена (L: {lvl_l}%, R: {lvl_r}%). Рекомендуется подключить к зарядке.",
                    )
                    self._last_warn_time = now

    def run(self) -> None:
        # Start background hardware telemetry
        telemetry.start()

        # Start tray icon
        self.tray.start()

        # Check initial window visibility
        if config_mgr.get("app", "start_minimized", False):
            self.app.withdraw()
        else:
            self.app.show()

        # Start GUI main loop
        self.app.mainloop()


def main() -> None:
    application = CharybdisApp()
    application.run()


if __name__ == "__main__":
    main()
