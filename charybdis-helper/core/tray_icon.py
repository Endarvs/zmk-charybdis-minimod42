"""System Tray Icon Manager for Charybdis Helper.
Draws dynamic battery indicator, manages tooltip, and handles tray context menu.
"""

from __future__ import annotations
import threading
from typing import Callable, Optional
from PIL import Image, ImageDraw, ImageFont
import pystray


def create_battery_icon_image(
    level_l: int = 85,
    level_r: int = 80,
    connected: bool = True,
    width: int = 64,
    height: int = 64,
) -> Image.Image:
    """Draws a crisp, high-DPI tray icon showing dual split battery status."""
    img = Image.new("RGBA", (width, height), color=(0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Background rounded container
    bg_color = (24, 27, 32, 240) if connected else (40, 40, 40, 220)
    draw.rounded_rectangle([2, 2, width - 3, height - 3], radius=10, fill=bg_color, outline=(70, 75, 85, 255), width=2)

    # Color mapping based on lowest battery level
    def get_bar_color(pct: int) -> tuple:
        if not connected:
            return (130, 130, 130, 255)
        if pct > 45:
            return (46, 204, 113, 255)   # Green
        elif pct > 20:
            return (241, 196, 15, 255)   # Yellow
        else:
            return (231, 76, 60, 255)    # Red

    col_l = get_bar_color(level_l)
    col_r = get_bar_color(level_r)

    # Left battery bar (x: 10..26, y: 12..52)
    # Outer cell frame
    draw.rectangle([10, 14, 26, 50], outline=(120, 125, 135, 255), width=2)
    draw.rectangle([14, 10, 22, 13], fill=(120, 125, 135, 255))  # terminal nipple
    # Inner fill
    fill_h_l = int((level_l / 100.0) * 32)
    if fill_h_l > 0:
        draw.rectangle([12, 50 - fill_h_l, 24, 48], fill=col_l)

    # Right battery bar (x: 38..54, y: 12..52)
    # Outer cell frame
    draw.rectangle([38, 14, 54, 50], outline=(120, 125, 135, 255), width=2)
    draw.rectangle([42, 10, 50, 13], fill=(120, 125, 135, 255))  # terminal nipple
    # Inner fill
    fill_h_r = int((level_r / 100.0) * 32)
    if fill_h_r > 0:
        draw.rectangle([40, 50 - fill_h_r, 52, 48], fill=col_r)

    # Tiny labels 'L' and 'R' at bottom
    try:
        # Load default bitmap font
        font = ImageFont.load_default()
        draw.text((15, 52), "L", fill=(180, 185, 195, 255), font=font)
        draw.text((43, 52), "R", fill=(180, 185, 195, 255), font=font)
    except Exception:
        pass

    return img


class TrayManager:
    """Wraps pystray.Icon with dynamic battery rendering and event handlers."""

    def __init__(
        self,
        on_open_callback: Callable[[], None],
        on_exit_callback: Callable[[], None],
    ) -> None:
        self.on_open = on_open_callback
        self.on_exit = on_exit_callback
        self.icon: Optional[pystray.Icon] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        img = create_battery_icon_image(85, 82, connected=True)
        menu = pystray.Menu(
            pystray.MenuItem("📊 Открыть Charybdis Helper", self._on_menu_open, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("❌ Выход", self._on_menu_exit),
        )

        self.icon = pystray.Icon(
            name="CharybdisHelper",
            icon=img,
            title="Charybdis Mini MOD (Загрузка...)",
            menu=menu,
        )

        self._thread = threading.Thread(target=self.icon.run, daemon=True, name="PystrayWorker")
        self._thread.start()

    def update(self, level_l: int, level_r: int, connected: bool = True) -> None:
        if not self.icon:
            return
        img = create_battery_icon_image(level_l, level_r, connected)
        title = (
            f"Charybdis Mini MOD (L: {level_l}% | R: {level_r}%)"
            if connected
            else "Charybdis Mini MOD (Отключено)"
        )
        self.icon.icon = img
        self.icon.title = title

    def notify(self, title: str, message: str) -> None:
        if self.icon:
            try:
                self.icon.notify(title=title, message=message)
            except Exception as e:
                print(f"[TrayManager] Notification error: {e}")

    def stop(self) -> None:
        if self.icon:
            self.icon.stop()
            self.icon = None

    def _on_menu_open(self, icon, item) -> None:
        self.on_open()

    def _on_menu_exit(self, icon, item) -> None:
        self.on_exit()
