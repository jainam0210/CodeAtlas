pub trait Base {
    fn work(&self) -> i32 { shared() }
}

pub fn shared() -> i32 { 1 }
