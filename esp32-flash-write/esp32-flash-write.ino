// Reads and WRITES the camera's flash chip (Zbit ZB25VQ40B, ID 5E 60 13) with an ESP32-S3.
// The chip must be OFF the camera board. Used by flash.py.
// Chip pin: 1 CS=9, 2 DO=10, 3 WP=11, 5 DI=5, 6 CLK=6, 7 HOLD=7. Pin 4 = GND, pin 8 = 3V3.
#include <SPI.h>
#include <esp_rom_crc.h>
const int CS = 9, MISO_ = 10, WP = 11, MOSI_ = 5, CLK = 6, HOLD = 7;
const uint32_t BLOCK = 4096;
static uint8_t data[BLOCK], back[BLOCK];
SPIClass spi(FSPI);

void cmd(std::initializer_list<int> out, uint8_t *in = nullptr, uint32_t n = 0) {
  digitalWrite(CS, LOW);
  for (int b : out) spi.transfer((uint8_t)b);
  for (uint32_t i = 0; i < n; i++) in[i] = spi.transfer(0xFF);
  digitalWrite(CS, HIGH);
  delayMicroseconds(5);
}
uint8_t reg(uint8_t c) { uint8_t v; cmd({c}, &v, 1); return v; }
bool ready(uint32_t ms) { uint32_t t = millis(); while (reg(0x05) & 1) if (millis() - t > ms) return false; return true; }
bool rightChip() { uint8_t id[3]; cmd({0x9F}, id, 3); return id[0] == 0x5E && id[1] == 0x60 && id[2] == 0x13; }
void readBlock(uint8_t n, uint8_t *to) { uint32_t a = n * BLOCK; cmd({0x03, (int)(a >> 16), (int)(a >> 8 & 255), 0}, to, BLOCK); }

// Protection bits. First the temporary way (50h, gone after power off), then the permanent way.
bool setStatus(uint8_t s1) {
  uint8_t s2 = reg(0x35);
  if ((reg(0x05) & 0xFC) == s1) return true;
  cmd({0x50}); cmd({0x01, s1}); ready(500);
  if ((reg(0x05) & 0xFC) == s1 && reg(0x35) == s2) return true;
  cmd({0x06}); cmd({0x01, s1, s2}); ready(500);
  return (reg(0x05) & 0xFC) == s1;
}

const char *writeBlock(uint8_t n) {
  if (!rightChip()) return "ERR wrong chip or bad contact, nothing erased";
  if (reg(0x05) & 0x7C) return "ERR chip is protected, nothing erased";
  uint32_t a = n * BLOCK;
  cmd({0x06});
  if (!(reg(0x05) & 2)) return "ERR write not enabled, nothing erased";
  cmd({0x20, (int)(a >> 16), (int)(a >> 8 & 255), 0});
  if (!ready(2000)) return "ERR erase timeout";
  for (uint32_t p = 0; p < BLOCK; p += 256) {
    cmd({0x06});
    digitalWrite(CS, LOW);
    spi.transfer(0x02); spi.transfer((a + p) >> 16); spi.transfer((a + p) >> 8); spi.transfer(0);
    for (int i = 0; i < 256; i++) spi.transfer(data[p + i]);
    digitalWrite(CS, HIGH);
    delayMicroseconds(5);
    if (!ready(100)) return "ERR write timeout";
  }
  readBlock(n, back);
  return memcmp(data, back, BLOCK) ? "ERR check failed" : "OK";
}

void serve(Stream &s) {
  if (!s.available()) return;
  int c = s.read(); uint8_t n; uint32_t crc;
  s.setTimeout(1500);
  if (c == '?') s.print("FLASHWRITE1\n");
  if (c == 'I') { uint8_t id[3]; cmd({0x9F}, id, 3); s.printf("ID %02X %02X %02X %02X %02X\n", id[0], id[1], id[2], reg(0x05), reg(0x35)); }
  if (c == 'R' && s.readBytes(&n, 1) == 1 && n < 128) {
    readBlock(n, back); crc = esp_rom_crc32_le(0, back, BLOCK);
    s.write(back, BLOCK); s.write((uint8_t *)&crc, 4); s.flush();
  }
  if (c == 'U' || c == 'P') s.print(rightChip() && setStatus(c == 'U' ? 0x00 : 0x1C) ? "OK\n" : "ERR protection bits did not change\n");
  if (c == 'W') {
    if (s.readBytes(&n, 1) != 1 || n >= 128 || s.readBytes(data, BLOCK) != BLOCK || s.readBytes((uint8_t *)&crc, 4) != 4) s.print("ERR transfer incomplete, nothing erased\n");
    else if (esp_rom_crc32_le(n, data, BLOCK) != crc) s.print("ERR transfer damaged, nothing erased\n");   // block number is part of the check
    else { s.print(writeBlock(n)); s.print("\n"); }
  }
}

void setup() {
  digitalWrite(CS, HIGH); pinMode(CS, OUTPUT); digitalWrite(CS, HIGH);
  pinMode(WP, OUTPUT); digitalWrite(WP, HIGH);
  pinMode(HOLD, OUTPUT); digitalWrite(HOLD, HIGH);
  spi.begin(CLK, MISO_, MOSI_, -1);
  spi.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  Serial.setRxBufferSize(8192); Serial.begin(921600);
  Serial0.setRxBufferSize(8192); Serial0.begin(921600);
}
void loop() { serve(Serial); serve(Serial0); }
