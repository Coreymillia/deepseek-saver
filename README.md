# System Screensavers

Lightweight fullscreen screensaver for the HDMI desktop (Wayland/labwc).

- Starts with the desktop session via `~/.config/autostart/system-screensaver.desktop`.
- Waits for a period of physical inactivity (default 10 minutes).
- Shows a fullscreen retro animation on the HDMI display.
- Any key press, mouse click, or mouse movement dismisses it and returns to the desktop.

## Commands

```bash
system-screensaver settings   # interactive settings menu
system-screensaver status     # current status
system-screensaver timeout 10 # set idle timeout (minutes; also 90s / 2h)
system-screensaver saver list
system-screensaver saver retro_geometry
system-screensaver boot on    # enable autostart at login
system-screensaver boot off
system-screensaver preview    # run screensaver immediately
system-screensaver start      # start idle daemon now
system-screensaver stop       # stop idle daemon
system-screensaver restart
```

## Files

- Config: `~/.config/SystemScreensavers/config.json`
- Autostart: `~/.config/autostart/system-screensaver.desktop`
- Log: `~/.local/state/system-screensaver/daemon.log`

## Layout

- `screensaverd.py` — idle daemon (reads `/dev/input/event*`, launches the screensaver)
- `screensaver.py` — fullscreen Pygame application
- `savers/` — screensaver designs (ported/improved from the Waveshare LCD HAT examples for the HDMI desktop)
- `cli.py` — `system-screensaver` command implementation
- `input_monitor.py` — lightweight evdev activity monitor
- `config.py` — paths/config helpers

## Included Screensavers

- `retro_geometry` — Retro Geometry
- `bouncing_balls` — Bouncing Balls
- `kaleidoscope` — Kaleidoscope
- `sierpinski` — Sierpinski Triangle
- `campfire` — Campfire
- `dragon_curve` — Dragon Curve
- `matrix_rain` — Matrix Rain
- `raindrops` — Raindrops
- `neon_rain` — Neon Rain
- `plasma_field` — Plasma Field
- `julia_set` — Julia Set
