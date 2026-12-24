//! Interface for future Tree-sitter language adapters.
pub trait Parser {
    fn imports(&self, source: &[u8]) -> Result<Vec<String>, String>;
}
