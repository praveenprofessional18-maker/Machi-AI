from __future__ import annotations

import ctypes
import os
import platform
import shutil
import sys
from dataclasses import dataclass
from enum import Enum


class OperatingMode(str, Enum):
    ULTRA_LITE = "ultra_lite"
    LITE = "lite"
    STANDARD = "standard"
    PRO = "pro"

    @classmethod
    def from_name(cls, name: str | None) -> "OperatingMode":
        if not name:
            return cls.STANDARD
        try:
            return cls(name.lower())
        except ValueError as exc:
            raise ValueError(f"Unknown operating mode: {name}") from exc

    @classmethod
    def from_ram_bytes(cls, ram_bytes: int) -> "OperatingMode":
        if ram_bytes < 3 * 1024**3:
            return cls.ULTRA_LITE
        if ram_bytes < 6 * 1024**3:
            return cls.LITE
        if ram_bytes < 12 * 1024**3:
            return cls.STANDARD
        return cls.PRO


@dataclass(frozen=True)
class HardwareProfile:
    system: str
    release: str
    architecture: str
    cpu_count: int
    ram_bytes: int
    disk_free_bytes: int
    mode: OperatingMode

    def to_dict(self) -> dict[str, object]:
        return {
            "system": self.system,
            "release": self.release,
            "architecture": self.architecture,
            "cpu_count": self.cpu_count,
            "ram_bytes": self.ram_bytes,
            "disk_free_bytes": self.disk_free_bytes,
            "mode": self.mode.value,
        }


def _windows_ram_bytes() -> int:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ulong),
            ("memory_load", ctypes.c_ulong),
            ("total_physical", ctypes.c_ulonglong),
            ("available_physical", ctypes.c_ulonglong),
            ("total_page_file", ctypes.c_ulonglong),
            ("available_page_file", ctypes.c_ulonglong),
            ("total_virtual", ctypes.c_ulonglong),
            ("available_virtual", ctypes.c_ulonglong),
            ("available_extended_virtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) == 0:
        raise OSError("GlobalMemoryStatusEx failed")
    return int(status.total_physical)


def _linux_ram_bytes() -> int:
    with open("/proc/meminfo", encoding="utf-8") as meminfo:
        for line in meminfo:
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    raise OSError("MemTotal unavailable")


def detect_ram_bytes() -> int:
    if sys.platform == "win32":
        return _windows_ram_bytes()
    if sys.platform.startswith("linux"):
        return _linux_ram_bytes()
    try:
        import subprocess

        output = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True)
        return int(output.strip())
    except (ImportError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise OSError("Unable to detect system RAM") from exc


def detect_hardware(data_dir: str | os.PathLike[str] = ".") -> HardwareProfile:
    ram_bytes = detect_ram_bytes()
    disk_free = shutil.disk_usage(data_dir).free
    return HardwareProfile(
        system=platform.system() or "Unknown",
        release=platform.release() or "Unknown",
        architecture=platform.machine() or "Unknown",
        cpu_count=os.cpu_count() or 1,
        ram_bytes=ram_bytes,
        disk_free_bytes=disk_free,
        mode=OperatingMode.from_ram_bytes(ram_bytes),
    )


def detect_resource_usage(data_dir: str | os.PathLike[str] = ".") -> dict[str, object]:
    ram_total = detect_ram_bytes()
    available = ram_total
    if sys.platform.startswith("linux"):
        with open("/proc/meminfo", encoding="utf-8") as meminfo:
            for line in meminfo:
                if line.startswith("MemAvailable:"):
                    available = int(line.split()[1]) * 1024
                    break
    elif sys.platform == "win32":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_ulong),
                ("memory_load", ctypes.c_ulong),
                ("total_physical", ctypes.c_ulonglong),
                ("available_physical", ctypes.c_ulonglong),
                ("total_page_file", ctypes.c_ulonglong),
                ("available_page_file", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("available_virtual", ctypes.c_ulonglong),
                ("available_extended_virtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) == 0:
            raise OSError("GlobalMemoryStatusEx failed")
        available = int(status.available_physical)
    ram_used = max(0, ram_total - available)
    return {
        "ram_total_bytes": ram_total,
        "ram_available_bytes": available,
        "ram_used_bytes": ram_used,
        "ram_used_percent": round(ram_used * 100 / ram_total, 2),
        "disk_free_bytes": shutil.disk_usage(data_dir).free,
        "cpu_count": os.cpu_count() or 1,
    }
