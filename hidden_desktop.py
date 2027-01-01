#!/usr/bin/env python3
"""See and drive a Hyprland desktop that nobody sees: for tests, pictures and agents.
Hyprland draws to a pretend monitor inside a compositor without a screen, so no window opens on your desktop. It has an empty
temporary home, and the commands that could change the computer (power, network, sound, ...) are stand-ins. Two at a time at most;
everything is removed at the end. It protects against accidents, not against harmful programs: what runs inside can read your files.

  hidden_desktop.py [--start "waybar"] [--config hyprland.conf] [--size 1920x1200] [--env KEY=VALUE] STEP...
Steps: wait:1.5  shot:/abs/out.png  crop:X,Y,W,H,/abs/out.png  frames:N,/abs/prefix (N pictures as fast as possible)
       exec:"kitty --hold true"  hypr:"dispatch workspace 2"  move:960,1150  click  rclick  drag:x1,y1,x2,y2  carry:x1,y1,x2,y2  drop
       type:text  key:Escape  keys:"-M ctrl -k c" (as wtype)  log (warnings of what --start runs)  blocked (commands it tried)
Needs Hyprland, hyprctl, cage (patched, see flake.nix), dbus-run-session, grim and wtype."""
import argparse
import fcntl
import glob
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time

OUTPUT = "HIDDEN"
CONF = """misc {
    disable_hyprland_logo = true
    disable_splash_rendering = true
}
ecosystem {
    no_donation_nag = true
    no_update_news = true
}
xwayland {
    enabled = false
}
"""
BUS = '''<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><auth>EXTERNAL</auth>
<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>'''


class Mouse:
    """A mouse for the hidden copy, plugged in for the whole run (programs miss the first click of a new one). Speaks Wayland itself."""
    def __init__(self, path, size):
        self.size = size
        self.s = socket.socket(socket.AF_UNIX); self.s.settimeout(5); self.s.connect(path)
        self.send(1, 1, struct.pack("=I", 2)); self.send(1, 0, struct.pack("=I", 3))   # registry, then "tell me when that's all"
        data, name = b"", None
        while True:
            data += self.s.recv(65536)
            done = False
            while len(data) >= 8 and len(data) >= (size := struct.unpack("=I", data[4:8])[0] >> 16):
                obj, op, body = struct.unpack("=I", data[:4])[0], struct.unpack("=I", data[4:8])[0] & 0xffff, data[8:size]
                data = data[size:]
                if obj == 2 and op == 0 and b"zwlr_virtual_pointer_manager_v1\0" in body: name = body[:4]
                done = done or obj == 3
            if done: break
        if name is None: raise RuntimeError("no virtual mouse here")
        iface = b"zwlr_virtual_pointer_manager_v1\0"
        self.send(2, 0, name + struct.pack("=I", len(iface)) + iface.ljust((len(iface) + 3) // 4 * 4, b"\0") + struct.pack("=II", 1, 4))
        self.send(4, 0, struct.pack("=II", 0, 5))

    def send(self, obj, op, body=b""): self.s.sendall(struct.pack("=II", obj, (8 + len(body)) << 16 | op) + body)
    def now(self): return int(time.monotonic() * 1000) & 0xffffffff
    def move(self, x, y): self.send(5, 1, struct.pack("=5I", self.now(), int(x), int(y), *self.size)); self.send(5, 4)
    def button(self, down, code=0x110): self.send(5, 2, struct.pack("=3I", self.now(), code, int(down))); self.send(5, 4); time.sleep(.05)
    def click(self, code=0x110): self.button(True, code); self.button(False, code)
    def drag(self, x1, y1, x2, y2, drop=True):
        self.move(x1, y1); time.sleep(.1); self.button(True)
        for i in range(1, 16): self.move(x1 + (x2 - x1) * i / 15, y1 + (y2 - y1) * i / 15); time.sleep(.02)
        if drop: self.button(False)


def free_slot(run):
    """Two at most, so the computer stays usable; one when memory is low."""
    slots = [open(f"{run}/hidden-desktop-{i}.lock", "w") for i in range(2)]
    while True:
        try:
            free = int(re.search(r"MemAvailable:\s+(\d+)", open("/proc/meminfo").read()).group(1)) / 1e6
            if slots[0].name.endswith("1.lock") and free < 3: raise OSError("low memory: one copy only")
            fcntl.flock(slots[0], fcntl.LOCK_EX | fcntl.LOCK_NB)
            return slots
        except OSError:
            slots.append(slots.pop(0))
            time.sleep(.4)


def run(steps, start=None, conf=CONF, size=(1920, 1200), env=(), prepare=None, extra=None, cage="cage", wtype="wtype"):
    """start: the command to run on the hidden desktop. prepare(tmp, env): sets files and env up, may return that command.
    extra: {step name: function(value, do)} for steps of your own."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    added, run = env, os.environ["XDG_RUNTIME_DIR"]
    slots = free_slot(run)  # noqa: F841  held until the end
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="hidden"))
    mark = f"HOME={tmp / 'home'}".encode()   # only processes carrying our temporary HOME are ours
    hy = None
    try:
        (tmp / "home").mkdir()
        (tmp / "bus.conf").write_text(BUS)
        conf = "\n".join(l for l in conf.splitlines() if not l.startswith("exec-once"))
        conf += f"\nmonitor = {OUTPUT}, {size[0]}x{size[1]}@60, 0x0, 1\ninput:resolve_binds_by_sym = 1\n"   # wtype has its own key positions
        (tmp / "hyprland.conf").write_text(conf)
        env = dict(os.environ, HYPRLAND_NO_SD_VARS="1", HYPRLAND_NO_SD_NOTIFY="1", HOME=str(tmp / "home"))
        for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
            env.pop(k, None)
        # Hyprland needs a compositor around it. Never the owner's: its window would open on the desktop in use.
        hidden = dict(env, WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1", LIBSEAT_BACKEND="none")   # and never ask for the real screen or keyboard
        for k in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"):
            hidden.pop(k, None)
        hy = subprocess.Popen(["dbus-run-session", f"--config-file={tmp}/bus.conf", "--", cage, "--", "Hyprland", "-c", str(tmp / "hyprland.conf")],
                              env=hidden, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        inst = None
        for _ in range(100):
            time.sleep(.1)
            for f in glob.glob(run + "/hypr/*/hyprland.lock"):
                try:
                    if mark in open(f"/proc/{open(f).read().split()[0]}/environ", "rb").read().split(b"\0"): inst = os.path.dirname(f)
                except (OSError, IndexError):
                    pass
            if inst: break
        if not inst:
            sys.exit("the hidden copy did not start")
        time.sleep(.5)
        pid, wl = open(inst + "/hyprland.lock").read().split()[:2]
        bus = next((v for v in open(f"/proc/{pid}/environ").read().split("\0") if v.startswith("DBUS_SESSION_BUS_ADDRESS=")), "=").split("=", 1)[1]
        env.update(HYPRLAND_INSTANCE_SIGNATURE=os.path.basename(inst), WAYLAND_DISPLAY=wl, DBUS_SESSION_BUS_ADDRESS=bus, QT_QPA_PLATFORM="wayland")
        env.pop("DISPLAY", None)
        # Nothing here may reach the owner's computer: power, agents, network, processes, sound, Bluetooth.
        shims = tmp / "shims"
        shims.mkdir()
        for c in ("systemctl loginctl brightnessctl orca orca-ide nmcli bluetoothctl rfkill kill pkill killall docker nix-collect-garbage nix-env nix-store "
                  "gio trash-put sudo kdeconnect-cli wpctl pactl playerctl shutdown reboot poweroff swww waypaper xdg-open").split():
            (shims / c).write_text(f'#!/bin/sh\necho "{c} $*" >>"{tmp}/blocked"\nexit 0\n')
            (shims / c).chmod(0o755)
        if prepare: start = prepare(tmp, env) or start
        env.update(f.split("=", 1) for f in added)   # tests may add their own stand-ins
        env.update(PATH=f"{shims}:{env['PATH']}", PIPEWIRE_REMOTE="hidden-none", PULSE_SERVER="unix:/nonexistent",
                   DBUS_SYSTEM_BUS_ADDRESS="unix:path=/nonexistent")
        def hypr(*c):
            return subprocess.run(["hyprctl", *c], env=env, capture_output=True, text=True, timeout=10).stdout
        for _ in range(60):   # a virtual monitor only: our window leaves the real desktop
            names = [m["name"] for m in json.loads(hypr("monitors", "-j") or "[]")]
            if names == [OUTPUT]: break
            if OUTPUT not in names: hypr("output", "create", "headless", OUTPUT)
            for n in names:
                if n != OUTPUT and OUTPUT in names: hypr("output", "remove", n)
            time.sleep(.3)
        else:
            sys.exit("no virtual monitor")
        log = open(tmp / "log", "w+")
        shell = subprocess.Popen(start, env=env, stdout=log, stderr=log, start_new_session=True, shell=isinstance(start, str)) if start else None
        time.sleep(2.5 if start else .5)

        def do(*cmd, **kw):
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30, **kw)
            if r.returncode:
                print("step failed:", " ".join(cmd), r.stderr.strip()[-300:], file=sys.stderr)
            return r.stdout.strip()

        mouse = Mouse(f"{env['XDG_RUNTIME_DIR']}/{env['WAYLAND_DISPLAY']}", size)
        for s in steps:
            k, _, v = s.partition(":")
            if k == "wait": time.sleep(float(v))
            elif k == "shot": do("grim", "-o", OUTPUT, v)
            elif k == "crop":
                x, y, w, h, out = v.split(",", 4)
                do("grim", "-g", f"{x},{y} {w}x{h}", out)
            elif k == "frames":
                n, prefix = v.split(",", 1)
                for i in range(int(n)): do("grim", "-t", "jpeg", "-o", OUTPUT, f"{prefix}{i:02}.jpg")
            elif extra and k in extra: extra[k](v, do)
            elif k == "hypr": print(do("hyprctl", *v.split(" ", 2)))
            elif k == "exec": subprocess.Popen(["sh", "-c", v], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            elif k == "move":
                x, y = v.split(",")
                mouse.move(x, y); time.sleep(.05)
            elif k in ("click", "rclick"): mouse.click(0x111 if k == "rclick" else 0x110)
            elif k in ("drag", "carry"): mouse.drag(*map(int, v.split(",")), drop=k == "drag")   # carry: keeps holding, `drop` lets go
            elif k == "drop": mouse.button(False)
            elif k == "type": do(wtype, "-s", "150", v)   # the wait: programs miss keys pressed right after a keyboard appears
            elif k == "key": do(wtype, "-s", "150", "-k", v)
            elif k == "keys": do(wtype, "-s", "150", *v.split())
            elif k == "blocked": print((tmp / "blocked").read_text() if (tmp / "blocked").exists() else "nothing blocked")
            elif k == "log": print("\n".join(l for l in open(tmp / "log").read().splitlines() if "WARN" in l or "ERROR" in l))
            else: sys.exit("unknown step " + s)
        if shell and shell.poll():
            print("what was started has died:\n" + open(tmp / "log").read()[-1500:], file=sys.stderr)
            sys.exit(1)
    finally:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for q in glob.glob("/proc/[0-9]*/environ"):
                try:
                    if mark in open(q, "rb").read().split(b"\0"): os.kill(int(q.split("/")[2]), sig)
                except OSError:
                    pass
            time.sleep(.8)
        if hy: hy.wait()
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", help="a command to run on the hidden desktop")
    ap.add_argument("--config", type=pathlib.Path, help="a hyprland.conf; its exec-once lines are left out")
    ap.add_argument("--size", default="1920x1200")
    ap.add_argument("--env", action="append", default=[], help="KEY=VALUE for what is started")
    ap.add_argument("steps", nargs="+")
    a = ap.parse_args()
    run(a.steps, a.start, a.config.read_text() if a.config else CONF, tuple(map(int, a.size.split("x"))), a.env)


if __name__ == "__main__":
    main()
