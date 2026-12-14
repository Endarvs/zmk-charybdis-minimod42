"""Main Window for Charybdis Helper.
Sidebar navigation with modern dark theme and seamless tab switching.
"""

from __future__ import annotations
from typing import Dict, Optional
import customtkinter as ctk

from core.config import config_mgr
from core.telemetry import telemetry
from ui.battery_tab import BatteryTab
from ui.brm_tab import BrmTab
from ui.settings_tab import SettingsTab
from ui.trackball_tab import TrackballTab


class MainWindow(ctk.CTk):
    """Primary application GUI window with sidebar navigation."""

    def __init__(self) -> None:
        super().__init__()

        # Appearance configuration
        ctk.set_appearance_mode(config_mgr.get("app", "theme", "dark"))
        ctk.set_default_color_theme(config_mgr.get("app", "color_theme", "blue"))

        self.title("Charybdis Helper — Mini MOD 42")
        self.geometry("1060x720")
        self.minsize(940, 620)

        # Intercept close button to minimize to tray
        self.protocol("WM_DELETE_WINDOW", self.on_close_button)

        self._build_sidebar()
        self._build_content_area()

        # Telemetry status subscription
        telemetry.register_listener(self._on_telemetry)

        # Select initial tab
        self.select_tab("battery")

    def _build_sidebar(self) -> None:
        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color="#181b20")
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # App branding
        brand_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand_frame.pack(fill="x", padx=16, pady=(20, 16))

        lbl_logo = ctk.CTkLabel(
            brand_frame,
            text="CHARYBDIS",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color="#00d2ff",
        )
        lbl_logo.pack(anchor="w")

        lbl_sub = ctk.CTkLabel(
            brand_frame,
            text="Mini MOD 42-Key Helper",
            font=ctk.CTkFont(size=11),
            text_color="#7f8c8d",
        )
        lbl_sub.pack(anchor="w")

        # Navigation buttons
        nav_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_frame.pack(fill="x", padx=10, pady=10)

        self.btn_nav_battery = ctk.CTkButton(
            nav_frame,
            text="🔋  Батарея и статус",
            anchor="w",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.select_tab("battery"),
        )
        self.btn_nav_battery.pack(fill="x", pady=4)

        self.btn_nav_trackball = ctk.CTkButton(
            nav_frame,
            text="🖱️  Трекбол и курсор",
            anchor="w",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.select_tab("trackball"),
        )
        self.btn_nav_trackball.pack(fill="x", pady=4)

        self.btn_nav_brm = ctk.CTkButton(
            nav_frame,
            text="⌨️  Тайминги BRM",
            anchor="w",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.select_tab("brm"),
        )
        self.btn_nav_brm.pack(fill="x", pady=4)

        self.btn_nav_settings = ctk.CTkButton(
            nav_frame,
            text="⚙️  Настройки и порты",
            anchor="w",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.select_tab("settings"),
        )
        self.btn_nav_settings.pack(fill="x", pady=4)

        # Bottom connection badge
        bottom_badge = ctk.CTkFrame(self.sidebar, fg_color="#13161a", corner_radius=8)
        bottom_badge.pack(side="bottom", fill="x", padx=12, pady=16)

        self.lbl_hw_status = ctk.CTkLabel(
            bottom_badge,
            text="● Поиск USB-донгла...",
            font=ctk.CTkFont(size=11),
            text_color="#e67e22",
        )
        self.lbl_hw_status.pack(padx=8, pady=8)

    def _build_content_area(self) -> None:
        self.content_container = ctk.CTkFrame(self, fg_color="#1e2227", corner_radius=0)
        self.content_container.pack(side="right", fill="both", expand=True)

        # Tab instances
        self.tab_battery = BatteryTab(self.content_container)
        self.tab_trackball = TrackballTab(self.content_container)
        self.tab_brm = BrmTab(self.content_container)
        self.tab_settings = SettingsTab(self.content_container)

        self._tabs = {
            "battery": (self.tab_battery, self.btn_nav_battery),
            "trackball": (self.tab_trackball, self.btn_nav_trackball),
            "brm": (self.tab_brm, self.btn_nav_brm),
            "settings": (self.tab_settings, self.btn_nav_settings),
        }

    def select_tab(self, tab_key: str) -> None:
        for k, (frame, btn) in self._tabs.items():
            if k == tab_key:
                frame.pack(fill="both", expand=True, padx=14, pady=14)
                btn.configure(fg_color=["#3B8ED0", "#1F6AA5"])
            else:
                frame.pack_forget()
                btn.configure(fg_color="transparent")

    def _on_telemetry(self, state: Dict) -> None:
        def _update():
            dongle = state.get("dongle", {})
            if dongle.get("live_bridge"):
                self.lbl_hw_status.configure(
                    text=f"🟢 Live-мост: {dongle.get('port', '—')}",
                    text_color="#2ecc71",
                )
            elif dongle.get("connected"):
                self.lbl_hw_status.configure(
                    text=f"🟠 Только Studio ({dongle.get('studio_port', 'COM8')})",
                    text_color="#e67e22",
                )
            else:
                self.lbl_hw_status.configure(
                    text="○ Донгл не найден",
                    text_color="#e74c3c",
                )
        self.after(0, _update)

    def on_close_button(self) -> None:
        """Minimizes window to tray instead of quitting."""
        self.withdraw()

    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.withdraw()
        else:
            self.show()
