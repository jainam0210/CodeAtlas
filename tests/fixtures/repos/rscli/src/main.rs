mod config;

use config::{Config, Describe};

fn main() {
    let cfg = Config::load();
    println!("{}", cfg.describe());
}
