//! A repo rule's `when` entries, and the showing of a rule that the start list left out, once a tool call touches them.

use std::fs;
use std::path::{Component, Path, PathBuf};

use serde_json::{Value, json};

use crate::index::{self, Candidate, Memory, Rank};

/// The most that one tool call adds.
const MAX_RULES: usize = 5;
const MAX_CHARS: usize = 2_000;

/// `file:<glob>` or `run:<first words>`, tidied, or None. A comma cannot stand inside the frontmatter's list.
pub fn entry(text: &str) -> Option<String> {
    let (kind, rest) = text.trim().split_once(':')?;
    if rest.contains([',', '\n']) {
        return None;
    }
    match kind {
        "file" => {
            let glob = rest.trim().trim_start_matches("./");
            let everything = glob.split('/').all(|s| matches!(s, "" | "**"));
            let outside = glob.starts_with(['/', '~']) || glob.split('/').any(|s| s == "..");
            (!everything && !outside).then(|| format!("file:{glob}"))
        }
        "run" => {
            let words = rest.split_whitespace().collect::<Vec<_>>().join(" ");
            (!words.is_empty()).then(|| format!("run:{words}"))
        }
        _ => None,
    }
}

/// The entries of a rule without a `when` line: the repo paths that its text names, and its backticked commands.
fn derived(text: &str) -> Vec<String> {
    let paths = crate::turn::paths_in(text).into_iter().filter(|p| !p.starts_with(['/', '~']));
    let mut out: Vec<String> = paths.filter_map(|p| entry(&format!("file:{}", p.split(':').next()?))).collect();
    // Every second piece between backticks stands inside a pair.
    for code in text.split('`').skip(1).step_by(2) {
        let mut words = code.split_whitespace();
        if let (Some(first), Some(second)) = (words.next(), words.next())
            && first.starts_with(|c: char| c.is_ascii_alphabetic())
            && !first.contains(['/', ':', '='])
        {
            out.extend(entry(&format!("run:{first} {second}")));
        }
    }
    out.sort();
    out.dedup();
    out
}

/// One segment of a path against one of a glob, where `*` is any run of characters.
fn segment(pattern: &[u8], text: &[u8]) -> bool {
    let (mut p, mut t, mut star) = (0, 0, None);
    while t < text.len() {
        if pattern.get(p) == Some(&b'*') {
            star = Some((p, t));
            p += 1;
        } else if pattern.get(p) == Some(&text[t]) {
            p += 1;
            t += 1;
        } else if let Some((at, from)) = star {
            (p, t, star) = (at + 1, from + 1, Some((at, from + 1)));
        } else {
            return false;
        }
    }
    pattern[p..].iter().all(|&c| c == b'*')
}

fn walk(pattern: &[&str], path: &[&str]) -> bool {
    match pattern.split_first() {
        None => path.is_empty(),
        Some((&"**", [])) => !path.is_empty(),
        Some((&"**", rest)) => (0..=path.len()).any(|i| walk(rest, &path[i..])),
        Some((first, rest)) => {
            path.split_first().is_some_and(|(s, tail)| segment(first.as_bytes(), s.as_bytes()) && walk(rest, tail))
        }
    }
}

/// The glob matches any end of `path` that starts at a folder, because a worktree inside the repo adds a prefix.
fn file_matches(glob: &str, path: &str) -> bool {
    let mut pattern: Vec<&str> = glob.split('/').collect();
    if let Some(last) = pattern.last_mut().filter(|s| s.is_empty()) {
        *last = "**";
    }
    let path: Vec<&str> = path.split('/').collect();
    (0..path.len()).any(|i| walk(&pattern, &path[i..]))
}

fn assignment(word: &str) -> bool {
    word.split_once('=').is_some_and(|(name, _)| {
        !name.is_empty() && !name.starts_with(|c: char| c.is_ascii_digit()) && name.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
    })
}

/// Each command of a shell line as its words: cut at `&&`, `||`, `;`, `|`, `&`, brackets and new lines, without quotes,
/// redirect signs, leading `NAME=value` words and here-document bodies.
fn commands(line: &str) -> Vec<Vec<String>> {
    let mut all: Vec<Vec<String>> = vec![];
    let (mut words, mut word) = (vec![], String::new());
    let (mut quote, mut wants_end, mut ends, mut before) = (None, false, Vec::<String>::new(), ' ');
    let mut chars = line.chars().chain(['\n']).peekable();
    while let Some(c) = chars.next() {
        let last = std::mem::replace(&mut before, c);
        if let Some(q) = quote {
            match c {
                _ if c == q => quote = None,
                '\\' if q == '"' => word.extend(chars.next()),
                _ => word.push(c),
            }
            continue;
        }
        match c {
            '\'' | '"' => quote = Some(c),
            '\\' => word.extend(chars.next().filter(|&n| n != '\n')),
            ' ' | '\t' | '\r' | '\n' | ';' | '|' | '&' | '(' | ')' | '<' | '>' => {
                if !word.is_empty() {
                    let done = std::mem::take(&mut word);
                    if std::mem::take(&mut wants_end) { ends.push(done) } else { words.push(done) }
                }
                match c {
                    '<' if chars.next_if_eq(&'<').is_some() => {
                        if chars.next_if_eq(&'<').is_none() {
                            chars.next_if_eq(&'-');
                            wants_end = true;
                        }
                    }
                    ' ' | '\t' | '\r' | '<' | '>' => {}
                    '&' if last == '>' || chars.peek() == Some(&'>') => {}
                    _ => {
                        let command: Vec<String> = words.drain(..).skip_while(|w: &String| assignment(w)).collect();
                        if !command.is_empty() {
                            all.push(command);
                        }
                        if c == '\n' {
                            for end in ends.drain(..) {
                                while chars.peek().is_some() {
                                    let body: String = chars.by_ref().take_while(|&c| c != '\n').collect();
                                    if body.trim() == end {
                                        break;
                                    }
                                }
                            }
                        }
                    }
                }
            }
            _ => word.push(c),
        }
    }
    all
}

/// The paths and the commands of one tool call. Codex names a file only in a shell command or an apply_patch.
fn touched(input: &Value) -> (Vec<PathBuf>, Vec<Vec<String>>) {
    let cwd = PathBuf::from(input["cwd"].as_str().unwrap_or(""));
    let args = &input["tool_input"];
    let at = |dir: &Path, path: &str| match path.strip_prefix("~/") {
        Some(rest) => crate::user_home().join(rest),
        None => dir.join(path),
    };
    let named = ["file_path", "notebook_path", "path"].iter().filter_map(|k| args[*k].as_str());
    let mut paths: Vec<PathBuf> = named.map(|p| at(&cwd, p)).collect();
    let text = args["command"].as_str().unwrap_or("");
    let heads = ["*** Add File: ", "*** Update File: ", "*** Delete File: ", "*** Move to: "];
    let patched = text.lines().filter_map(|l| heads.iter().find_map(|head| l.strip_prefix(head)));
    paths.extend(patched.map(|p| at(&cwd, p.trim())));
    let mut ran = vec![];
    if input["tool_name"] != "apply_patch" {
        let mut dir = cwd.clone();
        for words in commands(text) {
            if words.len() == 2 && words[0] == "cd" && !words[1].contains('$') {
                dir = at(&dir, &words[1]);
                continue;
            }
            paths.extend(words.iter().filter(|w| !w.starts_with('-')).map(|w| at(&dir, w)));
            ran.push(words);
        }
    }
    (paths, ran)
}

/// The path from the repo root, or None for a path outside it.
fn inside(path: &Path, roots: &[PathBuf]) -> Option<String> {
    let mut clean = PathBuf::new();
    for part in path.components() {
        match part {
            Component::CurDir => {}
            Component::ParentDir => {
                clean.pop();
            }
            part => clean.push(part),
        }
    }
    let under = |p: &Path| roots.iter().find_map(|r| Some(p.strip_prefix(r).ok()?.to_string_lossy().into_owned()));
    under(&clean).or_else(|| under(&fs::canonicalize(&clean).ok()?)).filter(|rest| !rest.is_empty())
}

fn folder() -> PathBuf {
    crate::home().join("sessions")
}

/// A new context: what was shown is forgotten, and the repo's rules that have entries go into the session's rule file.
/// The first `listed` of `rules` are on the start list.
pub fn arm(sid: &str, root: Option<&Path>, rules: &[(Memory, Candidate)], listed: usize) -> crate::Result<()> {
    let own = format!("{sid}.");
    for file in fs::read_dir(folder()).into_iter().flatten().flatten() {
        let name = file.file_name();
        let name = name.to_string_lossy();
        if name.starts_with(&own) && name.ends_with(".shown") {
            let _ = fs::remove_file(file.path());
        }
    }
    let rows: Vec<Value> = rules
        .iter()
        .enumerate()
        .filter_map(|(i, (m, c))| {
            let when = if m.when.is_empty() { derived(&format!("{}\n{}", c.description, m.body)) } else { m.when.clone() };
            let by = match m.by {
                Rank::You => "you",
                Rank::Brief => "brief",
                Rank::Unknown => "",
            };
            (!when.is_empty())
                .then(|| json!({"address": c.address, "description": c.description, "when": when, "by": by, "listed": i < listed}))
        })
        .collect();
    let file = folder().join(format!("{sid}.rules"));
    match root.filter(|_| !rows.is_empty()) {
        Some(root) => {
            let real = fs::canonicalize(root).unwrap_or_else(|_| root.to_path_buf());
            crate::write_atomic(&file, &json!({"roots": [root, real], "rules": rows}).to_string())?;
        }
        None => {
            let _ = fs::remove_file(file);
        }
    }
    Ok(())
}

/// As `index::flag_note`, read from `flags.jsonl`, so that the tool hook opens no index.
fn flagged(address: &str, file: &Path) -> bool {
    let changed = fs::metadata(file).and_then(|m| m.modified()).ok();
    let changed = changed.and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map_or(0, |d| d.as_millis() as i64);
    let now = crate::now_ms() as i64;
    fs::read_to_string(crate::home().join("flags.jsonl"))
        .unwrap_or_default()
        .lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .any(|v| v["address"] == address && v["at"].as_i64().is_some_and(|at| index::flag_holds(at, changed, now)))
}

/// The text of the rules that this tool call brings, and its log line. The main conversation gets the rules that the
/// start list left out, and a subagent, which never saw the list, gets all. Of parallel calls, the one that creates a
/// rule's `.shown` file shows it.
pub fn due(input: &Value, sid: &str) -> Option<(String, Value)> {
    let list: Value = serde_json::from_str(&fs::read_to_string(folder().join(format!("{sid}.rules"))).ok()?).ok()?;
    let agent = &input["agent_id"];
    let context = if agent.is_null() { "main" } else { agent.as_str().filter(|a| crate::plain(a))? };
    let roots: Vec<PathBuf> = list["roots"].as_array()?.iter().filter_map(|r| r.as_str().map(PathBuf::from)).collect();
    let (paths, ran) = touched(input);
    let files: Vec<String> = paths.iter().filter_map(|p| inside(p, &roots)).collect();
    let matches = |entry: &str| match entry.split_once(':') {
        Some(("file", glob)) => files.iter().any(|f| file_matches(glob, f)),
        Some(("run", first)) => {
            let first: Vec<&str> = first.split(' ').collect();
            ran.iter().any(|words| words.len() >= first.len() && words.iter().zip(&first).all(|(a, b)| a == b))
        }
        _ => false,
    };

    let (mut lines, mut memories, mut entries, mut size) = (Vec::new(), Vec::new(), Vec::new(), 0);
    for rule in list["rules"].as_array()? {
        if lines.len() == MAX_RULES {
            break;
        }
        if agent.is_null() && rule["listed"] == true {
            continue;
        }
        let when = rule["when"].as_array().into_iter().flatten().filter_map(Value::as_str);
        let (Some(hit), Some(address)) = (when.clone().find(|e| matches(e)), rule["address"].as_str()) else {
            continue;
        };
        let claim = folder().join(format!("{sid}.{context}.{}.shown", address.rsplit('/').next().unwrap_or_default()));
        let file = crate::home().join("repos").join(format!("{address}.md"));
        if claim.exists() {
            continue;
        }
        let Ok(text) = fs::read_to_string(&file) else { continue };
        if flagged(address, &file) {
            continue;
        }
        let memory = index::parse(&text);
        let whose = if memory.by == Rank::You { "the user's rule" } else { "a rule" };
        let line = format!(
            "Monot: {whose} for this repo, for work on `{}`: {}. Follow it now and for the rest of this session, also in \
             what you changed before you saw this. ({address})",
            hit.split_once(':').map_or(hit, |(_, v)| v),
            memory.description.trim_end_matches('.'),
        );
        let line: String = line.chars().take(MAX_CHARS).collect();
        let chars = line.chars().count() + usize::from(!lines.is_empty());
        if size + chars > MAX_CHARS {
            break;
        }
        if fs::File::create_new(&claim).is_err() {
            continue;
        }
        size += chars;
        lines.push(line);
        memories.push(address.to_string());
        entries.push(hit.to_string());
    }
    if lines.is_empty() {
        return None;
    }
    // The main conversation holds these now, so no prompt and no pick gives them again.
    if agent.is_null()
        && let Ok((_lock, mut s)) = crate::load_session(sid)
    {
        memories.iter().for_each(|address| crate::see(&mut s, address));
        let _ = crate::save_session(sid, &s);
    }
    let line = json!({"event": "rule", "session": sid, "agent": !agent.is_null(), "memories": memories, "entries": entries,
                      "chars": size});
    Some((lines.join("\n"), line))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_glob_keeps_a_star_inside_one_folder() {
        for (glob, path, hit) in [
            ("web/**", "web/a.js", true),
            ("web/**", "web/pages/a.js", true),
            ("web/**", "trees/one/web/a.js", true),
            ("web/**", "web", false),
            ("web/**", "website/a.js", false),
            ("web/", "web/a.js", true),
            ("web/*.js", "web/a.js", true),
            ("web/*.js", "web/pages/a.js", false),
            ("web/**/*.js", "web/a.js", true),
            ("web/**/*.js", "web/pages/deep/a.js", true),
            ("*.sql", "db/schema.sql", true),
            ("*.sql", "db/schema.sqlite", false),
            ("db/schema.sql", "db/schema.sql", true),
            ("db/schema.sql", "mydb/schema.sql", false),
            ("a*b*c", "aXXbYbZc", true),
            ("a*b*c", "aXXbYbZ", false),
        ] {
            assert_eq!(file_matches(glob, path), hit, "{glob} {path}");
        }
    }

    #[test]
    fn a_shell_line_is_cut_into_commands() {
        let cut = |line: &str| commands(line).iter().map(|c| c.join(" ")).collect::<Vec<_>>();
        assert_eq!(cut("cd web && A=1 B='x y' npm test || echo no; ls|wc -l &\nmake"), ["cd web", "npm test", "echo no", "ls", "wc -l", "make"]);
        assert_eq!(cut("cat >web/a.js <<-'EOF' 2>&1\ncargo fmt\n\tEOF\necho \"a; b\" (c)"), ["cat web/a.js 2 1", "echo a; b", "c"]);
        assert_eq!(cut("grep x <<< web/a.js"), ["grep x web/a.js"]);
    }

    #[test]
    fn entries_are_tidied_and_derived_from_a_rules_text() {
        assert_eq!(entry(" file:./web/** ").unwrap(), "file:web/**");
        assert_eq!(entry("run: cargo   fmt").unwrap(), "run:cargo fmt");
        for bad in ["web/**", "file:", "file:**", "file:**/**", "file:/etc/x", "file:~/x", "file:a/../b", "run: ", "read:x", "run:a,b"] {
            assert_eq!(entry(bad), None, "{bad}");
        }
        let text = "Edit src/web/routes.rs:12, not ~/notes/a.md. Run `make routes --all`, `by: you`, `src/x.sh -v` and `pnpm`.";
        assert_eq!(derived(text), ["file:src/web/routes.rs", "file:src/x.sh", "run:make routes"]);
    }
}
