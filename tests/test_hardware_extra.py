from machi_ai.hardware import HardwareProfile, OperatingMode

def test_profile_dict_uses_mode_value():
    profile = HardwareProfile("a", "b", "c", 1, 2, 3, OperatingMode.LITE)
    assert profile.to_dict()["mode"] == "lite"