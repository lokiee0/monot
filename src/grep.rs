//! A grep of past transcripts by the assistant brings the memories that hold the words it looks for.

use std::sync::LazyLock;

use regex::Regex;
use serde_json::{Value, json};

use crate::{extract, git, index, pick, rules};

/// Where the coding agents keep their transcripts.
const STORES: [&str; 3] = [
    ".claude/projects",
    ".codex/sessions",
    ".codex/archived_sessions",
];
const MAX_WORDS: usize = 8;
/// Options of grep and rg whose value is not a pattern and is no number.
const VALUED: [&str; 6] = ["-g", "--glob", "-t", "--type", "--include", "-f"];

static CLASS: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\(\?[a-zA-Z]+\)|\\[bBsSwWdDn<>]").unwrap());
static WILD: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\[[^\]]*\]|\.[*+?]\??|\{[\d,]+\}").unwrap());

/// The memories for this tool call and its log line. A grep that finds none is logged here.
pub fn due(input: &Value, sid: &str, started: u128) -> crate::Result<Option<(String, Value)>> {
    if !input["agent_id"].is_null()
        || input["tool_name"] == "apply_patch"
        || !names_past(input, sid)
    {
        return Ok(None);
    }
    let words = words(input);
    if words.is_empty() {
        return Ok(None);
    }
    let query = words
        .iter()
        .map(|w| format!("`{w}`"))
        .collect::<Vec<_>>()
        .join(" ");
    let (_lock, mut s) = crate::load_session(sid)?;
    let asked = json!(crate::fnv(&query));
    let mut earlier = s["grepped"].as_array().cloned().unwrap_or_default();
    if earlier.contains(&asked) {
        return Ok(None);
    }
    earlier.push(asked);
    s["grepped"] = json!(earlier);

    let repo = git::Repo::find(input["cwd"].as_str().unwrap_or(""));
    let demote = extract::demote_on(&extract::settings_text(&crate::home()));
    let holds = |c: &index::Candidate| {
        let text = format!("{} {} {} {}", c.address, c.name, c.description, c.body).to_lowercase();
        2 * words
            .iter()
            .filter(|w| text.contains(&w.to_lowercase()))
            .count()
            >= words.len()
    };
    let (found, mut line) = crate::level2(&query, repo.as_ref(), sid, &s, demote, Some(&holds))?;
    let (addresses, lines): (Vec<String>, Vec<String>) = found.into_iter().unzip();
    addresses.iter().for_each(|a| crate::see(&mut s, a));
    crate::save_session(sid, &s)?;

    let text = format!("{}\n{}", crate::said(index::FRAME), lines.join("\n"));
    line["event"] = json!("grep_match");
    line["session"] = json!(sid);
    line["prompt_id"] = json!(pick::prompt_id(input));
    line["memories"] = json!(addresses);
    line["words"] = json!(words.len());
    if lines.is_empty() {
        line["chars"] = json!(0);
        line["ms"] = json!(crate::now_ms() - started);
        crate::log(line);
        return Ok(None);
    }
    line["chars"] = json!(text.chars().count());
    Ok(Some((text, line)))
}

/// Whether the call names a transcript other than the session's own. Claude Code's built-in memory lies beside them.
fn names_past(input: &Value, sid: &str) -> bool {
    let args = &input["tool_input"];
    ["command", "path", "glob"]
        .iter()
        .filter_map(|k| args[*k].as_str())
        .flat_map(|text| text.split(|c: char| c.is_whitespace() || "|;&()<>".contains(c)))
        .any(|w| STORES.iter().any(|s| w.contains(s)) && !w.contains(sid) && !w.contains("/memory"))
}

/// The plain words that the call's grep commands look for, each once.
fn words(input: &Value) -> Vec<String> {
    let args = &input["tool_input"];
    let patterns: Vec<String> = match args["pattern"]
        .as_str()
        .filter(|_| input["tool_name"] == "Grep")
    {
        Some(pattern) => vec![pattern.to_string()],
        None => rules::commands(args["command"].as_str().unwrap_or(""))
            .iter()
            .flat_map(|c| patterns(c))
            .collect(),
    };
    let mut out: Vec<String> = vec![];
    for word in patterns.iter().flat_map(|p| plain(p)) {
        if !out.contains(&word) {
            out.push(word);
        }
    }
    out.truncate(MAX_WORDS);
    out
}

/// The patterns of one shell command that runs grep or rg, none for one that leaves lines out (`-v`).
fn patterns(command: &[String]) -> Vec<String> {
    let is_grep = |w: &String| {
        let program = w.rsplit('/').next().unwrap_or(w);
        !w.starts_with('-') && (program == "rg" || program.ends_with("grep"))
    };
    let Some(at) = command.iter().position(is_grep) else {
        return vec![];
    };
    let (mut named, mut first) = (vec![], None);
    let mut args = command[at + 1..].iter();
    while let Some(arg) = args.next() {
        let short = arg.starts_with('-') && !arg.starts_with("--");
        if arg == "--" {
            first = first.or(args.next());
        } else if VALUED.contains(&arg.as_str()) {
            args.next();
        } else if short && arg.contains('v') {
            return vec![];
        } else if short && arg.ends_with('e') || arg == "--regexp" {
            named.extend(args.next().cloned());
        } else if first.is_none()
            && !arg.starts_with('-')
            && !arg.chars().all(|c| c.is_ascii_digit())
        {
            first = Some(arg);
        }
    }
    if named.is_empty() {
        first.cloned().into_iter().collect()
    } else {
        named
    }
}

/// A pattern cut at its regex signs, without the pieces that only match a transcript's JSON.
fn plain(pattern: &str) -> Vec<String> {
    let text = CLASS.replace_all(pattern, "|").replace('\\', "");
    WILD.replace_all(&text, "|")
        .split(['|', '(', ')', '^', '$', '*'])
        .map(|piece| {
            piece
                .trim()
                .trim_matches(['"', '\''])
                .trim()
                .replace('`', "")
        })
        .filter(|w| {
            w.chars().count() > 2
                && !w.contains("\":")
                && !w.contains(":\"")
                && w.contains(|c: char| c.is_alphabetic())
        })
        .collect()
}
