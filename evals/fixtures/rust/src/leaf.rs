use crate::api::Public as Parent;
use crate::rival as other;

pub trait Leaf: Parent {
    fn local(&self) -> i32 { 3 }

    fn run(&self) -> i32 {
        fn shared() -> i32 { 4 }
        shared() + self.local() + other::shared()
    }

    fn cycle_a(&self, n: u32) -> u32 {
        if n == 0 { 0 } else { self.cycle_b(n - 1) }
    }

    fn cycle_b(&self, n: u32) -> u32 {
        if n == 0 { 0 } else { self.cycle_a(n - 1) }
    }
}

pub fn dynamic(callbacks: &[fn() -> i32], index: usize) -> i32 {
    (callbacks[index])()
}
