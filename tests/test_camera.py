from companion import camera


def test_change_and_off_state():
    assert camera.change(bytes([0, 0]), bytes([10, 30])) == 20
    assert "camera is off" in camera.latest()
