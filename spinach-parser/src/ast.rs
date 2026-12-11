use serde::Serialize;

/// Byte-offset span of a token in the source: (start, end).
pub type Span = (usize, usize);

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(untagged)]
pub enum Num {
    Int(i64),
    Float(f64),
}

impl Num {
    pub fn as_index(&self, what: &str) -> Result<i64, String> {
        match self {
            Num::Int(i) if *i >= 0 => Ok(*i),
            _ => Err(format!("{what} must be a non-negative integer, got {self:?}")),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(untagged)]
pub enum Atom {
    Name(String),
    Num(Num),
    QubitRef(String, Num),
    Dotted(String),
    List(Vec<Atom>),
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(untagged)]
pub enum Target {
    Name(String),
    Num(Num),
    List(Vec<Atom>),
    QubitRef(String, Num),
    Dotted(String),
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Part {
    Gate { name: String, args: Vec<Atom> },
    Ref { name: String, rev: bool },
    Call { name: String, args: Vec<Atom>, rev: bool },
    Group { parts: Vec<Part> },
    Controlled { inner: Box<Part>, controls: Vec<Atom> },
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Cond {
    Bit { name: String },
    Compare { name: String, op: String, value: Num },
    Not { cond: Box<Cond> },
    And { conds: Vec<Cond> },
    Or { conds: Vec<Cond> },
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Statement {
    QubitDecl {
        name: String,
        register: Option<String>,
        index: Num,
        #[serde(skip_serializing_if = "Option::is_none")]
        span: Option<Span>,
    },
    BitDecl {
        name: String,
        register: Option<String>,
        index: Num,
        #[serde(skip_serializing_if = "Option::is_none")]
        span: Option<Span>,
    },
    ListDecl {
        name: String,
        items: Vec<Atom>,
        #[serde(skip_serializing_if = "Option::is_none")]
        span: Option<Span>,
    },
    InstructionDecl {
        name: String,
        params: Vec<String>,
        pipeline: Vec<Part>,
        #[serde(skip_serializing_if = "Option::is_none")]
        span: Option<Span>,
    },
    Action {
        target: Target,
        count: Option<Num>,
        pipeline: Vec<Part>,
    },
    Import {
        module: String,
        alias: Option<String>,
        #[serde(skip_serializing_if = "Option::is_none")]
        span: Option<Span>,
    },
    FromImport {
        module: String,
        items: Vec<(String, Option<String>)>,
        star: bool,
        #[serde(skip_serializing_if = "Option::is_none")]
        span: Option<Span>,
    },
    Export {
        names: Vec<String>,
        star: bool,
    },
    Conditional {
        target: Target,
        cond: Cond,
        if_pipeline: Vec<Part>,
        else_pipeline: Option<Vec<Part>>,
    },
}
