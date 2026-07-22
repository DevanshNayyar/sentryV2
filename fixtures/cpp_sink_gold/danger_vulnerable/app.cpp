#include <cstdio>
void handle(char *buf, const char *src) {
    sprintf(buf, "%s", src);   /* CWE-676 unbounded format write -> FIRES */
}
