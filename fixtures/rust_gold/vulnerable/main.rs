use std::process::Command;
pub fn handle_request(cmd: &str) {
    Command::new(cmd).spawn().ok(); // SINK: std::process::Command::new
}
fn main() { handle_request("x"); }
