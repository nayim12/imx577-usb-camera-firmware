"""Read and write the camera's flash chip through an ESP32-S3 (program esp32-flash-write).
  python flash.py PORT backup     read the chip twice and save it as original.bin (never overwrites a file)
  python flash.py PORT check      only compare the chip, write nothing
  python flash.py PORT v3         write v3.bin (made by build-v3.py)
  python flash.py PORT original   put original.bin back
PORT is for example COM15 or /dev/ttyUSB0. Only blocks that differ are erased and written.
The chip must be off the camera board."""
import hashlib, os, struct, sys, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); BLOCK = 4096
SETTINGS = 28                                                # the camera saves its last mode and controls in this block
FILES = {'original': ('original.bin', 'f31039816d139fb6f9cbab10acdc613736b429b82e4a8f652a87f24d7229a953'),
         'v3': ('v3.bin', '643611fc25c04ffb94eca1c869488b53968cf5c17b4616cb1b5ec31b4d84f57d')}
if len(sys.argv) != 3 or sys.argv[2] not in ('backup', 'check', 'v3', 'original'): sys.exit(__doc__)
try: import serial
except ImportError: sys.exit('pyserial is missing: pip install pyserial')
what = sys.argv[2]; path = lambda k: os.path.join(HERE, FILES[k][0])
part = lambda d, n: d[n*BLOCK:(n+1)*BLOCK]
known = lambda d: hashlib.sha256(d[:SETTINGS*BLOCK] + d[(SETTINGS+1)*BLOCK:]).hexdigest()      # without the settings
same = lambda a, b: all(part(a, n) == part(b, n) for n in range(128) if n != SETTINGS)
img = {}
if what == 'backup':
    if os.path.exists(path('original')): sys.exit('original.bin exists already. Nothing read, nothing changed.')
else:
    for k, (f, h) in FILES.items():
        if not os.path.exists(path(k)): sys.exit('%s is missing, see README. Nothing written.' % f)
        img[k] = open(path(k), 'rb').read()
        if len(img[k]) != 128 * BLOCK or known(img[k]) != h: sys.exit('%s is damaged or another version. Nothing written.' % f)
s = serial.Serial(); s.port, s.baudrate, s.timeout = sys.argv[1], 921600, 4; s.dtr = s.rts = False; s.open(); time.sleep(1)

def line(c): s.reset_input_buffer(); s.write(c); return s.readline().decode('ascii', 'replace').strip()
def block(n):
    for _ in range(5):
        s.reset_input_buffer(); s.write(bytes([0x52, n])); d = s.read(BLOCK + 4)
        if len(d) == BLOCK + 4 and struct.unpack('<I', d[BLOCK:])[0] == zlib.crc32(d[:BLOCK]): return d[:BLOCK]
        time.sleep(0.3)
    sys.exit('The ESP32-S3 stopped answering at block %d.' % n)
def whole(text):
    d = b''
    for n in range(128): d += block(n); print('\r%s: %3d %%' % (text, (n + 1) * 100 // 128), end='', flush=True)
    print(); return d

for _ in range(10):
    if 'FLASHWRITE1' in line(b'?'): break
    time.sleep(0.3)
else: sys.exit('The ESP32-S3 does not answer, or the program esp32-flash-write is not on it.')
ids = [line(b'I') for _ in range(20)]
print('Chip:', ids[0])
if len(set(ids)) != 1 or not ids[0].startswith('ID 5E 60 13'): sys.exit('Wrong chip or bad contact. Nothing written.')
now = whole('Reading the chip')
if whole('Reading again   ') != now: sys.exit('The two readings differ: bad contact. Nothing written.')
if what == 'backup':
    if known(now) == FILES['v3'][1]: sys.exit('The chip already holds version 3, this is not the original. Nothing saved.')
    if len(set(now)) < 3: sys.exit('The chip looks empty. Nothing saved.')
    with open(path('original'), 'xb') as f: f.write(now)
    print('Saved: original.bin. Keep a second copy in another place.')
    print('This is version 11.13, version 3 can be built.' if known(now) == FILES['original'][1] else
          'This is NOT the version 11.13 that the changes were made for: build-v3.py will refuse it.')
    sys.exit(0)
name = next((k for k in img if same(img[k], now)), None)
print('The chip holds now:', {'original': 'the ORIGINAL firmware', 'v3': 'version 3', None: 'something else'}[name])
if name and img[name] != now: print('(with settings saved by the camera in block 28; writing resets them)')
if what == 'check': sys.exit(0)
CHANGED = [n for n in range(128) if part(img['v3'], n) != part(img['original'], n)]
odd = [n for n in range(128) if n not in CHANGED + [SETTINGS] and part(now, n) != part(img['original'], n)]
if odd: sys.exit('Blocks %s do not match the backup. Nothing written.' % odd)
goal = img[what]; todo = [n for n in range(128) if part(now, n) != part(goal, n)]
if not todo: print('Nothing to do.'); sys.exit(0)
print('Blocks to write:', todo)
a = line(b'U'); print('Protection off:', a)
if a != 'OK': sys.exit('Nothing written.')
bad = False
for n in todo:
    d = part(goal, n); s.reset_input_buffer(); s.write(bytes([0x57, n]) + d + struct.pack('<I', zlib.crc32(d, n)))
    a = s.readline().decode('ascii', 'replace').strip(); print('Block %3d: %s' % (n, a or 'no answer'), flush=True)
    if a != 'OK': bad = True; break
print('Protection on again:', line(b'P'), '|', line(b'I'))
if not bad: bad = whole('Checking the whole chip') != goal
if bad: sys.exit('FAILED. Keep the wires connected and run this again, or run it with "original".')
print('GOOD: every byte on the chip matches %s' % FILES[what][0])
