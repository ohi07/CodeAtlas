//! Native Tree-sitter adapter for extracting import statements with source lines.
pub trait Parser {
    fn imports(&self, source: &[u8]) -> Result<Vec<String>, String>;
}

pub enum Language {
    Python,
    JavaScript,
    TypeScript,
    Tsx,
}

impl Language {
    pub fn statements(&self, source: &[u8]) -> Result<Vec<(usize, String)>, String> {
        let grammar = match self {
            Self::Python => tree_sitter_python::LANGUAGE,
            Self::JavaScript => tree_sitter_javascript::LANGUAGE,
            Self::TypeScript => tree_sitter_typescript::LANGUAGE_TYPESCRIPT,
            Self::Tsx => tree_sitter_typescript::LANGUAGE_TSX,
        };
        let mut parser = tree_sitter::Parser::new();
        parser.set_language(&grammar.into()).map_err(|e| e.to_string())?;
        let tree = parser.parse(source, None).ok_or("parse failed")?;
        if tree.root_node().has_error() {
            return Err("invalid syntax".into());
        }
        let mut result = Vec::new();
        let mut stack = vec![tree.root_node()];
        while let Some(node) = stack.pop() {
            if matches!(node.kind(), "import_statement" | "import_from_statement")
                || (node.kind() == "export_statement" && node.child_by_field_name("source").is_some())
            {
                result.push((node.start_position().row + 1, node.utf8_text(source).map_err(|e| e.to_string())?.to_owned()));
            } else {
                for i in (0..node.named_child_count()).rev() {
                    if let Some(child) = node.named_child(i) {
                        stack.push(child);
                    }
                }
            }
        }
        Ok(result)
    }
}

impl Parser for Language {
    fn imports(&self, source: &[u8]) -> Result<Vec<String>, String> {
        Ok(self.statements(source)?.into_iter().map(|(_, s)| s).collect())
    }
}

#[test]
fn extracts_imports() {
    for (lang, stmt) in [
        (Language::Python, "from . import x"),
        (Language::JavaScript, "import x from './x';"),
        (Language::TypeScript, "import type { X } from './x';"),
        (Language::Tsx, "export { X } from './x';"),
    ] {
        assert_eq!(lang.statements(format!("\n{stmt}").as_bytes()).unwrap(), vec![(2, stmt.to_owned())]);
    }
}
