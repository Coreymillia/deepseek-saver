# System Screensavers

Lightweight fullscreen screensaver for the HDMI desktop (Wayland/labwc).

- Starts with the desktop session via `~/.config/autostart/system-screensaver.desktop`.
- Waits for a period of physical inactivity (default 10 minutes).
- Shows a fullscreen retro animation on the HDMI display.
- Any key press, mouse click, or mouse movement dismisses it and returns to the desktop.
- Optional DeepSeek peak/off-peak indicator in the top-right corner (toggle in `settings`):
  - Red dot during peak hours: 01:00–04:00 and 06:00–10:00 UTC, Monday–Friday
  - Bright blue dot during off-peak hours: all other times, including weekends
  - Chinese public holidays are also off-peak; edit the `deepseek_holidays` date list in `config.json` or run `system-screensaver holidays update` to pull current/next year from the holiday-cn feed (also available via Enter on the settings menu item)
  - Optional bold red/blue UTC clock (off, 24h, or 12h)
  - Dot size adjustable in `settings` (2–32 px, default 4)

## Commands

```bash
system-screensaver settings   # interactive settings menu
system-screensaver status     # current status
system-screensaver timeout 10 # set idle timeout (minutes; also 90s / 2h)
system-screensaver holidays update        # pull Chinese holidays for current/next year
system-screensaver holidays add 2026-10-01
system-screensaver holidays remove 2026-10-01
system-screensaver holidays list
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
- `overlay.py` — DeepSeek peak/off-peak dot and UTC clock overlay
- `holiday_sync.py` — fetches Chinese public holiday dates from the holiday-cn dataset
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
- `fireworks_classic` — Classic Fireworks (traditional rockets, peonies, rings, willows, palms)
- `fireworks_finale` — Fireworks Finale (fast salvos, big bursts, crossettes, strobes)
- `fireworks_puddles` — Firework Puddles (slow liquid splats dripping into glowing ripples)
- `snowy_hills` — Snowy Hills (falling snow accumulating on rolling hills)
- `merry_christmas` — Merry Christmas (glowing greeting, string lights, snow)
- `holiday_candy` — Holiday Candy (bouncing candies with Happy Holidays greeting)
- `bouncing_pumpkins` — Bouncing Pumpkins (glowing jack-o'-lanterns with ember trails)
- `haunted_house` — Haunted House (moonlit house with flickering windows, bats, fog)
- `halloween_skull` — Happy Halloween Skull (glowing skull with pulsing eyes and greeting)
- `tetris_demo` — Tetris Demo (CPU plays a continuous game with score and next panel)
- `tetrimino_bounce` — Bouncing Tetriminos (spinning pieces with trails and sparks)
- `tetris_rain` — Tetris Rain (Matrix-style falling tetrimino streams)
- `tetris_vs_cpu` — Tetris vs CPU (interactive: CPU demo until Enter/PLAY; ESC exits)

## Interactive Tetris vs CPU

Select `tetris_vs_cpu` (or preview it) to start. The CPU plays a demo until you
press **Enter** or click **PLAY**. Then you play the left board against the CPU
on the right, with NEXT/HOLD panels, ghost piece, wall kicks, T-spin detection,
7-bag randomizer, and levels.

Default controls:

- Move: Left / Right arrows
- Soft drop: Down arrow
- Hard drop: Space
- Rotate: X (clockwise) / Z (counter-clockwise)
- Hold: C
- Exit screensaver: Esc

Controls can be remapped from `system-screensaver settings` → `Tetris controls`
(or edited as `tetris_key_*` values in `config.json`). While an interactive
screensaver is running, the idle daemon ignores activity so it only closes on
its own exit (Esc for Tetris vs CPU).
