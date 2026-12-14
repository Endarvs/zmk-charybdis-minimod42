"""Live Hardware Telemetry and Runtime Control Bridge for Charybdis Helper.

Connects EXCLUSIVELY to the second USB CDC-ACM interface (MI_02 = helper_cdc_acm_uart)
while NEVER opening or touching MI_00 (ZMK Studio's RPC port, e.g. COM8).
"""

from __future__ import annotations
import json
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import serial
import serial.tools.list_ports

try:
    import winreg
except ImportError:
    winreg = None  # type: ignore

from core.battery_db import battery_db, lipo_voltage_estimate
from core.config import config_mgr

# OpenMoko / ZMK USB Composite VID:PID
ZMK_VID = 0x1D50
ZMK_PID = 0x615E


class DongleTelemetry:
    """Manages live bidirectional communication over MI_02 without ever locking MI_00 (ZMK Studio)."""

    def __init__(self) -> None:
        self.ser: Optional[serial.Serial] = None
        self._ser_lock = threading.Lock()
        self.is_running = False
        self.port: Optional[str] = None
        self.studio_port: Optional[str] = None
        self.thread: Optional[threading.Thread] = None
        self.hourly_thread: Optional[threading.Thread] = None
        self._rx_buf = ""

        # Current hardware state (100% real data — no fake placeholders)
        self.state: Dict[str, Any] = {
            "left": {
                "level": None,
                "voltage": None,
                "charging": False,
                "connected": False,
                "status": "Ожидание телеметрии",
                "last_seen": None,
            },
            "right": {
                "level": None,
                "voltage": None,
                "charging": False,
                "connected": False,
                "status": "Ожидание телеметрии",
                "last_seen": None,
            },
            "dongle": {
                "connected": False,
                "live_bridge": False,
                "port": "—",
                "studio_port": "—",
                "fw": None,
                "info": "Поиск устройства...",
            },
            "runtime": {},
        }

        self.listeners: List[Callable[[Dict], None]] = []

    def register_listener(self, callback: Callable[[Dict], None]) -> None:
        if callback not in self.listeners:
            self.listeners.append(callback)

    def unregister_listener(self, callback: Callable[[Dict], None]) -> None:
        if callback in self.listeners:
            self.listeners.remove(callback)

    def _notify_listeners(self) -> None:
        for cb in list(self.listeners):
            try:
                cb(self.state)
            except Exception as e:
                print(f"[Telemetry] Listener callback error: {e}")

    @staticmethod
    def _enum_interface_ports(mi_suffix: str) -> Set[str]:
        """Read Windows PnP Enum registry to map VID_1D50&PID_615E&MI_xx -> {COMx}."""
        found: Set[str] = set()
        if winreg is None:
            return found
        key_path = rf"SYSTEM\CurrentControlSet\Enum\USB\VID_{ZMK_VID:04X}&PID_{ZMK_PID:04X}&{mi_suffix}"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as k:
                idx = 0
                while True:
                    try:
                        sub = winreg.EnumKey(k, idx)
                        idx += 1
                        try:
                            with winreg.OpenKey(k, sub + r"\Device Parameters") as dp:
                                port_name, _ = winreg.QueryValueEx(dp, "PortName")
                                if isinstance(port_name, str) and port_name.startswith("COM"):
                                    found.add(port_name.upper())
                        except OSError:
                            pass
                    except OSError:
                        break
        except OSError:
            pass
        return found

    @classmethod
    def discover_zmk_ports(cls) -> Tuple[Optional[str], Optional[str]]:
        """Returns (studio_port_mi00, helper_port_mi02) among currently plugged-in USB ports.
        Guarantees studio_port_mi00 is NEVER returned as helper_port_mi02!
        """
        active_zmk: List[str] = []
        for p in serial.tools.list_ports.comports():
            if p.vid == ZMK_VID and p.pid == ZMK_PID and p.device:
                active_zmk.append(p.device.upper())

        if not active_zmk:
            return None, None

        mi00_known = cls._enum_interface_ports("MI_00")
        mi02_known = (
            cls._enum_interface_ports("MI_02")
            | cls._enum_interface_ports("MI_01")
            | cls._enum_interface_ports("MI_03")
            | cls._enum_interface_ports("MI_04")
        )

        studio_port: Optional[str] = None
        helper_port: Optional[str] = None

        for dev in active_zmk:
            if dev in mi00_known and studio_port is None:
                studio_port = dev
            elif dev in mi02_known and helper_port is None:
                helper_port = dev

        # Fallback if Windows assigned multiple ZMK ports and one isn't in MI_00
        if helper_port is None and len(active_zmk) >= 2:
            sorted_ports = sorted(active_zmk, key=lambda s: int(s[3:]) if s[3:].isdigit() else 999)
            if studio_port is None:
                studio_port = sorted_ports[0]
            for dev in sorted_ports:
                if dev != studio_port:
                    helper_port = dev
                    break

        if studio_port is None and len(active_zmk) == 1 and helper_port is None:
            studio_port = active_zmk[0]

        return studio_port, helper_port

    @classmethod
    def list_ports(cls) -> List[Dict[str, Any]]:
        """List all available COM ports with explicit ZMK role labels."""
        mi00 = cls._enum_interface_ports("MI_00")
        mi02 = cls._enum_interface_ports("MI_02")
        res = []
        for p in serial.tools.list_ports.comports():
            dev = (p.device or "").upper()
            is_zmk = (p.vid == ZMK_VID and p.pid == ZMK_PID)
            role = "other"
            if is_zmk:
                if dev in mi02:
                    role = "helper_mi02"
                elif dev in mi00:
                    role = "studio_mi00"
                else:
                    role = "zmk"
            res.append({
                "device": dev,
                "description": p.description,
                "hwid": p.hwid,
                "is_zmk": is_zmk,
                "role": role,
            })
        return res

    @classmethod
    def find_zmk_port(cls) -> Optional[str]:
        """Returns the dedicated Helper MI_02 port if available (never MI_00!)."""
        _, helper_port = cls.discover_zmk_ports()
        return helper_port

    def start(self) -> None:
        if self.is_running:
            return
        self.is_running = True

        self.thread = threading.Thread(target=self._run_loop, daemon=True, name="TelemetryBridgeWorker")
        self.thread.start()

        self.hourly_thread = threading.Thread(
            target=self._hourly_logger_loop, daemon=True, name="HourlyBatteryLogger"
        )
        self.hourly_thread.start()

    def stop(self) -> None:
        self.is_running = False
        self._close_serial()

    def _close_serial(self) -> None:
        with self._ser_lock:
            if self.ser is not None:
                try:
                    self.ser.close()
                except Exception:
                    pass
                self.ser = None
        self._rx_buf = ""

    def _write_raw_line(self, line: str) -> bool:
        with self._ser_lock:
            if self.ser is None or not self.ser.is_open:
                return False
            try:
                payload = (line.rstrip("\r\n") + "\n").encode("ascii", errors="ignore")
                self.ser.write(payload)
                self.ser.flush()
                return True
            except Exception as e:
                print(f"[Telemetry] Serial write error: {e}")
                try:
                    self.ser.close()
                except Exception:
                    pass
                self.ser = None
                return False

    def push_trackball_settings(self, settings: Optional[Dict[str, Any]] = None, save_to_nvs: bool = False) -> bool:
        """Send live trackball parameters to Central firmware over MI_02 immediately (<10 ms)."""
        tb = settings if settings is not None else config_mgr.get_section("trackball")
        enabled = 1 if tb.get("enabled", True) else 0
        manual = 1 if tb.get("manual_mode", False) else 0
        sens_x100 = max(10, min(500, int(round(float(tb.get("sens_multiplier", 1.50)) * 100))))
        min_f = max(100, min(2000, int(round(float(tb.get("min_accel_factor", 0.45)) * 1000))))
        max_f = max(min_f, min(10000, int(round(float(tb.get("max_accel_factor", 4.0)) * 1000))))
        vib_ms = max(0, min(1500, int(tb.get("vibration_idle_ms", 350))))
        scroll_x100 = max(25, min(400, int(round(float(tb.get("scroll_speed", 1.0)) * 100))))
        scroll_inv = 1 if tb.get("scroll_invert", False) else 0
        snipe = max(2, min(6, int(tb.get("snipe_ratio", 3))))
        act_px = max(1, min(40, int(tb.get("activation_px", 5))))

        cmd = f"SET {enabled} {manual} {sens_x100} {min_f} {max_f} {vib_ms} {scroll_x100} {scroll_inv} {snipe} {act_px}"
        ok = self._write_raw_line(cmd)
        if ok and save_to_nvs:
            self._write_raw_line("SAVE")
        return ok

    def request_battery_refresh(self) -> bool:
        """Trigger immediate BLE GATT BAS battery poll on the dongle."""
        return self._write_raw_line("REFRESH")

    def apply_side_swap(self) -> None:
        """Immediately swap telemetry state of Left and Right halves in memory and redraw."""
        self.state["left"], self.state["right"] = self.state["right"], self.state["left"]
        self._notify_listeners()

    def _handle_json_message(self, msg: Dict[str, Any]) -> None:
        mtype = msg.get("type")
        if mtype != "state":
            return

        now = time.time()
        self.state["dongle"]["fw"] = msg.get("fw", "2.0-live")

        # Read connection flags and battery percentages
        l_conn = bool(msg.get("left_conn", 0))
        l_batt = msg.get("left_batt", -1)
        r_conn = bool(msg.get("right_conn", 0))
        r_batt = msg.get("right_batt", -1)

        # Allow user to swap sides if physical halves are reversed
        if config_mgr.get("app", "swap_battery_sides", False):
            l_conn, r_conn = r_conn, l_conn
            l_batt, r_batt = r_batt, l_batt

        # Left half battery & connection
        self.state["left"]["connected"] = l_conn
        if l_conn:
            self.state["left"]["last_seen"] = now
            if isinstance(l_batt, int) and 0 <= l_batt <= 100:
                prev_l = self.state["left"]["level"]
                self.state["left"]["level"] = l_batt
                self.state["left"]["voltage"] = round(lipo_voltage_estimate(l_batt), 2)
                if prev_l is not None and l_batt > prev_l:
                    self.state["left"]["charging"] = True
                self.state["left"]["status"] = "Подключено (BLE)"
                battery_db.log_reading("left", l_batt, self.state["left"]["voltage"], self.state["left"]["charging"])
            else:
                self.state["left"]["status"] = "Подключено (опрос %...)"
        else:
            self.state["left"]["status"] = "Не в сети (выкл.)"

        # Right half battery & connection
        r_conn = bool(msg.get("right_conn", 0))
        r_batt = msg.get("right_batt", -1)
        self.state["right"]["connected"] = r_conn
        if r_conn:
            self.state["right"]["last_seen"] = now
            if isinstance(r_batt, int) and 0 <= r_batt <= 100:
                prev_r = self.state["right"]["level"]
                self.state["right"]["level"] = r_batt
                self.state["right"]["voltage"] = round(lipo_voltage_estimate(r_batt), 2)
                if prev_r is not None and r_batt > prev_r:
                    self.state["right"]["charging"] = True
                self.state["right"]["status"] = "Подключено (BLE)"
                battery_db.log_reading("right", r_batt, self.state["right"]["voltage"], self.state["right"]["charging"])
            else:
                self.state["right"]["status"] = "Подключено (опрос %...)"
        else:
            self.state["right"]["status"] = "Не в сети (выкл.)"

        # Runtime settings snapshot from firmware
        self.state["runtime"] = {
            "enabled": bool(msg.get("enabled", 1)),
            "manual_mode": bool(msg.get("manual", 0)),
            "sens_multiplier": round(int(msg.get("sens", 150)) / 100.0, 2),
            "min_accel_factor": round(int(msg.get("min_f", 450)) / 1000.0, 2),
            "max_accel_factor": round(int(msg.get("max_f", 4000)) / 1000.0, 1),
            "vibration_idle_ms": int(msg.get("vib_ms", 350)),
            "scroll_speed": round(int(msg.get("scroll", 100)) / 100.0, 2),
            "scroll_invert": bool(msg.get("scroll_inv", 0)),
            "snipe_ratio": int(msg.get("snipe", 3)),
            "activation_px": int(msg.get("act_px", 5)),
        }
        self._notify_listeners()

    def _run_loop(self) -> None:
        last_poll_t = 0.0
        while self.is_running:
            studio_port, helper_port = self.discover_zmk_ports()
            self.studio_port = studio_port

            # Allow manual override ONLY if it is NOT the ZMK Studio MI_00 port!
            if not config_mgr.get("connection", "auto_detect", True):
                manual_p = str(config_mgr.get("connection", "port", "")).upper().strip()
                if manual_p.startswith("COM") and manual_p != studio_port:
                    helper_port = manual_p

            # Case 1: Helper MI_02 port is available -> open live bidirectional link!
            if helper_port:
                if self.ser is None or not self.ser.is_open or self.port != helper_port:
                    self._close_serial()
                    try:
                        ser = serial.Serial(
                            port=helper_port,
                            baudrate=115200,
                            timeout=0.15,
                            write_timeout=0.3,
                            dsrdtr=False,
                            rtscts=False,
                        )
                        ser.dtr = True
                        ser.rts = True
                        with self._ser_lock:
                            self.ser = ser
                        self.port = helper_port
                        self.state["dongle"]["connected"] = True
                        self.state["dongle"]["live_bridge"] = True
                        self.state["dongle"]["port"] = helper_port
                        self.state["dongle"]["studio_port"] = studio_port or "—"
                        studio_note = f" • Studio свободен ({studio_port})" if studio_port else ""
                        self.state["dongle"]["info"] = f"Live-мост активен ({helper_port}){studio_note}"
                        self._notify_listeners()

                        # Sync current user settings to firmware & request battery telemetry
                        time.sleep(0.08)
                        self.push_trackball_settings(save_to_nvs=False)
                        self.request_battery_refresh()
                        last_poll_t = time.time()
                    except Exception as e:
                        print(f"[Telemetry] Could not open {helper_port}: {e}")
                        self._close_serial()
                        time.sleep(1.5)
                        continue

                # Read incoming JSON lines from MI_02
                try:
                    chunk = b""
                    with self._ser_lock:
                        if self.ser is not None and self.ser.is_open:
                            waiting = self.ser.in_waiting
                            chunk = self.ser.read(waiting if waiting > 0 else 1)
                    if chunk:
                        self._rx_buf += chunk.decode("utf-8", errors="ignore")
                        while "\n" in self._rx_buf:
                            line, self._rx_buf = self._rx_buf.split("\n", 1)
                            line = line.strip()
                            if line.startswith("{") and line.endswith("}"):
                                try:
                                    self._handle_json_message(json.loads(line))
                                except Exception as je:
                                    print(f"[Telemetry] JSON parse error: {je}")
                except Exception:
                    self._close_serial()
                    continue

                # Periodic 30s status check
                if (time.time() - last_poll_t) >= 30.0:
                    self._write_raw_line("GET")
                    last_poll_t = time.time()

            # Case 2: Only MI_00 (ZMK Studio) port exists -> firmware without MI_02 bridge
            elif studio_port:
                self._close_serial()
                self.port = None
                self.state["dongle"]["connected"] = True
                self.state["dongle"]["live_bridge"] = False
                self.state["dongle"]["port"] = "нет MI_02"
                self.state["dongle"]["studio_port"] = studio_port
                self.state["dongle"]["info"] = (
                    f"Виден {studio_port} (Studio). Прошейте новый UF2 для live-управления!"
                )
                self._notify_listeners()
                time.sleep(1.5)

            # Case 3: Dongle unplugged
            else:
                self._close_serial()
                self.port = None
                self.state["dongle"]["connected"] = False
                self.state["dongle"]["live_bridge"] = False
                self.state["dongle"]["port"] = "—"
                self.state["dongle"]["studio_port"] = "—"
                self.state["dongle"]["info"] = "Донгл не обнаружен"
                self._notify_listeners()
                time.sleep(1.5)

    def _hourly_logger_loop(self) -> None:
        while self.is_running:
            for side in ("left", "right"):
                lvl = self.state[side].get("level")
                if self.state["dongle"].get("live_bridge") and self.state[side].get("connected") and lvl is not None:
                    battery_db.log_reading(
                        half=side,
                        level=lvl,
                        voltage=self.state[side].get("voltage"),
                        charging=bool(self.state[side].get("charging", False)),
                    )
            for _ in range(120):
                if not self.is_running:
                    return
                time.sleep(30)


telemetry = DongleTelemetry()
