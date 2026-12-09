import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import glob
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
import zlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
HASH_CH = chr(35)

ARM_TC_BASE = 'https://developer.arm.com/-/media/Files/downloads/gnu/14.2.rel1/binrel/'
ARM_TC_ARCHIVES = {
    'win32_x64': (
        'arm-gnu-toolchain-14.2.rel1-mingw-w64-x86_64-arm-none-eabi.zip',
        'f074615953f76036e9a51b87f6577fdb4ed8e77d3322a6f68214e92e7859888f',
    ),
    'linux_x64': (
        'arm-gnu-toolchain-14.2.rel1-x86_64-arm-none-eabi.tar.xz',
        '62a63b981fe391a9cbad7ef51b17e49aeaa3e7b0d029b36ca1e9c3b2a9b78823',
    ),
    'linux_arm64': (
        'arm-gnu-toolchain-14.2.rel1-aarch64-arm-none-eabi.tar.xz',
        '87330bab085dd8749d4ed0ad633674b9dc48b237b61069e3b481abd364d0a684',
    ),
    'darwin_arm64': (
        'arm-gnu-toolchain-14.2.rel1-darwin-arm64-arm-none-eabi.tar.xz',
        'c7c78ffab9bebfce91d99d3c24da6bf4b81c01e16cf551eb2ff9f25b9e0a3818',
    ),
    'darwin_x64': (
        'arm-gnu-toolchain-14.2.rel1-darwin-x86_64-arm-none-eabi.tar.xz',
        '2d9e717dd4f7751d18936ae1365d25916534105ebcb7583039eff1092b824505',
    ),
}

DEFAULT_CFG = (
    "mhz=340\n"
    "vreg_mv=1200\n"
    "intro=1\n"
    "backlight=160\n"
)

REQUIRED_DATA_FILES = (
    'wil.sty',
    'wil.gmp',
    'wil.scr',
    'e.gxt',
    'nyc.gci',
    'test1.seq',
)

MAP_W = 256
MAP_Z = 8
GTC_MAGIC = 0x31435447
NSHADE = 5

FLAGS = {
    'lid': [0, 8, 0x20, 0x28, 0x40, 0x48, 0x60, 0x68],
    'left': [0x23, 0x33, 0x43, 0x53, 0x63, 0x73, 0x03, 0x13],
    'right': [0x64, 0x74, 0x04, 0x14, 0x24, 0x34, 0x44, 0x54],
    'top': [0x41, 0x49, 0x61, 0x69, 0x01, 0x09, 0x21, 0x29],
    'bottom': [0x02, 0x0A, 0x22, 0x2A, 0x42, 0x4A, 0x62, 0x6A],
}

VERTS = {
    'lid': [(0, 0), (1, 0), (1, 1), (0, 1)],
    'left': [(0, 1), (0, 0), (1, 0), (1, 1)],
    'right': [(0, 0), (0, 1), (1, 1), (1, 0)],
    'top': [(0, 1), (1, 1), (1, 0), (0, 0)],
    'bottom': [(0, 0), (1, 0), (1, 1), (0, 1)],
}

FACES = ['left', 'right', 'top', 'bottom', 'lid']

PAGE = 4096
BACK = 48
STY_SHARED = ('SPRX', 'SPRB', 'FONB', 'OBJI', 'CARI', 'DELX', 'DELS', 'PALB')
STY_OWN = ('PALX', 'SPEC', 'RECY')
GMP_PAGED = ('ZONE', 'ANIM', 'LGHT', 'RGEN', 'MOBJ')

G2FP_MAGIC = b'G2FP'
G2FP_VERSION = 1
PAGE_ALIGN = 256

SMP_PAGE = 1024
SMP_PART = 64
SMP_HIST = 32
QE = 16
EB = 24
MAX_K = 20
BANKS = ('wil', 'ste', 'bil')
RADIO_FIRST = 69
RADIO_LAST = 136

FIXED_TAPS = (
    np.zeros(0, dtype=np.int64),
    np.array([1], dtype=np.int64),
    np.array([2, -1], dtype=np.int64),
    np.array([3, -3, 1], dtype=np.int64),
)

_KS = np.arange(MAX_K + 1, dtype=np.int32)
_DK = _KS[None, :] - _KS[:, None]
_Z = np.where(_DK > 0, 2 * _DK, np.where(_DK < 0, -2 * _DK - 1, 0))
TRANS_BITS = np.where(_Z <= 24, _Z + 1, 10_000_000).astype(np.int32)

VID_SRC_W = 640
VID_SRC_H = 480
VID_W = 320
VID_H = 240
BAND_H = 16
NBANDS = VID_H // BAND_H
BAND_PIX = VID_W * BAND_H
RAW18_BYTES = (BAND_PIX * 3 * 3) // 4
AUDIO_RATE = 44100
SECTOR = 512
G2MV_VERSION = 2

_BN8 = np.array([
    [16,  7, 24,  8, 18,  5, 26, 10],
    [32, 48, 40, 56, 34, 50, 42, 58],
    [28, 12, 20,  3, 30, 14, 22,  1],
    [44, 60, 36, 52, 46, 62, 38, 54],
    [19,  4, 27, 11, 17,  6, 25,  9],
    [35, 51, 43, 59, 33, 49, 41, 57],
    [31, 15, 23,  0, 29, 13, 21,  2],
    [47, 63, 39, 55, 45, 61, 37, 53],
], dtype=np.float32)
DITHER_63 = np.tile(0.5 + 0.85 * ((_BN8 + 0.5) / 64.0 - 0.5), (VID_H // 8, VID_W // 8)).astype(np.float32)

_U8 = np.arange(256, dtype=np.float32) / 255.0
SRGB_TO_LIN = np.where(_U8 <= 0.04045, _U8 / 12.92, ((_U8 + 0.055) / 1.055) ** 2.4).astype(np.float32)
_LIN_GRID = np.arange(4097, dtype=np.float32) / 4096.0
LIN_TO_SRGB63 = (
    np.where(_LIN_GRID <= 0.0031308, _LIN_GRID * 12.92, 1.055 * (_LIN_GRID ** (1.0 / 2.4)) - 0.055) * 63.0
).astype(np.float32)


def find_ci_opt(folder: str, target: str):
    if not os.path.isdir(folder):
        return None
    lo = target.lower()
    for f in os.listdir(folder):
        if f.lower() == lo:
            return os.path.join(folder, f)
    return None


def find_ci(folder: str, target: str) -> str:
    hit = find_ci_opt(folder, target)
    if not hit:
        raise FileNotFoundError(f"Missing {target} in {folder}")
    return hit


def chunks(data: bytes, magic: bytes, versions):
    if data[:4] != magic:
        raise ValueError('not a %s file' % magic.decode())
    ver = struct.unpack_from('<H', data, 4)[0]
    if ver not in versions:
        raise ValueError('%s version %d' % (magic.decode(), ver))
    out = {}
    at = 6
    while at + 8 <= len(data):
        name = data[at:at + 4].decode('latin1')
        size = struct.unpack_from('<I', data, at + 4)[0]
        out[name] = data[at + 8:at + 8 + size]
        at += 8 + size
    return out


class Gmp:
    def __init__(self, path: str):
        ch = chunks(open(path, 'rb').read(), b'GBMP', (500,))
        d = ch['DMAP']
        base = np.frombuffer(d, '<u4', MAP_W * MAP_W, 0)
        at = MAP_W * MAP_W * 4
        ncolw = struct.unpack_from('<I', d, at)[0]
        cols = np.frombuffer(d, '<u4', ncolw, at + 4)
        at += 4 + ncolw * 4
        nblk = struct.unpack_from('<I', d, at)[0]
        self.blocks = np.frombuffer(d, np.uint8, nblk * 12, at + 4).reshape(nblk, 12).copy()
        self.grid = np.zeros((MAP_Z, MAP_W, MAP_W), np.uint32)
        for i in range(MAP_W * MAP_W):
            w = int(base[i])
            head = int(cols[w])
            height, offset = head & 255, (head >> 8) & 255
            n = height - offset
            if n > 0:
                self.grid[offset:height, i >> 8, i & 255] = cols[w + 1:w + 1 + n]
        self.words = self.blocks[:, :10].copy().view('<u2')
        self.arrows = self.blocks[:, 10]
        self.slope_type = self.blocks[:, 11]


class Sty:
    def __init__(self, path: str):
        ch = chunks(open(path, 'rb').read(), b'GBST', (600, 700))
        palx = np.frombuffer(ch['PALX'], '<u2')
        counts = struct.unpack('<8H', ch['PALB'])
        ppal = np.frombuffer(ch['PPAL'], np.uint8)
        npage = len(ppal) // 65536
        pg = ppal.reshape(npage, 256, 64, 4)
        bgra = pg.transpose(0, 2, 1, 3).reshape(npage * 64, 256, 4)
        self.pal = bgra[:, :, [2, 1, 0, 3]].copy()
        self.pal[:, :, 3] = 255
        self.pal[:, 0, 3] = 0
        t = np.frombuffer(ch['TILE'], np.uint8)
        pages_n = len(t) // 65536
        t = t.reshape(pages_n, 4, 64, 4, 64).transpose(0, 1, 3, 2, 4).reshape(pages_n * 16, 64, 64)
        self.ntiles = counts[0]
        self.tiles = t[:self.ntiles].copy()
        self.tile_pal = palx[:self.ntiles].astype(np.int32)

    def tile_rgba(self, n: int):
        return self.pal[self.tile_pal[n]][self.tiles[n]]


def tile_uv(flags: int):
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)]

    def assign(order):
        return [uv[o] for o in order]

    rot = flags & 0x60
    if rot == 0x20:
        uv = assign((3, 0, 1, 2))
    elif rot == 0x40:
        flags ^= 0x18
    elif rot == 0x60:
        uv = assign((1, 2, 3, 0))
    if flags & 0x08:
        uv = assign((1, 0, 3, 2))
    if flags & 0x10:
        uv = assign((3, 2, 1, 0))
    return uv


def orient_code(face: str, idx: int) -> int:
    uv = tile_uv(FLAGS[face][idx])
    for code in range(8):
        ok = True
        for (a, b), (u, v) in zip(VERTS[face], uv):
            su, sv = (b, a) if code & 1 else (a, b)
            if code & 2:
                su = 1 - su
            if code & 4:
                sv = 1 - sv
            ok &= (su, sv) == (u, v)
        if ok:
            return code
    raise AssertionError((face, idx))


ORIENT = {f: [orient_code(f, i) for i in range(8)] for f in FACES}


def shade_factors(level: int):
    mid = 2 * level // 3
    base = 255 - 4 * level
    lev = 5 * (51 - level)
    t1, t2, t3, right = base + 2 * mid, base, lev - mid, lev - 3 * mid
    return np.array([255, t1, t2, t3, right], np.float64) / 255.0


def rgb565(rgb):
    rgb = np.asarray(rgb, np.uint32)
    return (((rgb[..., 0] >> 3) << 11) | ((rgb[..., 1] >> 2) << 5) | (rgb[..., 2] >> 3)).astype('<u2')


def bake_city_pack(city: str, data_dir: str, out_dir: str, shade_level: int = 15) -> str:
    g = Gmp(find_ci(data_dir, city + '.gmp'))
    s = Sty(find_ci(data_dir, city + '.sty'))

    placed = np.unique(g.grid)
    assert placed[0] == 0 and len(placed) < 65536
    blk_new = np.zeros(len(g.blocks), np.uint16)
    blk_new[placed] = np.arange(len(placed))
    w = g.words[placed]
    tile = w & 1023
    three_sided = tile[:, 4] == 1023
    tile[tile >= s.ntiles] = 0
    used = np.unique(tile)
    used = used[used != 0]
    dense = np.zeros(1024, np.uint16)
    dense[used] = used
    words = np.zeros_like(w)
    for f, face in enumerate(FACES):
        orient = np.array(ORIENT[face], np.uint16)[w[:, f] >> 13]
        flat = (w[:, f] >> 12) & 1
        shade = (w[:, f] >> 10) & 3 if face == 'lid' else 0
        words[:, f] = np.where(tile[:, f] != 0, dense[tile[:, f]] | (orient << 10) | (flat << 13) | (shade << 14), 0)
    blocks = np.zeros((len(placed), 12), np.uint8)
    blocks[:, :10] = words.astype('<u2').view(np.uint8).reshape(-1, 10)
    blocks[:, 10] = three_sided | (g.arrows[placed] & 15) << 1
    blocks[:, 11] = g.slope_type[placed]

    cols8 = blk_new[g.grid].reshape(8, -1).T
    ucols, colidx = np.unique(cols8, axis=0, return_inverse=True)
    assert len(ucols) < 65536
    coldata = bytearray()
    coloff = []
    for c in ucols:
        nz = np.nonzero(c)[0]
        lo, hi = (int(nz[0]), int(nz[-1]) + 1) if len(nz) else (0, 0)
        coloff.append(len(coldata))
        coldata += bytes((lo, hi)) + c[lo:hi].astype('<u2').tobytes()

    n = int(used.max())
    cols = np.zeros((n, 64, 64, 3))
    opaque = np.ones((n, 64, 64), bool)
    for t in used:
        rgba = s.tile_rgba(int(t))
        cols[int(t) - 1] = rgba[..., :3].astype(np.float64)
        opaque[int(t) - 1] = rgba[..., 3] > 0

    shades = shade_factors(shade_level)
    tinfo = np.zeros((n, 4), np.uint8)
    tinfo[:, 0] = (~opaque).any((1, 2))
    pals = np.unique(s.tile_pal[used])
    pal_new = {int(p): i for i, p in enumerate(pals)}
    for t in used:
        tinfo[int(t) - 1, 1] = pal_new[int(s.tile_pal[t])]
    base = s.pal[pals][:, :, :3].astype(np.float64)
    pal16 = rgb565(np.clip(base[:, None] * shades[None, :, None, None] + 0.5, 0, 255))
    avg = np.where(opaque[..., None], cols, 0).sum((1, 2)) / np.maximum(opaque.sum((1, 2)), 1)[:, None]
    tinfo[:, 2:4] = rgb565(avg + 0.5).view(np.uint8).reshape(-1, 2)

    parts = [
        ('colidx', colidx.astype('<u2').tobytes()),
        ('coloff', np.array(coloff, '<u4').tobytes()),
        ('cols', bytes(coldata)),
        ('blocks', blocks.tobytes()),
        ('tinfo', tinfo.tobytes()),
        ('tiles', b''),
        ('pal16', pal16.tobytes()),
        ('shade8', b''),
        ('cars', b''),
    ]
    off = 64
    offs = {}
    body = bytearray()
    for nm, b in parts:
        pad = -off % 4
        body += bytes(pad)
        off += pad
        offs[nm] = off
        body += b
        off += len(b)
    head = struct.pack(
        '<16I', GTC_MAGIC, 6 | (NSHADE << 16), n, len(placed), len(ucols), len(pals),
        offs['colidx'], offs['coloff'], offs['cols'], offs['blocks'], offs['tinfo'], offs['tiles'],
        offs['pal16'], offs['shade8'], off, 0
    )
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f'{city}_pk.gtc')
    with open(path, 'wb') as f:
        f.write(head + body)
    return path


def deflate(b: bytes, d=None) -> bytes:
    c = zlib.compressobj(9, zlib.DEFLATED, -15, 9, zlib.Z_DEFAULT_STRATEGY, d) if d else zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    return c.compress(b) + c.flush()


def inflate(b: bytes, d=None) -> bytes:
    c = zlib.decompressobj(-15, zdict=d) if d else zlib.decompressobj(-15)
    return c.decompress(b) + c.flush()


def pages(b: bytes, n: int = PAGE):
    return [b[i:i + n] for i in range(0, len(b), n)] or [b'']


def sty_chunks(city: str, data_dir: str):
    return chunks(open(find_ci(data_dir, city + '.sty'), 'rb').read(), b'GBST', (600, 700))


def tiles_of(ch):
    t = np.frombuffer(ch['TILE'], np.uint8)
    n = len(t) // 65536
    return [x.tobytes() for x in t.reshape(n, 4, 64, 4, 64).transpose(0, 1, 3, 2, 4).reshape(n * 16, 4096)]


def tiles_back(units):
    t = np.frombuffer(b''.join(units), np.uint8)
    n = len(units) // 16
    return t.reshape(n, 4, 4, 64, 64).transpose(0, 1, 3, 2, 4).tobytes()


def pals_of(ch):
    p = np.frombuffer(ch['PPAL'], np.uint8)
    n = len(p) // 65536
    assert not p.reshape(-1, 4)[:, 3].any()
    return [x.tobytes() for x in p.reshape(n, 256, 64, 4).transpose(0, 2, 1, 3).reshape(n * 64, 256, 4)[:, :, :3]]


def pals_back(units):
    a = np.frombuffer(b''.join(units), np.uint8).reshape(-1, 64, 256, 3)
    out = np.zeros((a.shape[0], 256, 64, 4), np.uint8)
    out[:, :, :, :3] = a.transpose(0, 2, 1, 3)
    return out.tobytes()


def sprites_of(ch):
    sprx = np.frombuffer(ch['SPRX'], np.dtype([('ptr', '<u4'), ('w', 'u1'), ('h', 'u1'), ('pad', '<u2')]))
    g = np.frombuffer(ch['SPRG'], np.uint8)
    units, seen = [], set()
    for s in sprx:
        ptr, w, h = int(s['ptr']), int(s['w']), int(s['h'])
        key = (ptr, w, h)
        if key in seen:
            units.append(b'')
            continue
        seen.add(key)
        units.append(b''.join(g[ptr + y * 256: ptr + y * 256 + w].tobytes() for y in range(h)))
    return units


def sprites_back(ch, units):
    sprx = np.frombuffer(ch['SPRX'], np.dtype([('ptr', '<u4'), ('w', 'u1'), ('h', 'u1'), ('pad', '<u2')]))
    g = np.zeros(len(ch['SPRG']), np.uint8)
    for s, u in zip(sprx, units):
        ptr, w, h = int(s['ptr']), int(s['w']), int(s['h'])
        if u:
            a = np.frombuffer(u, np.uint8).reshape(h, w)
            for y in range(h):
                g[ptr + y * 256: ptr + y * 256 + w] = a[y]
    return g.tobytes()


def dmap_parts(d: bytes):
    at = 65536 * 4
    ncolw = struct.unpack_from('<I', d, at)[0]
    cols_at = at + 4
    nblk_at = cols_at + ncolw * 4
    nblk = struct.unpack_from('<I', d, nblk_at)[0]
    assert nblk_at + 4 + nblk * 12 == len(d)
    base = np.frombuffer(d, '<u4', 65536, 0).reshape(16, 16, 16, 16).transpose(0, 2, 1, 3)
    mbas = [np.ascontiguousarray(base[y, x]).tobytes() for y in range(16) for x in range(16)]
    return mbas, d[cols_at:nblk_at], d[nblk_at + 4:]


def dmap_back(mbas, mcol, mblk):
    base = np.frombuffer(b''.join(mbas), '<u4').reshape(16, 16, 16, 16).transpose(0, 2, 1, 3)
    return base.tobytes() + struct.pack('<I', len(mcol) // 4) + mcol + struct.pack('<I', len(mblk) // 12) + mblk


def lean(tiles, depth: int):
    n = len(tiles)
    n_thr = min(os.cpu_count() or 4, 16)
    with ThreadPoolExecutor(max_workers=n_thr) as ex:
        alone = list(ex.map(lambda t: len(deflate(t)), tiles))

        def row_edges(i):
            ti = tiles[i]
            ai = alone[i]
            out = []
            for j in range(max(0, i - BACK), min(n, i + BACK + 1)):
                if j != i:
                    g = ai - len(deflate(ti, tiles[j]))
                    if g > 0:
                        out.append((g, i, j))
            return out

        edges = [e for row in ex.map(row_edges, range(n)) for e in row]
    edges.sort(reverse=True)
    ref = [-1] * n
    kids = [[] for _ in range(n)]

    def up(i):
        d = 0
        while ref[i] >= 0:
            i = ref[i]
            d += 1
        return d, i

    def down(i):
        return 1 + max(map(down, kids[i])) if kids[i] else 0

    for g, i, j in edges:
        if ref[i] >= 0:
            continue
        dj, root = up(j)
        if root == i:
            continue
        if dj + 1 + down(i) > depth:
            continue
        ref[i] = j
        kids[j].append(i)
    return ref


class Pack:
    def __init__(self):
        self.kinds = []

    def add(self, name: str, raws, fixed: int = 0, refs=None):
        units = []
        for i, raw in enumerate(raws):
            r = [refs[i]] if refs and refs[i] >= 0 else []
            window = b''.join(raws[j] for j in reversed(r)) if r else None
            coded = deflate(raw, window) if raw else b''
            stored = len(coded) >= len(raw)
            head = bytes([len(r) | (4 if stored else 0)])
            if not fixed:
                head += struct.pack('<I', len(raw))[:3]
            else:
                assert len(raw) == fixed, (name, i, len(raw))
            head += b''.join(struct.pack('<H', j) for j in r)
            body = raw if stored else coded
            if not stored:
                assert inflate(coded, window) == raw
            units.append(head + body)
        self.kinds.append((name, fixed, units))

    def write(self, path: str) -> int:
        at = 8 + 16 * len(self.kinds)
        head, tables, data = b'', b'', b''
        table_at = at
        data_at = at + sum(4 * (len(k[2]) + 1) for k in self.kinds)
        for name, fixed, units in self.kinds:
            head += name.ljust(4).encode() + struct.pack('<III', len(units), table_at, fixed)
            offs = [data_at + len(data)]
            for u in units:
                data += u
                offs.append(data_at + len(data))
            tables += struct.pack('<%dI' % len(offs), *offs)
            table_at += 4 * len(offs)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'wb').write(b'GTP1' + struct.pack('<I', len(self.kinds)) + head + tables + data)
        return len(head) + 8 + len(tables) + len(data)


def pack_district(city: str, depth: int, data_dir: str) -> Pack:
    ch = sty_chunks(city, data_dir)
    gm = chunks(open(find_ci(data_dir, city + '.gmp'), 'rb').read(), b'GBMP', (500,))
    p = Pack()
    tiles = tiles_of(ch)
    assert tiles_back(tiles) == ch['TILE']
    ref = lean(tiles, depth) if depth else None
    p.add('TILE', tiles, 4096, ref)
    pals = pals_of(ch)
    assert pals_back(pals) == ch['PPAL']
    p.add('PAL', pals, 768)
    for n in STY_OWN:
        p.add(n, pages(ch[n]))
    mbas, mcol, mblk = dmap_parts(gm['DMAP'])
    assert dmap_back(mbas, mcol, mblk) == gm['DMAP']
    p.add('MBAS', mbas, 1024)
    p.add('MCOL', pages(mcol))
    p.add('MBLK', pages(mblk, 4092))
    for n in GMP_PAGED:
        if n in gm:
            p.add(n, pages(gm[n]))
    p.add('SCR', pages(open(find_ci(data_dir, city + '.scr'), 'rb').read()))
    folder = find_ci_opt(data_dir, city) or ''
    names = sorted(os.listdir(folder), key=lambda s: s.lower()) if os.path.isdir(folder) else []
    mis, where = [], []
    for f in names:
        b = open(os.path.join(folder, f), 'rb').read()
        where += [len(mis), len(b)]
        mis += pages(b)
    p.add('MIS', mis or [b''])
    p.add('MISX', pages(struct.pack('<%dI' % len(where), *where)))
    p.add('MISN', pages('\n'.join(names).encode()))
    return p


def pack_shared(data_dir: str) -> Pack:
    ch = sty_chunks('wil', data_dir)
    p = Pack()
    spr = sprites_of(ch)
    back = sprites_back(ch, spr)
    rest = (np.frombuffer(ch['SPRG'], np.uint8) - np.frombuffer(back, np.uint8)).astype(np.uint8)
    assert ((np.frombuffer(back, np.uint8).astype(np.int32) + rest) & 255).astype(np.uint8).tobytes() == ch['SPRG']
    p.add('SPR', spr)
    p.add('SPRR', pages(rest.tobytes()))
    for n in STY_SHARED:
        p.add(n, pages(ch[n]))
    gxt = chunks(open(find_ci(data_dir, 'e.gxt'), 'rb').read(), b'GBLE', (100,))
    p.add('TKEY', pages(gxt['TKEY']))
    p.add('TDAT', pages(gxt['TDAT']))
    return p


class BitWriter:
    __slots__ = ('buf', 'acc', 'nbits')

    def __init__(self):
        self.buf = bytearray()
        self.acc = 0
        self.nbits = 0

    def put(self, val: int, n: int):
        if n <= 0:
            return
        mask = (1 << n) - 1
        self.acc = (self.acc << n) | (val & mask)
        self.nbits += n
        while self.nbits >= 8:
            self.nbits -= 8
            self.buf.append((self.acc >> self.nbits) & 0xFF)
        if self.nbits:
            self.acc &= (1 << self.nbits) - 1

    def put_unary_one(self, zeros: int):
        while zeros >= 16:
            self.put(0, 16)
            zeros -= 16
        self.put(1, zeros + 1)

    def finish(self) -> bytes:
        if self.nbits:
            self.buf.append((self.acc << (8 - self.nbits)) & 0xFF)
            self.acc = 0
            self.nbits = 0
        return bytes(self.buf)


def read_bank(audio_dir: str, stem: str):
    sdt_path = find_ci(audio_dir, stem + '.sdt')
    raw_path = find_ci(audio_dir, stem + '.raw')
    sdt = open(sdt_path, 'rb').read()
    raw = open(raw_path, 'rb').read()
    if len(sdt) < 320 * 24:
        raise ValueError(f"{sdt_path}: expected 320 SDT entries (7680 B), got {len(sdt)} B")
    entries = []
    for i in range(320):
        off, length, rate, disp, loop_s, loop_e = struct.unpack_from('<6i', sdt, 24 * i)
        bits = 8 if (RADIO_FIRST <= i <= RADIO_LAST) else 16
        step = bits // 8
        assert length >= 0 and length % step == 0, (stem, i, length, bits)
        assert loop_s >= 0 and loop_s % step == 0 and loop_e == -1, (stem, i, loop_s, loop_e)
        blob = raw[off:off + length]
        if len(blob) != length:
            raise ValueError(f"{raw_path}: truncated sample {i} at {off}+{length}")
        entries.append((bits, rate, disp, loop_s // step, blob))
    return entries


def split_sample_pages(pcm: np.ndarray, loop: int):
    n = len(pcm)
    out = []
    end0 = loop if loop > 0 else n
    for a in range(0, end0, SMP_PAGE):
        out.append(pcm[a:min(a + SMP_PAGE, end0)])
    if loop > 0:
        for a in range(loop, n, SMP_PAGE):
            out.append(pcm[a:min(a + SMP_PAGE, n)])
    return out


def viterbi_rice_dp(u: np.ndarray):
    m = len(u)
    if m == 0:
        return 5, [0], []
    if int(u.max()) >= (1 << EB):
        return None
    bounds = [(0, min(SMP_PART - 1, m))]
    pos = SMP_PART - 1
    while pos < m:
        nxt = min(pos + SMP_PART, m)
        bounds.append((pos, nxt))
        pos = nxt

    q = u[:, None] >> _KS[None, :]
    sample_bits = np.where(q < QE, q + (1 + _KS[None, :]), QE + EB)
    p_n = len(bounds)
    part_cost = np.empty((p_n, MAX_K + 1), dtype=np.int32)
    for pi, (a, b) in enumerate(bounds):
        part_cost[pi] = sample_bits[a:b].sum(axis=0)

    dp = part_cost[0] + 5
    back = np.zeros((p_n, MAX_K + 1), dtype=np.int32)
    for pi in range(1, p_n):
        scores = dp[:, None] + TRANS_BITS
        best_prev = scores.argmin(axis=0)
        back[pi] = best_prev
        dp = scores[best_prev, _KS] + part_cost[pi]

    last_k = int(dp.argmin())
    total_bits = int(dp[last_k])
    ks = [0] * p_n
    ks[-1] = last_k
    for pi in range(p_n - 1, 0, -1):
        ks[pi - 1] = int(back[pi, ks[pi]])
    return total_bits, ks, bounds


def pack_pred_page(x0: int, kind: int, header_extra, u: np.ndarray, ks, bounds) -> bytes:
    bw = BitWriter()
    bw.put(x0 & 0xFFFF, 16)
    bw.put(kind, 2)
    for val, nbits in header_extra:
        bw.put(val, nbits)
    bw.put(ks[0], 5)
    for pi, (a, b) in enumerate(bounds):
        k = ks[pi]
        if pi > 0:
            dk = k - ks[pi - 1]
            z = 2 * dk if dk > 0 else (-2 * dk - 1 if dk < 0 else 0)
            bw.put_unary_one(z)
        mask = (1 << k) - 1
        for val in u[a:b].tolist():
            q = val >> k
            if q < QE:
                bw.put_unary_one(q)
                if k:
                    bw.put(val & mask, k)
            else:
                bw.put(0, QE)
                bw.put(val, EB)
    return bw.finish()


def pack_verbatim_page(x: np.ndarray) -> bytes:
    x0 = int(x[0])
    if len(x) == 1:
        bw = BitWriter()
        bw.put(x0 & 0xFFFF, 16)
        bw.put(0, 2)
        return bw.finish()
    rest = x[1:]
    lo, hi = int(rest.min()), int(rest.max())
    width = 1
    while width < 16 and (lo < -(1 << (width - 1)) or hi >= (1 << (width - 1))):
        width += 1
    bw = BitWriter()
    bw.put(x0 & 0xFFFF, 16)
    bw.put(3, 2)
    bw.put(width - 1, 4)
    for v in rest.tolist():
        bw.put(v, width)
    return bw.finish()


def needed_prec(taps: np.ndarray) -> int:
    lo, hi = int(taps.min()), int(taps.max())
    for p in range(1, 17):
        if lo >= -(1 << (p - 1)) and hi < (1 << (p - 1)):
            return p
    return 17


def encode_page(x_i16: np.ndarray, max_order: int = 32, pair_penalty_bits: float = 12.0) -> bytes:
    x = x_i16.astype(np.int64)
    n = len(x)
    x0 = int(x[0])

    if n == 1 or np.all(x == x0):
        bw = BitWriter()
        bw.put(x0 & 0xFFFF, 16)
        bw.put(0, 2)
        return bw.finish()

    best_bytes = pack_verbatim_page(x)
    best_score = float(len(best_bytes) * 8)

    max_lag = max(3, min(SMP_HIST, max_order))
    padded = np.empty(max_lag + n, dtype=np.int64)
    padded[:max_lag] = x0
    padded[max_lag:] = x
    y = x[1:]
    m = n - 1
    H = np.empty((m, max_lag), dtype=np.int64)
    for lag in range(1, max_lag + 1):
        H[:, lag - 1] = padded[max_lag + 1 - lag:max_lag + n - lag]

    def try_candidate(kind: int, order: int, shift: int, taps: np.ndarray, header_extra, hdr_bits: int):
        nonlocal best_bytes, best_score
        if order == 0:
            res = y
        else:
            pred = (H[:, :order] @ taps) >> shift
            res = y - pred
        u = np.where(res >= 0, res << 1, (-res << 1) - 1)
        dp_res = viterbi_rice_dp(u)
        if dp_res is None:
            return
        rice_bits, ks, bounds = dp_res
        raw_bits = 18 + hdr_bits + rice_bits
        byte_bits = (raw_bits + 7) & ~7
        pairs = (order + 1) >> 1
        score = byte_bits + pair_penalty_bits * pairs
        if score < best_score and (byte_bits >> 3) <= 2072:
            coded = pack_pred_page(x0, kind, header_extra, u, ks, bounds)
            if len(coded) <= 2072:
                best_bytes = coded
                best_score = score

    for fo in range(4):
        try_candidate(1, fo, 0, FIXED_TAPS[fo], [(fo, 2)], 2)

    if m >= 8 and max_order >= 2:
        Hf = H[:, :max_order].astype(np.float64)
        yf = y.astype(np.float64)
        G = Hf.T @ Hf
        rhs = Hf.T @ yf
        diag_eps = max(1.0, float(np.trace(G)) * 1e-9 / max_order)

        cand_orders = sorted({
            o for o in (1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32)
            if o <= max_order and o <= m
        })
        for o in cand_orders:
            Go = G[:o, :o].copy()
            Go[np.arange(o), np.arange(o)] += diag_eps
            try:
                cf = np.linalg.solve(Go, rhs[:o])
            except np.linalg.LinAlgError:
                continue
            max_abs = float(np.max(np.abs(cf)))
            if not np.isfinite(max_abs) or max_abs <= 1e-6 or max_abs > 512.0:
                continue

            shifts_seen = set()
            cand_shifts = []
            for target_bits in (4, 5, 6, 7, 8, 9, 10):
                max_mag = (1 << (target_bits - 1)) - 1
                sh = int(np.floor(np.log2(max(max_mag / max_abs, 1e-9))))
                sh = max(0, min(14, sh))
                if sh not in shifts_seen:
                    shifts_seen.add(sh)
                    cand_shifts.append(sh)

            for shift in cand_shifts:
                taps = np.rint(cf * (1 << shift)).astype(np.int64)
                if not np.any(taps):
                    continue
                prec = needed_prec(taps)
                if prec > 15:
                    continue

                pred_raw = H[:, :o] @ taps
                best_l1 = int(np.abs(y - (pred_raw >> shift)).sum())
                lo_lim, hi_lim = -(1 << (prec - 1)), (1 << (prec - 1)) - 1
                for ti in range(min(4, o)):
                    col = H[:, ti]
                    cur = int(taps[ti])
                    for delta in (-1, 1):
                        cand_t = cur + delta
                        if cand_t < lo_lim or cand_t > hi_lim:
                            continue
                        cand_raw = pred_raw + delta * col
                        l1 = int(np.abs(y - (cand_raw >> shift)).sum())
                        if l1 < best_l1:
                            best_l1 = l1
                            taps[ti] = cand_t
                            pred_raw = cand_raw
                            break

                prec = needed_prec(taps)
                if prec > 15:
                    continue
                hdr_extra = [(o - 1, 5), (prec - 1, 4), (shift, 4)] + [(int(t), prec) for t in taps]
                hdr_bits = 13 + o * prec
                try_candidate(2, o, shift, taps, hdr_extra, hdr_bits)

    return best_bytes


def _encode_sample_worker(args):
    idx, bits, loop, blob, max_order, penalty_bits = args
    if bits == 8:
        pcm = np.frombuffer(blob, dtype=np.uint8).astype(np.int16) - 128
    else:
        pcm = np.frombuffer(blob, dtype='<i2').copy()
    pgs = split_sample_pages(pcm, loop)
    coded_pages = [encode_page(pg, max_order=max_order, pair_penalty_bits=penalty_bits) for pg in pgs]
    return idx, len(pcm), coded_pages


def build_g2sm(audio_dir: str, out_path: str, only_cities=('wil',)) -> dict:
    t0 = time.perf_counter()
    active_banks = tuple(only_cities)
    loaded = {stem: read_bank(audio_dir, stem) for stem in active_banks}

    unique_map = {}
    unique_samples = []
    bank_tables = []

    for stem in BANKS:
        entries = loaded[stem] if stem in loaded else loaded[active_banks[0]]
        b_tab = []
        for bits, rate, disp, loop, blob in entries:
            key = (bits, rate, disp, loop, blob)
            sid = unique_map.get(key)
            if sid is None:
                sid = len(unique_samples)
                unique_map[key] = sid
                unique_samples.append(key)
            b_tab.append(sid)
        bank_tables.append(b_tab)

    tasks = [(sid, s[0], s[3], s[4], 32, 12.0) for sid, s in enumerate(unique_samples)]
    n_workers = min(os.cpu_count() or 4, 16)
    results = [None] * len(tasks)
    if n_workers > 1:
        with ProcessPoolExecutor(max_workers=n_workers) as ex:
            for sid, nvals, cpages in ex.map(_encode_sample_worker, tasks, chunksize=8):
                results[sid] = (nvals, cpages)
    else:
        for t in tasks:
            sid, nvals, cpages = _encode_sample_worker(t)
            results[sid] = (nvals, cpages)

    n_samples = len(unique_samples)
    n_banks = len(BANKS)
    n_entries = 320
    total_pages = sum(len(r[1]) for r in results)
    if total_pages > 3584:
        raise RuntimeError(f"G2SM page count {total_pages} exceeds 3584")

    off_samples = 36
    off_banks = off_samples + 16 * n_samples
    off_pagetab = off_banks + 2 * n_banks * n_entries
    off_data = off_pagetab + 4 * total_pages
    if off_data > 0x6000:
        raise RuntimeError(f"G2SM header {off_data} B exceeds 24576 B")

    dir_buf = bytearray()
    ptab_buf = bytearray()
    data_buf = bytearray()
    cur_page = 0

    for sid, (bits, rate, disp, loop, _blob) in enumerate(unique_samples):
        nvals, cpages = results[sid]
        npages = len(cpages)
        if npages > 255:
            raise RuntimeError(f"Sample {sid} has {npages} pages (> 255)")
        dir_buf += struct.pack('<IIHBBHH', nvals, loop, cur_page, bits, npages, rate, disp)
        for pg in cpages:
            ptab_buf += struct.pack('<I', off_data + len(data_buf))
            data_buf += pg
        cur_page += npages

    data_buf += b'\x00\x00\x00\x00'
    if len(results[-1][1][-1]) + 4 > 2076:
        raise RuntimeError("Last page + 4 bytes exceeds 2076")

    banks_buf = bytearray()
    for b_tab in bank_tables:
        banks_buf += struct.pack('<320H', *b_tab)

    head = struct.pack(
        '<4sHHHHHHIIIII',
        b'G2SM', 1, SMP_PAGE, n_samples, n_banks, n_entries, 0,
        total_pages, off_samples, off_banks, off_pagetab, off_data
    )
    blob_out = bytes(head + dir_buf + banks_buf + ptab_buf + data_buf)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, 'wb') as f:
        f.write(blob_out)

    return {
        'bytes': len(blob_out),
        'samples': n_samples,
        'pages': total_pages,
        'seconds': time.perf_counter() - t0,
    }


def extract_gtp_slices(shared_gtp_bytes: bytes, city_gtp_bytes: bytes, city: str = 'wil'):
    slices = {}
    for stem, b in (('shared', shared_gtp_bytes), (city, city_gtp_bytes)):
        tab0 = struct.unpack_from('<I', b, 16)[0]
        end = struct.unpack_from('<I', b, tab0)[0]
        slices[f'out/pack/{stem}.head'] = b[:end]
        nk = struct.unpack_from('<I', b, 4)[0]
        kinds = {
            b[8 + 16 * ki:12 + 16 * ki]: struct.unpack_from('<3I', b, 12 + 16 * ki)
            for ki in range(nk)
        }
        if stem == city and b'PAL ' in kinds:
            ku, kt, _ = kinds[b'PAL ']
            a0 = struct.unpack_from('<I', b, kt)[0]
            a1 = struct.unpack_from('<I', b, kt + 4 * ku)[0]
            slices[f'out/pack/{city}.pal'] = b[a0:a1]
        if stem == 'shared' and b'SPR ' in kinds and b'SPRX' in kinds:
            def dec(kn, idx):
                ku, kt, kf = kinds[kn]
                a0, a1 = struct.unpack_from('<2I', b, kt + 4 * idx)
                hd = b[a0]
                raw = kf if kf else (b[a0 + 1] | (b[a0 + 2] << 8) | (b[a0 + 3] << 16))
                p = a0 + (1 if kf else 4)
                return b[p:p + raw] if (hd & 4) else (zlib.decompress(b[p:a1], -15) if raw else b'')

            sprx = b''.join(dec(b'SPRX', i) for i in range(kinds[b'SPRX'][0]))
            ku = kinds[b'SPR '][0]
            box = bytearray(4 * ku)
            canon = {}
            for i in range(ku):
                ptr, w, h, _ = struct.unpack_from('<IBBH', sprx, 8 * i)
                key = (ptr, w, h)
                if key in canon:
                    f = canon[key]
                    box[4 * i:4 * i + 4] = box[4 * f:4 * f + 4]
                    continue
                canon[key] = i
                px = dec(b'SPR ', i)
                if not px or not w or not h:
                    continue
                x0, x1, y0, y1 = w, 0, h, 0
                for y in range(h):
                    row = px[y * w:(y + 1) * w]
                    if any(row):
                        if y < y0:
                            y0 = y
                        y1 = y
                        a = next(j for j, v in enumerate(row) if v)
                        c = w - 1 - next(j for j, v in enumerate(reversed(row)) if v)
                        if a < x0:
                            x0 = a
                        if c > x1:
                            x1 = c
                if y0 < h:
                    box[4 * i:4 * i + 4] = bytes((x0, y0, x1 - x0 + 1, y1 - y0 + 1))
            slices['out/pack/shared.box'] = bytes(box)
    return slices


def build_flash_pack(data_dir: str, out_dir: str, out_flash_path: str, city: str = 'wil') -> dict:
    pack_dir = os.path.join(out_dir, 'pack')
    entries = []

    for rel_dir, fname, canon in (
        (data_dir, f'{city}.gmp', f'data/{city}.gmp'),
        (data_dir, 'e.gxt', 'data/e.gxt'),
        (data_dir, 'nyc.gci', 'data/nyc.gci'),
        (data_dir, 'test1.seq', 'data/test1.seq'),
        (data_dir, f'{city}.scr', f'data/{city}.scr'),
    ):
        entries.append((canon, open(find_ci(rel_dir, fname), 'rb').read()))

    mis_folder = find_ci(data_dir, city)
    for fn in sorted(os.listdir(mis_folder), key=lambda s: s.lower()):
        if fn.lower().endswith('.scr'):
            entries.append((f'data/{city}/{fn}', open(os.path.join(mis_folder, fn), 'rb').read()))

    gtc_path = os.path.join(out_dir, f'{city}_pk.gtc')
    entries.append((f'out/{city}_pk.gtc', open(gtc_path, 'rb').read()))

    smp_path = os.path.join(pack_dir, 'wil_samples.g2sm')
    with open(smp_path, 'rb') as sf:
        sh_hdr = sf.read(64)
        sh_end = struct.unpack_from('<I', sh_hdr, 32)[0]
        sf.seek(0)
        entries.append(('out/pack/samples.head', sf.read(sh_end)))

    shared_bytes = open(os.path.join(pack_dir, 'shared.gtp'), 'rb').read()
    city_bytes = open(os.path.join(pack_dir, f'{city}.gtp'), 'rb').read()
    gtp_slices = extract_gtp_slices(shared_bytes, city_bytes, city=city)
    for key in ('out/pack/shared.head', 'out/pack/shared.box', f'out/pack/{city}.head', f'out/pack/{city}.pal'):
        entries.append((key, gtp_slices[key]))

    nfiles = len(entries)
    dir_start = 32
    data_start = (dir_start + nfiles * 72 + 3) & ~3

    dir_buf = bytearray()
    payload_buf = bytearray(b'\x00' * (data_start - (dir_start + nfiles * 72)))

    for name, blob in entries:
        nb = name.encode('ascii')
        if len(nb) >= 64:
            raise ValueError(f"Flash entry name too long ({len(nb)} >= 64): {name}")
        cur_off = dir_start + nfiles * 72 + len(payload_buf)
        assert (cur_off & 3) == 0
        dir_buf += nb + b'\x00' * (64 - len(nb)) + struct.pack('<II', cur_off, len(blob))
        payload_buf += blob
        pad4 = (-len(payload_buf)) & 3
        if pad4:
            payload_buf += b'\x00' * pad4

    raw_total = 32 + len(dir_buf) + len(payload_buf)
    total_bytes = (raw_total + PAGE_ALIGN - 1) & ~(PAGE_ALIGN - 1)
    if total_bytes > raw_total:
        payload_buf += b'\xFF' * (total_bytes - raw_total)

    tail_from_16 = struct.pack('<IIII', nfiles, 0, 0, 0) + bytes(dir_buf) + bytes(payload_buf)
    assert 16 + len(tail_from_16) == total_bytes
    crc = zlib.crc32(tail_from_16) & 0xFFFFFFFF
    header_0_16 = struct.pack('<4sIII', G2FP_MAGIC, G2FP_VERSION, total_bytes, crc)
    full_blob = header_0_16 + tail_from_16

    os.makedirs(os.path.dirname(os.path.abspath(out_flash_path)), exist_ok=True)
    with open(out_flash_path, 'wb') as f:
        f.write(full_blob)

    return {'bytes': total_bytes, 'files': nfiles, 'crc32': crc}


def find_ffmpeg(explicit=None) -> str:
    if explicit and os.path.isfile(explicit):
        return explicit
    w = shutil.which('ffmpeg')
    if w:
        return w
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA', '')
        pats = [
            os.path.join(local, 'Microsoft', 'WinGet', 'Packages', '*FFmpeg*', '**', 'ffmpeg.exe'),
            r'C:\ProgramData\chocolatey\bin\ffmpeg.exe',
            r'C:\ffmpeg\bin\ffmpeg.exe',
        ]
        for pat in pats:
            hits = glob.glob(pat, recursive=True)
            if hits:
                return hits[0]
    raise FileNotFoundError(
        "FFmpeg not found. Install imageio-ffmpeg ('pip install imageio-ffmpeg') or add ffmpeg to PATH."
    )


def probe_fps(ffmpeg_exe: str, bik_path: str):
    ffprobe = os.path.join(os.path.dirname(ffmpeg_exe), 'ffprobe' + ('.exe' if os.name == 'nt' else ''))
    if os.path.isfile(ffprobe):
        r = subprocess.run(
            [ffprobe, '-v', 'error', '-select_streams', 'v:0',
             '-show_entries', 'stream=r_frame_rate', '-of', 'json', bik_path],
            capture_output=True, text=True
        )
        if r.returncode == 0:
            data = json.loads(r.stdout)
            rate = data['streams'][0]['r_frame_rate']
            num, den = (int(x) for x in rate.split('/'))
            if num > 0 and den > 0:
                return num, den
    return 1873, 125


def deflate_raw(data: bytes) -> bytes:
    c = zlib.compressobj(6, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush()


def pred_avg64(plane: np.ndarray) -> np.ndarray:
    out = np.empty_like(plane)
    out[0, 0] = plane[0, 0]
    out[0, 1:] = (plane[0, 1:] - plane[0, :-1]) & 63
    out[1:, 0] = (plane[1:, 0] - plane[:-1, 0]) & 63
    out[1:, 1:] = (plane[1:, 1:] - ((plane[1:, :-1] + plane[:-1, 1:]) >> 1)) & 63
    return out


def pack_raw18(r6: np.ndarray, g6: np.ndarray, b6: np.ndarray) -> bytes:
    vals = np.stack([r6, g6, b6], axis=-1).ravel().astype(np.uint8).reshape(-1, 4)
    b0 = vals[:, 0] | ((vals[:, 1] & 3) << 6)
    b1 = (vals[:, 1] >> 2) | ((vals[:, 2] & 15) << 4)
    b2 = (vals[:, 2] >> 4) | (vals[:, 3] << 2)
    return np.stack([b0, b1, b2], axis=-1).astype(np.uint8).tobytes()


def _encode_band_v2(args):
    r6, g6, b6, co, cg, prev_band = args
    if prev_band is not None:
        pg, pco, pcg = prev_band
        if np.array_equal(g6, pg) and np.array_equal(co, pco) and np.array_equal(cg, pcg):
            return 0, 0, b''

    b_intra = np.concatenate([
        pred_avg64(g6).ravel(), pred_avg64(co).ravel(), pred_avg64(cg).ravel()
    ]).astype(np.uint8).tobytes()
    c_intra = deflate_raw(b_intra)
    best_mode, best_blob = 1, c_intra

    if prev_band is not None:
        pg, pco, pcg = prev_band
        dg = (g6 - pg) & 63
        dco = (co - pco) & 63
        dcg = (cg - pcg) & 63

        b_td = np.concatenate([dg.ravel(), dco.ravel(), dcg.ravel()]).astype(np.uint8).tobytes()
        c_td = deflate_raw(b_td)
        if len(c_td) < len(best_blob):
            best_mode, best_blob = 0, c_td

        dg2 = np.empty_like(dg); dg2[:, 0] = dg[:, 0]; dg2[:, 1:] = (dg[:, 1:] - dg[:, :-1]) & 63
        dco2 = np.empty_like(dco); dco2[:, 0] = dco[:, 0]; dco2[:, 1:] = (dco[:, 1:] - dco[:, :-1]) & 63
        dcg2 = np.empty_like(dcg); dcg2[:, 0] = dcg[:, 0]; dcg2[:, 1:] = (dcg[:, 1:] - dcg[:, :-1]) & 63
        b_tds = np.concatenate([dg2.ravel(), dco2.ravel(), dcg2.ravel()]).astype(np.uint8).tobytes()
        c_tds = deflate_raw(b_tds)
        if len(c_tds) < len(best_blob):
            best_mode, best_blob = 2, c_tds

    if len(best_blob) >= RAW18_BYTES:
        return 1, 3, pack_raw18(r6, g6, b6)
    return 1, best_mode, best_blob


def yuv420_to_ips_rgb666(Y: np.ndarray, U: np.ndarray, V: np.ndarray):
    Y_pairs = Y.reshape(VID_H, 2, VID_SRC_W)
    row_max = Y_pairs.max(axis=(1, 2))
    uv_dev = np.maximum(np.abs(U.astype(np.int16) - 128).max(axis=1), np.abs(V.astype(np.int16) - 128).max(axis=1))
    is_matte = (row_max <= 24) & (uv_dev <= 6)
    top_m = 0
    while top_m < 32 and is_matte[top_m]:
        top_m += 1
    bot_m = 0
    while bot_m < 32 and is_matte[VID_H - 1 - bot_m]:
        bot_m += 1
    if top_m > 1:
        top_m -= 1
    if bot_m > 1:
        bot_m -= 1

    Uf = (U.astype(np.float32) - 128.0) * (255.0 / 224.0)
    Vf = (V.astype(np.float32) - 128.0) * (255.0 / 224.0)
    Up = np.pad(Uf, ((0, 0), (1, 1)), mode='edge')
    Vp = np.pad(Vf, ((0, 0), (1, 1)), mode='edge')
    U640 = np.empty((VID_H, VID_SRC_W), dtype=np.float32)
    V640 = np.empty((VID_H, VID_SRC_W), dtype=np.float32)
    U640[:, 0::2] = 0.75 * Up[:, 1:-1] + 0.25 * Up[:, :-2]
    U640[:, 1::2] = 0.75 * Up[:, 1:-1] + 0.25 * Up[:, 2:]
    V640[:, 0::2] = 0.75 * Vp[:, 1:-1] + 0.25 * Vp[:, :-2]
    V640[:, 1::2] = 0.75 * Vp[:, 1:-1] + 0.25 * Vp[:, 2:]

    Yf = (Y.astype(np.float32) - 16.0) * (255.0 / 219.0)
    U480 = np.repeat(U640, 2, axis=0)
    V480 = np.repeat(V640, 2, axis=0)

    R8 = np.clip(Yf + 1.402 * V480 + 0.5, 0, 255).astype(np.uint8)
    G8 = np.clip(Yf - 0.344136 * U480 - 0.714136 * V480 + 0.5, 0, 255).astype(np.uint8)
    B8 = np.clip(Yf + 1.772 * U480 + 0.5, 0, 255).astype(np.uint8)

    RL = SRGB_TO_LIN[R8].reshape(VID_H, 2, VID_SRC_W).mean(axis=1)
    GL = SRGB_TO_LIN[G8].reshape(VID_H, 2, VID_SRC_W).mean(axis=1)
    BL = SRGB_TO_LIN[B8].reshape(VID_H, 2, VID_SRC_W).mean(axis=1)

    RL_pad = np.pad(RL, ((0, 0), (1, 0)), mode='edge')
    BL_pad = np.pad(BL, ((0, 0), (0, 1)), mode='edge')
    r_idx = np.clip(((2.0 * RL_pad[:, 0:VID_SRC_W:2] + 3.0 * RL[:, 0:VID_SRC_W:2] + RL[:, 1:VID_SRC_W:2]) * (4096.0 / 6.0) + 0.5).astype(np.int32), 0, 4096)
    g_idx = np.clip(((GL[:, 0:VID_SRC_W:2] + GL[:, 1:VID_SRC_W:2]) * (4096.0 / 2.0) + 0.5).astype(np.int32), 0, 4096)
    b_idx = np.clip(((BL[:, 0:VID_SRC_W:2] + 3.0 * BL[:, 1:VID_SRC_W:2] + 2.0 * BL_pad[:, 2:VID_SRC_W + 2:2]) * (4096.0 / 6.0) + 0.5).astype(np.int32), 0, 4096)

    r6 = np.clip(np.floor(LIN_TO_SRGB63[r_idx] + DITHER_63), 0, 63).astype(np.int16)
    g6 = np.clip(np.floor(LIN_TO_SRGB63[g_idx] + DITHER_63), 0, 63).astype(np.int16)
    b6 = np.clip(np.floor(LIN_TO_SRGB63[b_idx] + DITHER_63), 0, 63).astype(np.int16)

    if top_m > 0:
        r6[:top_m] = 0; g6[:top_m] = 0; b6[:top_m] = 0
    if bot_m > 0:
        r6[VID_H - bot_m:] = 0; g6[VID_H - bot_m:] = 0; b6[VID_H - bot_m:] = 0
    return r6, g6, b6


def convert_intro(bik_path: str, out_path: str, ffmpeg_exe: str = None) -> dict:
    t0 = time.perf_counter()
    ff = find_ffmpeg(ffmpeg_exe)
    fps_num, fps_den = probe_fps(ff, bik_path)

    aud_cmd = [
        ff, '-v', 'error', '-i', bik_path,
        '-vn', '-ac', '2', '-ar', str(AUDIO_RATE), '-f', 's16le', '-'
    ]
    aud_raw = subprocess.run(aud_cmd, capture_output=True, check=True).stdout
    total_aud_frames = len(aud_raw) // 4

    vid_cmd = [
        ff, '-v', 'error', '-i', bik_path,
        '-an', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'
    ]
    y_bytes = VID_SRC_W * VID_SRC_H
    uv_bytes = VID_W * VID_H
    frame_yuv_bytes = y_bytes + 2 * uv_bytes
    proc = subprocess.Popen(vid_cmd, stdout=subprocess.PIPE, bufsize=frame_yuv_bytes * 4)

    prev_Y = prev_U = prev_V = None
    prev_bands = None
    encoded_frames = []

    pool = ThreadPoolExecutor(max_workers=min(os.cpu_count() or 4, 15))
    try:
        f_idx = 0
        while True:
            buf = proc.stdout.read(frame_yuv_bytes)
            if len(buf) < frame_yuv_bytes:
                break
            raw = np.frombuffer(buf, dtype=np.uint8)
            Y_raw = raw[:y_bytes].reshape(VID_SRC_H, VID_SRC_W)
            U_raw = raw[y_bytes:y_bytes + uv_bytes].reshape(VID_H, VID_W)
            V_raw = raw[y_bytes + uv_bytes:].reshape(VID_H, VID_W)

            if prev_Y is not None:
                dy = Y_raw.astype(np.int16) - prev_Y.astype(np.int16)
                blk_mean = np.abs(dy.reshape(VID_SRC_H // 8, 8, VID_SRC_W // 8, 8).mean(axis=(1, 3)))
                fade_y = np.repeat(np.repeat(blk_mean > 0.6, 8, axis=0), 8, axis=1)
                still_y = (np.abs(dy) <= 2) & (~fade_y)
                Y = np.where(still_y, prev_Y, Y_raw)

                fade_uv = np.repeat(np.repeat(blk_mean > 0.6, 4, axis=0), 4, axis=1)
                du = U_raw.astype(np.int16) - prev_U.astype(np.int16)
                dv = V_raw.astype(np.int16) - prev_V.astype(np.int16)
                U = np.where((np.abs(du) <= 1) & (~fade_uv), prev_U, U_raw)
                V = np.where((np.abs(dv) <= 1) & (~fade_uv), prev_V, V_raw)
            else:
                Y, U, V = Y_raw, U_raw, V_raw
            prev_Y, prev_U, prev_V = Y, U, V

            r6, g6, b6 = yuv420_to_ips_rgb666(Y, U, V)
            co = (r6 - g6) & 63
            cg = (b6 - g6) & 63

            band_tasks = []
            cur_bands = []
            for bi in range(NBANDS):
                y0, y1 = bi * BAND_H, (bi + 1) * BAND_H
                gb, cob, cgb = g6[y0:y1], co[y0:y1], cg[y0:y1]
                cur_bands.append((gb, cob, cgb))
                pb = None if prev_bands is None else prev_bands[bi]
                band_tasks.append((r6[y0:y1], gb, b6[y0:y1], cob, cgb, pb))

            band_res = list(pool.map(_encode_band_v2, band_tasks))
            present_mask = 0
            mode_lo = 0
            mode_hi = 0
            band_lens = []
            v_parts = []
            for bi, (pres, mode, payload) in enumerate(band_res):
                if pres:
                    present_mask |= (1 << bi)
                    if mode & 1:
                        mode_lo |= (1 << bi)
                    if mode & 2:
                        mode_hi |= (1 << bi)
                band_lens.append(len(payload))
                if payload:
                    v_parts.append(payload)

            a0 = (f_idx * AUDIO_RATE * fps_den + (fps_num // 2)) // fps_num
            a1 = ((f_idx + 1) * AUDIO_RATE * fps_den + (fps_num // 2)) // fps_num
            a0_clamped = min(a0, total_aud_frames)
            a1_clamped = min(a1, total_aud_frames)
            aud_samples = a1 - a0
            aud_slice = aud_raw[a0_clamped * 4:a1_clamped * 4]
            if len(aud_slice) < aud_samples * 4:
                aud_slice = aud_slice + b'\x00' * (aud_samples * 4 - len(aud_slice))

            encoded_frames.append((
                aud_samples, present_mask, mode_lo, mode_hi,
                band_lens, aud_slice, b''.join(v_parts)
            ))
            prev_bands = cur_bands
            f_idx += 1
    finally:
        pool.shutdown(wait=True)
        proc.stdout.close()
        proc.wait()

    if not encoded_frames:
        raise RuntimeError(f"No video frames decoded from {bik_path}")

    rec_sizes = []
    for aud_samples, _pm, _ml, _mh, _bl, aud_blob, vid_blob in encoded_frames:
        raw_len = 48 + len(aud_blob) + len(vid_blob) + 4
        rec_sizes.append((raw_len + SECTOR - 1) & ~(SECTOR - 1))

    max_rec = max(rec_sizes)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    total_bytes = SECTOR + sum(rec_sizes)

    with open(out_path, 'wb') as out:
        hdr = struct.pack(
            '<4sHHHHIIIIII',
            b'G2MV', G2MV_VERSION, VID_W, VID_H, NBANDS,
            len(encoded_frames), fps_num, fps_den, AUDIO_RATE,
            max_rec, rec_sizes[0]
        )
        out.write(hdr + b'\x00' * (SECTOR - len(hdr)))

        for idx, (aud_samples, pm, ml, mh, blens, aud_blob, vid_blob) in enumerate(encoded_frames):
            cur_sz = rec_sizes[idx]
            nxt_sz = rec_sizes[idx + 1] if idx + 1 < len(encoded_frames) else 0
            fhdr = struct.pack('<IHHHH15HHI', cur_sz, aud_samples, pm, ml, mh, *blens, 0, nxt_sz)
            assert len(fhdr) == 48
            written = 48 + len(aud_blob) + len(vid_blob)
            pad = cur_sz - written
            assert pad >= 4
            out.write(fhdr)
            out.write(aud_blob)
            out.write(vid_blob)
            out.write(b'\x00' * pad)

    return {
        'frames': len(encoded_frames),
        'bytes': total_bytes,
        'seconds': time.perf_counter() - t0,
    }


def resolve_data_dir(src_path: str) -> str:
    src = os.path.abspath(src_path)
    if not os.path.isdir(src):
        raise FileNotFoundError(f"Input directory does not exist: {src}")
    if find_ci_opt(src, 'wil.sty') and find_ci_opt(src, 'wil.gmp'):
        return src
    sub = find_ci_opt(src, 'data')
    if sub and os.path.isdir(sub) and find_ci_opt(sub, 'wil.sty'):
        return sub
    raise FileNotFoundError(
        f"Could not find GTA 2 'data' folder (wil.sty, wil.gmp) inside: {src}\n"
        "Point convert.py to your GTA 2 installation folder (e.g. C:\\GTA2)."
    )


def validate_install(data_dir: str):
    missing = [f for f in REQUIRED_DATA_FILES if not find_ci_opt(data_dir, f)]
    wil_dir = find_ci_opt(data_dir, 'wil')
    if not wil_dir or not os.path.isdir(wil_dir):
        missing.append('wil/ (mission scripts folder)')
    aud_dir = find_ci_opt(data_dir, 'Audio')
    if not aud_dir or not find_ci_opt(aud_dir, 'wil.sdt') or not find_ci_opt(aud_dir, 'wil.raw'):
        missing.append('Audio/WIL.SDT + Audio/WIL.RAW')
    if missing:
        raise FileNotFoundError(
            "Incomplete GTA 2 data folder. Missing required files:\n  - " + "\n  - ".join(missing)
        )


def copy_file_writable(src_file: str, dst_file: str):
    if os.path.isfile(dst_file):
        os.chmod(dst_file, 0o666)
    shutil.copyfile(src_file, dst_file)


def copy_matching_files(src_dir: str, dst_dir: str, ext_lower: str) -> tuple[int, int]:
    if not src_dir or not os.path.isdir(src_dir):
        return 0, 0
    os.makedirs(dst_dir, exist_ok=True)
    count = 0
    total_b = 0
    for fn in sorted(os.listdir(src_dir), key=lambda s: s.lower()):
        if fn.lower().endswith(ext_lower):
            sp = os.path.join(src_dir, fn)
            if os.path.isfile(sp):
                dp = os.path.join(dst_dir, fn)
                copy_file_writable(sp, dp)
                count += 1
                total_b += os.path.getsize(dp)
    return count, total_b


def strip_tc_prefix(norm_path: str) -> str:
    parts = norm_path.lstrip('/').split('/', 1)
    if parts[0].startswith('arm-gnu-toolchain-'):
        return parts[1] if len(parts) > 1 else ''
    return norm_path.lstrip('/')


def win_long_path(p: str) -> str:
    ap = os.path.abspath(p)
    if os.name == 'nt' and not ap.startswith('\\\\?\\'):
        if ap.startswith('\\\\'):
            return '\\\\?\\UNC\\' + ap[2:]
        return '\\\\?\\' + ap
    return ap


def select_toolchain_archive() -> tuple[str, str]:
    arch = platform.machine().lower()
    if sys.platform == 'win32':
        return ARM_TC_ARCHIVES['win32_x64']
    if sys.platform == 'darwin':
        if 'arm' in arch or 'aarch64' in arch:
            return ARM_TC_ARCHIVES['darwin_arm64']
        return ARM_TC_ARCHIVES['darwin_x64']
    if sys.platform.startswith('linux'):
        if 'aarch64' in arch or 'arm64' in arch:
            return ARM_TC_ARCHIVES['linux_arm64']
        return ARM_TC_ARCHIVES['linux_x64']
    raise RuntimeError(f"Unsupported host platform {sys.platform} ({arch}); pass --toolchain <bin-dir>.")


def ensure_toolchain(cache_dir: str, explicit_dir: str = None) -> str:
    exe_ext = '.exe' if os.name == 'nt' else ''
    gxx_name = 'arm-none-eabi-g++' + exe_ext
    if explicit_dir:
        for cand in (explicit_dir, os.path.join(explicit_dir, 'bin')):
            if os.path.isfile(os.path.join(cand, gxx_name)):
                return os.path.abspath(cand)
        raise FileNotFoundError(f"Could not find {gxx_name} inside --toolchain path: {explicit_dir}")

    tc_dir = os.path.join(cache_dir, 'tc')
    bin_dir = os.path.join(tc_dir, 'bin')
    ready_flag = os.path.join(tc_dir, '.ready')
    if os.path.isfile(ready_flag) and os.path.isfile(os.path.join(bin_dir, gxx_name)):
        return bin_dir

    fname, exp_sha = select_toolchain_archive()
    os.makedirs(cache_dir, exist_ok=True)
    arc_path = os.path.join(cache_dir, fname)
    need_dl = True
    if os.path.isfile(arc_path):
        h0 = hashlib.sha256()
        with open(arc_path, 'rb') as f:
            while True:
                blk = f.read(1048576)
                if not blk:
                    break
                h0.update(blk)
        if h0.hexdigest().lower() == exp_sha:
            need_dl = False
        else:
            os.remove(arc_path)

    if need_dl:
        url = ARM_TC_BASE + fname
        part_path = arc_path + '.part'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        h = hashlib.sha256()
        got = 0
        with urllib.request.urlopen(req, timeout=60) as resp, open(part_path, 'wb') as out:
            total = int(resp.headers.get('Content-Length') or 0)
            while True:
                blk = resp.read(1048576)
                if not blk:
                    break
                out.write(blk)
                h.update(blk)
                got += len(blk)
                if total > 0:
                    sys.stdout.write(
                        f"\r      Downloading Arm GNU Toolchain 14.2.Rel1: "
                        f"{got / 1048576:.1f} / {total / 1048576:.1f} MB"
                    )
                else:
                    sys.stdout.write(f"\r      Downloading Arm GNU Toolchain 14.2.Rel1: {got / 1048576:.1f} MB")
                sys.stdout.flush()
        sys.stdout.write('\n')
        if h.hexdigest().lower() != exp_sha:
            os.remove(part_path)
            raise RuntimeError(f"SHA-256 mismatch on downloaded toolchain archive {fname}")
        os.replace(part_path, arc_path)

    print("      Extracting portable Arm GNU Toolchain...")
    tc_tmp = os.path.join(cache_dir, 'tc_tmp')
    if os.path.exists(win_long_path(tc_tmp)):
        shutil.rmtree(win_long_path(tc_tmp))
    if os.path.exists(win_long_path(tc_dir)):
        shutil.rmtree(win_long_path(tc_dir))
    os.makedirs(win_long_path(tc_tmp), exist_ok=True)

    if fname.endswith('.zip'):
        with zipfile.ZipFile(arc_path, 'r') as zf:
            for info in zf.infolist():
                rel = strip_tc_prefix(info.filename.replace('\\', '/'))
                if not rel:
                    continue
                dst = win_long_path(os.path.join(tc_tmp, rel.replace('/', os.sep)))
                if rel.endswith('/'):
                    os.makedirs(dst, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with zf.open(info, 'r') as src_f, open(dst, 'wb') as dst_f:
                        shutil.copyfileobj(src_f, dst_f, 262144)
    else:
        with tarfile.open(arc_path, 'r:xz') as tf:
            for member in tf:
                rel = strip_tc_prefix(member.name)
                if not rel:
                    continue
                dst = os.path.join(tc_tmp, rel)
                if member.isdir():
                    os.makedirs(dst, exist_ok=True)
                elif member.issym():
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    if os.path.lexists(dst):
                        os.remove(dst)
                    os.symlink(member.linkname, dst)
                elif member.islnk():
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    lrel = strip_tc_prefix(member.linkname)
                    if os.path.lexists(dst):
                        os.remove(dst)
                    os.link(os.path.join(tc_tmp, lrel), dst)
                elif member.isfile():
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    fobj = tf.extractfile(member)
                    with open(dst, 'wb') as dst_f:
                        shutil.copyfileobj(fobj, dst_f, 262144)
                    os.chmod(dst, member.mode & 0o777)

    os.replace(win_long_path(tc_tmp), win_long_path(tc_dir))
    with open(ready_flag, 'w', encoding='utf-8') as rf:
        rf.write('ok\n')
    if os.path.isfile(arc_path):
        os.remove(arc_path)
    return bin_dir


def find_git() -> str:
    w = shutil.which('git')
    if w:
        return w
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA', '')
        for cand in (
            r'C:\Program Files\Git\cmd\git.exe',
            r'C:\Program Files (x86)\Git\cmd\git.exe',
            os.path.join(local, 'Programs', 'Git', 'cmd', 'git.exe'),
        ):
            if os.path.isfile(cand):
                return cand
    raise FileNotFoundError("Git not found. Install Git (https://git-scm.com) or pass --gta2-re <path>.")


def ensure_gta2_re(cache_dir: str, repo_url: str, commit: str, explicit_dir: str = None) -> str:
    if explicit_dir:
        ap = os.path.abspath(explicit_dir)
        if not os.path.isdir(os.path.join(ap, 'Source')):
            raise FileNotFoundError(f"--gta2-re directory does not contain Source/: {ap}")
        return ap

    re_dir = os.path.join(cache_dir, 'gta2_re')
    git_exe = find_git()
    if os.path.isdir(os.path.join(re_dir, '.git')) and os.path.isdir(os.path.join(re_dir, 'Source')):
        r = subprocess.run([git_exe, '-C', re_dir, 'rev-parse', 'HEAD'], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip().lower() == commit.lower():
            return re_dir

    if os.path.exists(win_long_path(re_dir)):
        def _onerror(func, p, _exc):
            os.chmod(p, 0o666)
            func(p)
        shutil.rmtree(win_long_path(re_dir), onerror=_onerror)
    os.makedirs(re_dir, exist_ok=True)

    print(f"      Cloning {repo_url} @ {commit[:8]}...")
    subprocess.run([git_exe, 'init', '-q', re_dir], check=True)
    subprocess.run([git_exe, '-C', re_dir, 'remote', 'add', 'origin', repo_url], check=True)
    subprocess.run([git_exe, '-C', re_dir, 'fetch', '-q', '--depth', '1', 'origin', commit], check=True)
    subprocess.run(
        [git_exe, '-C', re_dir, '-c', 'core.autocrlf=false', 'checkout', '-q', '--force', 'FETCH_HEAD'],
        check=True,
    )
    return re_dir


def pack_rp2350_uf2(bin_bytes: bytes, art_bytes: bytes) -> bytes:
    if len(bin_bytes) % 256:
        bin_bytes = bin_bytes + b'\x00' * (256 - len(bin_bytes) % 256)
    if len(art_bytes) % 256:
        art_bytes = art_bytes + b'\xff' * (256 - len(art_bytes) % 256)
    tail_off = (len(bin_bytes) + 4095) & ~4095
    full = bin_bytes + b'\xff' * (tail_off - len(bin_bytes)) + art_bytes
    npages = len(full) // 256
    total = 1 + npages
    blocks = []

    b0 = bytearray(512)
    struct.pack_into('<8I', b0, 0, 0x0A324655, 0x9E5D5157, 0xA000, 0x10FFFF00, 256, 0, total, 0xE48BFF57)
    b0[32:288] = b'\xef' * 256
    b0[288:292] = b'\x04\xe3\x57\x99'
    struct.pack_into('<I', b0, 508, 0x0AB16F30)
    blocks.append(b0)

    for p in range(npages):
        blk = bytearray(512)
        struct.pack_into(
            '<8I', blk, 0,
            0x0A324655, 0x9E5D5157, 0x2000, 0x10000000 + p * 256, 256, p + 1, total, 0xE48BFF59,
        )
        blk[32:288] = full[p * 256:(p + 1) * 256]
        struct.pack_into('<I', blk, 508, 0x0AB16F30)
        blocks.append(blk)

    return b''.join(blocks)


def build_firmware_uf2(cache_dir: str, tc_arg: str = None, re_arg: str = None) -> bytes:
    t0 = time.perf_counter()
    rt_archive = os.path.join(HERE, 'runtime.tar.xz')
    if not os.path.isfile(rt_archive):
        raise FileNotFoundError(f"Missing runtime archive: {rt_archive}")

    os.makedirs(cache_dir, exist_ok=True)
    tc_bin = ensure_toolchain(cache_dir, tc_arg)
    exe_ext = '.exe' if os.name == 'nt' else ''
    gxx = os.path.join(tc_bin, 'arm-none-eabi-g++' + exe_ext)
    ar_exe = os.path.join(tc_bin, 'arm-none-eabi-ar' + exe_ext)
    objcopy_exe = os.path.join(tc_bin, 'arm-none-eabi-objcopy' + exe_ext)

    with tempfile.TemporaryDirectory(dir=cache_dir, prefix='bld_') as work:
        rt = os.path.join(work, 'rt')
        os.makedirs(rt, exist_ok=True)
        with tarfile.open(rt_archive, 'r:xz') as tf:
            for member in tf:
                dst = os.path.join(rt, member.name.replace('/', os.sep))
                if member.isdir():
                    os.makedirs(dst, exist_ok=True)
                elif member.isfile():
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with open(dst, 'wb') as out_f:
                        shutil.copyfileobj(tf.extractfile(member), out_f)

        manifest = json.loads(open(os.path.join(rt, 'manifest.json'), 'r', encoding='utf-8').read())
        re_dir = ensure_gta2_re(cache_dir, manifest['gta2_re_repo'], manifest['gta2_re_commit'], re_arg)

        eng_dir = os.path.join(rt, 'src', 'eng')
        for rel, exp_sha in manifest['unchanged_shas'].items():
            up_file = os.path.join(re_dir, rel.replace('/', os.sep))
            raw = open(up_file, 'rb').read().replace(b'\r\n', b'\n')
            if hashlib.sha256(raw).hexdigest() != exp_sha:
                raise RuntimeError(f"Upstream SHA-256 mismatch on {rel}")
            dst = os.path.join(eng_dir, rel.replace('/', os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(raw)

        for rel, exp_sha, ops in manifest['patches']:
            up_file = os.path.join(re_dir, rel.replace('/', os.sep))
            raw = open(up_file, 'rb').read().replace(b'\r\n', b'\n')
            if hashlib.sha256(raw).hexdigest() != exp_sha:
                raise RuntimeError(f"Upstream SHA-256 mismatch on {rel}")
            out_b = bytearray()
            pos = 0
            for off, dlen, ins in ops:
                out_b.extend(raw[pos:off])
                out_b.extend(ins.encode('utf-8'))
                pos = off + dlen
            out_b.extend(raw[pos:])
            dst = os.path.join(eng_dir, rel.replace('/', os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(out_b)

        inc_re = re.compile(HASH_CH + r'\s*include\s+["<]([^">]+)[">]')
        inc_roots = [
            os.path.join(eng_dir, 'compat'),
            os.path.join(eng_dir, 'Source'),
            eng_dir,
            os.path.join(eng_dir, 'pico'),
        ]
        ci_dirs = {}
        for ir in inc_roots:
            for r_dir, _ds, fs in os.walk(ir):
                ci_dirs[r_dir] = {fn.lower(): fn for fn in fs}
        needed_incs = set()
        for r_dir, _ds, fs in os.walk(eng_dir):
            for fn in fs:
                txt = open(os.path.join(r_dir, fn), 'r', encoding='utf-8', errors='ignore').read()
                for hit in inc_re.findall(txt):
                    needed_incs.add(hit.replace('\\', '/'))
        for inc in sorted(needed_incs):
            for ir in inc_roots:
                cand = os.path.normpath(os.path.join(ir, inc))
                if os.path.exists(cand):
                    continue
                parent = os.path.dirname(cand)
                bn = os.path.basename(cand)
                actual = ci_dirs.get(parent, {}).get(bn.lower())
                if actual and actual != bn:
                    with open(cand, 'w', encoding='utf-8', newline='\n') as af:
                        af.write(f'{HASH_CH}pragma once\n{HASH_CH}include "{actual}"\n')

        eobj_dir = os.path.join(work, 'eobj')
        os.makedirs(eobj_dir, exist_ok=True)
        units = manifest['eng_units']
        common_cxx = manifest['common_cxx']
        total_u = len(units)
        done_u = 0

        def compile_one(unit):
            src_rel, obj_name, extra = unit
            cmd = [gxx] + common_cxx + extra + ['-c', src_rel, '-o', os.path.join(eobj_dir, obj_name)]
            res = subprocess.run(cmd, cwd=eng_dir, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"Compile failed on {src_rel}:\n{res.stderr}")
            return obj_name

        n_threads = min(os.cpu_count() or 4, 16)
        with ThreadPoolExecutor(max_workers=n_threads) as ex:
            for _obj_name in ex.map(compile_one, units):
                done_u += 1
                sys.stdout.write(f"\r      Compiling engine C++ units: {done_u}/{total_u}")
                sys.stdout.flush()
        sys.stdout.write('\n')

        libeng_path = os.path.join(rt, 'libeng.a')
        subprocess.run([ar_exe, 'rcs', libeng_path] + [u[1] for u in units], cwd=eobj_dir, check=True)

        libs_after_eng = list(manifest.get('libs_after_eng', []))
        if any(x in ('libpcalc_gcc_flash.a', 'libpcalc_m_flash.a') for x in libs_after_eng):
            arch_flags = ['-mcpu=cortex-m33', '-mthumb', '-mfloat-abi=softfp', '-mfpu=fpv5-sp-d16']
            if 'libpcalc_gcc_flash.a' in libs_after_eng:
                lgcc = subprocess.check_output([gxx] + arch_flags + ['-print-libgcc-file-name'], text=True).strip()
                shutil.copyfile(lgcc, os.path.join(rt, 'libpcalc_gcc_flash.a'))
            if 'libpcalc_m_flash.a' in libs_after_eng:
                lm = subprocess.check_output([gxx] + arch_flags + ['-print-file-name=libm.a'], text=True).strip()
                shutil.copyfile(lm, os.path.join(rt, 'libpcalc_m_flash.a'))

        link_flags = [f.replace('{LD_DIR}', 'ld') for f in manifest['link_flags_pre']]
        link_cmd = (
            [gxx, '-Wl,-Map=gta2.elf.map']
            + link_flags
            + manifest['objs_before_out']
            + ['-o', 'gta2.elf']
            + manifest['objs_after_out']
            + ['-Wl,--whole-archive', 'libeng.a', '-Wl,--no-whole-archive']
            + libs_after_eng
        )
        lres = subprocess.run(link_cmd, cwd=rt, capture_output=True, text=True)
        if lres.returncode != 0:
            raise RuntimeError(f"Firmware link failed:\n{lres.stdout}\n{lres.stderr}")

        elf_path = os.path.join(rt, 'gta2.elf')
        map_path = os.path.join(rt, 'gta2.elf.map')
        bin_path = os.path.join(rt, 'gta2.bin')
        shutil.copyfile(elf_path, os.path.join(cache_dir, 'gta2.elf'))
        shutil.copyfile(map_path, os.path.join(cache_dir, 'gta2.elf.map'))
        subprocess.run([objcopy_exe, '-O', 'binary', elf_path, bin_path], check=True)

        uf2_bytes = pack_rp2350_uf2(
            open(bin_path, 'rb').read(),
            open(os.path.join(rt, 'flasher_art.bin'), 'rb').read(),
        )
        print(f"      Built gta2.uf2 ({len(uf2_bytes):,} B in {time.perf_counter() - t0:.1f} s)")
        return uf2_bytes


def main():
    ap = argparse.ArgumentParser(
        description="Build PicoCalc GTA 2 firmware and convert PC GTA 2 assets onto an SD card."
    )
    ap.add_argument('gta2_dir', help="Path to your PC GTA 2 folder (containing data/wil.sty)")
    ap.add_argument('dest_dir', help="Target SD card root (e.g. E:\\) or output folder")
    ap.add_argument('--no-music', action='store_true', help="Skip copying the 22 radio WAVs (~291 MB)")
    ap.add_argument('--no-intro', action='store_true', help="Skip converting data/Movie/intro.bik")
    ap.add_argument('--fast-tiles', action='store_true', help="Skip cross-tile dictionary search for faster test builds")
    ap.add_argument('--overwrite-cfg', action='store_true', help="Overwrite existing /gta2/gta2.cfg with defaults")
    ap.add_argument('--ffmpeg', default=None, help="Explicit path to ffmpeg executable for intro.bik")
    ap.add_argument('--toolchain', default=None, help="Optional path to existing Arm GNU Toolchain 14.2 bin folder")
    ap.add_argument('--gta2-re', default=None, help="Optional path to local CriminalRETeam/gta2_re checkout")
    args = ap.parse_args()

    t0 = time.perf_counter()
    data_dir = resolve_data_dir(args.gta2_dir)
    validate_install(data_dir)

    dest_root = os.path.abspath(args.dest_dir)
    if os.path.basename(dest_root).lower() == 'gta2':
        gta2_out = dest_root
        sd_root = os.path.dirname(dest_root)
    else:
        sd_root = dest_root
        gta2_out = os.path.join(dest_root, 'gta2')

    out_dir = os.path.join(gta2_out, 'out')
    pack_dir = os.path.join(out_dir, 'pack')
    out_data_dir = os.path.join(gta2_out, 'data')
    os.makedirs(pack_dir, exist_ok=True)
    os.makedirs(out_data_dir, exist_ok=True)
    os.makedirs(os.path.join(gta2_out, 'player'), exist_ok=True)

    print(f"[1/7] Source GTA 2 data: {data_dir}")
    print(f"      Target SD folder : {gta2_out}")

    print("[2/7] Building PicoCalc firmware (gta2.uf2) from CriminalRETeam/gta2_re...")
    cache_dir = os.path.join(HERE, '.cache')
    uf2_bytes = build_firmware_uf2(cache_dir, tc_arg=args.toolchain, re_arg=args.gta2_re)

    print("[3/7] Baking Downtown (wil) city geometry & lighting palettes...")
    gtc_path = bake_city_pack('wil', data_dir, out_dir)

    print("[4/7] Packing lossless sprite & tile archives (shared.gtp, wil.gtp)...")
    depth = 0 if args.fast_tiles else 2
    p_shared = pack_shared(data_dir)
    n_shared = p_shared.write(os.path.join(pack_dir, 'shared.gtp'))
    print(f"      shared.gtp: {n_shared:,} B")
    p_wil = pack_district('wil', depth, data_dir)
    n_wil = p_wil.write(os.path.join(pack_dir, 'wil.gtp'))
    print(f"      wil.gtp   : {n_wil:,} B")

    print("[5/7] Encoding lossless sound effects pack (wil_samples.g2sm)...")
    audio_dir = find_ci(data_dir, 'audio')
    smp_stats = build_g2sm(audio_dir, os.path.join(pack_dir, 'wil_samples.g2sm'))
    print(
        f"      wil_samples.g2sm: {smp_stats['bytes']:,} B "
        f"({smp_stats['samples']} samples, {smp_stats['pages']} pages, {smp_stats['seconds']:.1f} s)"
    )

    print("[6/7] Building flash-resident District 1 image (wil.flash)...")
    flash_path = os.path.join(out_dir, 'wil.flash')
    fl_stats = build_flash_pack(data_dir, out_dir, flash_path, city='wil')
    if os.path.isfile(gtc_path):
        os.remove(gtc_path)
    print(f"      wil.flash : {fl_stats['bytes']:,} B ({fl_stats['files']} files, CRC32 {fl_stats['crc32']:08x})")

    movie_dir = find_ci_opt(data_dir, 'Movie')
    bik_path = find_ci_opt(movie_dir, 'intro.bik') if movie_dir else None
    if args.no_intro:
        print("[7/7] Skipping intro movie (--no-intro).")
    elif not bik_path:
        print("[7/7] data/Movie/intro.bik not found in source install; skipping intro video.")
    else:
        print("[7/7] Converting data/Movie/intro.bik -> intro.g2mv (320x240 18-bit IPS subpixel + 44.1 kHz stereo)...")
        mv_stats = convert_intro(bik_path, os.path.join(out_dir, 'intro.g2mv'), ffmpeg_exe=args.ffmpeg)
        print(
            f"      intro.g2mv: {mv_stats['bytes']:,} B "
            f"({mv_stats['frames']} frames, {mv_stats['seconds']:.1f} s)"
        )

    copy_file_writable(find_ci(data_dir, 'wil.sty'), os.path.join(out_data_dir, 'wil.sty'))
    voc_src = find_ci_opt(audio_dir, 'Vocals')
    n_voc, b_voc = copy_matching_files(voc_src, os.path.join(out_data_dir, 'Audio', 'Vocals'), '.wav')
    print(f"      Copied wil.sty + {n_voc} announcer vocals ({b_voc / (1024 * 1024):.1f} MB)")

    if not args.no_music:
        mus_src = find_ci_opt(data_dir, 'GTAudio')
        n_mus, b_mus = copy_matching_files(mus_src, os.path.join(out_data_dir, 'GTAudio'), '.wav')
        if n_mus > 0:
            print(f"      Copied {n_mus} radio station audio streams ({b_mus / (1024 * 1024):.1f} MB)")
        else:
            print(
                "      Note: No radio WAVs found in data/GTAudio (CD-rip installs omit radio streams; "
                "all sound effects and announcer vocals will still work)."
            )

    cfg_path = os.path.join(gta2_out, 'gta2.cfg')
    if args.overwrite_cfg or not os.path.isfile(cfg_path):
        with open(cfg_path, 'w', encoding='utf-8', newline='\n') as cf:
            cf.write(DEFAULT_CFG)

    uf2_local = os.path.join(gta2_out, 'gta2.uf2')
    if os.path.isfile(uf2_local):
        os.chmod(uf2_local, 0o666)
    with open(uf2_local, 'wb') as uf:
        uf.write(uf2_bytes)
    if sd_root:
        apps_dir = os.path.join(sd_root, 'pico2-apps')
        os.makedirs(apps_dir, exist_ok=True)
        uf2_dst = os.path.join(apps_dir, 'gta2.uf2')
        if os.path.isfile(uf2_dst):
            os.chmod(uf2_dst, 0o666)
        with open(uf2_dst, 'wb') as uf:
            uf.write(uf2_bytes)
        print(f"      Installed launcher/game UF2 -> {uf2_dst} (and /gta2/gta2.uf2)")

    print(f"\nDone in {time.perf_counter() - t0:.1f} s! Ready to insert SD card and launch gta2.uf2.")


if __name__ == '__main__':
    main()
