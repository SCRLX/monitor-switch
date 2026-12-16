"""
macOS companion: when the MX Keys keyboard disconnects from this Mac
(you pressed Easy-Switch 1 -> keyboard goes to the PC), tell the MX Master 3S
to switch to host 1 (the PC) as well, via HID++ 2.0 ChangeHost (0x1814).

Setup:  pip3 install hidapi
Run:    python3 mac_watch_keyboard.py
"""
import hid, time, datetime, sys

VID = 0x046D
KEYBOARD_NAME = "MX Keys"
MOUSE_NAME = "MX Master 3S"
MOUSE_PC_HOST = 0          # zero-based: 0 = Easy-Switch channel 1 (the PC)
CONFIRM_ABSENT = 3         # consecutive 1s polls before acting


def log(msg):
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def present(name):
    return any(name in (d.get("product_string") or "")
               for d in hid.enumerate(VID, 0))


def mouse_to_pc():
    path = None
    for d in hid.enumerate(VID, 0):
        if MOUSE_NAME in (d.get("product_string") or "") and d["usage_page"] == 0xFF43:
            path = d["path"]
    if path is None:
        log("mouse HID++ interface not found (is the mouse on this Mac?)")
        return
    h = hid.device()
    h.open_path(path)
    h.set_nonblocking(True)

    def send(feat, fn, params=()):
        pkt = [0x11, 0xFF, feat, (fn << 4) | 0xA] + list(params)
        h.write(pkt + [0] * (20 - len(pkt)))

    def req(feat, fn, params=()):
        while h.read(32):
            pass
        send(feat, fn, params)
        end = time.time() + 1.5
        while time.time() < end:
            x = h.read(32)
            if x and x[1] == 0xFF and x[2] == feat and x[3] == ((fn << 4) | 0xA):
                return x
            time.sleep(0.01)

    r = req(0x00, 0, [0x18, 0x14])
    if not r or r[4] == 0:
        log("ChangeHost feature not found on mouse")
        return
    send(r[4], 1, [MOUSE_PC_HOST])
    log(f"mouse switched to host {MOUSE_PC_HOST + 1}")
    time.sleep(0.3)
    h.close()


def main():
    here = present(KEYBOARD_NAME)
    log(f"started, keyboard {'connected' if here else 'not connected'} to this Mac")
    gone = 0
    while True:
        now = present(KEYBOARD_NAME)
        if now:
            here, gone = True, 0
        elif here:
            gone += 1
            if gone >= CONFIRM_ABSENT:
                log("keyboard left this Mac")
                here = False
                try:
                    mouse_to_pc()
                except Exception as e:
                    log(f"mouse switch failed: {e!r}")
        time.sleep(1)


if __name__ == "__main__":
    main()
