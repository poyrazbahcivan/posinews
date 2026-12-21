#ifndef EPD_2IN9_H
#define EPD_2IN9_H

#include <stdint.h>

#define EPD_WIDTH   296
#define EPD_HEIGHT  128
#define EPD_BUF_LEN ((EPD_WIDTH * EPD_HEIGHT) / 8)

/* Wiring defaults for ESP32-C3 + Waveshare 2.9in e-Paper (SPI2) */
#define EPD_PIN_MOSI  7
#define EPD_PIN_SCLK  6
#define EPD_PIN_CS    10
#define EPD_PIN_DC    4
#define EPD_PIN_RST   5
#define EPD_PIN_BUSY  3

void epd_init(void);
void epd_clear(uint8_t *fb);
void epd_draw_text(uint8_t *fb, int x, int y, const char *text, int scale);
void epd_draw_hline(uint8_t *fb, int x, int y, int w);
void epd_display(const uint8_t *fb);
void epd_sleep(void);

#endif /* EPD_2IN9_H */
