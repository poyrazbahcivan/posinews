idf_component_register(
    SRCS "main.c" "epd_2in9.c" "text.c" "../../../engine/src/student.c"
    INCLUDE_DIRS "." "../../../engine/include" "../../../engine/build"
    REQUIRES esp_wifi esp_event esp_netif nvs_flash esp_http_client esp_hw_support driver json
)
target_compile_options(${COMPONENT_LIB} PRIVATE -Os -std=c99)
