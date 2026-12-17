# Faster firmware for an IMX577 USB camera

Tools that change the firmware of one USB camera so it reaches higher speeds over USB 2.0. With the original firmware, it stops at 30 fps.

**There is no firmware in this repository.** It belongs to the manufacturer. You read the firmware from your own camera, and the script here makes version 3 from it.

> **This can break your camera.** You have to take a chip off the board, and nobody but me has tried this. It is not from the manufacturer or Waveshare, and it probably ends your warranty. You do it at your own risk.

## Which camera

It fits only this one, and the tools refuse anything else:

| | |
|---|---|
| Camera | Waveshare IMX577 12MP USB Camera (B) |
| Name over USB | OPENAICAM |
| USB id | `2b16:6689` |
| Firmware | 11.13 (`lsusb -v` shows `bcdDevice 11.13`) |
| Flash chip | Zbit ZB25VQ40B, 512 KB, id `5E 60 13` |

Waveshare may sell the same camera with another firmware or another chip.

## Speeds

MJPEG, all tested on my camera with version 3, with no lost or torn pictures:

| Size | fps | Part of the view |
|---|---|---|
| 3840x3024 | 20, 10 | all |
| 3840x2160 | 30 | all of the 16:9 view |
| 2592x1944 | 50, 30 | 90 % |
| 2560x1440 | 60, 30 | 67 % |
| 2048x1536 | 60, 50, 30 | 80 % |
| 1920x1080 | **120**, 60, 30 | all of the 16:9 view |
| 1280x720 | **240**, 60, 30 | 67 % |
| 1024x768, 640x480, 640x360 | 120, 60, 30 | as before |

- 2560x1440 is new and **replaces 1600x1200**.
- In dim light, many programs slow the camera down. For full speed, switch off "exposure, dynamic framerate": `v4l2-ctl -c exposure_dynamic_framerate=0`
- At 240 fps each picture gets at most about 4 ms of light, so you need a bright scene.
- Uncompressed video (YUYV) is not faster.

## What you need

- An ESP32-S3 board and the Arduino IDE
- Tools to unsolder a small 8-pin chip and solder it back
- Python 3 with pyserial: `pip install pyserial`

Reading the chip while it was on the camera board did not work for me, so it has to come off.

## Wiring

| Chip pin | ESP32-S3 |
|---|---|
| 1 CS | GPIO 9 |
| 2 DO | GPIO 10 |
| 3 WP | GPIO 11 |
| 4 GND | GND |
| 5 DI | GPIO 5 |
| 6 CLK | GPIO 6 |
| 7 HOLD | GPIO 7 |
| 8 VCC | **3.3 V, never 5 V** |

## Steps

Replace `COM15` with the port of your ESP32-S3.

1. Put `esp32-flash-write/esp32-flash-write.ino` on the ESP32-S3. Do this before you connect the chip.
2. Unplug the camera, take the chip off, and wire it to the ESP32-S3.
3. Make a backup. It reads the chip twice and compares:
   ```
   python flash.py COM15 backup
   ```
   **Keep a second copy of `original.bin` somewhere else.** It is the only way back.
4. Build version 3. The script stops if your firmware is another version:
   ```
   python build-v3.py
   ```
5. Write it. Only the changed blocks are written, and then the whole chip is checked:
   ```
   python flash.py COM15 v3
   ```
6. Put the chip back on the camera board and connect the camera.

**To go back**, take the chip off again and run `python flash.py COM15 original`.

Please do not share `original.bin` or `v3.bin`. Both contain the manufacturer's code.

## How it works

- The firmware has tables for sensor settings, speeds, clocks and USB sizes. There is no room in them for more, so `build-v3.py` writes larger ones to an unused part of the chip and changes the pointers.
- Two small additions to the program stop the automatic exposure from slowing down the two fastest speeds.
- In total, about 9,700 of 524,288 bytes change.

## What has been tested

- Version 3 on one camera, on a Radxa Cubie A7Z with Linux. Windows and macOS are not tested.
- `build-v3.py` makes exactly the file that runs on my camera.
- `flash.py` is a tidied version of the script I used on the real chip. This version, including `backup`, was tested only with a simulated chip.

## Viewer

My [USB camera viewer](https://github.com/nayim12/usb-camera-viewer) for Linux supports these speeds.

## Licence

[MIT](LICENSE) for the files in this repository. It does not cover the manufacturer's firmware, or a `v3.bin` made from it. There is no warranty.
