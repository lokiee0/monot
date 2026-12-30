//! The MCP server that OpenCode runs, one for each folder, and what `history` shows of OpenCode's sessions.
mod opencode;

use opencode::*;
use serde_json::{Value, json};
use std::fs;

const FORK: &str = "ses_00000000000000000000000003";

fn world(name: &str) -> World {
    let w = World::new(name);
    w.write("extract.toml", "extract = false\npick = false\n");
    w
}

fn server(w: &World) -> Mcp {
    Mcp::start(w, &["mcp", "--opencode"])
}

fn asked(w: &World, sid: &str, n: i64, ask: &str) {
    w.session(sid);
    w.turn(sid, n, ask, &[text("Done.")]);
}

/// The first word of each line: the session id of a listed session or of a hit.
fn ids(text: &str) -> Vec<&str> {
    text.lines().map(|l| l.split(' ').next().unwrap()).collect()
}

#[test]
fn opencode_names_the_session_in_each_call() {
    let mut w = world("session");
    w.set("CLAUDE_CODE_SESSION_ID", "from-env");
    asked(&w, S1, 0, "Count the heron.");
    asked(&w, S2, 1, "Find the heron.");
    let mut m = server(&w);
    let remember = json!({"text": "The heron limit is 40.", "description": "The heron limit is 40", "type": "decision", "scope": "repo", "name": "first", "replaces": "none"});
    m.tool(S1, "remember", remember);
    let stored = w.read(&format!("repos/{APP}/first.md"));
    assert!(stored.contains(&format!("source: {S1} ")), "{stored}");
    m.tool(S2, "flag", json!({"address": format!("{APP}/first"), "note": "The limit is 50 now."}));
    assert!(w.read("flags.jsonl").contains(&format!("\"{S2}\"")));
    let seen: Vec<Value> = w.log_of("mcp").iter().map(|e| json!([e["tool"], e["session"], e["coding_agent"]])).collect();
    assert_eq!(json!(seen), json!([["remember", S1, "opencode"], ["flag", S2, "opencode"]]));
    assert_eq!(ids(&m.tool(S1, "history", json!({}))), [S2], "the running session is left out");
    assert_eq!(ids(&m.tool(S2, "history", json!({"query": "heron"}))), [S1]);
}

#[test]
fn opencode_gets_the_servers_instructions_and_a_session_turned_off_gets_no_answer() {
    let w = world("off");
    asked(&w, S1, 0, "Count the heron.");
    let mut m = server(&w);
    let info = m.call("initialize", json!({"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}));
    assert!(info["result"]["instructions"].as_str().unwrap().starts_with("Memory of past sessions in this repo."), "{info}");
    assert_eq!(m.tool(S2, "recall", json!({"query": "heron"})), "No memory matches.");
    w.hook("off", S1, json!({}));
    let off = "Monot is off in this session, so it answers nothing here. Go on without it.";
    assert_eq!(m.tool(S1, "recall", json!({"query": "heron"})), off);
    assert_eq!(m.tool(S2, "recall", json!({"query": "heron"})), "No memory matches.");
    // A fork stays off also when the database cannot say which session it comes from.
    w.session(FORK);
    w.change(FORK, "fork_session_id", S1);
    w.sql("ALTER TABLE session_message RENAME TO session_event", []);
    assert_eq!(m.tool(FORK, "recall", json!({"query": "heron"})), off);
}

#[test]
fn history_shows_no_session_where_monot_is_off_and_none_of_its_forks() {
    let w = world("off-history");
    asked(&w, S1, 0, "Count the heron.");
    w.session(FORK);
    w.change(FORK, "fork_session_id", S1);
    w.turn(FORK, 1, "Count the heron again.", &[text("Done.")]);
    let mut m = server(&w);
    assert_eq!(m.tool(S2, "history", json!({"query": "heron"})).lines().count(), 2);
    w.hook("off", S1, json!({}));
    assert_eq!(m.tool(S2, "history", json!({"query": "heron"})), "No turn matches in 0 sessions.");
    assert!(m.tool(S2, "history", json!({"session": S1})).starts_with("no transcript for session"));
}

#[test]
fn a_database_can_have_any_name() {
    let mut w = world("name");
    w.set("OPENCODE_DB", "sessions.sqlite");
    w.db = w.db.with_file_name("sessions.sqlite");
    make_database(&w.db);
    w.session(S1);
    w.live(S1, 0, "Count the heron.", "40.");
    assert!(w.log_of("unread").is_empty() && w.record("feat--x").contains("40."), "{:?}", w.log());
    assert!(server(&w).tool(S2, "history", json!({"session": S1})).contains("Count the heron."));
}

#[test]
fn history_holds_each_coding_agent_that_has_monot() {
    let claude = "cccccccc-0000-4000-8000-000000000001";
    for (name, in_claude, in_opencode) in [("both", true, true), ("only-claude", true, false), ("only-opencode", false, true)] {
        let w = world(name);
        w.install(in_claude, false, in_opencode);
        asked(&w, S1, 0, "The heron limit is 40.");
        w.claude_transcript(claude, "cli", "2026-01-05T09:00:00.000Z", "What is the heron rule?", "Forty.");
        w.claude_transcript("cccccccc-0000-4000-8000-000000000002", "cli", "2026-01-06T10:00:00.000Z", "the running session", "Yes.");
        let from_opencode = server(&w).tool(S2, "history", json!({"query": "heron"}));
        let mut from_claude = Mcp::start(&w, &["mcp"]);
        let from_claude = from_claude.tool("", "history", json!({"query": "heron"}));
        let sorted = |text: &str| {
            let mut ids: Vec<String> = ids(text).iter().map(|s| s.to_string()).collect();
            ids.sort();
            ids
        };
        let both = vec![claude.to_string(), S1.to_string()];
        let (own, other) = if in_claude && in_opencode { (both.clone(), both) } else { (vec![S1.into()], vec![claude.into()]) };
        assert_eq!((sorted(&from_opencode), sorted(&from_claude)), (own, other), "{name}");
    }
}

#[test]
fn history_shows_a_session_with_its_tools_and_none_of_monots_own_text() {
    let w = world("read");
    w.session(S1);
    w.row(S1, "synthetic", "msg_0", START, json!({"text": "Recalled memories: PLANTED heron", "metadata": {"source": "monot"}}));
    let shell = tool("shell", json!({"command": "cargo test heron"}), "ok", json!({}));
    w.turn(S1, 0, "Count the heron.", &[shell, text("There are 40.")]);
    let mut m = server(&w);
    let read = m.tool(S2, "history", json!({"session": S1}));
    assert!(read.starts_with(&format!("Session {S1} (OpenCode): turns 0 to 0 of 1, ")), "{read}");
    assert!(read.contains("[user] Count the heron.") && read.contains("cargo test heron") && read.ends_with("[assistant] There are 40."), "{read}");
    assert!(!read.contains("PLANTED"), "{read}");
    let long = format!("Count this:\n{}\nand say the heron total.", "x".repeat(1000));
    w.turn(S1, 1, &long, &[text("41.")]);
    let read = m.tool(S2, "history", json!({"session": S1, "from": 1}));
    assert!(read.contains("and say the heron total.") && !read.contains("pasted_content"), "{read}");
}

#[test]
fn history_follows_a_session_that_goes_back_and_forgets_a_deleted_one() {
    let w = world("changes");
    w.session(S1);
    w.turn(S1, 0, "Count the heron.", &[text("40.")]);
    w.turn(S1, 1, "Count the walrus.", &[text("2.")]);
    let mut m = server(&w);
    assert_eq!(ids(&m.tool(S2, "history", json!({"query": "walrus"}))), [S1]);
    w.change(S1, "revert", json!({"messageID": prompt_id(S1, 1)}).to_string());
    assert_eq!(m.tool(S2, "history", json!({"query": "walrus"})), "No turn matches in 1 sessions.");
    assert_eq!(ids(&m.tool(S2, "history", json!({"query": "heron"}))), [S1]);
    w.sql("DELETE FROM session_v2 WHERE id = ?1", [S1]);
    assert_eq!(m.tool(S2, "history", json!({"session": S1})), format!("no transcript for session {S1}: it was deleted or never written"));
}

#[test]
fn history_leaves_out_subagents_side_questions_and_empty_sessions_and_holds_the_other_accounts() {
    let mut w = world("which");
    for (sid, column, value) in [
        (S2, "parent_id", S1.to_string()),
        (FORK, "metadata", json!({"$opencode_experimental_side": true}).to_string()),
    ] {
        asked(&w, sid, 0, "PLANTED heron");
        w.change(sid, column, value);
    }
    w.session("ses_00000000000000000000000004");
    asked(&w, S1, 1, "Count the heron.");
    w.write("opencode-path", &format!("{}\n", w.db.display()));
    // The server of another account keeps its sessions in another folder.
    let first = w.other_server();
    asked(&w, "ses_00000000000000000000000005", 2, "Where is the heron?");
    let listed = server(&w).tool("", "history", json!({}));
    assert_eq!(ids(&listed), ["ses_00000000000000000000000005", S1], "{listed}");
    assert!(first.exists());
}

#[test]
fn a_session_belongs_to_the_queue_entrys_repository_first_and_shows_its_branches() {
    let w = world("repository");
    w.session(S1);
    w.live(S1, 0, "Count the heron.", "40.");
    w.checkout("feat/y");
    w.live(S1, 1, "Count the heron again.", "41.");
    w.change(S1, "directory", "/no/such/folder");
    let found = server(&w).tool(S2, "history", json!({"session": S1}));
    assert!(found.contains("feat/x") && found.contains("feat/y"), "{found}");
    assert_eq!(ids(&server(&w).tool(S2, "history", json!({}))), [S1]);
}

#[test]
fn a_database_that_monot_cannot_read_leaves_a_log_line_and_an_empty_history() {
    let w = world("broken");
    fs::write(&w.db, "not a database, and long enough to be read as one".repeat(100)).unwrap();
    let _ = fs::remove_file(w.db.with_extension("db-wal"));
    assert_eq!(server(&w).tool(S1, "history", json!({})), "No session has a transcript.");
    assert_eq!(w.log_of("error")[0]["cmd"], "history");
}

#[test]
fn the_recall_tool_reads_a_builtin_address_only_with_monot_in_claude_code() {
    for (name, in_claude) in [("builtin", true), ("no-builtin", false)] {
        let w = world(name);
        w.install(in_claude, false, true);
        let slug: String = w.folder.display().to_string().chars().map(|c| if c.is_ascii_alphanumeric() { c } else { '-' }).collect();
        let dir = w.home.join(".claude/projects").join(slug).join("memory");
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join("heron.md"), "---\nname: heron\ndescription: The heron limit is 40\ntype: project\n---\n\nThe heron limit is 40.\n").unwrap();
        let found = server(&w).tool(S1, "recall", json!({"query": "heron limit"}));
        assert_eq!(found.contains("The heron limit is 40"), in_claude, "{name}: {found}");
    }
}
