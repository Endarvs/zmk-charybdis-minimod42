"""Settings & System Configuration Tab for Charybdis Helper.
Manages dual USB CDC-ACM port visibility (MI_02 Helper vs MI_00 ZMK Studio),
Windows autorun, low battery warnings, and CSV history export.
"""

from __future__ import annotations
import os
from pathlib import Path
import tkinter.filedialog
import webbrowser
import customtkinter as ctk

from core.autostart import is_autostart_enabled, set_autostart
from core.battery_db import battery_db
from core.config import config_mgr
from core.telemetry import telemetry


class SettingsTab(ctk.CTkFrame):
    """UI panel for managing application preferences and hardware ports."""

    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)

        self._build_header()

        box = ctk.CTkScrollableFrame(self, corner_radius=12, border_width=1, border_color="#3a3e47")
        box.pack(fill="both", expand=True, padx=10, pady=5)

        self._build_connection_box(box)
        self._build_system_box(box)
        self._build_data_box(box)
        self._build_tools_box(box)

        self.load_settings()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(5, 10))

        title = ctk.CTkLabel(
            header,
            text="Настройки системы, соединения и интеграций",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        title.pack(side="left")

    def _build_connection_box(self, parent) -> None:
        sec = ctk.CTkFrame(parent, fg_color="#1e2227", corner_radius=10)
        sec.pack(fill="x", padx=10, pady=8)

        lbl = ctk.CTkLabel(
            sec,
            text="🔌 Двухпортовая архитектура USB CDC-ACM (ZMK Studio + Charybdis Helper)",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        lbl.pack(anchor="w", padx=14, pady=(10, 4))

        self.lbl_ports_summary = ctk.CTkLabel(
            sec,
            text="Определение портов...",
            font=ctk.CTkFont(size=12),
            text_color="#00d2ff",
            justify="left",
        )
        self.lbl_ports_summary.pack(anchor="w", padx=14, pady=(0, 6))

        self.switch_autodetect = ctk.CTkSwitch(
            sec,
            text="Автоматически подключаться к порту управления MI_02 (порт ZMK Studio MI_00 никогда не блокируется)",
            command=self._on_autodetect_toggle,
        )
        self.switch_autodetect.pack(anchor="w", padx=14, pady=6)

        port_row = ctk.CTkFrame(sec, fg_color="transparent")
        port_row.pack(fill="x", padx=14, pady=(4, 12))

        lbl_port = ctk.CTkLabel(port_row, text="Порт управления (MI_02):", font=ctk.CTkFont(size=12))
        lbl_port.pack(side="left", padx=(0, 8))

        self.combo_ports = ctk.CTkComboBox(port_row, values=["AUTO"], width=180)
        self.combo_ports.pack(side="left", padx=(0, 8))

        btn_refresh = ctk.CTkButton(
            port_row, text="🔄 Обновить порты", width=130, height=28, command=self.refresh_ports
        )
        btn_refresh.pack(side="left")

    def _build_system_box(self, parent) -> None:
        sec = ctk.CTkFrame(parent, fg_color="#1e2227", corner_radius=10)
        sec.pack(fill="x", padx=10, pady=8)

        lbl = ctk.CTkLabel(sec, text="⚙️ Поведение приложения", font=ctk.CTkFont(size=14, weight="bold"))
        lbl.pack(anchor="w", padx=14, pady=(10, 4))

        self.switch_autostart = ctk.CTkSwitch(
            sec,
            text="Запускать Charybdis Helper при входе в Windows (Автозагрузка)",
            command=self._on_autostart_toggle,
        )
        self.switch_autostart.pack(anchor="w", padx=14, pady=6)

        self.switch_minimized = ctk.CTkSwitch(
            sec,
            text="Запускать свернутым в системный трей",
            command=self._on_minimized_toggle,
        )
        self.switch_minimized.pack(anchor="w", padx=14, pady=6)

        self.switch_low_bat = ctk.CTkSwitch(
            sec,
            text="Всплывающее уведомление Windows при падении заряда ниже 15%",
            command=self._on_low_bat_toggle,
        )
        self.switch_low_bat.pack(anchor="w", padx=14, pady=(6, 12))

    def _build_data_box(self, parent) -> None:
        sec = ctk.CTkFrame(parent, fg_color="#1e2227", corner_radius=10)
        sec.pack(fill="x", padx=10, pady=8)

        lbl = ctk.CTkLabel(sec, text="📊 Управление историей разряда", font=ctk.CTkFont(size=14, weight="bold"))
        lbl.pack(anchor="w", padx=14, pady=(10, 4))

        desc = ctk.CTkLabel(
            sec,
            text="Реальные замеры с половин сохраняются в локальный файл battery_history.sqlite. Вы можете выгрузить таблицу в CSV.",
            font=ctk.CTkFont(size=11),
            text_color="#888888",
            wraplength=680,
            justify="left",
        )
        desc.pack(anchor="w", padx=14, pady=(0, 8))

        btn_row = ctk.CTkFrame(sec, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(4, 12))

        btn_csv = ctk.CTkButton(
            btn_row,
            text="📥 Экспорт истории в .CSV",
            height=30,
            command=self._export_csv,
        )
        btn_csv.pack(side="left", padx=(0, 10))

        self.lbl_csv_status = ctk.CTkLabel(btn_row, text="", font=ctk.CTkFont(size=11), text_color="#2ecc71")
        self.lbl_csv_status.pack(side="left")

    def _build_tools_box(self, parent) -> None:
        sec = ctk.CTkFrame(parent, fg_color="#1e2227", corner_radius=10)
        sec.pack(fill="x", padx=10, pady=8)

        lbl = ctk.CTkLabel(sec, text="🔗 Инструменты и ссылки", font=ctk.CTkFont(size=14, weight="bold"))
        lbl.pack(anchor="w", padx=14, pady=(10, 6))

        tools_row = ctk.CTkFrame(sec, fg_color="transparent")
        tools_row.pack(fill="x", padx=14, pady=(0, 14))

        btn_studio = ctk.CTkButton(
            tools_row,
            text="🌐 Открыть ZMK Studio Web",
            height=32,
            fg_color="#3498db",
            hover_color="#2980b9",
            command=lambda: webbrowser.open("https://zmk.studio/"),
        )
        btn_studio.pack(side="left", padx=(0, 10))

        btn_folder = ctk.CTkButton(
            tools_row,
            text="📁 Папка с прошивками (.uf2)",
            height=32,
            fg_color="#34495e",
            hover_color="#2c3e50",
            command=self._open_firmware_folder,
        )
        btn_folder.pack(side="left")

    def refresh_ports(self) -> None:
        studio_p, helper_p = telemetry.discover_zmk_ports()
        ports = telemetry.list_ports()
        selectable = ["AUTO"] + [p["device"] for p in ports if p["role"] != "studio_mi00"]
        self.combo_ports.configure(values=selectable)

        if helper_p:
            self.combo_ports.set(helper_p)
            self.lbl_ports_summary.configure(
                text=f"🟢 Порт Helper (MI_02): {helper_p}   |   🔒 Порт ZMK Studio (MI_00): {studio_p or '—'} (свободен)",
                text_color="#2ecc71",
            )
        elif studio_p:
            self.combo_ports.set("AUTO")
            self.lbl_ports_summary.configure(
                text=f"🟠 Обнаружен только порт ZMK Studio ({studio_p}, MI_00). Прошейте новый UF2 для появления второго порта MI_02!",
                text_color="#e67e22",
            )
        else:
            self.combo_ports.set("AUTO")
            self.lbl_ports_summary.configure(
                text="🔴 USB-донгл ZMK не подключен",
                text_color="#e74c3c",
            )

    def load_settings(self) -> None:
        self.refresh_ports()

        if config_mgr.get("connection", "auto_detect", True):
            self.switch_autodetect.select()
        else:
            self.switch_autodetect.deselect()

        if is_autostart_enabled():
            self.switch_autostart.select()
        else:
            self.switch_autostart.deselect()

        if config_mgr.get("app", "start_minimized", False):
            self.switch_minimized.select()
        else:
            self.switch_minimized.deselect()

        if config_mgr.get("app", "notify_low_battery", True):
            self.switch_low_bat.select()
        else:
            self.switch_low_bat.deselect()

    def _on_autodetect_toggle(self) -> None:
        config_mgr.set("connection", "auto_detect", bool(self.switch_autodetect.get()))

    def _on_autostart_toggle(self) -> None:
        set_autostart(bool(self.switch_autostart.get()))

    def _on_minimized_toggle(self) -> None:
        config_mgr.set("app", "start_minimized", bool(self.switch_minimized.get()))

    def _on_low_bat_toggle(self) -> None:
        config_mgr.set("app", "notify_low_battery", bool(self.switch_low_bat.get()))

    def _export_csv(self) -> None:
        path = tkinter.filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
            initialfile="charybdis_battery_history.csv",
        )
        if path:
            count = battery_db.export_csv(Path(path))
            self.lbl_csv_status.configure(text=f"Экспортировано {count} строк!")

    def _open_firmware_folder(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent.parent
        fw_candidates = [
            repo_root / "firmware",
            repo_root / "Charybdis" / "firmware",
        ]
        for fw_path in fw_candidates:
            if fw_path.exists():
                os.startfile(str(fw_path))
                return
        webbrowser.open("https://github.com/Endarvs/zmk-charybdis-minimod42/releases")
