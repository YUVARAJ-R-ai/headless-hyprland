# Headless Hyprland

Starts a real Hyprland desktop that nobody sees, does what you tell it, and takes pictures. For testing bars, docks, lock screens and setups without touching your own screen.

```bash
nix run . -- --start "waybar" wait:2 shot:/tmp/bar.png
nix run . -- exec:"kitty --hold true" wait:2 type:"echo hello" key:Return wait:.5 shot:/tmp/kitty.png
```
All steps: `nix run . -- --help`.

It has an empty temporary home. Commands that could change the computer (power, network, sound, other programs) are stand-ins; `blocked` shows what was tried. It is made against accidents, **not against harmful programs**: what runs inside can still read your files.

From Python: `hidden_desktop.run(steps, start=..., prepare=..., extra=...)`.

## Licence

Not chosen yet, so for now all rights are reserved.
