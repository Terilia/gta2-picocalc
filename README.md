# GTA 2 on PicoCalc

![GTA 2 running on PicoCalc](gameplay.gif)

Firmware builder and asset packer (`convert.py`) for running Grand Theft Auto 2 (District 1 / Downtown) on a ClockworkPi PicoCalc with a Raspberry Pi Pico 2 W.

No game data, prebuilt game binary, or decompiled game source is distributed in this repository. On first run, `convert.py` fetches the portable Arm GNU Toolchain (`14.2.Rel1`) and clones [CriminalRETeam/gta2_re](https://github.com/CriminalRETeam/gta2_re) into `.cache/`, applies the RP2350 port patch, links `gta2.uf2` locally against the PicoCalc hardware and renderer runtime (`runtime.tar.xz`), and packs your PC copy of GTA 2 (Rockstar Classics freeware, Steam, or CD) onto your SD card.

## Hardware

Requires a **Raspberry Pi Pico 2 W** (`RP2350A` + `CYW43439`) in a **PicoCalc** (8 MB QSPI PSRAM, ST7365P 320x320 LCD, STM32 southbridge).

All three ARM cores on the board are used: RP2350 Core 0 runs the game logic and map setup, Core 1 runs the lit 3D span loops from SRAM, and the CYW43439 wireless chip's Cortex-M3 runs a bare-metal 16-voice audio and reverb mixer from its internal RAM.

At boot, before changing core voltage, system clocks, panel VCOM, or flash, the firmware checks at stock 150 MHz / 1.10 V for an `RP2350A` (QFN-60), the PicoCalc southbridge on `I2C1` (`0x1F`), all 8 MB of PSRAM, and a `CYW43439` (`0xA9AF`). Non-W Pico 2 boards, RP2040 boards, and RP2350B (QFN-80) boards stop immediately at stock voltage.

## Setup

1. Make sure `git` and Python 3.10+ are installed, format an SD card as FAT32, and install the Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Run `convert.py` pointing to your PC `GTA2` directory and your SD card:
   ```bash
   python convert.py "C:\GTA2" "E:\"
   ```
   You can also run `convert.bat` on Windows or `./convert.sh` on Linux / macOS.

   Flags:
   - `--no-music` skips copying the ~291 MB `data/GTAudio/*.wav` radio tracks (~80 MB install instead of ~370 MB).
   - `--no-intro` skips converting `data/Movie/intro.bik`.
   - `--toolchain <dir>` uses an existing `arm-none-eabi-g++` (`14.2`) bin folder instead of downloading it.
   - `--gta2-re <dir>` uses a local `CriminalRETeam/gta2_re` checkout (`d43309d9`) instead of cloning it.

   This compiles `gta2.uf2` and builds `/gta2/...` on the SD card (`/gta2/gta2.cfg`, `/gta2/out/wil.flash`, `/gta2/out/intro.g2mv`, `/gta2/out/pack/*`, vocals, and radio tracks), writing `gta2.uf2` to `/pico2-apps/gta2.uf2` and `/gta2/gta2.uf2`.

## Controls

The six main actions are mapped to the top-right 3x2 key cluster on the PicoCalc (works on stock ClockworkPi keyboard firmware), alongside the original PC keys:

```text
   Movement                    Top-right 3x2 cluster
      [Up]                    [ F3: Prev Wpn ] [ F4: Next Wpn ] [ F5: Enter/Exit Car ]
 [Left][Down][Right]          [ CapsLK: Horn ] [ Del: Jump/Brk] [ Back: Fire         ]
```

| PicoCalc | Alternate | Action |
|---|---|---|
| Arrows | | Move, steer, throttle / brake |
| `Back` | `Ctrl` | Fire / attack |
| `Del` | `Space` | Jump / handbrake |
| `F5` | `Enter` | Enter or exit vehicle, confirm |
| `F3` / `F4` | `[` / `]`, `Z` / `X` | Previous / next weapon |
| `CapsLK` | `Tab` | Horn / siren / special 1 |
| `Alt` | | Look around / special 2 (custom keyboard fw) |
| `Right Shift` | | Special 3 (custom keyboard fw) |
| `F1` / `F2` | | Radio station |
| `-` / `=` | | Music volume down / up |
| `F6` (`Shift+F1`) | | Pause |
| `F7` (`Shift+F2`) | | Last mission brief |
| `F9` (`Shift+F4`) | | District / zone name |
| `Esc` or `F10` (`Shift+F5`) | | Quit (restores flash and prepares power-off) |

## Flash, Wi-Fi RAM, and Bootloaders

Downtown maps ~2.6 MB of city geometry, scripts, and palettes directly in XIP flash. On first launch, any non-empty upper flash sectors are backed up to `/gta2/.flash_backup.bin` on the SD card before `/gta2/out/wil.flash` is written. Pressing `Esc` or `F10` in-game restores those sectors from the backup and verifies them over XIP, zeroes PSRAM and gameplay SRAM, powers down the CYW43439, resets VCOM, and drops back to 150 MHz @ 1.10 V before power-off.

The audio DSP image uploaded to the CYW43439 only touches volatile SRAM over gSPI; nothing non-volatile on the Wi-Fi chip is written.

- **Partitioned bootloaders (`uf2loader`, etc.):** `QMI_ATRANS0` is detected automatically. Flash writes stay within the app partition, and powering back on returns to the bootloader.
- **Stock Picoware (`UF2Loader` in File Browser) or USB BOOTSEL:** Stock Picoware runs without a bootloader partition (`QMI_ATRANS0.BASE == 0`) and writes `gta2.uf2` at `0x000000`, with its LittleFS `/flash` partition at `0x220000..0x400000`. Upper flash (including LittleFS files and settings) is backed up on boot and restored on exit. If `Picoware-PicoCalcPico2W.uf2` is in `/` or `/picoware/` on the SD card (or any Pico 2 W return image is saved as `/gta2/return.uf2`), pressing `Back` on the power-off screen stages that UF2 in PSRAM and flashes it back below LittleFS from SRAM.

If power is cut mid-game before pressing `Esc`, boot GTA 2 once more and press `Esc`; `/gta2/.flash_backup.bin` is kept intact until a full restore succeeds.

## Configuration (`/gta2/gta2.cfg`)

```ini
mhz=340
vreg_mv=1200
intro=1
backlight=160

# Optional ST7365P VCOM (0..63); omit to keep panel default
# vcom=28

# Optional top-right cluster overrides
# Actions: fire, car, jump, prev_wpn, next_wpn, horn, look, special3, radio_next, radio_prev, pause, brief, zone
# key_f3=prev_wpn
# key_f4=next_wpn
# key_f5=car
# key_caps=horn
# key_del=jump
# key_back=fire

# Optional return UF2 path when running without a partitioned bootloader
# return_uf2=/gta2/return.uf2
```

## Credits and Licenses

- Engine reverse-engineering base: [CriminalRETeam/gta2_re](https://github.com/CriminalRETeam/gta2_re)
- Converter scripts and documentation: MIT ([LICENSE](LICENSE))
- Launcher fonts (Cinzel and Atkinson Hyperlegible): SIL Open Font License 1.1 ([FONT_LICENSE.txt](FONT_LICENSE.txt))
- SDK, driver notices, and trademark disclaimer: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
