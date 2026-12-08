# Third-Party Notices

This repository distributes no game data, textures, maps, scripts, video, audio, prebuilt game binary, or decompiled game source files. When `convert.py` runs, it clones `CriminalRETeam/gta2_re` locally, compiles `gta2.uf2` on the user's machine, and converts the user's own copy of Grand Theft Auto 2.

Grand Theft Auto and GTA 2 are registered trademarks of Take-Two Interactive Software, Inc. / Rockstar Games. This project is independent and is not affiliated with or endorsed by Rockstar Games or Take-Two Interactive.

## GTA 2 Decompilation Base (`CriminalRETeam/gta2_re`)

At build time, `convert.py` fetches [CriminalRETeam/gta2_re](https://github.com/CriminalRETeam/gta2_re) (`d43309d9`) and applies a zero-context port patch adapting it for bare-metal RP2350 / Cortex-M33 memory, renderer, and CYW43439 audio constraints before compiling and linking locally.

## Raspberry Pi Pico SDK (`pico-sdk`)

`runtime.tar.xz` includes hardware support objects compiled from `pico-sdk` for RP2350 hardware initialization, multicore support, PIO, DMA, SPI, I2C, PWM, clocks, and bootrom calls.

```text
Copyright 2020-2024 (c) Raspberry Pi (Trading) Ltd.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its contributors
   may be used to endorse or promote products derived from this software without
   specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## PicoCalc Display and Southbridge Drivers (`picocalc-text-starter`)

Display (`lcd.c`) and I2C southbridge (`southbridge.c`) code derives from `picocalc-text-starter` by Blair Leduc:

```text
MIT License

Copyright (c) 2025 Blair Leduc

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## SD Card / FAT32 and QSPI PSRAM Drivers

- `fat32.c`, `sdcard.c`: derived from Picoware (JBlanked, Slasher006; MIT License, https://github.com/jblanked/Picoware).
- `psram_qspi.c`: derived from `rp2040-psram` (Sven Bieg and contributors; MIT License).

## Fonts and Graphics in the Launcher UI

- Cinzel (Copyright 2020 The Cinzel Project Authors) and Atkinson Hyperlegible (Copyright 2020 Braille Institute of America, Inc.) under SIL Open Font License 1.1; full text in [FONT_LICENSE.txt](FONT_LICENSE.txt).
- Lunar texture derived from public-domain NASA LROC imagery.
