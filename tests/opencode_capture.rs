//! What the end of an OpenCode turn leaves: the queue entry, the handoff record and the state of the session.
mod opencode;

use opencode::*;
use serde_json::{Value, json};
use std::fs;

const ASK: &str = "make the export retry on timeouts";
const FORK: &str = "ses_00000000000000000000000003";

fn world(name: &str) -> World {
    let w = World::new(name);
    w.write("extract.toml", "extract = false\npick = false\n");
    w.session(S1);
    w
}

fn state(w: &World, sid: &str) -> Value {
    serde_json::from_str(&w.read(&format!("sessions/{sid}.json"))).unwrap_or_default()
}

/// The first line of a part of a record.
fn part<'a>(rec: &'a str, name: &str) -> &'a str {
    rec.split_once(&format!("## {name}\n")).map_or("", |(_, r)| r.lines().next().unwrap_or(""))
}

#[test]
fn the_end_of_a_turn_queues_the_session_with_its_coding_agent_and_writes_its_record() {
    let w = world("queue");
    w.live(S1, 1, ASK, "Retries are in.");
    let (e, rec) = (w.entry(S1), w.record("feat--x"));
    assert_eq!((&e["coding_agent"], &e["transcript"]), (&json!("opencode"), &json!(w.transcript(S1))), "{e}");
    assert_eq!((part(&rec, "Last ask"), part(&rec, "Last answer")), (ASK, "Retries are in."), "{rec}");
    assert_eq!(state(&w, S1)["turns"], 1);
}

#[test]
fn the_record_holds_the_commands_and_files_of_each_shape_of_a_tool_call() {
    let w = world("tools");
    w.prompt(S1, "msg_1", ASK);
    w.user(S1, "msg_1", START, ASK);
    let edited = |name: &str, file: &str| tool(name, json!({"path": file}), "", json!({"files": [{"file": w.folder.join(file), "patch": "+retry"}]}));
    let nested = json!({"toolCalls": [{"tool": "shell", "input": {"command": "cargo test --test nested"}, "status": "completed"},
                                      {"tool": "monot.recall", "input": {"query": "export"}, "status": "completed"}]});
    let content = [
        tool("shell", json!({"command": "cargo test --test direct"}), "ok", json!({"exit": 0})),
        tool("execute", json!({"code": "made up"}), "ok", nested),
        edited("edit", "src/edited.rs"),
        edited("write", "src/written.rs"),
        edited("patch", "src/patched.rs"),
        text("Retries are in, see PR #77."),
    ];
    // The content of a step is in its own table, or in the row as older sessions keep it.
    w.assistant(S1, "msg_2", START + 1000, &content[..3], json!({"finish": "tool-calls"}));
    w.assistant(S1, "msg_3", START + 2000, &[], json!({"content": &content[3..]}));
    w.hook("capture", S1, json!({"ended": "idle"}));
    let rec = w.record("feat--x");
    for word in ["cargo test --test direct", "cargo test --test nested", "src/edited.rs", "src/written.rs", "src/patched.rs", "#77"] {
        assert!(rec.contains(word), "{word}: {rec}");
    }
}

#[test]
fn a_step_that_still_runs_and_the_text_of_monot_are_no_part_of_the_turn() {
    let w = world("open");
    w.prompt(S1, "msg_1", ASK);
    w.row(S1, "synthetic", "msg_0", START, json!({"text": "Handoff record: planted walrus", "metadata": {"source": "monot"}}));
    w.user(S1, "msg_1", START + 1, ASK);
    w.assistant(S1, "msg_2", START + 1000, &[text("Retries are in.")], json!({}));
    w.row(S1, "synthetic", "msg_3", START + 1001, json!({"text": "Recalled memories: planted walrus", "metadata": {"source": "monot"}}));
    w.row(S1, "assistant", "msg_4", START + 2000, json!({"content": [text("half a planted walrus")], "time": {"created": START + 2000}}));
    w.hook("capture", S1, json!({"ended": "interrupted"}));
    let rec = w.record("feat--x");
    assert_eq!((part(&rec, "Last ask"), part(&rec, "Last answer")), (ASK, "Retries are in."), "{rec}");
    assert!(!rec.contains("walrus"), "{rec}");
}

#[test]
fn going_back_leaves_the_record_of_the_turns_that_the_session_still_has() {
    let w = world("back");
    w.live(S1, 1, ASK, "Retries are in.");
    w.live(S1, 2, "now drop the walrus table", "Dropped.");
    w.change(S1, "revert", json!({"messageID": prompt_id(S1, 2)}).to_string());
    w.hook("capture", S1, json!({"ended": "idle"}));
    assert_eq!(part(&w.record("feat--x"), "Last ask"), ASK, "a staged revert hides the turn");
    w.sql("DELETE FROM session_message WHERE session_id = ?1 AND seq >= (SELECT seq FROM session_message WHERE id = ?2)", [S1, &prompt_id(S1, 2)]);
    w.sql("UPDATE session_v2 SET revert = NULL WHERE id = ?1", [S1]);
    w.live(S1, 3, "and log each retry", "Logged.");
    assert_eq!(part(&w.record("feat--x"), "Last ask"), "and log each retry");
}

#[test]
fn the_queue_entry_notes_the_branch_only_when_it_changed_at_the_end_of_a_turn() {
    let w = world("branches");
    w.live(S1, 1, ASK, "Retries are in.");
    w.live(S1, 2, "and log each retry", "Logged.");
    w.checkout("feat/y");
    w.live(S1, 3, "now the import side", "Done.");
    let at = |n: i64| START + n * 60_000;
    assert_eq!(w.entry(S1)["branches"], json!([[at(1), "feat/x"], [at(3), "feat/y"]]));
}

#[test]
fn only_a_turn_that_ended_well_without_an_answer_counts_as_unread_and_a_readable_one_removes_it() {
    let w = world("unread");
    w.prompt(S1, "msg_1", ASK);
    w.user(S1, "msg_1", START, ASK);
    for ended in ["failed", "interrupted"] {
        w.hook("capture", S1, json!({"ended": ended}));
        assert_eq!(w.read("opencode-unread"), "", "{ended}");
    }
    // A model that wrote nothing.
    w.assistant(S1, "msg_0", START + 500, &[], json!({"tokens": {"input": 60, "output": 0}}));
    w.hook("capture", S1, json!({"ended": "idle"}));
    assert_eq!(w.read("opencode-unread"), "");
    // Rows of a later OpenCode whose content is in another place.
    w.assistant(S1, "msg_2", START + 1000, &[], json!({}));
    let told = w.hook("capture", S1, json!({"ended": "idle"}));
    assert!(notices(&told)[0].starts_with("Monot cannot read the sessions of OpenCode 2.7.0"), "{told:?}");
    assert_eq!((w.read("opencode-unread"), w.log_of("unread").len()), ("2.7.0".into(), 1));
    w.live(S1, 2, "and log each retry", "Logged.");
    assert!(!w.monot().join("opencode-unread").exists());
}

#[test]
fn a_detached_session_that_creates_a_branch_starts_its_record_from_the_waiting_turns() {
    let w = world("carry");
    fs::write(w.folder.join(".git/HEAD"), "0123456789abcdef0123456789abcdef01234567\n").unwrap();
    w.live(S1, 1, "Build the walrus export for ABC-12, please do it step by step", "Step 1 done, opened PR #77.");
    w.checkout("opencode/walrus");
    w.live(S1, 2, "go on", "Step 2 done.");
    let rec = w.record("opencode--walrus");
    assert!(part(&rec, "Goal").contains("walrus") && rec.contains("#77"), "{rec}");
    assert_eq!(part(&rec, "Last answer"), "Step 2 done.");
}

#[test]
fn a_fork_takes_the_waiting_turns_of_its_parent_and_none_of_the_copied_rows() {
    let w = world("fork");
    fs::write(w.folder.join(".git/HEAD"), "0123456789abcdef0123456789abcdef01234567\n").unwrap();
    w.live(S1, 1, "Build the walrus export for ABC-12, please do it step by step", "Step 1 done, opened PR #77.");
    w.session(FORK);
    w.change(FORK, "fork_session_id", S1);
    w.change(FORK, "time_created", START + 90_000);
    w.user(FORK, "msg_copy1", START + 60_000, "Build the walrus export for ABC-12, please do it step by step");
    w.assistant(FORK, "msg_copy2", START + 65_000, &[text("Step 1 done, opened PR #77.")], json!({}));
    w.checkout("feat/fork");
    w.live(FORK, 2, "go on", "Step 2 done.");
    let rec = w.record("feat--fork");
    assert!(part(&rec, "Goal").contains("walrus") && rec.contains("#77"), "{rec}");
    assert_eq!((part(&rec, "Last ask"), part(&rec, "Last answer")), ("go on", "Step 2 done."));
    assert_eq!(state(&w, FORK)["turns"], 1, "the copied turn is not one of the fork");
}

#[test]
fn a_session_with_no_repository_writes_nothing_to_the_queue() {
    let w = world("no-repo");
    let outside = w.root.join("elsewhere");
    fs::create_dir_all(&outside).unwrap();
    w.change(S1, "directory", outside.display().to_string());
    w.live(S1, 1, ASK, "Retries are in.");
    assert_eq!(w.entry(S1), Value::Null);
    assert!(w.log_of("error").is_empty(), "{:?}", w.log_of("error"));
}

#[test]
fn an_archived_session_loses_its_picks_and_is_due_at_once_and_a_deleted_one_leaves_the_queue() {
    let w = world("ends");
    w.live(S1, 1, ASK, "Retries are in.");
    let lines = w.hook("extract", S1, json!({}));
    assert_eq!(lines, [json!({"job": ["extract", "--job"], "input": null})], "the plugin starts the worker");
    assert!(w.entry(S1)["ended"] != true, "the database says that it is archived");
    w.sql("DELETE FROM session_v2 WHERE id = ?1", [S1]);
    w.write("extract.toml", "pick = false\n");
    w.hook("extract", S1, json!({}));
    w.plugin(&["extract", "--job", "--opencode"], &Value::Null, |line| panic!("no text of a deleted session goes out: {line}"));
    assert_eq!(w.entry(S1), Value::Null);
}
