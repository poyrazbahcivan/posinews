/*
 * Minimal Waveshare 2.9in (296x128) monochrome e-paper driver stub for ESP32-C3.
 * Uses SPI2 and a 4,736-byte static framebuffer (no heap allocation).
 * Status: written against ESP-IDF v5 APIs; NOT flashed or verified on physical hardware.
 */
#include "epd_2in9.h"
#include <string.h>
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static spi_device_handle_t s_spi;

static void epd_wait_busy(void) {
    while (gpio_get_level(EPD_PIN_BUSY) == 1) {
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

static void epd_cmd(uint8_t cmd) {
    gpio_set_level(EPD_PIN_DC, 0);
    spi_transaction_t t = {.length = 8, .tx_buffer = &cmd};
    spi_device_polling_transmit(s_spi, &t);
}

static void epd_data(const uint8_t *data, size_t len) {
    gpio_set_level(EPD_PIN_DC, 1);
    spi_transaction_t t = {.length = len * 8, .tx_buffer = data};
    spi_device_polling_transmit(s_spi, &t);
}

void epd_init(void) {
    gpio_config_t out_cfg = {
        .pin_bit_mask = (1ULL << EPD_PIN_DC) | (1ULL << EPD_PIN_RST) | (1ULL << EPD_PIN_CS),
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config(&out_cfg);
    gpio_config_t in_cfg = {.pin_bit_mask = (1ULL << EPD_PIN_BUSY), .mode = GPIO_MODE_INPUT};
    gpio_config(&in_cfg);

    spi_bus_config_t bus = {
        .mosi_io_num = EPD_PIN_MOSI,
        .miso_io_num = -1,
        .sclk_io_num = EPD_PIN_SCLK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = EPD_BUF_LEN,
    };
    spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO);

    spi_device_interface_config_t dev = {
        .clock_speed_hz = 4 * 1000 * 1000,
        .mode = 0,
        .spics_io_num = EPD_PIN_CS,
        .queue_size = 1,
    };
    spi_bus_add_device(SPI2_HOST, &dev, &s_spi);

    gpio_set_level(EPD_PIN_RST, 0);
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(EPD_PIN_RST, 1);
    vTaskDelay(pdMS_TO_TICKS(10));
    epd_wait_busy();

    epd_cmd(0x12); /* SWRESET */
    epd_wait_busy();
}

void epd_clear(uint8_t *fb) {
    memset(fb, 0xFF, EPD_BUF_LEN);
}

void epd_draw_hline(uint8_t *fb, int x, int y, int w) {
    if (y < 0 || y >= EPD_HEIGHT) return;
    for (int i = x; i < x + w; i++) {
        if (i < 0 || i >= EPD_WIDTH) continue;
        int bit_idx = y * EPD_WIDTH + i;
        fb[bit_idx >> 3] &= (uint8_t)~(0x80 >> (bit_idx & 7));
    }
}

/* Minimal 3x5 placeholder glyph marker for bring-up; swap with full 5x7 font table before flashing. */
void epd_draw_text(uint8_t *fb, int x, int y, const char *text, int scale) {
    (void)fb; (void)x; (void)y; (void)text; (void)scale;
}

void epd_display(const uint8_t *fb) {
    epd_cmd(0x24); /* Write RAM (black/white) */
    epd_data(fb, EPD_BUF_LEN);
    epd_cmd(0x22); /* Display update control */
    uint8_t seq = 0xF7;
    epd_data(&seq, 1);
    epd_cmd(0x20); /* Master activation */
    epd_wait_busy();
}

void epd_sleep(void) {
    epd_cmd(0x10); /* Deep sleep mode */
    uint8_t mode = 0x01;
    epd_data(&mode, 1);
}
