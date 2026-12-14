"""Live Trackball & Hardware Acceleration Tab for Charybdis Helper.
Applies all speed, dynamic V^2 acceleration, Mute, Auto-Mouse/Manual Mode,
Anti-Jitter, 2D Scroll, and Snipe settings IN REAL TIME over MI_02 (CDC-ACM #2)
with NVS flash persistence — 100% isolated from Windows global mouse settings.
"""

from __future__ import annotations
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional
import customtkinter as ctk
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import numpy as np

from core.config import config_mgr
from core.telemetry import telemetry


class TrackballTab(ctk.CTkFrame):
    """UI panel for live runtime tuning of Charybdis trackball and modes."""

    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)

        self._loading_ui = True
        self._last_user_edit = 0.0
        self._live_after_id: Optional[str] = None
        self._persist_after_id: Optional[str] = None

        self._build_header()

        scroll_box = ctk.CTkScrollableFrame(self, corner_radius=12, border_width=1, border_color="#3a3e47")
        scroll_box.pack(fill="both", expand=True, padx=6, pady=4)

        top_grid = ctk.CTkFrame(scroll_box, fg_color="transparent")
        top_grid.pack(fill="x", padx=4, pady=4)
        top_grid.grid_columnconfigure((0, 1), weight=1, uniform="trackball_top")

        self._build_left_controls_card(top_grid)
        self._build_curve_card(top_grid)
        self._build_modes_card(scroll_box)

        self.load_settings()
        self._loading_ui = False

        telemetry.register_listener(self._on_telemetry_state)
        self._on_telemetry_state(telemetry.state)

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(6, 4))

        title = ctk.CTkLabel(
            header,
            text="Настройки трекбола и живой аппаратной акселерации",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        title.pack(side="left")

        self.lbl_bridge_badge = ctk.CTkLabel(
            header,
            text="⏳ Поиск порта управления MI_02...",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#e67e22",
        )
        self.lbl_bridge_badge.pack(side="right", padx=10)

    def _build_left_controls_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(parent, corner_radius=12, border_width=1, border_color="#3a3e47")
        card.grid(row=0, column=0, padx=6, pady=4, sticky="nsew")

        # ── 1. Trackball Power Toggle ──
        lbl_pwr_title = ctk.CTkLabel(
            card,
            text="⭕ Выключатель трекбола (Hardware Mute)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#00d2ff",
        )
        lbl_pwr_title.pack(anchor="w", padx=16, pady=(12, 2))

        self.switch_tb_enable = ctk.CTkSwitch(
            card,
            text="Трекбол активен (снимите для мгновенной блокировки шара)",
            command=self._on_tb_power_toggle,
        )
        self.switch_tb_enable.select()
        self.switch_tb_enable.pack(anchor="w", padx=16, pady=(0, 12))

        # ── 2. Mouse Mode Switch (Auto vs Manual) ──
        lbl_mode_title = ctk.CTkLabel(
            card,
            text="🖱️ Режим активации слоя мыши",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#e67e22",
        )
        lbl_mode_title.pack(anchor="w", padx=16, pady=(4, 2))

        lbl_mode_desc = ctk.CTkLabel(
            card,
            text="• Автоматический: движение шара само включает кнопки мыши (SDF/JKL).\n"
                 "• Ручной: курсор бегает всегда, но кнопки мыши активны ТОЛЬКО при удержании Nav + ~.",
            font=ctk.CTkFont(size=11),
            text_color="#aaaaaa",
            wraplength=440,
            justify="left",
        )
        lbl_mode_desc.pack(anchor="w", padx=16, pady=(0, 6))

        self.seg_mouse_mode = ctk.CTkSegmentedButton(
            card,
            values=["Автоматический (Auto-Mouse)", "Ручной (удержание Nav + ~)"],
            command=self._on_mouse_mode_change,
        )
        self.seg_mouse_mode.set("Автоматический (Auto-Mouse)")
        self.seg_mouse_mode.pack(fill="x", padx=16, pady=(0, 14))

        # ── 3. Base Hardware Sensitivity (0.10x .. 5.00x on 3200 CPI) ──
        lbl_sens_title = ctk.CTkLabel(
            card,
            text="⚡ Базовая скорость трекбола (3200 CPI × множитель)",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        lbl_sens_title.pack(anchor="w", padx=16, pady=(4, 2))

        self.lbl_sens_val = ctk.CTkLabel(
            card,
            text="1.50x — Рекомендуемая быстрая скорость",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#00d2ff",
        )
        self.lbl_sens_val.pack(anchor="w", padx=16, pady=(0, 4))

        self.slider_sens = ctk.CTkSlider(
            card,
            from_=0.10,
            to=5.00,
            number_of_steps=98,
            command=self._on_sens_change,
        )
        self.slider_sens.pack(fill="x", padx=16, pady=(0, 8))

        lbl_iso = ctk.CTkLabel(
            card,
            text="🔒 Применяется внутри донгла/клавиатуры — ваша обычная мышь Windows не затрагивается.",
            font=ctk.CTkFont(size=11),
            text_color="#2ecc71",
            wraplength=440,
            justify="left",
        )
        lbl_iso.pack(anchor="w", padx=16, pady=(0, 12))

    def _build_curve_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(parent, corner_radius=12, border_width=1, border_color="#3a3e47")
        card.grid(row=0, column=1, padx=6, pady=4, sticky="nsew")

        lbl_curve_title = ctk.CTkLabel(
            card,
            text="📈 Динамическая квадратичная акселерация (V²)",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        lbl_curve_title.pack(anchor="w", padx=14, pady=(12, 2))

        lbl_curve_hint = ctk.CTkLabel(
            card,
            text="Медленное ведение даёт попиксельную точность, резкий бросок — перелёт через весь экран:",
            font=ctk.CTkFont(size=11),
            text_color="#aaaaaa",
            wraplength=400,
            justify="left",
        )
        lbl_curve_hint.pack(anchor="w", padx=14, pady=(0, 4))

        self.fig = Figure(figsize=(3.8, 1.8), dpi=100, facecolor="#23272e")
        self.ax = self.fig.add_subplot(111)
        self.ax.set_facecolor("#1e2227")

        self.canvas = FigureCanvasTkAgg(self.fig, master=card)
        self.canvas_widget = self.canvas.get_tk_widget()
        self.canvas_widget.pack(fill="both", expand=True, padx=10, pady=(2, 6))

        ctrl_frame = ctk.CTkFrame(card, fg_color="transparent")
        ctrl_frame.pack(fill="x", padx=14, pady=(0, 10))

        self.lbl_max_accel_val = ctk.CTkLabel(
            ctrl_frame,
            text="4.0x — Ускорение при быстром броске (max-factor)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#00d2ff",
        )
        self.lbl_max_accel_val.pack(anchor="w", pady=(2, 2))

        self.slider_max_accel = ctk.CTkSlider(
            ctrl_frame,
            from_=1.0,
            to=8.0,
            number_of_steps=70,
            command=self._on_max_accel_change,
        )
        self.slider_max_accel.pack(fill="x", pady=(0, 6))

        self.lbl_min_accel_val = ctk.CTkLabel(
            ctrl_frame,
            text="0.45x — Замедление для мелких деталей (min-factor)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#2ecc71",
        )
        self.lbl_min_accel_val.pack(anchor="w", pady=(2, 2))

        self.slider_min_accel = ctk.CTkSlider(
            ctrl_frame,
            from_=0.10,
            to=1.50,
            number_of_steps=70,
            command=self._on_min_accel_change,
        )
        self.slider_min_accel.pack(fill="x", pady=(0, 4))

    def _build_modes_card(self, parent) -> None:
        card = ctk.CTkFrame(parent, corner_radius=12, border_width=1, border_color="#3a3e47")
        card.pack(fill="x", padx=10, pady=(6, 12))

        lbl_sec = ctk.CTkLabel(
            card,
            text="⚙️ Защита от вибраций Auto-Mouse, 2D-скролл и Snipe",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        lbl_sec.pack(anchor="w", padx=16, pady=(12, 6))

        grid_frame = ctk.CTkFrame(card, fg_color="transparent")
        grid_frame.pack(fill="x", padx=16, pady=(0, 10))
        grid_frame.grid_columnconfigure((0, 1), weight=1, uniform="modes")

        # ── LEFT SUBCOLUMN: Anti-vibration + Pixel Threshold ──
        sub_left = ctk.CTkFrame(grid_frame, fg_color="#1e2227", corner_radius=10)
        sub_left.grid(row=0, column=0, padx=(0, 8), pady=4, sticky="nsew")

        lbl_vib_title = ctk.CTkLabel(
            sub_left,
            text="🛡️ Пауза после печати (Anti-Jitter)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#2ecc71",
        )
        lbl_vib_title.pack(anchor="w", padx=12, pady=(10, 2))

        self.lbl_vib_val = ctk.CTkLabel(
            sub_left,
            text="350 мс — Надёжная фильтрация печати",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#2ecc71",
        )
        self.lbl_vib_val.pack(anchor="w", padx=12, pady=(0, 4))

        self.slider_vib = ctk.CTkSlider(
            sub_left,
            from_=0,
            to=900,
            number_of_steps=90,
            command=self._on_vib_change,
        )
        self.slider_vib.pack(fill="x", padx=12, pady=(0, 10))

        lbl_px_title = ctk.CTkLabel(
            sub_left,
            text="📏 Минимальный сдвиг для включения мыши",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        lbl_px_title.pack(anchor="w", padx=12, pady=(2, 2))

        self.lbl_act_px_val = ctk.CTkLabel(
            sub_left,
            text="5 пикс. — Дрожь шара < 5 px игнорируется",
            font=ctk.CTkFont(size=12),
            text_color="#00d2ff",
        )
        self.lbl_act_px_val.pack(anchor="w", padx=12, pady=(0, 4))

        self.slider_act_px = ctk.CTkSlider(
            sub_left,
            from_=1,
            to=25,
            number_of_steps=24,
            command=self._on_act_px_change,
        )
        self.slider_act_px.pack(fill="x", padx=12, pady=(0, 14))

        # ── RIGHT SUBCOLUMN: 2D-Scroll & Snipe ──
        sub_right = ctk.CTkFrame(grid_frame, fg_color="#1e2227", corner_radius=10)
        sub_right.grid(row=0, column=1, padx=(8, 0), pady=4, sticky="nsew")

        lbl_scroll_title = ctk.CTkLabel(
            sub_right,
            text="📜 Скорость 2D-скролла (удержание E)",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        lbl_scroll_title.pack(anchor="w", padx=12, pady=(10, 2))

        self.lbl_scroll_val = ctk.CTkLabel(
            sub_right,
            text="1.0x — Стандартная плавность",
            font=ctk.CTkFont(size=12),
            text_color="#aaaaaa",
        )
        self.lbl_scroll_val.pack(anchor="w", padx=12, pady=(0, 4))

        self.slider_scroll = ctk.CTkSlider(
            sub_right,
            from_=0.3,
            to=3.5,
            number_of_steps=32,
            command=self._on_scroll_change,
        )
        self.slider_scroll.pack(fill="x", padx=12, pady=(0, 8))

        self.switch_scroll_invert = ctk.CTkSwitch(
            sub_right,
            text="Инвертировать прокрутку (Natural Scroll)",
            command=self._on_any_control_changed,
        )
        self.switch_scroll_invert.pack(anchor="w", padx=12, pady=(0, 10))

        lbl_snipe_title = ctk.CTkLabel(
            sub_right,
            text="🎯 Кратность Snipe (удержание R):",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        lbl_snipe_title.pack(anchor="w", padx=12, pady=(4, 4))

        self.seg_snipe = ctk.CTkSegmentedButton(
            sub_right,
            values=["1:2 (50%)", "1:3 (33%)", "1:4 (25%)"],
            command=lambda _v: self._on_any_control_changed(),
        )
        self.seg_snipe.set("1:3 (33%)")
        self.seg_snipe.pack(anchor="w", padx=12, pady=(0, 14))

        # Apply & Persist Button
        self.btn_apply = ctk.CTkButton(
            card,
            text="💾 Применить и сохранить в память клавиатуры (NVS)",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=38,
            fg_color="#2ecc71",
            hover_color="#27ae60",
            command=self.save_settings,
        )
        self.btn_apply.pack(fill="x", padx=16, pady=(4, 6))

        self.lbl_save_status = ctk.CTkLabel(
            card,
            text="Все ползунки и переключатели на этой вкладке применяются НА ЛЕТУ и сохраняются в память донгла.",
            font=ctk.CTkFont(size=11),
            text_color="#888888",
        )
        self.lbl_save_status.pack(anchor="center", pady=(0, 10))

    def _collect_ui_settings(self) -> Dict[str, Any]:
        snipe_val_str = self.seg_snipe.get()
        snipe_ratio = 3
        if "1:2" in snipe_val_str:
            snipe_ratio = 2
        elif "1:4" in snipe_val_str:
            snipe_ratio = 4

        min_f = round(float(self.slider_min_accel.get()), 2)
        max_f = max(min_f, round(float(self.slider_max_accel.get()), 1))

        return {
            "enabled": bool(self.switch_tb_enable.get()),
            "manual_mode": "Ручной" in self.seg_mouse_mode.get(),
            "sens_multiplier": round(float(self.slider_sens.get()), 2),
            "min_accel_factor": min_f,
            "max_accel_factor": max_f,
            "vibration_idle_ms": int(round(self.slider_vib.get())),
            "activation_px": int(round(self.slider_act_px.get())),
            "scroll_speed": round(float(self.slider_scroll.get()), 1),
            "scroll_invert": bool(self.switch_scroll_invert.get()),
            "snipe_ratio": snipe_ratio,
        }

    def _schedule_live_push(self) -> None:
        if self._loading_ui:
            return
        self._last_user_edit = time.monotonic()

        if self._live_after_id is not None:
            try:
                self.after_cancel(self._live_after_id)
            except Exception:
                pass
        self._live_after_id = self.after(40, self._flush_live_ram)

        if self._persist_after_id is not None:
            try:
                self.after_cancel(self._persist_after_id)
            except Exception:
                pass
        self._persist_after_id = self.after(1100, self._auto_persist_nvs)

    def _flush_live_ram(self) -> None:
        self._live_after_id = None
        settings = self._collect_ui_settings()
        ok = telemetry.push_trackball_settings(settings, save_to_nvs=False)
        if ok:
            self.lbl_save_status.configure(
                text=f"⚡ Применено на лету ({telemetry.port}): Sens {settings['sens_multiplier']:.2f}x, "
                     f"Accel {settings['min_accel_factor']:.2f}x..{settings['max_accel_factor']:.1f}x",
                text_color="#00d2ff",
            )

    def _auto_persist_nvs(self) -> None:
        self._persist_after_id = None
        settings = self._collect_ui_settings()
        config_mgr.update_section("trackball", settings)
        if telemetry.push_trackball_settings(settings, save_to_nvs=True):
            self.lbl_save_status.configure(
                text=f"✓ Применено в реальном времени и сохранено во Flash-память донгла ({telemetry.port})",
                text_color="#2ecc71",
            )

    def _on_any_control_changed(self) -> None:
        self._schedule_live_push()

    def _on_tb_power_toggle(self) -> None:
        self._schedule_live_push()

    def _on_mouse_mode_change(self, _val: str) -> None:
        self._schedule_live_push()

    def _on_sens_change(self, val: float) -> None:
        eff_cpi = int(round(3200 * val))
        if val < 0.45:
            desc = f"Сверхмедленно (~{eff_cpi} CPI база)"
        elif val < 1.25:
            desc = f"Умеренно (~{eff_cpi} CPI база)"
        elif val < 2.30:
            desc = f"Быстро (~{eff_cpi} CPI база)"
        else:
            desc = f"Турбо (~{eff_cpi} CPI база)"
        self.lbl_sens_val.configure(text=f"{val:.2f}x — {desc}")
        self.update_curve_plot()
        self._schedule_live_push()

    def _on_max_accel_change(self, val: float) -> None:
        self.lbl_max_accel_val.configure(text=f"{val:.1f}x — Ускорение при быстром броске (max-factor)")
        self.update_curve_plot()
        self._schedule_live_push()

    def _on_min_accel_change(self, val: float) -> None:
        self.lbl_min_accel_val.configure(text=f"{val:.2f}x — Замедление для мелких деталей (min-factor)")
        self.update_curve_plot()
        self._schedule_live_push()

    def _on_vib_change(self, val: float) -> None:
        ms = int(round(val))
        desc = "Выключена" if ms == 0 else ("Умеренная" if ms < 280 else ("Надёжная фильтрация" if ms <= 500 else "Максимальная"))
        self.lbl_vib_val.configure(text=f"{ms} мс — {desc}")
        self._schedule_live_push()

    def _on_act_px_change(self, val: float) -> None:
        px = int(round(val))
        self.lbl_act_px_val.configure(text=f"{px} пикс. — Дрожь шара < {px} px не включает мышь")
        self._schedule_live_push()

    def _on_scroll_change(self, val: float) -> None:
        self.lbl_scroll_val.configure(text=f"{val:.1f}x скорость 2D-прокрутки")
        self._schedule_live_push()

    def update_curve_plot(self) -> None:
        sens = self.slider_sens.get() if hasattr(self, "slider_sens") else 1.50
        min_f = self.slider_min_accel.get() if hasattr(self, "slider_min_accel") else 0.45
        max_f = max(min_f, self.slider_max_accel.get() if hasattr(self, "slider_max_accel") else 4.0)

        self.ax.clear()
        self.ax.set_facecolor("#1e2227")
        self.ax.tick_params(colors="#777777", labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_color("#3a3e47")

        v_in = np.linspace(0, 50, 100)
        factor = min_f + (max_f - min_f) * (v_in / 50.0) ** 2
        v_out = v_in * factor * sens

        v_linear = v_in * sens
        self.ax.plot(v_in, v_linear, "--", color="#555555", label=f"Линейно ({sens:.2f}x)")
        self.ax.plot(v_in, v_out, color="#00d2ff", linewidth=2.2, label=f"Live V² ({min_f:.2f}x..{max_f:.1f}x)")

        self.ax.set_xlabel("Скорость вращения шара", color="#888888", fontsize=8)
        self.ax.set_ylabel("Отклик курсора", color="#888888", fontsize=8)
        self.ax.grid(True, linestyle=":", alpha=0.3, color="#555555")
        self.ax.legend(facecolor="#23272e", edgecolor="#3a3e47", labelcolor="#cccccc", fontsize=8)

        self.fig.tight_layout()
        self.canvas.draw_idle()

    def _on_telemetry_state(self, state: Dict[str, Any]) -> None:
        def _sync() -> None:
            dongle = state.get("dongle", {})
            if dongle.get("live_bridge"):
                port = dongle.get("port", "")
                self.lbl_bridge_badge.configure(
                    text=f"🟢 Live-управление активно ({port}) • Мышь Windows изолирована",
                    text_color="#2ecc71",
                )
            elif dongle.get("connected"):
                st_port = dongle.get("studio_port", "COM8")
                self.lbl_bridge_badge.configure(
                    text=f"🟠 Донгл на {st_port} (без порта MI_02) — прошейте новый UF2!",
                    text_color="#e67e22",
                )
            else:
                self.lbl_bridge_badge.configure(
                    text="🔴 Донгл не подключен к USB",
                    text_color="#e74c3c",
                )

            # Sync physical keyboard toggles (&tog 9 / &tog 10) back into UI if idle
            rt = state.get("runtime")
            if rt and (time.monotonic() - self._last_user_edit) > 1.8:
                self._loading_ui = True
                try:
                    if rt.get("enabled", True):
                        self.switch_tb_enable.select()
                    else:
                        self.switch_tb_enable.deselect()

                    want_lbl = "Ручной (удержание Nav + ~)" if rt.get("manual_mode", False) else "Автоматический (Auto-Mouse)"
                    if self.seg_mouse_mode.get() != want_lbl:
                        self.seg_mouse_mode.set(want_lbl)
                finally:
                    self._loading_ui = False

        self.after(0, _sync)

    def load_settings(self) -> None:
        self._loading_ui = True
        try:
            tb = config_mgr.get_section("trackball")

            if tb.get("enabled", True):
                self.switch_tb_enable.select()
            else:
                self.switch_tb_enable.deselect()

            is_manual = tb.get("manual_mode", False)
            self.seg_mouse_mode.set("Ручной (удержание Nav + ~)" if is_manual else "Автоматический (Auto-Mouse)")

            sens = float(tb.get("sens_multiplier", 1.50))
            self.slider_sens.set(sens)
            self._on_sens_change(sens)

            max_accel = float(tb.get("max_accel_factor", 4.0))
            self.slider_max_accel.set(max_accel)
            self._on_max_accel_change(max_accel)

            min_accel = float(tb.get("min_accel_factor", 0.45))
            self.slider_min_accel.set(min_accel)
            self._on_min_accel_change(min_accel)

            vib = int(tb.get("vibration_idle_ms", 350))
            self.slider_vib.set(vib)
            self._on_vib_change(vib)

            act_px = int(tb.get("activation_px", 5))
            self.slider_act_px.set(act_px)
            self._on_act_px_change(act_px)

            sc = float(tb.get("scroll_speed", 1.0))
            self.slider_scroll.set(sc)
            self._on_scroll_change(sc)

            if tb.get("scroll_invert", False):
                self.switch_scroll_invert.select()
            else:
                self.switch_scroll_invert.deselect()

            snipe_ratio = int(tb.get("snipe_ratio", 3))
            snipe_map = {2: "1:2 (50%)", 3: "1:3 (33%)", 4: "1:4 (25%)"}
            self.seg_snipe.set(snipe_map.get(snipe_ratio, "1:3 (33%)"))
            self.update_curve_plot()
        finally:
            self._loading_ui = False

    def save_settings(self) -> None:
        new_settings = self._collect_ui_settings()
        config_mgr.update_section("trackball", new_settings)

        live_ok = telemetry.push_trackball_settings(new_settings, save_to_nvs=True)

        # Also sync defaults into charybdis_pointer.dtsi for future firmware builds
        repo_root = Path(__file__).resolve().parent.parent.parent
        dtsi_candidates = [
            repo_root / "config" / "charybdis_pointer.dtsi",
            repo_root / "Charybdis" / "config" / "charybdis_pointer.dtsi",
        ]
        dtsi_path = next((p for p in dtsi_candidates if p.exists()), dtsi_candidates[0])
        if dtsi_path.exists():
            try:
                content = dtsi_path.read_text(encoding="utf-8")
                content = re.sub(
                    r"min-factor\s*=\s*<\d+>;",
                    f"min-factor = <{int(round(new_settings['min_accel_factor'] * 1000))}>;",
                    content,
                )
                content = re.sub(
                    r"max-factor\s*=\s*<\d+>;",
                    f"max-factor = <{int(round(new_settings['max_accel_factor'] * 1000))}>;",
                    content,
                )
                dtsi_path.write_text(content, encoding="utf-8")
            except Exception as e:
                print(f"[TrackballTab] Error syncing {dtsi_path}: {e}")

        if live_ok:
            self.lbl_save_status.configure(
                text=f"✓ Применено на лету и записано в энергонезависимую NVS-память донгла ({telemetry.port})!",
                text_color="#2ecc71",
            )
            self.btn_apply.configure(text="✓ Записано в память клавиатуры", fg_color="#34495e")
        else:
            self.lbl_save_status.configure(
                text="⚠️ Сохранено локально. Для мгновенного применения прошейте новый UF2 с портом MI_02!",
                text_color="#e67e22",
            )
            self.btn_apply.configure(text="✓ Сохранено (ожидание MI_02)", fg_color="#34495e")

        self.after(
            2000,
            lambda: self.btn_apply.configure(
                text="💾 Применить и сохранить в память клавиатуры (NVS)", fg_color="#2ecc71"
            ),
        )
