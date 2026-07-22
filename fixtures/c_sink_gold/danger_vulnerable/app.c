#include <string.h>
void handle(char *dst, const char *src) {
    strcpy(dst, src);   /* CWE-676 unbounded copy -> FIRES */
}
