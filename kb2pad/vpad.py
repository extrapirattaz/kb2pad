"""Virtual Xbox 360 / DualShock 4 pad through the ViGEmBus driver (vgamepad)."""
import time

KEEPALIVE = 0.05  # resend unchanged state: a DS4 reader that opens the pad late only sees new reports


class DriverMissing(RuntimeError):
    pass


def _vg():
    try:
        import vgamepad  # creates the bus connection on import
    except Exception as e:  # VIGEM_ERROR_BUS_NOT_FOUND when the driver is not installed
        raise DriverMissing("Pilote ViGEmBus absent : installez-le pour créer la manette virtuelle.") from e
    return vgamepad


class VirtualPad:
    def __init__(self, kind="x360"):
        vg = _vg()
        self.kind = kind
        self.vg = vg
        if kind == "ds4":
            self.pad = vg.VDS4Gamepad()
            B = vg.DS4_BUTTONS
            self.btn = {"A": B.DS4_BUTTON_CROSS, "B": B.DS4_BUTTON_CIRCLE, "X": B.DS4_BUTTON_SQUARE,
                        "Y": B.DS4_BUTTON_TRIANGLE, "LB": B.DS4_BUTTON_SHOULDER_LEFT, "RB": B.DS4_BUTTON_SHOULDER_RIGHT,
                        "BACK": B.DS4_BUTTON_SHARE, "START": B.DS4_BUTTON_OPTIONS, "LS": B.DS4_BUTTON_THUMB_LEFT,
                        "RS": B.DS4_BUTTON_THUMB_RIGHT}
        else:
            self.pad = vg.VX360Gamepad()
            B = vg.XUSB_BUTTON
            self.btn = {"A": B.XUSB_GAMEPAD_A, "B": B.XUSB_GAMEPAD_B, "X": B.XUSB_GAMEPAD_X, "Y": B.XUSB_GAMEPAD_Y,
                        "LB": B.XUSB_GAMEPAD_LEFT_SHOULDER, "RB": B.XUSB_GAMEPAD_RIGHT_SHOULDER,
                        "BACK": B.XUSB_GAMEPAD_BACK, "START": B.XUSB_GAMEPAD_START, "GUIDE": B.XUSB_GAMEPAD_GUIDE,
                        "LS": B.XUSB_GAMEPAD_LEFT_THUMB, "RS": B.XUSB_GAMEPAD_RIGHT_THUMB,
                        "UP": B.XUSB_GAMEPAD_DPAD_UP, "DOWN": B.XUSB_GAMEPAD_DPAD_DOWN,
                        "LEFT": B.XUSB_GAMEPAD_DPAD_LEFT, "RIGHT": B.XUSB_GAMEPAD_DPAD_RIGHT}
        self.last = None
        self.sent_at = 0.0

    def _ds4_hat(self, b):
        D = self.vg.DS4_DPAD_DIRECTIONS
        dy = ("UP" in b) - ("DOWN" in b)
        dx = ("RIGHT" in b) - ("LEFT" in b)
        return {(0, 1): D.DS4_BUTTON_DPAD_NORTH, (1, 1): D.DS4_BUTTON_DPAD_NORTHEAST, (1, 0): D.DS4_BUTTON_DPAD_EAST,
                (1, -1): D.DS4_BUTTON_DPAD_SOUTHEAST, (0, -1): D.DS4_BUTTON_DPAD_SOUTH,
                (-1, -1): D.DS4_BUTTON_DPAD_SOUTHWEST, (-1, 0): D.DS4_BUTTON_DPAD_WEST,
                (-1, 1): D.DS4_BUTTON_DPAD_NORTHWEST}.get((dx, dy), D.DS4_BUTTON_DPAD_NONE)

    def send(self, s):
        now = time.monotonic()
        if s == self.last and now - self.sent_at < KEEPALIVE:
            return
        self.last, self.sent_at = s, now
        p = self.pad
        p.reset()
        for b in s.buttons:
            if b in self.btn:
                p.press_button(self.btn[b])
        if self.kind == "ds4":
            if "GUIDE" in s.buttons:
                p.press_special_button(self.vg.DS4_SPECIAL_BUTTONS.DS4_SPECIAL_BUTTON_PS)
            p.directional_pad(self._ds4_hat(s.buttons))
            p.left_joystick_float(s.lx, -s.ly)  # DS4 Y axis grows downwards
            p.right_joystick_float(s.rx, -s.ry)
        else:
            p.left_joystick_float(s.lx, s.ly)
            p.right_joystick_float(s.rx, s.ry)
        p.left_trigger_float(s.lt)
        p.right_trigger_float(s.rt)
        p.update()

    def close(self):
        del self.pad  # unplugs the virtual pad
