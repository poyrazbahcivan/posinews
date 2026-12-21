/*
 * PosiNews v2 Daily Uplifting Headline Desk Display (ESP32-C3 + 2.9in e-paper).
 *
 * Fetches the local edition JSON over Wi-Fi, runs the transformer-free C99
 * hashed n-gram student ON-CHIP (zero cloud LLM calls), picks the highest
 * uplifting minus loaded headline, renders to e-paper, and deep-sleeps 6 hours.
 *
 * Status: inference kernel cross-compiled for riscv32 (rv32imc). Full ESP-IDF
 * firmware is NOT yet compiled or flashed on physical hardware.
 */
#include <stdio.h>
#include <string.h>
#include "cJSON.h"
#include "esp_event.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_sleep.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "epd_2in9.h"
#include "posinews.h"

#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "config.example.h"
#endif

#define TAG "posinews_epd"
#define SLEEP_HOURS 6
#define MAX_JSON_BYTES (48 * 1024)

static char s_http_buf[MAX_JSON_BYTES];
static int s_http_len = 0;
static uint8_t s_fb[EPD_BUF_LEN];

static esp_err_t http_handler(esp_http_client_event_t *evt) {
    if (evt->event_id == HTTP_EVENT_ON_DATA && s_http_len + evt->data_len < MAX_JSON_BYTES - 1) {
        memcpy(s_http_buf + s_http_len, evt->data, (size_t)evt->data_len);
        s_http_len += evt->data_len;
        s_http_buf[s_http_len] = '\0';
    }
    return ESP_OK;
}

static float score_headline_on_chip(const char *title) {
    pn_student_run((const uint8_t *)title, strlen(title));
    float *logits = pn_student_output();
    /* Manifest layout: tone [0..2] (uplifting, neutral, distressing), loaded [5] */
    float uplift_margin = logits[0] - logits[2];
    float loaded_logit = logits[5];
    return uplift_margin - 0.5f * loaded_logit;
}

static void render_top_headline(const char *json_str) {
    cJSON *root = cJSON_Parse(json_str);
    if (!root) {
        ESP_LOGE(TAG, "JSON parse failed");
        return;
    }
    cJSON *stories = cJSON_GetObjectItem(root, "stories");
    const char *best_title = "No headlines available today.";
    const char *best_pub = "PosiNews";
    float best_score = -1e9f;

    cJSON *story = NULL;
    cJSON_ArrayForEach(story, stories) {
        cJSON *jt = cJSON_GetObjectItem(story, "calm_title");
        if (!cJSON_IsString(jt)) jt = cJSON_GetObjectItem(story, "title");
        cJSON *jp = cJSON_GetObjectItem(story, "publisher");
        if (!cJSON_IsString(jt)) continue;
        float sc = score_headline_on_chip(jt->valuestring);
        if (sc > best_score) {
            best_score = sc;
            best_title = jt->valuestring;
            best_pub = cJSON_IsString(jp) ? jp->valuestring : "Unknown";
        }
    }

    ESP_LOGI(TAG, "On-chip pick (score=%.2f): %s (%s)", best_score, best_title, best_pub);
    epd_init();
    epd_clear(s_fb);
    epd_draw_text(s_fb, 8, 8, "POSINEWS DAILY", 2);
    epd_draw_hline(s_fb, 8, 26, EPD_WIDTH - 16);
    epd_draw_text(s_fb, 8, 38, best_title, 1);
    epd_draw_text(s_fb, 8, 108, best_pub, 1);
    epd_display(s_fb);
    epd_sleep();
    cJSON_Delete(root);
}

void app_main(void) {
    ESP_ERROR_CHECK(nvs_flash_init());
    pn_student_init();

    esp_netif_init();
    esp_event_loop_create_default();
    esp_netif_t *net = esp_netif_create_default_wifi_sta();
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    wifi_config_t wifi_cfg = {0};
    strncpy((char *)wifi_cfg.sta.ssid, PN_WIFI_SSID, sizeof(wifi_cfg.sta.ssid) - 1);
    strncpy((char *)wifi_cfg.sta.password, PN_WIFI_PASSWORD, sizeof(wifi_cfg.sta.password) - 1);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_connect());

    esp_netif_ip_info_t info = {0};
    for(int i=0;i<100 && !info.ip.addr;i++) {
        vTaskDelay(pdMS_TO_TICKS(200));
        esp_netif_get_ip_info(net,&info);
    }
    s_http_len = 0;
    esp_http_client_config_t http_cfg = {
        .url = PN_DIGEST_URL,
        .event_handler = http_handler,
        .timeout_ms = 8000,
    };
    esp_http_client_handle_t client = esp_http_client_init(&http_cfg);
    if (client && esp_http_client_perform(client) == ESP_OK && esp_http_client_get_status_code(client)==200 && esp_http_client_is_complete_data_received(client)) {
        render_top_headline(s_http_buf);
    } else {
        ESP_LOGW(TAG, "Edition fetch failed; retrying next wake cycle");
    }
    if(client) esp_http_client_cleanup(client);

    esp_sleep_enable_timer_wakeup((uint64_t)SLEEP_HOURS * 3600ULL * 1000000ULL);
    esp_deep_sleep_start();
}
