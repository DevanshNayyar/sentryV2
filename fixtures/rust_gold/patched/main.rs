use std::path::Path;
pub fn handle_request(cmd: &str) {
    let _p = Path::new(cmd); // SAFE: std::path::Path::new
}
fn main() { handle_request("x"); }
