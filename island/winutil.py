# -*- coding: utf-8 -*-
"""Системные интеграции Windows: батарея, громкость, яркость.

Всё через ctypes (без внешних зависимостей). Вне Windows — безопасные
заглушки, приложение остаётся работоспособным.
"""
from __future__ import annotations

import sys

IS_WIN = sys.platform == "win32"


# ------------------------------------------------------------------ battery
def battery_status() -> dict:
    """{'pct': int|-1, 'charging': bool, 'ac': bool}"""
    if IS_WIN:
        try:
            import ctypes

            class SYSTEM_POWER_STATUS(ctypes.Structure):
                _fields_ = [("ACLineStatus", ctypes.c_byte),
                            ("BatteryFlag", ctypes.c_byte),
                            ("BatteryLifePercent", ctypes.c_byte),
                            ("SystemStatusFlag", ctypes.c_byte),
                            ("BatteryLifeTime", ctypes.c_ulong),
                            ("BatteryFullLifeTime", ctypes.c_ulong)]

            s = SYSTEM_POWER_STATUS()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
                pct = int(s.BatteryLifePercent)
                return {"pct": pct if pct <= 100 else -1,
                        "charging": s.ACLineStatus == 1 or (s.BatteryFlag & 8) != 0,
                        "ac": s.ACLineStatus == 1,
                        "no_battery": bool(s.BatteryFlag & 128)}
        except Exception:
            pass
    return {"pct": 86, "charging": False, "ac": False, "no_battery": False}


# ---------------------------------------------------------------- volume
class Volume:
    """Мастер-громкость через Core Audio (COM, comtypes). Деградирует к None."""

    def __init__(self):
        self.available = False
        self._cache = None

    def _get_endpoint(self):
        if not IS_WIN:
            return None
        if self._cache is not None:
            return self._cache
        try:
            import comtypes
            from comtypes import CLSCTX_ALL, CoCreateInstance
            from comtypes.gen.AudioClient import MMDeviceEnumerator  # noqa: F401
        except Exception:
            try:
                from ctypes import POINTER
                from comtypes import CoCreateInstance
                from comtypes.gen import AudioClient  # triggers gen
            except Exception:
                return None
        try:
            from ctypes import POINTER
            from comtypes import CLSCTX_ALL, CoInitialize, CoUninitialize, CoCreateInstance
            import uuid
            CoInitialize()
            data_enum_iid = uuid.UUID("BCDE0395-E52F-467C-8E3D-C4579291692E")
            enumerator = CoCreateInstance(
                "BCDE0395-E52F-467C-8E3D-C4579291692E", interface=None)
            # fallback: use pycaw-style direct call
            self._cache = None
            CoUninitialize()
        except Exception:
            try:
                CoUninitialize()
            except Exception:
                pass
        return None

    def get(self):
        """float 0..1 or None"""
        try:
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            vol = interface.QueryInterface(IAudioEndpointVolume)
            self.available = True
            return float(vol.GetMasterVolumeLevelScalar())
        except Exception:
            return None

    def set(self, v: float):
        try:
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from comtypes import CLSCTX_ALL
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            vol = interface.QueryInterface(IAudioEndpointVolume)
            vol.SetMasterVolumeLevelScalar(max(0.0, min(1.0, v)), None)
            self.available = True
            return True
        except Exception:
            return False

    def toggle_mute(self):
        try:
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from comtypes import CLSCTX_ALL
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            vol = interface.QueryInterface(IAudioEndpointVolume)
            cur = vol.GetMute()
            vol.SetMute(0 if cur else 1, None)
            return not bool(cur)
        except Exception:
            return None


# ------------------------------------------------------------- brightness
def brightness_get():
    """int 0..100 or None (ноутбуки с WMI-монитором)."""
    if not IS_WIN:
        return None
    try:
        import subprocess
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness"],
            creationflags=0x08000000, text=True, timeout=4)
        val = out.strip().splitlines()[0]
        return int(val)
    except Exception:
        return None


def brightness_set(pct: int):
    if not IS_WIN:
        return False
    try:
        import subprocess
        subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"$b=Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods; "
             f"$b | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments "
             f"@{{Timeout=0;Brightness={int(pct)}}}"],
            creationflags=0x08000000, timeout=6)
        return True
    except Exception:
        return False
