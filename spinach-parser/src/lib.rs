use lalrpop_util::ParseError;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use serde_json::json;

mod ast;
mod lexer;
mod spinach;

use ast::{Atom, Part, Statement, Target};

fn line_col(code: &str, offset: usize) -> (usize, usize) {
    let mut line = 1;
    let mut col = 1;
    for (i, ch) in code.char_indices() {
        if i >= offset {
            break;
        }
        if ch == '\n' {
            line += 1;
            col = 1;
        } else {
            col += 1;
        }
    }
    (line, col)
}

fn locate(code: &str, err: ParseError<usize, lexer::Tok<'_>, &'static str>) -> (usize, usize, String) {
    match err {
        ParseError::InvalidToken { location } => {
            let (line, col) = line_col(code, location);
            let ch = code[location..].chars().next().unwrap_or(' ');
            (line, col, format!("invalid character '{ch}'"))
        }
        ParseError::UnrecognizedEof { location, .. } => {
            let (line, col) = line_col(code, location);
            (line, col, "unexpected end of input".to_string())
        }
        ParseError::UnrecognizedToken { token, .. } => {
            let (line, col) = line_col(code, token.0);
            (line, col, format!("unexpected token '{}'", token.1))
        }
        ParseError::User { error } => (1, 1, error.to_string()),
        other => (1, 1, format!("{other:?}")),
    }
}

fn expect_q(name: &str) -> Result<(), String> {
    if name == "q" {
        Ok(())
    } else {
        Err(format!("expected 'q' before a qubit index, got '{name}'"))
    }
}

fn convert_atom(atom: &mut Atom) -> Result<(), String> {
    match atom {
        Atom::QubitRef(name, num) => {
            expect_q(name)?;
            *atom = Atom::Num(*num);
        }
        Atom::List(items) => {
            for item in items.iter_mut() {
                convert_atom(item)?;
            }
        }
        _ => {}
    }
    Ok(())
}

fn convert_target(target: &mut Target) -> Result<(), String> {
    match target {
        Target::QubitRef(name, num) => {
            expect_q(name)?;
            *target = Target::Num(*num);
        }
        Target::List(items) => {
            for item in items.iter_mut() {
                convert_atom(item)?;
            }
        }
        _ => {}
    }
    Ok(())
}

fn convert_parts(parts: &mut [Part]) -> Result<(), String> {
    for part in parts.iter_mut() {
        match part {
            Part::Gate { args, .. } | Part::Call { args, .. } => {
                for arg in args.iter_mut() {
                    convert_atom(arg)?;
                }
            }
            Part::Group { parts: inner } => convert_parts(inner)?,
            Part::Controlled { inner, controls } => {
                convert_parts(std::slice::from_mut(inner.as_mut()))?;
                for ctl in controls.iter_mut() {
                    convert_atom(ctl)?;
                }
            }
            Part::Ref { .. } => {}
        }
    }
    Ok(())
}

fn validate(statements: &mut [Statement]) -> Result<(), String> {
    for stmt in statements.iter_mut() {
        match stmt {
            Statement::QubitDecl { index, .. } | Statement::BitDecl { index, .. } => {
                index.as_index("declaration index")?;
            }
            Statement::ListDecl { items, .. } => {
                for item in items.iter_mut() {
                    convert_atom(item)?;
                }
            }
            Statement::InstructionDecl { name, params, pipeline, .. } => {
                let mut seen = std::collections::HashSet::new();
                for p in params.iter() {
                    if !seen.insert(p) {
                        return Err(format!("pipeline {name:?} declares parameter {p:?} twice"));
                    }
                }
                convert_parts(pipeline)?
            }
            Statement::Action {
                target,
                count,
                pipeline,
            } => {
                convert_target(target)?;
                if let Some(c) = count {
                    c.as_index("repeat count")?;
                }
                convert_parts(pipeline)?;
            }
            Statement::Import { .. } | Statement::FromImport { .. } | Statement::Export { .. } => {}
            Statement::Conditional {
                target,
                if_pipeline,
                else_pipeline,
                ..
            } => {
                convert_target(target)?;
                convert_parts(if_pipeline)?;
                if let Some(else_parts) = else_pipeline {
                    convert_parts(else_parts)?;
                }
            }
        }
    }
    Ok(())
}

fn parse_inner(code: &str) -> Result<Vec<Statement>, (usize, usize, String)> {
    let tokens = lexer::tokenize(code).map_err(|e| (1, 1, e.to_string()))?;
    let tokens: Vec<Result<(usize, lexer::Tok<'_>, usize), &'static str>> =
        tokens.into_iter().map(Ok).collect();
    let mut statements = spinach::StartParser::new()
        .parse(tokens)
        .map_err(|e| locate(code, e))?;
    validate(&mut statements).map_err(|msg| (1, 1, msg))?;
    Ok(statements)
}

#[pyfunction]
fn parse(code: &str) -> PyResult<String> {
    match parse_inner(code) {
        Ok(statements) => serde_json::to_string(&statements)
            .map_err(|e| PyValueError::new_err(format!("serialization error: {e}"))),
        Err((line, col, msg)) => Err(PyValueError::new_err(format!("line {line}, col {col}: {msg}"))),
    }
}

#[pyfunction]
fn try_parse(code: &str) -> PyResult<String> {
    let result = match parse_inner(code) {
        Ok(statements) => json!({ "ok": true, "statements": statements }),
        Err((line, col, msg)) => json!({ "ok": false, "line": line, "col": col, "message": msg }),
    };
    serde_json::to_string(&result).map_err(|e| PyValueError::new_err(format!("serialization error: {e}")))
}

#[pymodule]
fn spinach_parser(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(parse, m)?)?;
    m.add_function(wrap_pyfunction!(try_parse, m)?)?;
    Ok(())
}

#[cfg(test)]
mod span_tests {
    use super::*;

    #[test]
    fn declaration_and_import_spans_are_byte_offsets() {
        let code = "q0 : q 0\npair : [q0, q1]\nrot(t) : RZ(t)\nfrom bell import bell\nimport adder as add\nq0 -> rot(0.5)\n";
        let stmts = parse_inner(code).unwrap();
        let span_of = |s: &Statement| -> (usize, usize) {
            match s {
                Statement::QubitDecl { span, .. }
                | Statement::BitDecl { span, .. }
                | Statement::ListDecl { span, .. }
                | Statement::InstructionDecl { span, .. }
                | Statement::Import { span, .. }
                | Statement::FromImport { span, .. } => span.unwrap(),
                other => panic!("unexpected statement {other:?}"),
            }
        };
        let names = ["q0", "pair", "rot", "bell", "add"];
        for (stmt, name) in stmts.iter().zip(names) {
            let (l, r) = span_of(stmt);
            assert_eq!(&code[l..r], name, "span of {name}");
        }
        assert!(matches!(stmts[5], Statement::Action { .. }));
    }

    #[test]
    fn spans_survive_json_roundtrip() {
        let code = "q0 : q 0\n";
        let json = serde_json::to_string(&parse_inner(code).unwrap()).unwrap();
        assert!(json.contains("\"span\":[0,2]"), "json was: {json}");
    }
}
