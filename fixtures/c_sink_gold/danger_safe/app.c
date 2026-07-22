#include <string.h>
void handle(char *dst, const char *src, unsigned n) {
    strncpy(dst, src, n);   /* bounded copy -> SILENT */
}
