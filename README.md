# Headless Hyprland

Starts a real Hyprland desktop that nobody sees, does what you tell it, and takes pictures. Test a bar, a dock, a lock screen or a whole config without touching your own screen.

![A dock, photographed on a desktop that was never on a screen](docs/media/example.webp)

## Examples

```bash
# What does my bar look like?
nix run github:YUVARAJ-R-ai/headless-hyprland -- --start waybar wait:2 shot:/tmp/bar.png

# Type into a terminal
nix run github:YUVARAJ-R-ai/headless-hyprland -- exec:"kitty --hold true" wait:2 type:"echo hello" key:Return wait:.5 shot:/tmp/kitty.png

# Does my config still load? Another screen size
nix run github:YUVARAJ-R-ai/headless-hyprland -- --config ~/.config/hypr/hyprland.conf --size 2560x1440 wait:1 shot:/tmp/desk.png
```

## The steps

They run from left to right.

| Step | What it does |
|---|---|
| `wait:1.5` | waits that many seconds |
| `shot:/abs/out.png` | takes a picture of the screen |
| `crop:X,Y,W,H,/abs/out.png` | takes a picture of one part |
| `frames:N,/abs/prefix` | takes N pictures as fast as possible |
| `exec:"command"` | starts a program |
| `hypr:"dispatch workspace 2"` | any `hyprctl` command |
| `move:960,1150` `click` `rclick` | the mouse |
| `drag:x1,y1,x2,y2` | drags and lets go |
| `carry:x1,y1,x2,y2` `drop` | the same, but you can take a picture in between |
| `type:text` `key:Escape` | the keyboard |
| `keys:"-M ctrl -k c"` | key combinations, written as for `wtype` |
| `log` | prints the warnings of the program from `--start` |
| `blocked` | prints the commands that were held back |

| Option | |
|---|---|
| `--start "command"` | the program to test; it stops with an error if this dies |
| `--config file` | your `hyprland.conf`; its `exec-once` lines are left out |
| `--size 1920x1200` | the size of the screen |
| `--env KEY=VALUE` | for the program from `--start`; can be given more than once |

## Is it safe?

It protects against **accidents**:
- an empty, temporary home folder and a message bus of its own;
- commands that could change the computer (power, network, sound and so on) are replaced by stand-ins that only write down the call;
- at most two copies at a time, only one when memory is low;
- everything is removed at the end.

It does **not** protect against harmful programs. What runs inside can still read your files and use the network. Don't use it for software you don't trust.

## Record a video

```bash
... exec:"wf-recorder -r 60 -f /tmp/out.mp4" wait:10 exec:"pkill -INT -x wf-recorder" wait:1
```

wf-recorder doesn't replace an existing file, so delete the old one first. To type several things on a lock screen, use one `wtype` command with pauses (`-s 500`); each new one is a new keyboard, and its keys may not arrive.

## From Python

```python
import hidden_desktop
hidden_desktop.run(["wait:2", "shot:/tmp/a.png"], start="waybar", size=(1920, 1080))
```

`prepare(tmp, env)` can write files before the start, and `extra={"name": function}` adds steps of your own.

## What you need

Linux with working graphics, and Hyprland, cage, dbus, grim and wtype. The Nix package brings them along, with a small patch to cage: it offers an older window protocol than Hyprland asks for (see `flake.nix`). Tested with Hyprland 0.52.1 on AMD graphics.

Test: `python3 -m unittest discover -s tests`. It starts a real hidden desktop.

## Part of Enma

This is one part of [Enma](https://github.com/YUVARAJ-R-ai/enma-hyprland), a complete Hyprland desktop. Enma takes new versions from here once its own tests pass. Its other parts: [lock screen](https://github.com/YUVARAJ-R-ai/hyprland-horror-lockscreen), [dock and themes](https://github.com/YUVARAJ-R-ai/hyprland-animated-dock), [desktop control for AI agents](https://github.com/YUVARAJ-R-ai/hyprland-computer-use), [fingerprint driver](https://github.com/YUVARAJ-R-ai/elan-04f3-0903-linux-driver).

## Licence

No licence is chosen yet. Until then you may read and try the code, but not reuse or republish it.
