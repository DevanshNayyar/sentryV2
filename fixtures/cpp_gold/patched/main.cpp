#include <cstdlib>
#include <string>
void handle_request(const std::string &cmd) {
  std::string s = cmd; // SAFE: no system call
}
int main(){ handle_request("x"); return 0; }
