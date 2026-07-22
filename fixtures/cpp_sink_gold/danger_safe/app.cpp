#include <cstdio>
void handle(char *buf, unsigned n, const char *src) {
    snprintf(buf, n, "%s", src);   /* bounded format write -> SILENT */
}
