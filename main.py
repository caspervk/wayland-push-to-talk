import itertools
import json
import os
import socket
import struct
import threading
import time
from pathlib import Path
from subprocess import Popen

# Keyboard input
KEYBOARD_INPUT = "/dev/input/by-id/usb-Keychron_Keychron_Q3-event-kbd"

# The physical key pressed on the keyboard
# https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/include/uapi/linux/input-event-codes.h
INPUT_KEYCODE = 58  # KEY_CAPSLOCK

# The key sent to Firefox
# https://www.w3.org/TR/webdriver/#keyboard-actions
FIREFOX_KEY = "\ue032"  # F2

# Push-to-Talk release delay
PUSH_TO_TALK_RELEASE_DELAY = 0.400

# The Firefox profile. You're not allowed to run multiple Firefox instances on
# the same profile, so we should use something other than the default.
FIREFOX_PROFILE = "wayland-push-to-talk"

# We need root to open the keyboard events
keyboard = Path(KEYBOARD_INPUT).open("rb")

# Drop privileges so Firefox is started as our normal user
os.setgid(int(os.environ["SUDO_GID"]))
os.setuid(int(os.environ["SUDO_UID"]))

# Ensure Firefox profile exists
# https://wiki.mozilla.org/Firefox/CommandLineOptions
Popen(["firefox", "-no-remote", "-CreateProfile", FIREFOX_PROFILE]).wait()

# Start Firefox with marionette enabled
Popen(["firefox", "-no-remote", "--marionette", "-P", FIREFOX_PROFILE])

# Connect to marionette
while True:
    print("Connecting to marionette")
    try:
        s = socket.create_connection(("127.0.0.1", 2828))
        break
    except ConnectionRefusedError:
        time.sleep(0.5)

# Sequencing number for marionette commands
MESSAGE_SEQUENCE = itertools.count(1)


def command(method: str, parameters: dict) -> None:
    # https://firefox-source-docs.mozilla.org/testing/marionette/Protocol.html#command
    type_ = 0  # command
    message_id = next(MESSAGE_SEQUENCE)
    json_s = json.dumps([type_, message_id, method, parameters])
    json_b = json_s.encode()
    s.sendall(str(len(json_b)).encode() + b":" + json_b)
    s.recv(1024)  # throw response away


# Start new marionette session
command("WebDriver:NewSession", {})

# https://docs.kernel.org/input/input.html
# struct input_event {
#     struct timeval time;
#     unsigned short type;
#     unsigned short code;
#     int value;
# };
INPUT_EVENT_FORMAT = "@llHHi"
INPUT_EVENT_SIZE = struct.calcsize(INPUT_EVENT_FORMAT)


up_timer = threading.Timer(0, lambda: None)


while True:
    # Read a keyboard event
    event = keyboard.read(INPUT_EVENT_SIZE)
    sec, usec, type_, code, value = struct.unpack(INPUT_EVENT_FORMAT, event)

    # DOWN
    if (code, value) == (INPUT_KEYCODE, 1):
        print("down")
        # Don't stop talking if the push-to-talk key was repressed during the
        # release delay window.
        up_timer.cancel()
        command(
            "WebDriver:PerformActions",
            {
                "actions": [
                    {
                        "type": "key",
                        "id": "1337",
                        "actions": [{"type": "keyDown", "value": FIREFOX_KEY}],
                    }
                ]
            },
        )

    # UP
    if (code, value) == (INPUT_KEYCODE, 0):
        print("up")
        # (re)start the release delay
        up_timer.cancel()
        up_timer = threading.Timer(
            interval=PUSH_TO_TALK_RELEASE_DELAY,
            function=command,
            args=(
                "WebDriver:PerformActions",
                {
                    "actions": [
                        {
                            "type": "key",
                            "id": "1337",
                            "actions": [{"type": "keyUp", "value": FIREFOX_KEY}],
                        }
                    ]
                },
            ),
        )
        up_timer.start()
