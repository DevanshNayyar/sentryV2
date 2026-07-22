#include <stdlib.h>
#include <stdio.h>
void handle_request(const char *cmd) {
  system(cmd); // SINK: system
}
int main(void){ handle_request("x"); return 0; }
