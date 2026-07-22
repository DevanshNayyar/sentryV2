#include <cstdlib>
#include <string>
void handle_request(const std::string &cmd) {
  std::system(cmd.c_str()); // SINK: system
}
int main(){ handle_request("x"); return 0; }
