"""Battery & Telemetry Tab for Charybdis Helper.
Displays real-time BLE BAS battery percentages, LiPo voltage estimates,
and embedded 3-month discharge history from MI_02 hardware telemetry.
"""

from __future__ import annotations
import datetime
from typing import Dict
import customtkinter as ctk
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import matplotlib.dates as mdates

from core.battery_db import battery_db
from core.config import config_mgr
from core.telemetry import telemetry


class BatteryTab(ctk.CTkFrame):
    """Visualizes split keyboard battery levels, voltage, and 90-day discharge trends."""

    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)

        self.selected_range_days = 30
        self._build_header()
        self._build_cards()
        self._build_graph_section()

        telemetry.register_listener(self.on_telemetry_update)
        self.on_telemetry_update(telemetry.state)
        self.refresh_graph()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(5, 10))

        title = ctk.CTkLabel(
            header,
            text="Мониторинг питания и напряжение половин",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        title.pack(side="left")

        self.btn_swap = ctk.CTkButton(
            header,
            text="⇄ L ↔ R",
            width=80,
            height=28,
            fg_color="#2c3e50",
            hover_color="#1a252f",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.toggle_swap_sides,
        )
        self.btn_swap.pack(side="right", padx=(6, 0))

        self.btn_refresh = ctk.CTkButton(
            header,
            text="🔄 Обновить данные питания",
            width=185,
            height=28,
            fg_color="#34495e",
            hover_color="#2c3e50",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.manual_refresh,
        )
        self.btn_refresh.pack(side="right", padx=(8, 0))

        self.lbl_dongle_status = ctk.CTkLabel(
            header,
            text="Донгл: подключение...",
            font=ctk.CTkFont(size=12),
            text_color="#888888",
        )
        self.lbl_dongle_status.pack(side="right", padx=10)

    def _build_cards(self) -> None:
        cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        cards_frame.pack(fill="x", padx=6, pady=5)
        cards_frame.grid_columnconfigure((0, 1), weight=1, uniform="card")

        # ── LEFT HALF CARD ──
        self.card_left = ctk.CTkFrame(cards_frame, corner_radius=12, border_width=1, border_color="#3a3e47")
        self.card_left.grid(row=0, column=0, padx=6, pady=4, sticky="nsew")

        lbl_l_title = ctk.CTkLabel(
            self.card_left,
            text="ЛЕВАЯ ПОЛОВИНА (LEFT)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#9da5b4",
        )
        lbl_l_title.pack(anchor="w", padx=16, pady=(12, 2))

        val_frame_l = ctk.CTkFrame(self.card_left, fg_color="transparent")
        val_frame_l.pack(fill="x", padx=16, pady=4)

        self.lbl_l_pct = ctk.CTkLabel(
            val_frame_l,
            text="—",
            font=ctk.CTkFont(size=36, weight="bold"),
            text_color="#00d2ff",
        )
        self.lbl_l_pct.pack(side="left", padx=(0, 12))

        volt_pill_l = ctk.CTkFrame(val_frame_l, fg_color="#182533", corner_radius=8, border_width=1, border_color="#00d2ff")
        volt_pill_l.pack(side="left", pady=4)

        self.lbl_l_volt_prominent = ctk.CTkLabel(
            volt_pill_l,
            text="⚡ — V",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#00d2ff",
        )
        self.lbl_l_volt_prominent.pack(padx=10, pady=4)

        self.lbl_l_badge = ctk.CTkLabel(
            val_frame_l,
            text="● Ожидание телеметрии",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#e67e22",
        )
        self.lbl_l_badge.pack(side="right", pady=(10, 0))

        self.bar_left = ctk.CTkProgressBar(self.card_left, height=12, corner_radius=6, progress_color="#00d2ff")
        self.bar_left.set(0.0)
        self.bar_left.pack(fill="x", padx=16, pady=8)

        info_l = ctk.CTkFrame(self.card_left, fg_color="transparent")
        info_l.pack(fill="x", padx=16, pady=(0, 12))

        self.lbl_l_type = ctk.CTkLabel(info_l, text="LiPo 1S • 0 dBm BLE", font=ctk.CTkFont(size=12), text_color="#888888")
        self.lbl_l_type.pack(side="left")

        self.lbl_l_eta = ctk.CTkLabel(info_l, text="Остаток: —", font=ctk.CTkFont(size=12), text_color="#aaaaaa")
        self.lbl_l_eta.pack(side="right")

        # ── RIGHT HALF CARD (WITH TRACKBALL) ──
        self.card_right = ctk.CTkFrame(cards_frame, corner_radius=12, border_width=1, border_color="#3a3e47")
        self.card_right.grid(row=0, column=1, padx=6, pady=4, sticky="nsew")

        lbl_r_title = ctk.CTkLabel(
            self.card_right,
            text="ПРАВАЯ ПОЛОВИНА + ТРЕКБОЛ (RIGHT)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#9da5b4",
        )
        lbl_r_title.pack(anchor="w", padx=16, pady=(12, 2))

        val_frame_r = ctk.CTkFrame(self.card_right, fg_color="transparent")
        val_frame_r.pack(fill="x", padx=16, pady=4)

        self.lbl_r_pct = ctk.CTkLabel(
            val_frame_r,
            text="—",
            font=ctk.CTkFont(size=36, weight="bold"),
            text_color="#b537f2",
        )
        self.lbl_r_pct.pack(side="left", padx=(0, 12))

        volt_pill_r = ctk.CTkFrame(val_frame_r, fg_color="#271833", corner_radius=8, border_width=1, border_color="#b537f2")
        volt_pill_r.pack(side="left", pady=4)

        self.lbl_r_volt_prominent = ctk.CTkLabel(
            volt_pill_r,
            text="⚡ — V",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#b537f2",
        )
        self.lbl_r_volt_prominent.pack(padx=10, pady=4)

        self.lbl_r_badge = ctk.CTkLabel(
            val_frame_r,
            text="● Ожидание телеметрии",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#e67e22",
        )
        self.lbl_r_badge.pack(side="right", pady=(10, 0))

        self.bar_right = ctk.CTkProgressBar(self.card_right, height=12, corner_radius=6, progress_color="#b537f2")
        self.bar_right.set(0.0)
        self.bar_right.pack(fill="x", padx=16, pady=8)

        info_r = ctk.CTkFrame(self.card_right, fg_color="transparent")
        info_r.pack(fill="x", padx=16, pady=(0, 12))

        self.lbl_r_type = ctk.CTkLabel(info_r, text="LiPo 1S + PMW3610 (3200 CPI)", font=ctk.CTkFont(size=12), text_color="#888888")
        self.lbl_r_type.pack(side="left")

        self.lbl_r_eta = ctk.CTkLabel(info_r, text="Остаток: —", font=ctk.CTkFont(size=12), text_color="#aaaaaa")
        self.lbl_r_eta.pack(side="right")

    def _build_graph_section(self) -> None:
        graph_box = ctk.CTkFrame(self, corner_radius=12, border_width=1, border_color="#3a3e47")
        graph_box.pack(fill="both", expand=True, padx=10, pady=(6, 10))

        top_controls = ctk.CTkFrame(graph_box, fg_color="transparent")
        top_controls.pack(fill="x", padx=14, pady=(10, 4))

        lbl_graph_title = ctk.CTkLabel(
            top_controls,
            text="Реальная история разряда аккумуляторов",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_graph_title.pack(side="left")

        range_btn_frame = ctk.CTkFrame(top_controls, fg_color="transparent")
        range_btn_frame.pack(side="right")

        self.btn_24h = ctk.CTkButton(
            range_btn_frame, text="24ч", width=45, height=26, command=lambda: self.set_range(1)
        )
        self.btn_24h.pack(side="left", padx=2)

        self.btn_7d = ctk.CTkButton(
            range_btn_frame, text="7 дней", width=60, height=26, command=lambda: self.set_range(7)
        )
        self.btn_7d.pack(side="left", padx=2)

        self.btn_30d = ctk.CTkButton(
            range_btn_frame, text="30 дней", width=65, height=26, command=lambda: self.set_range(30)
        )
        self.btn_30d.pack(side="left", padx=2)

        self.btn_90d = ctk.CTkButton(
            range_btn_frame, text="3 месяца", width=75, height=26, command=lambda: self.set_range(90)
        )
        self.btn_90d.pack(side="left", padx=2)

        self.fig = Figure(figsize=(7, 3.2), dpi=100, facecolor="#23272e")
        self.ax = self.fig.add_subplot(111)
        self.ax.set_facecolor("#1e2227")

        self.canvas = FigureCanvasTkAgg(self.fig, master=graph_box)
        self.canvas_widget = self.canvas.get_tk_widget()
        self.canvas_widget.pack(fill="both", expand=True, padx=12, pady=6)

        lbl_passive_note = ctk.CTkLabel(
            graph_box,
            text="* Примечание: в режиме покоя ZMK приостанавливает АЦП батареи; для мгновенного замера во время зарядки коснитесь клавиши/шара и нажмите «Обновить».",
            font=ctk.CTkFont(size=11),
            text_color="#777777",
        )
        lbl_passive_note.pack(anchor="w", padx=14, pady=(0, 8))

    def toggle_swap_sides(self) -> None:
        """Toggle Left/Right telemetry side mapping."""
        cur = config_mgr.get("app", "swap_battery_sides", False)
        config_mgr.set("app", "swap_battery_sides", not cur)
        telemetry.apply_side_swap()
        self.on_telemetry_update(telemetry.state)
        self.refresh_graph()

    def manual_refresh(self) -> None:
        """Request immediate BLE GATT BAS battery read from the dongle."""
        self.btn_refresh.configure(text="⏳ Опрос по BLE...", state="disabled")
        sent = telemetry.request_battery_refresh()

        def _finish_refresh() -> None:
            self.refresh_graph()
            self.on_telemetry_update(telemetry.state)
            lbl = "✓ Данные обновлены" if sent else "⚠️ Нет порта MI_02"
            self.btn_refresh.configure(text=lbl, state="normal")
            self.after(2000, lambda: self.btn_refresh.configure(text="🔄 Обновить данные питания"))

        self.after(450, _finish_refresh)

    def set_range(self, days: int) -> None:
        self.selected_range_days = days
        self.refresh_graph()

    def refresh_graph(self) -> None:
        history = battery_db.get_history(days=self.selected_range_days)
        self.ax.clear()

        self.ax.set_facecolor("#1e2227")
        self.ax.tick_params(colors="#888888", labelsize=9)
        for spine in self.ax.spines.values():
            spine.set_color("#3a3e47")

        self.ax.set_ylim(-2, 105)
        self.ax.set_ylabel("Заряд (%)", color="#aaaaaa", fontsize=10)
        self.ax.grid(True, linestyle="--", alpha=0.25, color="#555555")

        left_pts = history.get("left", [])
        right_pts = history.get("right", [])

        if left_pts:
            dates_l = [datetime.datetime.fromtimestamp(p[0]) for p in left_pts]
            lvls_l = [p[1] for p in left_pts]
            self.ax.plot(dates_l, lvls_l, "o-", markersize=3, label="Левая половина", color="#00d2ff", linewidth=2.0)
            self.ax.fill_between(dates_l, lvls_l, alpha=0.10, color="#00d2ff")

        if right_pts:
            dates_r = [datetime.datetime.fromtimestamp(p[0]) for p in right_pts]
            lvls_r = [p[1] for p in right_pts]
            self.ax.plot(dates_r, lvls_r, "o-", markersize=3, label="Правая половина", color="#b537f2", linewidth=2.0)
            self.ax.fill_between(dates_r, lvls_r, alpha=0.10, color="#b537f2")

        if not left_pts and not right_pts:
            self.ax.text(
                0.5,
                0.5,
                "История разряда пока пуста\nПервые реальные точки появятся сразу после подключения новой прошивки (порт MI_02)",
                color="#888888",
                ha="center",
                va="center",
                fontsize=11,
                transform=self.ax.transAxes,
            )
        else:
            if self.selected_range_days <= 1:
                self.ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
            elif self.selected_range_days <= 7:
                self.ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
            else:
                self.ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m"))

            self.ax.legend(
                loc="upper right",
                facecolor="#23272e",
                edgecolor="#3a3e47",
                labelcolor="#cccccc",
                fontsize=9,
            )

        self.fig.tight_layout()
        self.canvas.draw_idle()

    def on_telemetry_update(self, state: Dict) -> None:
        def _update() -> None:
            lvl_l = state["left"].get("level")
            volt_l = state["left"].get("voltage")
            if lvl_l is not None:
                self.lbl_l_pct.configure(text=f"{lvl_l}%")
                self.bar_left.set(lvl_l / 100.0)
                self.lbl_l_volt_prominent.configure(text=f"⚡ {volt_l:.2f} V" if volt_l else "⚡ — V")
                days_l = max(1, int(lvl_l / 1.5))
                self.lbl_l_eta.configure(text=f"Остаток: ~{days_l} дн.")
            else:
                self.lbl_l_pct.configure(text="—")
                self.bar_left.set(0.0)
                self.lbl_l_volt_prominent.configure(text="⚡ — V")
                self.lbl_l_eta.configure(text="Остаток: —")

            status_l = state["left"].get("status", "Ожидание телеметрии")
            self.lbl_l_badge.configure(
                text=f"● {status_l}",
                text_color="#2ecc71" if "Подкл" in status_l else "#e67e22",
            )

            lvl_r = state["right"].get("level")
            volt_r = state["right"].get("voltage")
            if lvl_r is not None:
                self.lbl_r_pct.configure(text=f"{lvl_r}%")
                self.bar_right.set(lvl_r / 100.0)
                self.lbl_r_volt_prominent.configure(text=f"⚡ {volt_r:.2f} V" if volt_r else "⚡ — V")
                days_r = max(1, int(lvl_r / 3.8))
                self.lbl_r_eta.configure(text=f"Остаток: ~{days_r} дн.")
            else:
                self.lbl_r_pct.configure(text="—")
                self.bar_right.set(0.0)
                self.lbl_r_volt_prominent.configure(text="⚡ — V")
                self.lbl_r_eta.configure(text="Остаток: —")

            status_r = state["right"].get("status", "Ожидание телеметрии")
            self.lbl_r_badge.configure(
                text=f"● {status_r}",
                text_color="#2ecc71" if "Подкл" in status_r else "#e67e22",
            )

            dongle_info = state["dongle"].get("info", "")
            self.lbl_dongle_status.configure(
                text=f"Донгл: {dongle_info}",
                text_color="#2ecc71" if state["dongle"].get("live_bridge") else (
                    "#e67e22" if state["dongle"].get("connected") else "#e74c3c"
                ),
            )

        self.after(0, _update)
