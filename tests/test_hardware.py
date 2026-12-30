import pytest

from machi_ai.hardware import OperatingMode

GB = 1024**3


@pytest.mark.parametrize(
    ("ram", "mode"),
    [(2 * GB, OperatingMode.ULTRA_LITE), (3 * GB, OperatingMode.LITE),
     (6 * GB, OperatingMode.STANDARD), (12 * GB, OperatingMode.PRO)],
)
def test_mode_from_ram(ram, mode):
    assert OperatingMode.from_ram_bytes(ram) is mode


def test_mode_from_name():
    assert OperatingMode.from_name("PRO") is OperatingMode.PRO
    assert OperatingMode.from_name(None) is OperatingMode.STANDARD
    with pytest.raises(ValueError, match="Unknown operating mode"):
        OperatingMode.from_name("huge")