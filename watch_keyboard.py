"""
Watches the Logitech MX Keys keyboard (Unifying receiver, slot 1) and switches
the monitors automatically when the keyboard's Easy-Switch channel changes:

  keyboard leaves this PC  -> switch-monitors-to-hdmi.bat
  keyboard returns to PC   -> switch-monitors-to-dp.bat

Detection: the receiver sends HID++ notifications on connect/disconnect, and
we confirm with a HID++ ping. A slow periodic ping is a safety net. A timeout
(e.g. keyboard asleep) is "unknown" and never triggers a switch.
"""
import hid, time, subprocess, os, datetime, sys

VID, PID, SLOT = 0x046D, 0xC52B, 1          # Unifying receiver, keyboard slot
MOUSE_PID = 0xC548                          # Bolt receiver, mouse slot 1
MOUSE_LAPTOP_HOST = 1                       # zero-based: 1 = Easy-Switch channel 2
HDMI_BAT = r"C:\Users\sande\Desktop\switch-monitors-to-hdmi.bat"
DP_BAT = r"C:\Users\sande\Desktop\switch-monitors-to-dp.bat"
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "watch.log")
CONFIRM_OFFLINE = 2     # consecutive offline readings before switching to HDMI
CONFIRM_ONLINE = 1
POLL_SECONDS = 10


def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        if os.path.getsize(LOG) > 500_000:
            os.replace(LOG, LOG + ".old")
    except OSError:
        pass


def open_receiver():
    paths = {}
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == 0xFF00:
            paths[d["usage"]] = d["path"]
    hs = []
    for u in (1, 2):
        h = hid.device()
        h.open_path(paths[u])
        h.set_nonblocking(True)
        hs.append(h)
    return hs


def drain(hs):
    for h in hs:
        while h.read(32):
            pass


def ping(hs, timeout=1.5):
    """Return 'online', 'offline' or 'unknown'."""
    drain(hs)
    hs[0].write([0x10, SLOT, 0x00, 0x1A, 0, 0, 0])
    end = time.time() + timeout
    while time.time() < end:
        for h in hs:
            x = h.read(32)
            if not x or x[1] != SLOT:
                continue
            if x[0] == 0x11 and x[2] == 0x00 and x[3] == 0x1A:
                return "online"
            if x[0] == 0x10 and x[2] == 0x8F:      # HID++1.0 error
                # 4 connect fail, 8 unknown device, 9 resource error
                return "offline" if x[5] in (4, 8, 9) else "unknown"
            if x[0] == 0x11 and x[2] == 0xFF:      # HID++2.0 error
                return "unknown"
        time.sleep(0.01)
    return "unknown"


def mouse_to_laptop():
    """Tell the MX Master 3S (Bolt receiver, slot 1) to switch to host 2 via
    HID++ 2.0 ChangeHost (feature 0x1814)."""
    try:
        paths = {}
        for d in hid.enumerate(VID, MOUSE_PID):
            if d["usage_page"] == 0xFF00:
                paths[d["usage"]] = d["path"]
        hs = []
        for u in (1, 2):
            h = hid.device()
            h.open_path(paths[u])
            h.set_nonblocking(True)
            hs.append(h)

        def req(feat, fn, params=()):
            for h in hs:
                while h.read(32):
                    pass
            hs[1].write([0x11, 1, feat, (fn << 4) | 0xA] + list(params)
                        + [0] * (16 - len(params)))
            end = time.time() + 1.5
            while time.time() < end:
                for h in hs:
                    x = h.read(32)
                    if x and x[1] == 1 and x[2] == feat and x[3] == ((fn << 4) | 0xA):
                        return x
                time.sleep(0.01)

        r = req(0, 0, [0x18, 0x14])
        if not r or r[4] == 0:
            log("mouse: ChangeHost feature not found")
            return
        # setHost has no reply once the mouse switches, so just write it
        hs[1].write([0x11, 1, r[4], 0x1A, MOUSE_LAPTOP_HOST] + [0] * 15)
        log(f"mouse switched to host {MOUSE_LAPTOP_HOST + 1}")
    except Exception as e:
        log(f"mouse switch failed: {e!r}")


def run(bat, why):
    log(f"{why} -> running {os.path.basename(bat)}")
    subprocess.Popen(["cmd", "/c", bat], creationflags=0x08000000)  # no window


def watch():
    hs = open_receiver()
    state = ping(hs)
    if state == "unknown":
        state = "online"
    log(f"started, keyboard is {state}")
    last = state
    bad = 0
    next_poll = time.time() + POLL_SECONDS
    while True:
        poke = False
        for h in hs:
            x = h.read(32)
            while x:
                if x[1] == SLOT and x[0] == 0x10 and x[2] == 0x41:
                    log(f"connection notification {x[:8]}")
                    poke = True
                x = h.read(32)
        if time.time() >= next_poll:
            poke = True
        if poke:
            next_poll = time.time() + POLL_SECONDS
            readings = []
            for _ in range(CONFIRM_OFFLINE):
                s = ping(hs)
                readings.append(s)
                if s != "offline":
                    break
                time.sleep(0.7)
            if all(r == "offline" for r in readings) and len(readings) >= CONFIRM_OFFLINE:
                now = "offline"
            elif readings[-1] == "online":
                now = "online"
            else:
                now = last   # unknown: no change
            if now != last:
                last = now
                run(HDMI_BAT if now == "offline" else DP_BAT,
                    f"keyboard {now}")
                if now == "offline":
                    mouse_to_laptop()
        time.sleep(0.1)


if __name__ == "__main__":
    while True:
        try:
            watch()
        except Exception as e:   # receiver unplugged, etc.
            log(f"error: {e!r}; retrying in 5s")
            time.sleep(5)
