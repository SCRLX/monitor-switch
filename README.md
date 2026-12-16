# MX Easy-Switch → monitor switcher

Press Easy-Switch **1** or **2** on a Logitech MX Keys and the monitors and mouse follow.

- `watch_keyboard.py` (Windows PC): watches the keyboard on the Unifying receiver.
  - Keyboard leaves the PC: runs the HDMI `.bat` and moves the MX Master 3S to host 2.
  - Keyboard returns: runs the DP `.bat`.
- `mac_watch_keyboard.py` (MacBook, Bluetooth): when the keyboard leaves the Mac,
  moves the mouse to host 1 (the PC) via HID++ ChangeHost (feature 0x1814).

The `.bat` files call ControlMyMonitor to set VCP code 60 (15 = DP, 17 = HDMI) and are not in this repo.

## Setup
`pip install hidapi`, then run the script for your platform. On the PC it is
registered as a logon scheduled task ("MX Keyboard Monitor Switch"); the Mac
needs Input Monitoring permission for Terminal/Python.
