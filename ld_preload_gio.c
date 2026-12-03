/**
 * ld_preload_gio.c — LD_PRELOAD библиотека для блокировки загрузки GIO/GVFS модулей.
 *
 * Перехватывает dlopen/g_module_open и блокирует загрузку GIO-модулей,
 * которые могут конфликтовать с системными библиотеками (libgvfsdbus.so).
 *
 * Используется в AppImage для предотвращения ошибок:
 *   "undefined symbol: g_variant_builder_init_static"
 *   "Failed to load module: /usr/lib/.../gio/modules/libgvfsdbus.so"
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

/* Список путей, которые нужно блокировать */
static const char* blocked_paths[] = {
    "libgvfsdbus.so",
    "gio/modules/",
    "gvfs/",
    NULL
};

/* Проверить, блокируется ли данный путь */
static int should_block(const char* path) {
    if (!path) return 0;

    for (int i = 0; blocked_paths[i] != NULL; i++) {
        if (strstr(path, blocked_paths[i]) != NULL) {
            return 1;
        }
    }
    return 0;
}

/* Перехват dlopen */
void* dlopen(const char* filename, int flags) {
    void* (*original_dlopen)(const char*, int);
    void* result;

    original_dlopen = dlsym(RTLD_NEXT, "dlopen");

    if (should_block(filename)) {
        fprintf(stderr, "[gio_preload] Blocking dlopen: %s\n", filename);
        return NULL;
    }

    result = original_dlopen(filename, flags);
    return result;
}

/* Перехват dlclose — не блокируем */
int dlclose(void* handle) {
    int (*original_dlclose)(void*);
    original_dlclose = dlsym(RTLD_NEXT, "dlclose");
    return original_dlclose(handle);
}

/* Перехват dlsym — не блокируем */
void* dlsym(void* handle, const char* symbol) {
    void* (*original_dlsym)(void*, const char*);
    original_dlsym = dlsym(RTLD_NEXT, "dlsym");
    return original_dlsym(handle, symbol);
}
