"""BRM & Timing Tuner Tab for Charybdis Helper.
Provides live tuning of tapping-term-ms, require-prior-idle-ms, quick-tap-ms,
and a full-width Live Keystroke Duration Inspector stacked vertically.
"""

from __future__ import annotations
import re
import time
from pathlib import Path
from typing import Dict, List
import customtkinter as ctk

from core.config import config_mgr


class BrmTab(ctk.CTkFrame):
    """UI panel for tuning BRM (Bottom Row Modifiers) with vertical card layout."""

    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)

        self._key_down_times: Dict[str, float] = {}
        self._tap_history: List[int] = []

        self._build_header()

        # Vertical scrollable container with full width for all cards
        scroll_box = ctk.CTkScrollableFrame(self, corner_radius=12, border_width=1, border_color="#3a3e47")
        scroll_box.pack(fill="both", expand=True, padx=6, pady=4)

        # 1. TOP CARD: Timing Controls (Full Width)
        self._build_timing_controls_card(scroll_box)

        # 2. BOTTOM CARD: Keystroke Inspector (Full Width)
        self._build_keystroke_inspector_card(scroll_box)

        self.load_settings()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(5, 10))

        title = ctk.CTkLabel(
            header,
            text="Тайминги BRM (Home/Bottom Row Mods) и тестер нажатий",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        title.pack(side="left")

        lbl_rom_note = ctk.CTkLabel(
            header,
            text="🛠️ Калибратор для компиляции (.dtsi)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#e67e22",
        )
        lbl_rom_note.pack(side="right", padx=10)

    def _build_timing_controls_card(self, parent) -> None:
        card = ctk.CTkFrame(parent, corner_radius=12, border_width=1, border_color="#3a3e47")
        card.pack(fill="x", padx=10, pady=(4, 10))

        lbl_sec_title = ctk.CTkLabel(
            card,
            text="⚙️ Параметры распознавания модификаторов (Hold-Tap Timings)",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_sec_title.pack(anchor="w", padx=16, pady=(14, 4))

        # ── 1. Tapping Term ──
        lbl_tt_title = ctk.CTkLabel(
            card,
            text="Tapping Term — Время распознавания удержания (мс)",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        lbl_tt_title.pack(anchor="w", padx=16, pady=(8, 2))

        lbl_tt_desc = ctk.CTkLabel(
            card,
            text="Если клавиша отпущена быстрее этого времени — регистрируется обычная буква. Если удерживается дольше — клавиша становится модификатором (Shift, Ctrl, Alt, Win).",
            font=ctk.CTkFont(size=11),
            text_color="#888888",
            wraplength=760,
            justify="left",
        )
        lbl_tt_desc.pack(anchor="w", padx=16, pady=(0, 2))

        self.lbl_tt_val = ctk.CTkLabel(
            card,
            text="200 мс — Стандарт",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#00d2ff",
        )
        self.lbl_tt_val.pack(anchor="w", padx=16, pady=(0, 4))

        self.slider_tt = ctk.CTkSlider(
            card,
            from_=120,
            to=350,
            number_of_steps=46,
            command=self._on_tt_change,
        )
        self.slider_tt.pack(fill="x", padx=16, pady=(0, 14))

        # ── 2. Require Prior Idle ──
        lbl_idle_title = ctk.CTkLabel(
            card,
            text="Require Prior Idle — Пауза перед модификатором (мс)",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        lbl_idle_title.pack(anchor="w", padx=16, pady=(4, 2))

        lbl_idle_desc = ctk.CTkLabel(
            card,
            text="Если предыдущая клавиша нажата менее N мс назад, следующее нажатие ВСЕГДА считается буквой (тапом). Исключает случайное срабатывание модификаторов при быстрой слепой печати.",
            font=ctk.CTkFont(size=11),
            text_color="#888888",
            wraplength=760,
            justify="left",
        )
        lbl_idle_desc.pack(anchor="w", padx=16, pady=(0, 2))

        self.lbl_idle_val = ctk.CTkLabel(
            card,
            text="125 мс — Рекомендуемое значение",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#b537f2",
        )
        self.lbl_idle_val.pack(anchor="w", padx=16, pady=(0, 4))

        self.slider_idle = ctk.CTkSlider(
            card,
            from_=0,
            to=250,
            number_of_steps=50,
            command=self._on_idle_change,
        )
        self.slider_idle.pack(fill="x", padx=16, pady=(0, 14))

        # ── 3. Quick Tap Term ──
        lbl_qt_title = ctk.CTkLabel(
            card,
            text="Quick Tap Term — Повтор буквы при двойном клике (мс)",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        lbl_qt_title.pack(anchor="w", padx=16, pady=(4, 2))

        lbl_qt_desc = ctk.CTkLabel(
            card,
            text="Интервал для мгновенного повтора того же символа при быстром двойном тапе (например, набор 'сс' или 'вв').",
            font=ctk.CTkFont(size=11),
            text_color="#888888",
            wraplength=760,
            justify="left",
        )
        lbl_qt_desc.pack(anchor="w", padx=16, pady=(0, 2))

        self.lbl_qt_val = ctk.CTkLabel(
            card,
            text="175 мс",
            font=ctk.CTkFont(size=12),
            text_color="#aaaaaa",
        )
        self.lbl_qt_val.pack(anchor="w", padx=16, pady=(0, 4))

        self.slider_qt = ctk.CTkSlider(
            card,
            from_=0,
            to=250,
            number_of_steps=50,
            command=self._on_qt_change,
        )
        self.slider_qt.pack(fill="x", padx=16, pady=(0, 14))

        # ── 4. Bilateral & Notes ──
        self.switch_bilateral = ctk.CTkSwitch(
            card,
            text="Включить Bilateral Combinations (Модификатор срабатывает только при нажатии клавиши другой рукой)",
        )
        self.switch_bilateral.pack(anchor="w", padx=16, pady=(4, 6))

        lbl_caps_note = ctk.CTkLabel(
            card,
            text="✓ Защита от срыва Caps Word: параметр 'hold-while-undecided' отключён в прошивке. Клавиатура не посылает ложный Control при наборе букв «й» и «м».",
            font=ctk.CTkFont(size=11),
            text_color="#2ecc71",
            wraplength=760,
            justify="left",
        )
        lbl_caps_note.pack(anchor="w", padx=16, pady=(2, 8))

        self.btn_apply = ctk.CTkButton(
            card,
            text="💾 Сохранить тайминги в конфигурацию прошивки",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            fg_color="#2ecc71",
            hover_color="#27ae60",
            command=self.save_settings,
        )
        self.btn_apply.pack(fill="x", padx=16, pady=(4, 4))

        self.lbl_brm_status = ctk.CTkLabel(
            card,
            text="Примечание: в отличие от вкладки «Трекбол» (которая работает на лету), структуры Hold-Tap в ZMK хранятся во Flash-ПЗУ (behaviors.dtsi) и требуют пересборки прошивки.",
            font=ctk.CTkFont(size=11),
            text_color="#888888",
            wraplength=760,
        )
        self.lbl_brm_status.pack(anchor="center", pady=(0, 10))

    def _build_keystroke_inspector_card(self, parent) -> None:
        card = ctk.CTkFrame(parent, corner_radius=12, border_width=1, border_color="#3a3e47")
        card.pack(fill="both", expand=True, padx=10, pady=(4, 14))

        lbl_test_title = ctk.CTkLabel(
            card,
            text="🔍 Инспектор длительности нажатий (Тестер в реальном времени)",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        lbl_test_title.pack(anchor="w", padx=16, pady=(14, 2))

        lbl_test_hint = ctk.CTkLabel(
            card,
            text="Печатайте любой текст в поле ниже. Утилита измерит точное время удержания каждой клавиши в миллисекундах и покажет, распознаётся ли нажатие как Клик (Tap) или Удержание (Hold).",
            font=ctk.CTkFont(size=11),
            text_color="#888888",
            wraplength=760,
            justify="left",
        )
        lbl_test_hint.pack(anchor="w", padx=16, pady=(0, 8))

        # Test input box
        self.entry_test = ctk.CTkEntry(
            card,
            placeholder_text="Начните печатать любой текст здесь для калибровки...",
            font=ctk.CTkFont(size=13),
            height=38,
        )
        self.entry_test.pack(fill="x", padx=16, pady=(0, 8))
        self.entry_test.bind("<KeyPress>", self._on_key_press)
        self.entry_test.bind("<KeyRelease>", self._on_key_release)

        # Real-time stats row
        stats_frame = ctk.CTkFrame(card, fg_color="#181b20", corner_radius=8)
        stats_frame.pack(fill="x", padx=16, pady=(0, 8))

        self.lbl_avg_tap = ctk.CTkLabel(
            stats_frame,
            text="Ср. длительность клика: — мс",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#00d2ff",
        )
        self.lbl_avg_tap.pack(side="left", padx=14, pady=8)

        self.lbl_rec_tt = ctk.CTkLabel(
            stats_frame,
            text="Рекомендуемый Tapping Term: ~180-200 мс",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#2ecc71",
        )
        self.lbl_rec_tt.pack(side="right", padx=14, pady=8)

        # Wide monospace log
        self.txt_log = ctk.CTkTextbox(
            card,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color="#14171b",
            height=140,
            border_width=1,
            border_color="#2b2f38",
        )
        self.txt_log.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        self.txt_log.insert("end", "=== ЖУРНАЛ НАЖАТИЙ (ОЖИДАНИЕ ВВОДА ТЕКСТА) ===\n")
        self.txt_log.configure(state="disabled")

        btn_clear = ctk.CTkButton(
            card,
            text="Очистить лог",
            height=28,
            width=120,
            command=self._clear_log,
        )
        btn_clear.pack(anchor="e", padx=16, pady=(0, 14))

    def _on_key_press(self, event) -> None:
        key_id = event.keysym
        if key_id not in self._key_down_times:
            self._key_down_times[key_id] = time.perf_counter()

    def _on_key_release(self, event) -> None:
        key_id = event.keysym
        start_t = self._key_down_times.pop(key_id, None)
        if start_t is None:
            return

        duration_ms = int((time.perf_counter() - start_t) * 1000)
        tt = int(self.slider_tt.get())

        is_tap = duration_ms <= tt
        tag = "[КЛИК / TAP]" if is_tap else "[УДЕРЖАНИЕ / HOLD]"
        color_indicator = "✓" if is_tap else "●"

        # Update stats
        if is_tap and 15 < duration_ms < 400:
            self._tap_history.append(duration_ms)
            if len(self._tap_history) > 30:
                self._tap_history.pop(0)
            avg = int(sum(self._tap_history) / len(self._tap_history))
            rec = max(160, int(avg * 2.2))
            self.lbl_avg_tap.configure(text=f"Ср. длительность клика: {avg} мс")
            self.lbl_rec_tt.configure(text=f"Рекомендуемый Tapping Term: ~{rec} мс")

        key_char = event.char if event.char and event.char.isprintable() else event.keysym
        log_line = f"{color_indicator} {key_char:<8} {duration_ms:>4} мс    {tag:<18} (Порог Tapping Term: {tt} мс)\n"

        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", log_line)
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _clear_log(self) -> None:
        self._tap_history.clear()
        self.lbl_avg_tap.configure(text="Ср. длительность клика: — мс")
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.insert("end", "=== ЖУРНАЛ ОЧИЩЕН ===\n")
        self.txt_log.configure(state="disabled")

    def _on_tt_change(self, val: float) -> None:
        ms = int(val)
        desc = "Быстрый отклик" if ms < 180 else ("Стандарт" if ms <= 230 else "Надежное удержание")
        self.lbl_tt_val.configure(text=f"{ms} мс — {desc}")

    def _on_idle_change(self, val: float) -> None:
        self.lbl_idle_val.configure(text=f"{int(val)} мс")

    def _on_qt_change(self, val: float) -> None:
        self.lbl_qt_val.configure(text=f"{int(val)} мс")

    def load_settings(self) -> None:
        brm = config_mgr.get_section("brm")
        self.slider_tt.set(brm.get("tapping_term_ms", 200))
        self._on_tt_change(self.slider_tt.get())

        self.slider_idle.set(brm.get("require_prior_idle_ms", 125))
        self._on_idle_change(self.slider_idle.get())

        self.slider_qt.set(brm.get("quick_tap_ms", 175))
        self._on_qt_change(self.slider_qt.get())

        if brm.get("bilateral_enabled", True):
            self.switch_bilateral.select()
        else:
            self.switch_bilateral.deselect()

    def save_settings(self) -> None:
        tt = int(self.slider_tt.get())
        idle = int(self.slider_idle.get())
        qt = int(self.slider_qt.get())
        bilateral = bool(self.switch_bilateral.get())

        new_settings = {
            "tapping_term_ms": tt,
            "require_prior_idle_ms": idle,
            "quick_tap_ms": qt,
            "bilateral_enabled": bilateral,
            "hold_while_undecided": False,
        }
        config_mgr.update_section("brm", new_settings)

        # Update firmware behaviors.dtsi directly (supports both in-repo charybdis-helper/ and sibling folder layouts)
        repo_root = Path(__file__).resolve().parent.parent.parent
        candidates = [
            repo_root / "config" / "keymap_features" / "behaviors.dtsi",
            repo_root / "Charybdis" / "config" / "keymap_features" / "behaviors.dtsi",
        ]
        behaviors_path = next((p for p in candidates if p.exists()), candidates[0])
        updated_ok = False
        if behaviors_path.exists():
            try:
                content = behaviors_path.read_text(encoding="utf-8")
                content = re.sub(r"tapping-term-ms\s*=\s*<\d+>;", f"tapping-term-ms = <{tt}>;", content)
                content = re.sub(r"require-prior-idle-ms\s*=\s*<\d+>;", f"require-prior-idle-ms = <{idle}>;", content)
                content = re.sub(r"quick-tap-ms\s*=\s*<\d+>;", f"quick-tap-ms = <{qt}>;", content)
                if bilateral:
                    content = content.replace("/* nobil-l */ hold-trigger-key-positions = <KEYS_L KEYS_R THUMBS>;", "hold-trigger-key-positions = <KEYS_R THUMBS>;")
                    content = content.replace("/* nobil-r */ hold-trigger-key-positions = <KEYS_L KEYS_R THUMBS>;", "hold-trigger-key-positions = <KEYS_L THUMBS>;")
                else:
                    content = content.replace("hold-trigger-key-positions = <KEYS_R THUMBS>;", "/* nobil-l */ hold-trigger-key-positions = <KEYS_L KEYS_R THUMBS>;")
                    content = content.replace("hold-trigger-key-positions = <KEYS_L THUMBS>;", "/* nobil-r */ hold-trigger-key-positions = <KEYS_L KEYS_R THUMBS>;")
                behaviors_path.write_text(content, encoding="utf-8")
                updated_ok = True
                print(f"[BrmTab] Saved hardware timings to {behaviors_path}")
            except Exception as e:
                print(f"[BrmTab] Error writing {behaviors_path}: {e}")

        status_text = "✓ Тайминги сохранены в behaviors.dtsi!" if updated_ok else "✓ Сохранено локально."
        self.lbl_brm_status.configure(text=status_text, text_color="#2ecc71")
        self.btn_apply.configure(text="✓ Сохранено", fg_color="#34495e")
        self.after(2000, lambda: self.btn_apply.configure(text="💾 Сохранить тайминги в конфигурацию прошивки", fg_color="#2ecc71"))
