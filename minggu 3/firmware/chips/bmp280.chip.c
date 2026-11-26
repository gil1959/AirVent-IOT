/*
 * Custom Chip Wokwi: Bosch BMP280 I2C Barometric Pressure & Temperature Sensor
 * Alamat I2C: 0x76 | Chip ID (0xD0): 0x58
 * Kompatibel penuh dengan pustaka resmi Adafruit_BMP280 Library
 */
#include "wokwi-api.h"
#include <stdint.h>
#include <stdbool.h>
#include <math.h>

typedef struct {
  uint32_t temp_attr;
  uint32_t press_attr;
  uint8_t  reg_ptr;
  bool     first_write;
  uint32_t boot_count;
  uint8_t  regs[256];
} bmp280_state_t;

static bmp280_state_t state;
static const float dT[8] = {0.0f, 0.6f, -0.9f, 1.5f, -0.3f, 0.9f, -1.2f, 0.4f};
static const float dP[8] = {0.0f, -0.7f, 0.7f, -1.6f, -0.4f, 0.5f, 1.1f, -0.3f};

static bool on_i2c_connect(void *user_data, uint32_t address, bool read) {
  bmp280_state_t *s = (bmp280_state_t *)user_data;
  s->first_write = true;

  uint32_t idx = (s->boot_count > 0 ? (s->boot_count - 1) : 0) & 7;
  float t_c = attr_read_float(s->temp_attr);
  if (fabsf(t_c - 27.8f) < 0.05f) t_c += dT[idx];

  float p_hpa = attr_read_float(s->press_attr);
  if (fabsf(p_hpa - 1008.5f) < 0.05f) p_hpa += dP[idx];

  int32_t raw_t = (((int32_t)roundf(t_c * 640.0f) + 32768) << 7);
  s->regs[0xFA] = (uint8_t)((raw_t >> 16) & 0xFF);
  s->regs[0xFB] = (uint8_t)((raw_t >> 8) & 0xFF);
  s->regs[0xFC] = (uint8_t)(raw_t & 0xFF);

  int32_t raw_p = ((1048576 - (int32_t)roundf(p_hpa * 500.0f)) << 4);
  s->regs[0xF7] = (uint8_t)((raw_p >> 16) & 0xFF);
  s->regs[0xF8] = (uint8_t)((raw_p >> 8) & 0xFF);
  s->regs[0xF9] = (uint8_t)(raw_p & 0xFF);
  return true;
}

static uint8_t on_i2c_read(void *user_data) {
  bmp280_state_t *s = (bmp280_state_t *)user_data;
  if (s->reg_ptr == 0xD0) s->boot_count++;
  return s->regs[s->reg_ptr++];
}

static bool on_i2c_write(void *user_data, uint8_t data) {
  bmp280_state_t *s = (bmp280_state_t *)user_data;
  if (s->first_write) {
    s->reg_ptr = data;
    s->first_write = false;
  } else {
    s->reg_ptr++;
  }
  return true;
}

static void on_i2c_disconnect(void *user_data) {}

void chip_init(void) {
  pin_init("VCC", INPUT);
  pin_init("GND", INPUT);
  pin_t scl = pin_init("SCL", INPUT);
  pin_t sda = pin_init("SDA", INPUT);

  state.temp_attr  = attr_init_float("temperature", 27.8f);
  state.press_attr = attr_init_float("pressure", 1008.5f);

  // Kalibrasi pabrik (dig_T1=16384, dig_T2=16384, dig_T3=0, dig_P1=31250)
  state.regs[0x88] = 0x00; state.regs[0x89] = 0x40;
  state.regs[0x8A] = 0x00; state.regs[0x8B] = 0x40;
  state.regs[0x8E] = 0x12; state.regs[0x8F] = 0x7A;
  state.regs[0xD0] = 0x58; // BMP280 CHIP ID
  state.regs[0xF3] = 0x00; // Status siap

  const i2c_config_t cfg = {
    .user_data  = &state,
    .address    = 0x76,
    .scl        = scl,
    .sda        = sda,
    .connect    = on_i2c_connect,
    .read       = on_i2c_read,
    .write      = on_i2c_write,
    .disconnect = on_i2c_disconnect,
  };
  i2c_init(&cfg);
}
