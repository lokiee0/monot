use crate::turn::{Found, TICKET, commits_in, norm_path, paths_in, prs_in, resolve, tickets};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

/// 800 tokens at 2.6 characters a token, the median over 727 text-only replies in Claude 5 transcripts here.
const BUDGET_CHARS: usize = 2080;
pub const RETIRE_SECS: u64 = 7 * 86400;
/// Common words of a greeting, a filler or a generic heading, and the agents' names. A heading made only of these
/// and of numbers is no task name.
// ken: a word list, a known limit: a heading with a common word that is not here still becomes a name.
const OPENERS: &[&str] = &[
    "hey", "hi", "hello", "there", "thanks", "thank", "you", "ok", "okay", "please", "good", "morning",
    "afternoon", "evening", "quick", "question", "one", "more", "thing", "next", "step", "follow", "up", "also",
    "so", "now", "well", "sorry", "great", "yes", "no", "sure", "wait", "again", "claude", "codex",
    "steps", "team", "side", "before", "bug", "bugs", "fix", "fixes", "bugfix", "note", "notes", "update",
    "updates", "status", "todo", "task", "tasks", "part", "phase", "summary", "context", "background", "plan",
    "goal", "review", "request", "issue", "problem", "questions", "things", "start", "started", "new", "first",
    "second", "last", "final", "another", "other", "small", "we", "the", "a", "an", "to", "for", "of", "and", "my",
    "our", "your", "this", "is",
];

/// A task's handoff record (ticket 14). The file is the writer's only state.
#[derive(Default)]
pub struct Record {
    pub repo: String,
    pub branch: String,
    /// Proof of the last move, for sessions that still know the previous address.
    pub moved_by: Option<crate::git::Rename>,
    pub folder: String,
    pub aliases: Vec<String>,
    pub writers: Vec<String>,
    pub updated_at: String,
    /// When the last answer was written. `updated_at` also moves on a partial merge: it is the retirement clock.
    pub answered_at: String,
    /// The coding agent that wrote the last answer: `codex`, `opencode`, or empty for Claude Code.
    pub answered_by: String,
    pub goal: String,
    /// `## ` sections the writer does not own, written by a person; kept word for word.
    pub kept: String,
    pub tickets: Vec<String>,
    pub prs: Vec<String>,
    pub commits: Vec<String>,
    pub paths: Vec<String>,
    pub commands: Vec<String>,
    pub ask: String,
    pub answer: String,
}

pub fn dir(home: &Path, identity: &str) -> PathBuf {
    home.join("repos").join(identity).join("handoffs")
}

pub fn stem(branch: &str) -> String {
    branch.replace('/', "--")
}

impl Record {
    pub fn parse(text: &str) -> Record {
        let mut r = Record::default();
        let body = match text
            .strip_prefix("---\n")
            .and_then(|t| t.split_once("\n---\n"))
        {
            Some((front, body)) => {
                for (key, value) in front.lines().filter_map(|l| l.split_once(':')) {
                    let value = value.trim().to_string();
                    let list = || split(&value);
                    match key.trim() {
                        "repo" => r.repo = value,
                        "branch" => r.branch = value,
                        "moved_by" => r.moved_by = serde_json::from_str(&value).ok(),
                        "folder" => r.folder = value,
                        "aliases" => r.aliases = list(),
                        "writers" => r.writers = list(),
                        "updated_at" => r.updated_at = value,
                        "answered_at" => r.answered_at = value,
                        "answered_by" => r.answered_by = value,
                        _ => {}
                    }
                }
                body
            }
            None => text,
        };
        let mut heading = None;
        let mut content = String::new();
        for line in body.split_inclusive('\n') {
            match line.strip_prefix("## ") {
                Some(h) => {
                    r.section(heading, &content);
                    heading = Some(h.trim_end());
                    content.clear();
                }
                None => content.push_str(line),
            }
        }
        r.section(heading, &content);
        r
    }

    fn section(&mut self, heading: Option<&str>, content: &str) {
        let text = content.trim().to_string();
        match heading {
            None => {}
            Some("Goal") => self.goal = text,
            Some("Last ask") => self.ask = text,
            Some("Last answer") => self.answer = text,
            Some("Identifiers") => {
                for line in text.lines() {
                    if let Some(cmd) = line.strip_prefix("- ") {
                        self.commands.push(cmd.to_string());
                    } else if let Some((key, value)) = line.split_once(':') {
                        let items = split(value);
                        match key {
                            "tickets" => self.tickets = items,
                            "prs" => {
                                self.prs = items
                                    .iter()
                                    .map(|p| p.trim_start_matches('#').to_string())
                                    .collect()
                            }
                            "commits" => self.commits = items,
                            "paths" => self.paths = items,
                            _ => {}
                        }
                    }
                }
            }
            Some(h) => self
                .kept
                .push_str(&format!("## {h}\n{}\n", content.trim_end())),
        }
    }

    /// Folds one captured turn in. A partial merge is for a session whose context window has not seen this
    /// record yet: it adds aliases and identifiers behind the record's own and leaves goal, ask and answer alone.
    pub fn merge(
        &mut self,
        found: &Found,
        ask: &str,
        answer: &str,
        full: bool,
        session: &str,
        now: &str,
    ) {
        if self.answered_at.is_empty() && !self.answer.is_empty() {
            self.answered_at = self.updated_at.clone();
        }
        for a in &found.aliases {
            if !self.aliases.contains(a) {
                self.aliases.push(a.clone());
            }
        }
        if full {
            // The IDE context is not what was asked, and a long one would push the request past the cuts.
            let below = request(ask);
            let ask = below.unwrap_or(ask);
            if self.sets_goal(ask, below.is_some()) {
                self.goal = cut(ask, 300);
            }
            if !ask.is_empty() {
                self.ask = cut(ask, 400);
            }
            if !answer.is_empty() {
                self.answer = cut_answer(answer, 1600);
                self.answered_at = now.to_string();
                self.answered_by = coding_agent().into();
            }
        }
        let fold = |new: &Vec<String>, old: &Vec<String>, cap| {
            if full {
                newest(&[new, old], cap)
            } else {
                newest(&[old, new], cap)
            }
        };
        self.tickets = newest(
            &[
                &self.aliases,
                &fold(&found.tickets, &self.tickets, usize::MAX),
            ],
            20,
        );
        // Issue 27: a ticket in the branch name, such as `abc-12` in `abc-12-empty-rows`, is an alias once the
        // record's identifiers hold it too.
        for t in tickets(&self.branch.to_uppercase()) {
            if self.tickets.contains(&t) && !self.aliases.contains(&t) {
                self.aliases.push(t);
            }
        }
        self.prs = fold(&found.prs, &self.prs, 10);
        self.commits = shortest_forms(fold(&found.commits, &self.commits, usize::MAX), 6);
        let commands: Vec<String> = found
            .commands
            .iter()
            .map(|c| c.chars().take(120).collect())
            .collect();
        self.commands = fold(&commands, &self.commands, 8);
        self.paths = fold(&found.paths, &self.paths, 20);
        if !self.writers.iter().any(|w| w == session) {
            self.writers.push(session.to_string());
        }
        self.updated_at = now.to_string();
        self.fit();
    }

    /// The time of the last answer. A record from before `answered_at` has its last write instead.
    pub fn written(&self) -> &str {
        if self.answered_at.is_empty() {
            &self.updated_at
        } else {
            &self.answered_at
        }
    }

    /// The last answer is from the other coding agent than the one of this session.
    pub fn from_other(&self) -> bool {
        !self.answer.is_empty() && self.answered_by != coding_agent()
    }

    /// Folds in another record's aliases and identifiers, behind this record's own.
    pub fn add_identifiers(&mut self, other: Record, session: &str, now: &str) {
        let found = Found {
            aliases: other.aliases,
            tickets: other.tickets,
            prs: other.prs,
            commits: other.commits,
            paths: other.paths,
            commands: other.commands,
        };
        self.merge(&found, "", "", false, session, now);
    }

    /// The Goal is the first ask that names a ticket or has 40 or more characters. A Goal that is a question and
    /// names no ticket gives way to the next such ask: a side question came before the task (build step 7). A Goal
    /// with a task name gives way only to an ask that would give the Goal the same name. Below an IDE context, a
    /// shorter ask that opens with a task name sets the Goal too.
    fn sets_goal(&self, ask: &str, below_context: bool) -> bool {
        let sets_a_task = ask.chars().count() >= 40
            || TICKET.is_match(ask)
            || below_context && Self::name_of(ask).is_some();
        // A record of an older version can hold the IDE context in its Goal.
        let goal = request(&self.goal).unwrap_or(&self.goal);
        let side_question = !TICKET.is_match(goal) && goal.trim_end().ends_with('?');
        sets_a_task
            && (self.goal.is_empty() || side_question)
            && self.task_name().is_none_or(|name| Self::name_of(&cut(ask, 300)) == Some(name))
    }

    /// Ticket 13's cut ladder: the generous caps above hold until the body passes 800 tokens, then
    /// commands, paths and the answer shrink first, the goal and the ask last.
    fn fit(&mut self) {
        let ladder = [
            ("commands", 4),
            ("paths", 12),
            ("answer", 1000),
            ("commands", 2),
            ("paths", 8),
            ("answer", 600),
            ("goal", 150),
            ("commands", 0),
            ("paths", 6),
            ("ask", 200),
            ("answer", 400),
        ];
        for (field, cap) in ladder {
            if self.sections().chars().count() <= BUDGET_CHARS {
                return;
            }
            match field {
                "commands" => self.commands.truncate(cap),
                "paths" => self.paths.truncate(cap),
                "answer" => self.answer = cut_answer(&self.answer, cap),
                "goal" => self.goal = cut(&self.goal, cap),
                _ => self.ask = cut(&self.ask, cap),
            }
        }
    }

    /// What a push injects: the file without its frontmatter, at most 800 tokens.
    pub fn body(&self) -> String {
        let b = self.sections();
        if b.chars().count() <= BUDGET_CHARS {
            return b;
        }
        let h = take_chars(&b, BUDGET_CHARS - 6);
        let at = h.rfind("\n\n").or_else(|| h.rfind('\n')).unwrap_or(h.len());
        format!("{}\n[...]\n", &h[..at])
    }

    fn sections(&self) -> String {
        let mut b = String::new();
        if !self.goal.is_empty() {
            b += &format!("## Goal\n{}\n", demote(&self.goal));
        }
        b += &self.kept;
        let line = |name: &str, items: &[String], mark: &str| {
            if items.is_empty() {
                String::new()
            } else {
                format!(
                    "{name}: {}\n",
                    items
                        .iter()
                        .map(|i| format!("{mark}{i}"))
                        .collect::<Vec<_>>()
                        .join(", ")
                )
            }
        };
        let mut ids = line("tickets", &self.tickets, "") + &line("prs", &self.prs, "#");
        ids += &(line("commits", &self.commits, "") + &line("paths", &self.paths, ""));
        if !self.commands.is_empty() {
            ids += "commands:\n";
            ids += &self
                .commands
                .iter()
                .map(|c| format!("- {c}\n"))
                .collect::<String>();
        }
        if !ids.is_empty() {
            b += &format!("## Identifiers\n{ids}");
        }
        if !self.ask.is_empty() {
            b += &format!("## Last ask\n{}\n", demote(&self.ask));
        }
        if !self.answer.is_empty() {
            b += &format!("## Last answer\n{}\n", demote(&self.answer));
        }
        b
    }

    pub fn render(&self) -> String {
        let moved = self.moved_by.as_ref().map_or_else(String::new, |event| {
            format!("moved_by: {}\n", serde_json::json!(event))
        });
        let by = if self.answered_by.is_empty() {
            String::new()
        } else {
            format!("answered_by: {}\n", self.answered_by)
        };
        format!(
            "---\nrepo: {}\nbranch: {}\nfolder: {}\naliases: {}\nwriters: {}\nupdated_at: {}\nanswered_at: {}\n{by}{moved}---\n{}",
            self.repo,
            self.branch,
            self.folder,
            self.aliases.join(", "),
            self.writers.join(", "),
            self.updated_at,
            self.answered_at,
            self.body()
        )
    }

    pub fn stale(&self, now: u64) -> bool {
        parse_iso(&self.updated_at).is_none_or(|t| now.saturating_sub(t) > RETIRE_SECS)
    }

    /// The text names the task, one of its paths (an `@` mention too), PR numbers or commits; a commit matches by
    /// prefix either way round, over 7 or more characters (issue 9).
    pub fn named_in(&self, text: &str, folder: &str, home: &str) -> bool {
        paths_in(text)
            .into_iter()
            .filter_map(|p| norm_path(p, folder, home))
            .any(|p| self.paths.contains(&p))
            || prs_in(text).iter().any(|(_, n)| self.prs.contains(n))
            || commits_in(text).any(|c| {
                self.commits
                    .iter()
                    .any(|k| k.len() >= 7 && (k.starts_with(c) || c.starts_with(k.as_str())))
            })
            || self.names_task(text)
    }

    fn opening(s: &str) -> (&str, &str) {
        let s = s.trim();
        for (i, c) in s.char_indices() {
            let rest = &s[i + c.len_utf8()..];
            // A dot inside a filename and a hyphen inside a name are not separators.
            let boundary = match c {
                ':' | '\n' | '。' | '：' | '，' | '；' | '！' | '？' | '—' | '–' => true,
                '.' | ',' | ';' | '!' | '?' | '…' => rest.is_empty() || rest.starts_with(char::is_whitespace),
                '-' => s[..i].ends_with(char::is_whitespace) && rest.starts_with(char::is_whitespace),
                _ => false,
            };
            if boundary {
                let title = s[..i].trim_end_matches(['.', '!', '?', '…']);
                return (title.trim_end(), rest.trim());
            }
        }
        (s, "")
    }

    fn task_name(&self) -> Option<String> {
        Self::name_of(&self.goal)
    }

    /// The task name of a Goal that holds `text`.
    fn name_of(text: &str) -> Option<String> {
        let goal = typed(text).trim();
        let (name, details) = Self::opening(goal);
        // Only a label's mark makes a heading. Before any other mark stands a clause or a sentence.
        let mark = goal[name.len()..].trim_start_matches([' ', '\t', '\r']);
        let label = mark.starts_with([':', '：', '。', '\n', '-', '–', '—'])
            || mark.strip_prefix('.').is_some_and(|after| !after.starts_with(['.', '!', '?']));
        if !label || details.is_empty() || name.split_whitespace().nth(1).is_none()
            || !name.chars().all(|c| c.is_alphanumeric() || matches!(c, ' ' | '-' | '_'))
        {
            return None;
        }
        let name = name.to_lowercase();
        // An empty part of the split is also a number: it has no character that is not.
        let opener = name.split([' ', '-', '_']).all(|w| w.chars().all(char::is_numeric) || OPENERS.contains(&w));
        (!opener).then_some(name)
    }

    // Require the whole name in a continuation or update, not a mention in another request.
    fn names_task(&self, text: &str) -> bool {
        let Some(name) = self.task_name() else { return false };
        // Codex Desktop puts the IDE's context above what the person typed.
        let at = if crate::codex() { crate::codex::request_at(text) } else { 0 };
        let request = Self::opening(&text[at..]).0.to_lowercase();
        let prefixes = ["resume ", "continue ", "pick up ", "back to ",
                        "correction for ", "correction to ", "update for ", "update on "];
        request == name
            || prefixes.iter().any(|prefix| request.strip_prefix(prefix) == Some(&name))
            || [" update", " correction"].iter().any(|suffix| request.strip_suffix(suffix) == Some(&name))
            || request.strip_prefix(&format!("change {name} to ")).is_some_and(|value| !value.is_empty())
    }

    /// The File route's test: one of the record's paths, resolved through its own folder, is `file`, or `body` (the
    /// record's text) holds the file's absolute, `/private/` or `~/` spelling as a whole path.
    pub fn names_file(&self, body: &str, file: &Path, home: &Path) -> bool {
        if self.paths.iter().any(|p| resolve(p, Path::new(&self.folder), home) == file) {
            return true;
        }
        let abs = file.to_string_lossy();
        let mut spellings = vec![abs.to_string()];
        if abs.starts_with("/tmp/") || abs.starts_with("/var/") {
            spellings.push(format!("/private{abs}"));
        }
        if let Ok(rest) = file.strip_prefix(home).map(Path::to_string_lossy)
            && !home.as_os_str().is_empty()
        {
            spellings.push(format!("~/{rest}"));
        }
        spellings.iter().any(|s| whole_in(body, s))
    }
}

/// The text after the block that `codex::marked` puts around what the person did not type.
fn typed(text: &str) -> &str {
    text.strip_prefix("<pasted_content>")
        .and_then(|t| t.split_once("</pasted_content>"))
        .map_or(text, |(_, typed)| typed)
}

/// What the person typed below the IDE context of Codex Desktop, in the form of `codex::marked`. None for every
/// other prompt: one that is marked as pasted whole, and one that quotes the heading above the request, where the
/// mark can stand inside the typed text.
fn request(ask: &str) -> Option<&str> {
    let (context, typed) = ask.strip_prefix("<pasted_content>")?.split_once("</pasted_content>")?;
    // A saved Goal has one more `#` before each `## ` line.
    let above = context.strip_suffix(crate::codex::REQUEST)?.trim_end_matches('#');
    let own_line = above.starts_with('#') && above.ends_with('\n');
    let typed = typed.trim();
    (own_line && !above.contains(crate::codex::REQUEST) && !typed.is_empty()).then_some(typed)
}

/// The session's coding agent, as `answered_by`, the queue and the log name it. Empty for Claude Code.
pub(crate) fn coding_agent() -> &'static str {
    match (crate::codex(), crate::opencode()) {
        (true, _) => "codex",
        (_, true) => "opencode",
        _ => "",
    }
}

/// `path` stands in `text` with no path character before it, and neither a path character nor a `.` that goes on
/// with a letter or digit after it.
fn whole_in(text: &str, path: &str) -> bool {
    let word = |c: char| c.is_alphanumeric() || c == '_';
    text.match_indices(path).any(|(i, _)| {
        let mut after = text[i + path.len()..].chars();
        !text[..i]
            .chars()
            .next_back()
            .is_some_and(|c| word(c) || ".~/-".contains(c))
            && match after.next() {
                Some('.') => !after.next().is_some_and(char::is_alphanumeric),
                Some(c) => !word(c) && !"/-".contains(c),
                None => true,
            }
    })
}

/// Exclusive locks on NFS require a writable file descriptor.
pub fn lock_file(dir: &Path) -> std::io::Result<fs::File> {
    fs::File::options().write(true).create(true).truncate(false).open(dir.join(".lock"))
}

/// A pending rename maps the Git branch to the name that still owns its history.
pub type Conflicts = BTreeMap<String, crate::git::Rename>;

pub fn conflicts(dir: &Path) -> crate::Result<Conflicts> {
    match fs::read(dir.join(".conflicts.json")) {
        Ok(bytes) => Ok(serde_json::from_slice(&bytes)?),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(BTreeMap::new()),
        Err(e) => Err(e.into()),
    }
}

pub fn reserved(pending: &Conflicts, file: &str) -> bool {
    pending.iter().any(|(to, r)| file == stem(to) || file == stem(&r.source))
}

/// A file is a record only under the name of its branch, so a copy that a person keeps beside it is not. Letter case
/// does not count: a rename that changes only the case keeps the old file name on a disk that ignores case.
/// Neither side of a conflict is safe for automatic recall or retirement.
pub fn candidates(dir: &Path, paths: impl Iterator<Item = PathBuf>) -> Vec<(PathBuf, Record)> {
    let Ok(pending) = conflicts(dir) else { return vec![] };
    paths.filter_map(|path| {
        let rec = Record::parse(&fs::read_to_string(&path).ok()?);
        let file = path.file_stem()?.to_str()?;
        if rec.branch.is_empty() || file.to_lowercase() != stem(&rec.branch).to_lowercase() || reserved(&pending, file) {
            return None;
        }
        Some((path, rec))
    }).collect()
}

/// The live records in a handoffs directory, with their files.
pub fn live(dir: &Path) -> Vec<(PathBuf, Record)> {
    let Ok(entries) = fs::read_dir(dir) else {
        return vec![];
    };
    let paths = entries
        .filter_map(Result::ok)
        .map(|e| e.path())
        .filter(|p| p.extension().is_some_and(|x| x == "md"));
    candidates(dir, paths)
}

/// Sets `retired_at` and moves the file to `retired/<stem>.<date>.md`, so a returning task never collides with it.
pub fn retire(path: &Path, now: u64) -> std::io::Result<PathBuf> {
    let text = fs::read_to_string(path)?;
    let stamped = text.replacen("\n---\n", &format!("\nretired_at: {}\n---\n", iso(now)), 1);
    let stem = path.file_stem().unwrap_or_default().to_string_lossy();
    let dest = path
        .with_file_name("retired")
        .join(format!("{stem}.{}.md", &iso(now)[..10]));
    crate::write_atomic(&dest, &stamped)?;
    fs::remove_file(path)?;
    Ok(dest)
}

fn split(value: &str) -> Vec<String> {
    value
        .split(", ")
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .collect()
}

/// Lists merged newest first: earlier lists win, each item once, at most `cap`.
fn newest(lists: &[&Vec<String>], cap: usize) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for item in lists.iter().flat_map(|l| l.iter()) {
        if !out.contains(item) {
            out.push(item.clone());
        }
    }
    out.truncate(cap);
    out
}

/// One form per commit, at its newest position: a hash that another one extends is kept in its shorter form.
fn shortest_forms(commits: Vec<String>, cap: usize) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for c in commits {
        match out
            .iter_mut()
            .find(|k| k.starts_with(&c) || c.starts_with(k.as_str()))
        {
            Some(k) if c.len() < k.len() => *k = c,
            Some(_) => {}
            None => out.push(c),
        }
    }
    out.truncate(cap);
    out
}

/// A `## ` line inside owned text would read as a new section on the next parse.
fn demote(text: &str) -> String {
    text.split_inclusive('\n')
        .map(|l| {
            if l.starts_with("## ") {
                format!("#{l}")
            } else {
                l.to_string()
            }
        })
        .collect()
}

fn take_chars(s: &str, n: usize) -> &str {
    s.char_indices().nth(n).map_or(s, |(i, _)| &s[..i])
}

/// The start of `text`, at most `cap` characters, ended after a line, a sentence or a word when one ends past halfway.
fn head(text: &str, cap: usize) -> &str {
    if text.chars().count() <= cap {
        return text;
    }
    let h = take_chars(text, cap);
    let past_half = |i: &usize| *i > h.len() / 2;
    let at = h
        .rfind('\n')
        .filter(past_half)
        .or_else(|| h.rfind(". ").filter(past_half).map(|i| i + 1))
        .or_else(|| h.rfind(' ').filter(past_half))
        .unwrap_or(h.len());
    h[..at].trim_end()
}

fn cut(text: &str, cap: usize) -> String {
    if text.chars().count() <= cap {
        text.to_string()
    } else {
        format!("{} [...]", head(text, cap - 6))
    }
}

/// Ticket 14: the head plus the last paragraph (at most 400 characters, less under a tight cap), joined by `[...]`.
fn cut_answer(text: &str, cap: usize) -> String {
    let text = text.trim();
    let n = text.chars().count();
    if n <= cap {
        return text.to_string();
    }
    let tail_cap = (cap * 2 / 5).min(400);
    let last = text
        .rsplit("\n\n")
        .find(|p| !p.trim().is_empty())
        .unwrap_or(text)
        .trim();
    let tail = if last.chars().count() <= tail_cap {
        last
    } else {
        let t = &text[text.char_indices().nth(n - tail_cap).map_or(0, |(i, _)| i)..];
        let half = t.len() / 2;
        let start = t
            .find(". ")
            .filter(|&i| i < half)
            .map(|i| i + 2)
            .or_else(|| t.find(' ').map(|i| i + 1))
            .unwrap_or(0);
        &t[start..]
    };
    format!(
        "{}\n[...]\n{tail}",
        head(text, cap - tail.chars().count() - 7)
    )
}

/// `updated_at` to the millisecond: an alias push takes the newest of several records sharing a ticket, and two
/// writes in one second are common when sessions are replayed (build step 3).
pub fn iso_ms(ms: u128) -> String {
    let s = iso((ms / 1000) as u64);
    format!("{}.{:03}Z", &s[..s.len() - 1], ms % 1000)
}

pub fn iso(secs: u64) -> String {
    let (y, m, d) = civil_from_days((secs / 86400) as i64);
    let s = secs % 86400;
    format!(
        "{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z",
        s / 3600,
        s % 3600 / 60,
        s % 60
    )
}

pub fn parse_iso(s: &str) -> Option<u64> {
    let n = |r: std::ops::Range<usize>| s.get(r)?.parse::<i64>().ok();
    let days = days_from_civil(n(0..4)?, n(5..7)?, n(8..10)?);
    u64::try_from(days * 86400 + n(11..13)? * 3600 + n(14..16)? * 60 + n(17..19)?).ok()
}

// Howard Hinnant's civil calendar algorithms, http://howardhinnant.github.io/date_algorithms.html
fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + d - 1;
    era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468
}

fn civil_from_days(z: i64) -> (i64, i64, i64) {
    let z = z + 719468;
    let era = if z >= 0 { z } else { z - 146096 } / 146097;
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let (d, m) = (
        doy - (153 * mp + 2) / 5 + 1,
        if mp < 10 { mp + 3 } else { mp - 9 },
    );
    (yoe + era * 400 + i64::from(m <= 2), m, d)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn time_round_trip() {
        assert_eq!(iso(0), "1970-01-01T00:00:00Z");
        assert_eq!(iso(1_790_763_307), "2026-09-30T10:15:07Z");
        assert_eq!(iso_ms(1_790_763_307_042), "2026-09-30T10:15:07.042Z");
        assert_eq!(parse_iso("2026-09-30T10:15:07.042Z"), Some(1_790_763_307));
        assert_eq!(parse_iso("2026-09-30T10:15:07Z"), Some(1_790_763_307));
        assert_eq!(
            parse_iso("2024-02-29T00:00:00Z").map(iso).as_deref(),
            Some("2024-02-29T00:00:00Z")
        );
    }

    #[test]
    fn merge_render_parse() {
        let mut r = Record {
            repo: "github.com/o/r".into(),
            branch: "feat/x".into(),
            folder: "/w".into(),
            ..Default::default()
        };
        let found = Found {
            aliases: vec!["ABC-12".into()],
            tickets: vec!["ABC-99".into()],
            prs: vec!["345".into()],
            commits: vec!["abc1234def".into(), "abc1234".into()],
            paths: vec!["src/a.py".into()],
            commands: vec!["git push origin feat/x".into()],
        };
        let ask = "Build ABC-12 so exports stop failing on empty rows";
        r.merge(
            &found,
            ask,
            "## Summary\nDone. Next: review.",
            true,
            "s1",
            "2026-09-30T10:00:00Z",
        );
        let text = r.render();
        assert!(
            text.contains("## Goal\nBuild ABC-12")
                && text.contains("### Summary")
                && text.contains("prs: #345\n")
        );
        assert!(text.contains("commits: abc1234\n") && text.contains("- git push origin feat/x\n"));
        let back = Record::parse(&text);
        assert_eq!(back.answer, "### Summary\nDone. Next: review.");
        assert_eq!(
            (back.tickets.clone(), back.writers.clone()),
            (vec!["ABC-12".into(), "ABC-99".into()], vec!["s1".into()])
        );

        let hand = text.replace(
            "## Identifiers",
            "## Done\nShipped the parser.\n## Identifiers",
        );
        let mut r2 = Record::parse(&hand);
        let later = Found {
            paths: vec!["src/b.py".into()],
            ..Default::default()
        };
        r2.merge(
            &later,
            "another ask that is long enough to be a goal",
            "new answer",
            false,
            "s2",
            "2026-09-30T11:00:00Z",
        );
        assert_eq!(r2.goal, back.goal);
        assert_eq!(r2.ask, back.ask);
        assert_eq!(
            r2.paths,
            ["src/a.py", "src/b.py"],
            "a partial merge adds behind the record's own"
        );
        assert_eq!(r2.writers, ["s1", "s2"]);
        assert_eq!(
            (r2.updated_at.as_str(), r2.answered_at.as_str()),
            ("2026-09-30T11:00:00Z", "2026-09-30T10:00:00Z"),
            "a partial merge moves the retirement clock, not the answer's time"
        );
        assert!(r2.render().contains(
            "## Goal\nBuild ABC-12 so exports stop failing on empty rows\n## Done\nShipped the parser.\n## Identifiers"
        ));

        let mut old_record = Record::parse(&text.replace("answered_at: 2026-09-30T10:00:00Z\n", ""));
        assert!(old_record.answered_at.is_empty());
        old_record.merge(&later, "", "", false, "s2", "2026-09-30T11:00:00Z");
        assert_eq!(
            old_record.answered_at, "2026-09-30T10:00:00Z",
            "a record from before `answered_at` keeps its last write as the answer's time"
        );
    }

    #[test]
    fn a_ticket_in_the_branch_name_becomes_an_alias_once_the_identifiers_hold_it() {
        let mut r = Record {
            branch: "abc-12-empty-rows".into(),
            ..Default::default()
        };
        let none = Found::default();
        r.merge(&none, "", "", true, "s1", "2026-09-30T10:00:00Z");
        assert!(r.aliases.is_empty(), "a ticket only in the branch name is no alias");

        let seen = Found {
            tickets: vec!["ABC-12".into(), "DEF-34".into()],
            ..Default::default()
        };
        r.merge(&seen, "", "", true, "s1", "2026-09-30T11:00:00Z");
        assert_eq!(r.aliases, ["ABC-12"], "DEF-34 is in the identifiers but not in the branch name");
        r.merge(&seen, "", "", true, "s1", "2026-09-30T12:00:00Z");
        assert_eq!(r.aliases, ["ABC-12"], "added once");

        let mut upper = Record {
            branch: "feat/QRS-56-export".into(),
            tickets: vec!["QRS-56".into()],
            ..Default::default()
        };
        upper.merge(&none, "", "", true, "s1", "2026-09-30T10:00:00Z");
        assert_eq!(upper.aliases, ["QRS-56"]);
    }

    #[test]
    fn the_goal_is_the_ask_that_sets_the_task() {
        let none = Found::default();
        let ask = |r: &mut Record, text: &str| r.merge(&none, text, "ok", true, "s", "2026-09-30T10:00:00Z");

        let mut r = Record::default();
        for text in ["go", "/implement ABC-12", "/pr-comments https://example.com/someone/app/pull/345"] {
            ask(&mut r, text);
        }
        assert_eq!(r.goal, "/implement ABC-12", "a short ask that names a ticket is a Goal");
        ask(&mut r, &"and a far longer follow-up about the review ".repeat(4));
        assert_eq!(r.goal, "/implement ABC-12", "a Goal that names a ticket stays");

        let mut r = Record::default();
        ask(&mut r, "Is the cleanup setting still on in the settings file?");
        let work = "Read src/export.py and src/batch.py and explain where the null check runs, without editing.";
        ask(&mut r, work);
        assert_eq!(r.goal, work, "a side question gives way to the next ask that sets a task");
        ask(&mut r, &format!("{work} Then say whether the export tests cover it?"));
        assert_eq!(r.goal, work, "a Goal that is not a question stays");
        r.merge(&none, &"x".repeat(400), "ok", false, "s2", "2026-09-30T11:00:00Z");
        assert_eq!(r.goal, work, "a partial merge never sets the Goal");

        let mut r = Record::default();
        ask(&mut r, "Why does ABC-12 fail on empty rows?");
        ask(&mut r, work);
        assert_eq!(r.goal, "Why does ABC-12 fail on empty rows?", "a question that names a ticket is the task");

        for side in ["Before we start, is the cleanup setting on?", "In this repo, is the cleanup setting on?"] {
            let mut r = Record::default();
            ask(&mut r, side);
            ask(&mut r, work);
            assert_eq!(r.goal, work, "{side}: a clause before a comma is no heading that the Goal keeps");
        }

        // An ask that would leave the Goal with no task name: the cut removes Codex Desktop's closing mark.
        let named = "Nightly sync: when should we run the account import?";
        let mut r = Record { goal: named.into(), ..Default::default() };
        let context = "- src/accounts.py\n".repeat(20);
        ask(&mut r, &format!("<pasted_content>{context}</pasted_content>\nNightly sync: run it at dawn."));
        assert_eq!(r.goal, named);
    }

    /// A Codex Desktop prompt as a turn holds it, with `tabs` as the IDE context.
    fn desktop(tabs: &str, typed: &str) -> String {
        crate::codex::marked(&format!(
            "# Context from my IDE setup:\n\n## Open tabs:\n{tabs}\n## My request for Codex:\n{typed}\n"
        ))
    }

    fn asked(r: &mut Record, text: &str) {
        r.merge(&Found::default(), text, "Done.", true, "s", "2026-09-30T10:00:00Z");
    }

    #[test]
    fn a_short_request_below_an_ide_context_sets_the_goal_only_with_a_task_name_or_a_ticket() {
        for sets in ["Nightly sync. Skip guests.", "Fix ABC-12"] {
            let mut r = Record::default();
            asked(&mut r, &desktop("- a.py: src/a.py", sets));
            assert_eq!((r.goal.as_str(), r.ask.as_str()), (sets, sets));
        }
        let work = "Catalog import: read the new price files and skip the empty rows.";
        for short in ["Hi", "Thanks, looks good", "Is it on?"] {
            let mut r = Record::default();
            asked(&mut r, &desktop("- DOC-42.md: docs/DOC-42.md", short));
            assert_eq!((r.goal.as_str(), r.ask.as_str()), ("", short));
            asked(&mut r, &desktop("- DOC-42.md: docs/DOC-42.md", work));
            assert_eq!(r.goal, work, "{short}");
        }
        // Claude Code and the Codex CLI put no IDE context above a prompt.
        for plain in ["Fix typo. Thanks.", "Nightly sync. Skip guests.", "<pasted_content>a log</pasted_content>\nFix the typo."] {
            let mut r = Record::default();
            asked(&mut r, plain);
            assert_eq!(r.ask, plain);
            assert_eq!(r.goal.is_empty(), plain.chars().count() < 40, "{plain}");
        }
    }

    #[test]
    fn a_named_goal_below_an_ide_context_gives_way_only_to_the_same_name() {
        let named = "Nightly sync: when should we run the account import?";
        let mut r = Record::default();
        asked(&mut r, &desktop("- a.py: src/a.py", named));
        asked(&mut r, &desktop("- a.py: src/a.py", "Catalog import: read the new price files at noon."));
        assert_eq!(r.goal, named);
        let same = "Nightly sync: run it at dawn.";
        asked(&mut r, &desktop(&"- a.py: src/a.py\n".repeat(30), same));
        assert_eq!(r.goal, same);
    }

    #[test]
    fn a_prompt_that_is_marked_as_pasted_whole_keeps_its_start() {
        let ask = desktop("- a.py: src/a.py", &"Nightly sync. Skip guests. ".repeat(40));
        assert!(ask.ends_with("</pasted_content>"));
        let mut r = Record::default();
        asked(&mut r, &ask);
        assert_eq!((r.goal, r.ask), (cut(&ask, 300), cut(&ask, 400)));
    }

    #[test]
    fn a_prompt_that_quotes_the_heading_of_the_request_stays_whole() {
        let heading = crate::codex::REQUEST;
        let quote = format!("Explain how {heading} is parsed.");
        for ask in [
            format!("Explain {heading}</pasted_content> Nightly sync. Skip guests."),
            "</pasted_content>\nNightly sync. Skip guests.".to_string(),
            crate::codex::marked(&quote),
            desktop("- a.py: src/a.py", &quote),
            desktop("- a.py: src/a.py", &format!("Remove this line from the notes:\n{heading}\nHi")),
        ] {
            let mut r = Record::default();
            asked(&mut r, &ask);
            assert_eq!((&r.goal, &r.ask), (&ask, &ask));
        }
    }

    #[test]
    fn a_goal_of_an_older_record_is_read_below_its_ide_context() {
        let old = |typed: &str| {
            let goal = desktop("- DOC-42.md: docs/DOC-42.md", typed);
            let text = Record { goal: goal.clone(), ask: goal, ..Default::default() }.render();
            Record::parse(&text)
        };
        let mut r = old("Nightly sync. Skip guests.");
        assert!(r.names_task("Resume nightly sync."));
        let work = "Catalog import: read the new price files and skip the empty rows.";
        asked(&mut r, work);
        assert!(r.names_task("Resume nightly sync.") && r.ask == work);

        let mut r = old("Is the cleanup setting on?");
        asked(&mut r, work);
        assert_eq!(r.goal, work, "the ticket of an open tab does not keep a side question");
        let mut r = old("Why does ABC-12 fail?");
        asked(&mut r, work);
        assert!(r.goal.contains("Why does ABC-12 fail?"), "the ticket of the request does");
    }

    #[test]
    fn the_size_ladder_cuts_the_request_and_not_the_ide_context() {
        let mut r = Record { paths: (0..20).map(|i| format!("src/{i}/{}.rs", "p".repeat(120))).collect(), ..Default::default() };
        let typed = format!("Nightly sync. {}", "Skip the guest accounts. ".repeat(12));
        let ask = desktop(&"- a.py: src/a.py\n".repeat(30), &typed);
        r.merge(&Found::default(), &ask, &"word ".repeat(400), true, "s", "2026-09-30T10:00:00Z");
        assert!(r.goal.chars().count() <= 150 && r.goal.starts_with("Nightly sync. Skip"), "{}", r.goal);
        assert!(r.ask.chars().count() <= 400 && r.ask.starts_with("Nightly sync. Skip"), "{}", r.ask);
        assert!(r.names_task("Resume nightly sync."));
    }

    #[test]
    fn a_task_name_requires_a_heading_and_a_direct_reference() {
        let names = |goal: &str, prompt: &str| {
            Record { goal: goal.into(), ..Default::default() }.names_task(prompt)
        };
        for goal in ["Nightly sync. Import accounts", "Nightly sync: import accounts", "Nightly sync\nImport accounts"] {
            for prompt in ["Resume NIGHTLY SYNC", "Back to nightly sync: next step",
                           "Nightly sync update. Skip guests.", "Nightly sync: skip guests",
                           "Change nightly sync to noon."] {
                assert!(names(goal, prompt), "{goal}: {prompt}");
            }
            for prompt in ["Resume sync", "Resume nightly sync jobs", "Do not resume nightly sync.",
                           "Compare nightly sync to weekly sync", "Resume nightly sync.md",
                           "Change nightly sync logs to JSON.", "Change nightly sync to",
                           "<pasted_content>Resume nightly sync.</pasted_content>", "Import accounts."] {
                assert!(!names(goal, prompt), "{goal}: {prompt}");
            }
        }
        assert!(!names("Sync. Import accounts", "Resume sync"));
        assert!(!names("Nightly sync", "Resume nightly sync"));
        assert!(!names("Nightly sync.py needs work", "Resume nightly sync"));
    }

    #[test]
    fn the_same_task_heading_works_in_the_goal_and_the_next_request() {
        // The marks that make a heading of the goal's opening, and those that leave it a clause or a sentence.
        let labels = [". ", ": ", ":", "\n", "\r\n", " - ", " – ", " — ", "。", "："];
        let others = [", ", "; ", "! ", "? ", "… ", "... ", "?! ", "，", "；", "！", "？"];
        let goal = |start: &str| Record { goal: format!("Nightly sync{start}Import new accounts."), ..Default::default() };
        for start in others {
            assert_eq!(goal(start).task_name(), None, "{start:?}");
        }
        for start in labels {
            let r = goal(start);
            for next in labels.into_iter().chain(others) {
                for title in ["NIGHTLY SYNC", "Resume nightly sync", "Correction to nightly sync"] {
                    let ask = format!("{title}{next}Use UTC: skip guests.");
                    assert!(r.names_task(&ask), "{start:?} / {ask:?}");
                }
                for title in ["Weekly sync", "Nightly sync logs", "Nightly sync-old", "Nightly sync.md",
                              "Compare nightly sync", "Other task"] {
                    let ask = format!("{title}{next}Nightly sync: skip guests.");
                    assert!(!r.names_task(&ask), "{start:?} / {ask:?}");
                }
            }
        }
        let r = Record { goal: "Pre-release sync: import records.".into(), ..Default::default() };
        assert!(r.names_task("Pre-release sync. Skip guests."));
        assert!(!r.names_task("Pre-release sync.py"));
        assert!(!r.names_task("Pre-release sync-old: skip guests."));
    }

    #[test]
    fn a_greeting_or_a_filler_is_no_task_name() {
        let name = |goal: String| Record { goal, ..Default::default() }.task_name();
        for start in ["Hey Claude,", "Hey Claude:", "Quick question:", "One more thing.", "Thank you.", "Quick follow-up:"] {
            assert_eq!(name(format!("{start} fix the sync job.")), None, "{start}");
        }
        for (start, want) in [("Nightly sync.", "nightly sync"), ("Catalog import:", "catalog import")] {
            assert_eq!(name(format!("{start} Fix the job.")).as_deref(), Some(want));
        }
        // A record that holds Codex Desktop's context in its Goal.
        let wrapped = "<pasted_content># Context from my IDE setup:</pasted_content>\nNightly sync. Fix the job.";
        assert_eq!(name(wrapped.into()).as_deref(), Some("nightly sync"));
    }

    #[test]
    fn a_heading_of_common_words_is_no_task_name() {
        let name = |start: &str| Record { goal: format!("{start} fix the job."), ..Default::default() }.task_name();
        for start in ["Next steps:", "Bug fix:", "Phase 2:", "Step 3:", "Status update:", "Follow-up 2:"] {
            assert_eq!(name(start), None, "{start}");
        }
        for (start, want) in [("Nightly sync:", "nightly sync"), ("Fix login:", "fix login"), ("Import accounts:", "import accounts")] {
            assert_eq!(name(start).as_deref(), Some(want));
        }
    }

    #[test]
    fn names_file_by_its_paths_or_a_whole_path_in_its_text() {
        let home = Path::new("/h");
        let r = Record { folder: "/w/app".into(), paths: vec!["docs/a.md".into(), "~/n/b.md".into()], ..Default::default() };
        let names = |body: &str, file: &str| r.names_file(body, Path::new(file), home);
        assert!(names("", "/w/app/docs/a.md") && names("", "/h/n/b.md"));
        assert!(!names("", "/w/other/docs/a.md"), "another worktree's file");
        for body in ["see /tmp/h.md.", "(/private/tmp/h.md)", "`/tmp/h.md`: done"] {
            assert!(names(body, "/tmp/h.md"), "{body}");
        }
        assert!(names("in ~/n/c.md", "/h/n/c.md"));
        for body in ["/tmp/h.md.bak", "/tmp/h.mdx", "/tmp/h.md/x", "x/tmp/h.md", "~/tmp/h.md", "/tmp/h.md-2"] {
            assert!(!names(body, "/tmp/h.md"), "{body}");
        }
    }

    #[test]
    fn cuts() {
        let long = format!("{}\n\nNext: open the PR.", "word ".repeat(300));
        let a = cut_answer(&long, 1000);
        assert!(a.chars().count() <= 1000 && a.ends_with("\n[...]\nNext: open the PR."));
        let paths = (0..20)
            .map(|i| format!("src/deep/module_{i}/file.rs"))
            .collect();
        let answer = cut_answer(
            &format!("{}\n\nNext: open the PR.", "word ".repeat(400)),
            1600,
        );
        let mut big = Record {
            goal: "g".repeat(300),
            answer,
            paths,
            ..Default::default()
        };
        big.commands = (0..8)
            .map(|i| {
                format!(
                    "cargo test --package p{i} -- --nocapture {}",
                    "x".repeat(60)
                )
            })
            .collect();
        big.fit();
        assert!(
            big.body().chars().count() <= BUDGET_CHARS
                && big.answer.ends_with("Next: open the PR.")
        );
        assert_eq!(
            (
                big.commands.len(),
                big.paths.len(),
                big.answer.chars().count() <= 1000
            ),
            (2, 12, true),
            "commands, then paths, then the answer shrink, in the ladder's order"
        );
        assert_eq!(cut(&"x".repeat(50), 40).chars().count(), 40);
        let huge = Record {
            answer: "y ".repeat(5000),
            ask: "z".into(),
            ..Default::default()
        };
        assert!(huge.body().chars().count() <= BUDGET_CHARS);
        assert_eq!(
            shortest_forms(
                vec!["abc1234def".into(), "fff0000".into(), "abc1234".into()],
                6
            ),
            ["abc1234", "fff0000"]
        );
    }
}
