#include <stdlib.h>
#include <stdio.h>
void handle_request(const char *cmd) {
  puts(cmd); // SAFE: puts
}
int main(void){ handle_request("x"); return 0; }
