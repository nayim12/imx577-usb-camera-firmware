"""Build version 3 of the firmware for the OPENAICAM / IMX577 USB camera (2b16:6689, version 11.13).

Reads  original.bin   the backup of your own camera, made with flash.py (never changed)
Writes v3.bin
This file does not contain the manufacturer's firmware, only the changes to it.

MJPG speeds: 1920x1080, 1024x768, 640x480, 640x360: 120, 60, 30 fps    1280x720 (middle of the sensor): 240, 60, 30
             2592x1944: 50, 30    2560x1440 (new, replaces 1600x1200): 60, 30    2048x1536: 60, 50, 30
             3840x2160: 30        3840x3024: 20, 10
The tables for sensor setups, speeds, clocks, picture chip and the USB size list have no room where they are,
so they are written to the unused area and their pointers are changed. Two small additions to the program keep the
speed at 120 and 240 fps, where the camera's own brightness control would otherwise slow it down.
"""
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC, DST = (os.path.join(HERE, n) for n in ('original.bin', 'v3.bin'))
SHA = 'f31039816d139fb6f9cbab10acdc613736b429b82e4a8f652a87f24d7229a953'     # without the settings block
SHA3 = '643611fc25c04ffb94eca1c869488b53968cf5c17b4616cb1b5ec31b4d84f57d'    # the result, without the settings block
BASE, FREE, FREE_END = 0x800000, 0x19540, 0x1C000        # flash address of offset 0; unused (FF) area up to the settings
CLOCK = 840e6
def stop(why): sys.exit(why + ' Nothing written.')
def check(d): return hashlib.sha256(d[:0x1C000] + d[0x1D000:]).hexdigest()    # 1C000-1CFFF: the camera saves its settings here
if not os.path.exists(SRC): stop('original.bin is missing: make a backup first, see README.')
old = open(SRC, 'rb').read()
if len(old) != 524288 or check(old) != SHA: stop('This is not firmware version 11.13 of the OPENAICAM camera. The changes do not fit.')
new = bytearray(old); pos = FREE; stored = {}
u32 = lambda v: struct.pack('>I', v)
def put(off, data, expect):
    if old[off:off+len(expect)] != expect: stop('Unexpected content at %05X.' % off)
    new[off:off+len(data)] = data
def add(data):
    """store data in the unused area (equal data only once), return its flash address"""
    global pos
    data = bytes(data)
    if data not in stored:
        if pos + len(data) > FREE_END or any(b != 0xFF for b in new[pos:pos+len(data)]): stop('No free space.')
        new[pos:pos+len(data)] = data; stored[data] = BASE + pos; pos = (pos + len(data) + 3) & ~3
    return stored[data]
def patched(off, count, values):
    """copy a list of 4-byte entries (flag, register, value) and change some values"""
    t = bytearray(old[off:off+4*count]); left = dict(values)
    for i in range(count):
        r = t[4*i+1] << 8 | t[4*i+2]
        if r in left: t[4*i+3] = left.pop(r)
    if left: stop('Register missing: %s.' % {hex(r) for r in left})
    return bytes(t)
def two(**regs): return {int(k[1:], 16) + i: v >> 8 * (1 - i) & 255 for k, v in regs.items() for i in (0, 1)}

# 1. the speeds this firmware knows, in 0.1 us. The last one also serves everything slower.
FPS = (240, 120, 60, 50, 30, 20, 10, 5)
TIME = (41666, 83333, 166666, 200000, 333333, 500000, 1000000, 2000000)
def speeds(height, shortest, longest, special={}):
    """timing for each speed: line time as long as possible, at least 1 ms and 80 lines pause between two pictures"""
    out = b''
    for f in FPS:
        c = int(min((1 / f - .001) * CLOCK / height, CLOCK / f / (height + 80.5))) & ~3
        c = max(shortest, min(longest, c)); n = round(CLOCK / f / c)
        while n < height + max(.0009 * CLOCK / c, 80): n += 1      # this area cannot go so fast: as fast as it can
        c, n = special.get(f, (c, n))
        if not (height + 50 < n < 65536 and c < 65536): stop('Bad timing %s.' % ((height, f, c, n),))
        out += struct.pack('>BH', 0, 4) + u32(add(b''.join(bytes([0, r >> 8, r & 255, v]) for r, v in two(x340=n, x342=c).items())))
    return out
old_speeds = lambda s: [old[0x4900+56*s+7*i:0x4907+56*s+7*i] for i in range(8)]
def moved(s):
    """original setups: same speeds as before, in the new order (they were 30 25 20 15 10 7.5 5 1)"""
    e = old_speeds(s); return e[0] * 5 + e[2] + e[4] + e[7]

# 2. sensor setups. A setup = sensor registers + its 8 speeds + clock + picture chip registers
setups = [(old[0x49A8:0x49AF], moved(0), old[0x4C91:0x4CC9], old[0x5371:0x5377]), (old[0x49AF:0x49B6], moved(1), old[0x4CC9:0x4D01], old[0x5377:0x537D])]
def setup(w, h, small, shortest, longest=12500, special={}):
    v = two(x40C=w, x40E=h, x34C=w, x34E=h)
    if small:                                             # 2x2 pixels combined, sensor rows count double
        y = 472 + 1088 - h; v.update({0x900: 1, 0x901: 0x22, 0x902: 2})
        v.update(two(x346=y, x34A=y + 2 * h - 1, x348=4055, x408=(1928 - w) // 2 & ~1))
    else:
        y = 476 + (2168 - h) // 2
        v.update(two(x346=y, x34A=y + h, x408=(3848 - w) // 2 & ~1))
    sp = speeds(h, shortest, longest, special); first = struct.unpack('>I', sp[17:21])[0] - BASE     # start with the 60 fps timing
    n, c = new[first+3] << 8 | new[first+7], new[first+11] << 8 | new[first+15]
    least = min(new[q+3] << 8 | new[q+7] for q in (struct.unpack('>I', sp[7*i+3:7*i+7])[0] - BASE for i in range(8)))
    v.update(two(x340=n, x342=c, x202=least - 26))        # the first exposure must fit at every speed
    chip = patched(0x5155, 46, {0x27E3: w * 10 // 8 & 255, 0x27E4: w * 10 // 8 >> 8, 0x27E5: h + 1 & 255, 0x27E6: h + 1 >> 8})
    setups.append((struct.pack('>BH', 0, 295) + u32(add(patched(0x3FC4, 295, v))), sp, old[0x4C91:0x4CC9], struct.pack('>H', 46) + u32(add(chip))))
    return len(setups) - 1
if old[0x49A8:0x49B6] != bytes.fromhex('00012700803fc400012700804464') or old[0x5371:0x537D] != bytes.fromhex('002e00805155002e008052b9'): stop('Setup table differs.')
FULL  = setup(1928, 1088, True, 6116, 24000, {60: (12000, 1166), 120: (6116, 1143)})    # 60 fps exactly as in version 2, 120 as tested live
MID   = setup(1288, 728, True, 4240, 24000, {60: (12000, 1167), 240: (4240, 825)})      # 240 fps as tested live
A2592 = setup(2600, 1952, False, 8176)
A1440 = setup(2568, 1448, False, 8080)
A2048 = setup(2312, 1736, False, 7320)
if len(setups) != 7: stop('Wrong number of setups.')
for where, what, expect in ((0x3FBC, [s[0] for s in setups], 0x49A8), (0x3FC0, [s[1] for s in setups], 0x4900), (0x4D11, [s[2] for s in setups], 0x4C91), (0x23, [s[3] for s in setups], 0x5371)):
    put(where, u32(add(b''.join(what))), u32(BASE + expect))
put(0x4D15, u32(add(b''.join(map(u32, TIME)))), u32(BASE + 0x4B05))

# 3. camera modes: number, size, setup, setup area, crop start, crop width and height
for i, w, h, s, W, H, x, cw in ((1, 1920, 1080, FULL, 1928, 1088, 2, 1924), (3, 2592, 1944, A2592, 2600, 1952, 2, 2596), (4, 2048, 1536, A2048, 2312, 1736, 2, 2308),
        (5, 2560, 1440, A1440, 2568, 1448, 2, 2564), (6, 1280, 720, MID, 1288, 728, 2, 1284), (7, 1024, 768, FULL, 1928, 1088, 242, 1444),
        (8, 640, 480, FULL, 1928, 1088, 242, 1444), (9, 640, 360, FULL, 1928, 1088, 2, 1924)):
    put(0x4D33 + 26*i, struct.pack('>B10H', s, W, H, x, 2, cw, H - 4, cw, H - 4, w, h), b'')
    if i != 5 and struct.unpack('>2H', old[0x4D33+26*i+17:0x4D33+26*i+21]) != (w, h): stop('Mode list differs.')

# 4. USB size list (configuration descriptor) with several speeds per size
MJPG = {1: (20, 10), 2: (120, 60, 30), 3: (30,), 4: (50, 30), 5: (60, 50, 30), 6: (60, 30), 7: (240, 60, 30), 8: (120, 60, 30), 9: (120, 60, 30), 10: (120, 60, 30)}
NORMAL = {1: 20, 2: 60, 3: 30, 4: 30, 5: 30, 6: 60, 7: 60, 8: 60, 9: 60, 10: 60}            # for programs that do not choose
YUYV = {1: (1,), 2: (5,), 3: (1,), 4: (1,), 5: (1,), 6: (1,), 7: (10,), 8: (10,), 9: (30,), 10: (30, 20, 10, 5)}
t = dict(zip(FPS, TIME)); t[1] = 10000000
conf, p, video, at = bytearray(), 0x39DF, 0, None
if old[0x3383:0x3389] != struct.pack('>HI', 1449, BASE + 0x39DF): stop('USB descriptor pointer differs.')
while p < 0x39DF + 1449:
    d = old[p:p+old[p]]; p += old[p]
    if d[1:3] in (b'\x24\x05', b'\x24\x07') and len(d) in (30, 50, 54):
        n, cap, w, h, mn, mx, buf = struct.unpack('<BB2H3I', d[3:21]); fs = (MJPG if d[2] == 7 else YUYV)[n]
        if n == 6: w, h, buf = 2560, 1440, 2560 * 1440 * 2
        normal = NORMAL[n] if d[2] == 7 else fs[0]
        d = struct.pack('<5B2H4IB', 26 + 4 * len(fs), 0x24, d[2], n, cap, w, h, w*h*16*fs[-1], w*h*16*fs[0], buf, t[normal], len(fs)) + b''.join(struct.pack('<I', t[f]) for f in fs)
    if d[1:3] == b'\x24\x01' and d[0] == 15: at = len(conf)                                      # video input header
    if at is not None and not video and d[1] == 4: video = len(conf) - at; conf[at+4:at+6] = struct.pack('<H', video)
    conf += d
conf[2:4] = struct.pack('<H', len(conf))
put(0x3383, struct.pack('>HI', len(conf), add(conf)), struct.pack('>HI', 1449, BASE + 0x39DF))

# 5. program: keep the speed at the two fastest settings (speed number 0 and 1, kept at 0485)
call = lambda code: b'\x9a' + u32(add(bytes.fromhex(code)))[1:] + bytes(4)                     # ECALL + 4 NOP
put(0x7A51, call('7eb30485 beb002 5005'                  # speed number below 2?
                 '7a270629 aa'                           # yes: longest exposure = this picture time - 22 lines, time stays
                 '7e370629 2e340016 aa'),                # no: as before, a longer exposure makes the picture time longer
    bytes.fromhex('7e3706292e340016'))
put(0xE923, call('7e3486a0 7e240001 bf01 5002 7f01'      # exposure table limit: never below 1/100 s, so gain can still be used
                 '7e342d00 7e240131 aa'), bytes.fromhex('7e342d007e240131'))

if check(new) != SHA3: stop('The result is not the tested version 3.')
open(DST, 'wb').write(new)
ch = [i for i in range(len(old)) if old[i] != new[i]]
print('Written:', os.path.basename(DST), len(new), 'bytes;', len(ch), 'bytes differ, all below', hex(max(ch)+1), '; free left', FREE_END - pos)
print('USB size list', len(conf), 'bytes, video part', video); print('sha256', hashlib.sha256(new).hexdigest())
