#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Tok<'input> {
    Arrow,
    ReverseArrow,
    Colon,
    Pipe,
    Lsqb,
    Rsqb,
    Comma,
    Lpar,
    Rpar,
    Star,
    Dot,
    Tilde,
    EqEq,
    NotEq,
    Le,
    Ge,
    Lt,
    Gt,
    Newline,
    ImportKw,
    FromKw,
    ExportKw,
    AsKw,
    QKw,
    BKw,
    IfKw,
    ElseKw,
    AndKw,
    OrKw,
    NotKw,
    UpperName(&'input str),
    Name(&'input str),
    Dotted(&'input str),
    Number(&'input str),
}

impl std::fmt::Display for Tok<'_> {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Tok::Arrow => write!(f, "->"),
            Tok::ReverseArrow => write!(f, "<-"),
            Tok::Colon => write!(f, ":"),
            Tok::Pipe => write!(f, "|"),
            Tok::Lsqb => write!(f, "["),
            Tok::Rsqb => write!(f, "]"),
            Tok::Comma => write!(f, ","),
            Tok::Lpar => write!(f, "("),
            Tok::Rpar => write!(f, ")"),
            Tok::Star => write!(f, "*"),
            Tok::Dot => write!(f, "."),
            Tok::Tilde => write!(f, "~"),
            Tok::EqEq => write!(f, "=="),
            Tok::NotEq => write!(f, "!="),
            Tok::Le => write!(f, "<="),
            Tok::Ge => write!(f, ">="),
            Tok::Lt => write!(f, "<"),
            Tok::Gt => write!(f, ">"),
            Tok::Newline => write!(f, "\\n"),
            Tok::ImportKw => write!(f, "import"),
            Tok::FromKw => write!(f, "from"),
            Tok::ExportKw => write!(f, "export"),
            Tok::AsKw => write!(f, "as"),
            Tok::QKw => write!(f, "q"),
            Tok::BKw => write!(f, "b"),
            Tok::IfKw => write!(f, "if"),
            Tok::ElseKw => write!(f, "else"),
            Tok::AndKw => write!(f, "and"),
            Tok::OrKw => write!(f, "or"),
            Tok::NotKw => write!(f, "not"),
            Tok::UpperName(s) | Tok::Name(s) | Tok::Dotted(s) | Tok::Number(s) => write!(f, "{s}"),
        }
    }
}

fn is_value_like(t: Option<Tok<'_>>) -> bool {
    matches!(
        t,
        Some(Tok::UpperName(_))
            | Some(Tok::Name(_))
            | Some(Tok::Dotted(_))
            | Some(Tok::Number(_))
            | Some(Tok::Rpar)
            | Some(Tok::Rsqb)
    )
}

pub fn tokenize(code: &str) -> Result<Vec<(usize, Tok<'_>, usize)>, &'static str> {
    let bytes = code.as_bytes();
    let mut out: Vec<(usize, Tok<'_>, usize)> = Vec::new();
    let mut i = 0;
    let mut prev: Option<Tok<'_>> = None;
    while i < bytes.len() {
        let start = i;
        let c = bytes[i];
        let tok = match c {
            b' ' | b'\t' | b'\r' | b'\x0b' | b'\x0c' => {
                i += 1;
                continue;
            }
            b'#' => {
                while i < bytes.len() && bytes[i] != b'\n' {
                    i += 1;
                }
                continue;
            }
            b'\n' => {
                i += 1;
                Tok::Newline
            }
            b'-' if code[i..].starts_with("->") => {
                i += 2;
                Tok::Arrow
            }
            b'<' if code[i..].starts_with("<-") => {
                i += 2;
                Tok::ReverseArrow
            }
            b'<' if code[i..].starts_with("<=") => {
                i += 2;
                Tok::Le
            }
            b'<' => {
                i += 1;
                Tok::Lt
            }
            b'>' if code[i..].starts_with(">=") => {
                i += 2;
                Tok::Ge
            }
            b'>' => {
                i += 1;
                Tok::Gt
            }
            b'=' if code[i..].starts_with("==") => {
                i += 2;
                Tok::EqEq
            }
            b'!' if code[i..].starts_with("!=") => {
                i += 2;
                Tok::NotEq
            }
            b'=' | b'!' => return Err("invalid character; use '==' or '!=' for comparison"),
            b'~' => {
                i += 1;
                Tok::Tilde
            }
            b':' => {
                i += 1;
                Tok::Colon
            }
            b'|' => {
                i += 1;
                Tok::Pipe
            }
            b'[' => {
                i += 1;
                Tok::Lsqb
            }
            b']' => {
                i += 1;
                Tok::Rsqb
            }
            b',' => {
                i += 1;
                Tok::Comma
            }
            b'(' => {
                i += 1;
                Tok::Lpar
            }
            b')' => {
                i += 1;
                Tok::Rpar
            }
            b'*' => {
                i += 1;
                Tok::Star
            }
            b'.' => {
                i += 1;
                Tok::Dot
            }
            b'0'..=b'9' => {
                i += 1;
                while i < bytes.len() && bytes[i].is_ascii_digit() {
                    i += 1;
                }
                if i < bytes.len() && bytes[i] == b'.' && i + 1 < bytes.len() && bytes[i + 1].is_ascii_digit() {
                    i += 1;
                    while i < bytes.len() && bytes[i].is_ascii_digit() {
                        i += 1;
                    }
                }
                Tok::Number(&code[start..i])
            }
            b'A'..=b'Z' => {
                i += 1;
                while i < bytes.len() && (bytes[i].is_ascii_uppercase() || bytes[i].is_ascii_digit()) {
                    i += 1;
                }
                Tok::UpperName(&code[start..i])
            }
            b'a'..=b'z' => {
                i += 1;
                while i < bytes.len() && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
                    i += 1;
                }
                // dotted navigation a.b.c is a single token (like Python)
                while i + 1 < bytes.len()
                    && bytes[i] == b'.'
                    && bytes[i + 1].is_ascii_lowercase()
                {
                    i += 1;
                    while i < bytes.len() && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
                        i += 1;
                    }
                }
                let word = &code[start..i];
                if word.contains('.') {
                    Tok::Dotted(word)
                } else {
                    // `q 0` (qubit reference) lexes as the q keyword when a number follows
                    let mut j = i;
                    while j < bytes.len() && (bytes[j] == b' ' || bytes[j] == b'\t') {
                        j += 1;
                    }
                    let number_follows = j < bytes.len() && bytes[j].is_ascii_digit();
                    match word {
                        "q" if prev == Some(Tok::Colon) || number_follows => Tok::QKw,
                        "b" if prev == Some(Tok::Colon) => Tok::BKw,
                        "if" if is_value_like(prev) => Tok::IfKw,
                        "else" if is_value_like(prev) => Tok::ElseKw,
                        "and" | "or" if is_value_like(prev) => {
                            if word == "and" { Tok::AndKw } else { Tok::OrKw }
                        }
                        "not" if matches!(
                            prev,
                            Some(Tok::IfKw) | Some(Tok::AndKw) | Some(Tok::OrKw) | Some(Tok::NotKw)
                        ) => Tok::NotKw,
                        "import" if matches!(
                            prev,
                            None | Some(Tok::Newline) | Some(Tok::Name(_)) | Some(Tok::Dotted(_))
                        ) => Tok::ImportKw,
                        "from" | "export" if matches!(prev, None | Some(Tok::Newline)) => {
                            if word == "from" { Tok::FromKw } else { Tok::ExportKw }
                        }
                        "as" if matches!(prev, Some(Tok::Name(_)) | Some(Tok::Dotted(_))) => Tok::AsKw,
                        _ => Tok::Name(word),
                    }
                }
            }
            _ => return Err("invalid character"),
        };
        out.push((start, tok, i));
        prev = Some(tok);
    }
    Ok(out)
}
