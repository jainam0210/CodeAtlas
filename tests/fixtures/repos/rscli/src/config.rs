/// Program configuration.
pub struct Config {
    name: String,
}

pub trait Describe {
    fn describe(&self) -> String;
}

impl Config {
    pub fn load() -> Self {
        Config { name: String::from("rscli") }
    }

    pub fn name(&self) -> &str {
        &self.name
    }
}

impl Describe for Config {
    fn describe(&self) -> String {
        format!("config {}", self.name())
    }
}
