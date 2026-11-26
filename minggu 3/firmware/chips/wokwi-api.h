#ifndef WOKWI_API_H
#define WOKWI_API_H
#include <stdint.h>
#include <stdbool.h>

#define INPUT 0
typedef int32_t pin_t;
typedef uint32_t i2c_dev_t;

typedef struct {
  void *user_data;
  uint32_t address;
  pin_t scl;
  pin_t sda;
  bool (*connect)(void *user_data, uint32_t address, bool read);
  uint8_t (*read)(void *user_data);
  bool (*write)(void *user_data, uint8_t data);
  void (*disconnect)(void *user_data);
  uint32_t reserved[8];
} i2c_config_t;

extern __attribute__((import_name("pinInit"))) pin_t pin_init(const char *name, uint32_t mode);
extern __attribute__((import_name("attrInitFloat"))) uint32_t attr_init_float(const char *name, float default_value);
extern __attribute__((import_name("attrReadFloat"))) float attr_read_float(uint32_t attr_id);
extern __attribute__((import_name("i2cInit"))) i2c_dev_t i2c_init(const i2c_config_t *config);

#endif
