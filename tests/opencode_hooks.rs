//! The hooks of an OpenCode session. OpenCode has no hook for a session start, so the first prompt does that work.
mod opencode;

use opencode::*;
use serde_json::{Value, json};

const TOO_OLD: &str = "Monot needs OpenCode 2.7.0 or later. Update OpenCode to turn it on.";
const SERVER_OFF: &str = "Monot is off in every session of this OpenCode server, because the server was started with MONOT=0.";
const SESSION_OFF: &str = "Monot is off in this session from now on. It brings no memories and reads nothing more of this \
                           session. What it saved from it before stays.";
const UNREAD: &str = "Monot cannot read the sessions of OpenCode 2.7.0, so it is off in them. An update of Monot will fix this.";
const ASK: &str = "why do exports retry on timeouts";

fn notice(settings: &str) -> String {
    format!(
        "Monot stores memories after your sessions and picks fitting ones while you work. For both it makes background \
         calls with the model and the login of each session. They count toward your plan's limits, or are billed with an \
         API key. To turn them off, set `extract = false` and `pick = false` in {settings}."
    )
}

/// A home with one memory that `ASK` matches, one global preference, and neither of the two model calls.
fn planted(name: &str) -> World {
    let w = World::new(name);
    w.write("extract.toml", "extract = false\npick = false\n");
    w.memory("global", "lint-first", "preference", "In Claude Code, run the linter before a push", "Run the linter first.");
    let repo = format!("repos/{APP}");
    w.memory(&repo, "export-retries", "gotcha", "Exports retry on timeouts", "Claude Code retries the export twice before the batch seals.");
    for i in 0..20 {
        w.memory(&repo, &format!("other-{i}"), "gotcha", &format!("Queue {i} drains in order"), "Body.");
    }
    w
}

#[test]
fn the_first_prompt_brings_the_history_line_the_habits_and_the_memory_and_the_second_only_what_is_new() {
    let w = planted("first");
    w.session(S1);
    let first = w.live(S1, 0, ASK, "Because the partner drops them.");
    assert_eq!(first.iter().filter(|l| l["text"].is_string()).count(), 3, "{first:?}");
    let all = texts(&first);
    assert!(all.starts_with("Monot: past sessions of this repo are searchable with tools.monot.history."), "{all}");
    assert!(all.contains("- global/lint-first: In Claude Code, run the linter before a push"), "{all}");
    assert!(all.contains("Claude Code retries the export twice"), "{all}");
    assert_eq!(w.live(S1, 1, ASK, "As I said."), Vec::<Value>::new(), "the ledger keeps what the session has");
    let state: Value = serde_json::from_str(&w.read(&format!("sessions/{S1}.json"))).unwrap();
    assert_eq!((&state["source"], &state["branch"]), (&json!("startup"), &json!("feat/x")));
}

#[test]
fn a_session_that_no_person_typed_in_gets_nothing_and_leaves_no_trace_also_with_monot_off() {
    let mut w = World::new("skips");
    let run = json!({"text": ASK, "files": [], "time": {"created": START}});
    w.session(S1);
    w.session("ses_00000000000000000000000003");
    w.change("ses_00000000000000000000000003", "parent_id", S1);
    w.session("ses_00000000000000000000000004");
    w.change("ses_00000000000000000000000004", "metadata", json!({"$opencode_experimental_side": true}).to_string());
    w.session("ses_00000000000000000000000005");
    w.row("ses_00000000000000000000000005", "user", "msg_run", START, run);
    let cases = [
        ("a subagent", "ses_00000000000000000000000003", Value::Null),
        ("a side question", "ses_00000000000000000000000004", Value::Null),
        ("opencode run", S1, json!(0)),
        ("a later prompt of opencode run", "ses_00000000000000000000000005", json!(0)),
    ];
    for off in ["", "0"] {
        w.set("MONOT", off);
        for (case, sid, files) in &cases {
            for hook in ["recall", "deliver", "capture", "handoff"] {
                let extra = match hook {
                    "recall" => json!({"prompt": ASK, "prompt_id": "msg_1", "files": files, "agents": null}),
                    "deliver" => json!({"tool": "shell", "tool_input": {"command": "ls"}, "status": "completed"}),
                    _ => json!({"ended": "idle"}),
                };
                if hook == "deliver" && *sid == S1 {
                    continue;
                }
                assert_eq!(w.hook(hook, sid, extra), Vec::<Value>::new(), "{hook} in {case}, MONOT={off}");
            }
        }
        assert!(!w.monot().join("sessions").exists() && !w.monot().join("extract").exists(), "MONOT={off}");
    }
}

#[test]
fn a_prompt_with_an_agent_list_is_typed_although_its_file_list_is_empty() {
    let w = World::new("draft");
    w.session(S1);
    let out = w.hook("recall", S1, json!({"prompt": ASK, "prompt_id": "msg_1", "files": 0, "agents": 0}));
    assert!(!out.is_empty() && w.monot().join(format!("sessions/{S1}.json")).exists(), "{out:?}");
}

#[test]
fn monot_0_on_the_server_says_so_in_the_first_prompt_and_keeps_the_session_out_of_the_import() {
    let mut w = planted("server-off");
    w.set("MONOT", "0");
    w.session(S1);
    let out = w.prompt(S1, &prompt_id(S1, 0), ASK);
    assert_eq!(notices(&out), [SERVER_OFF]);
    assert_eq!(texts(&out), format!("Monot told the user: {SERVER_OFF}"), "OpenCode shows a notice only with a text");
    w.turn(S1, 0, ASK, &[text("Yes.")]);
    assert_eq!(w.prompt(S1, &prompt_id(S1, 1), ASK), Vec::<Value>::new());
    assert!(!w.monot().join("sessions").exists());
    w.set("MONOT", "");
    w.session(S2);
    let next = w.prompt(S2, &prompt_id(S2, 0), ASK);
    assert!(!notices(&next).iter().any(|n| n.contains("has not read")), "{next:?}");
}

#[test]
fn an_old_opencode_gets_the_version_line_once_and_nothing_is_written() {
    let w = World::new("version");
    w.session(S1);
    let ask = |version: &str, id: i64| w.hook("recall", S1, json!({"version": version, "prompt": ASK, "prompt_id": prompt_id(S1, id)}));
    assert_eq!(notices(&ask("2.6.9", 0)), [TOO_OLD]);
    w.turn(S1, 0, ASK, &[text("Yes.")]);
    assert_eq!(ask("1.18.3", 1), Vec::<Value>::new());
    assert!(!w.monot().join("sessions").exists());
    // A build from source has the version 0.0.0 or a name.
    for (sid, version) in [(S2, "2.7.0"), ("ses_00000000000000000000000003", "0.0.0-dev-1"), ("ses_00000000000000000000000004", "2.10.1")] {
        w.session(sid);
        w.hook("recall", sid, json!({"version": version, "prompt": ASK, "prompt_id": "msg_1"}));
        assert!(w.monot().join(format!("sessions/{sid}.json")).exists(), "{version} runs");
    }
}

#[test]
fn an_old_opencode_without_the_tables_is_the_one_to_update() {
    let w = World::new("version-tables");
    w.sql("DROP TABLE session_part", []);
    w.sql("ALTER TABLE session_v2 RENAME TO session", []);
    let ask = |id: &str| w.hook("recall", S1, json!({"version": "2.3.0", "prompt": ASK, "prompt_id": id}));
    assert_eq!(notices(&ask("msg_1")), [TOO_OLD]);
    assert_eq!(ask("msg_2"), Vec::<Value>::new());
}

#[test]
fn the_due_lines_come_in_one_message_in_order_and_the_notice_shows_once_in_a_home() {
    let w = World::new("due");
    w.write("update/state.json", r#"{"attempted_at":1,"failures":0,"message":"Monot updated from 0.42.0 to 0.42.2."}"#);
    w.session(S1);
    w.session(S2);
    let first = w.prompt(S1, &prompt_id(S1, 0), ASK);
    let settings = w.monot().join("extract.toml").display().to_string();
    assert_eq!(notices(&first), [format!("Monot updated from 0.42.0 to 0.42.2.\n{}", notice(&settings))]);
    assert_eq!(notices(&w.prompt(S2, &prompt_id(S2, 0), ASK)), Vec::<&str>::new());

    let w = World::new("due-off");
    w.write("extract.toml", "extract = false\npick = false\n");
    w.session(S1);
    assert_eq!(notices(&w.prompt(S1, &prompt_id(S1, 0), ASK)), Vec::<&str>::new());
    assert!(!w.monot().join("opencode-notice").exists());
}

#[test]
fn a_session_that_monot_cannot_read_is_told_once_for_each_version_and_logged_each_time() {
    let w = World::new("unread");
    assert_eq!(notices(&w.prompt(S1, "msg_1", ASK)), [UNREAD], "the session is not in the database");
    assert_eq!(w.prompt(S1, "msg_2", ASK), Vec::<Value>::new());
    w.sql("ALTER TABLE session_message RENAME TO session_event", []);
    w.session(S1);
    assert_eq!(w.prompt(S1, "msg_3", ASK), Vec::<Value>::new());
    let unread = w.log_of("unread");
    assert_eq!(unread.len(), 3);
    assert!(unread.iter().all(|e| e["session"] == S1 && e["opencode_version"] == "2.7.0" && e["coding_agent"] == "opencode"), "{unread:?}");
    assert!(unread[2]["error"].as_str().unwrap().contains("session_message"), "{unread:?}");
    w.hook("recall", S1, json!({"version": "2.8.0", "prompt": ASK, "prompt_id": "msg_4"}));
    assert_eq!(w.read("opencode-unread"), "2.8.0");
    assert!(!w.monot().join("sessions").exists());
}

#[test]
fn a_database_that_cannot_be_opened_now_says_nothing_of_the_version() {
    use std::os::unix::fs::PermissionsExt;
    let w = World::new("unread-now");
    w.session(S1);
    let mode = |mode| std::fs::set_permissions(w.db.parent().unwrap(), std::fs::Permissions::from_mode(mode)).unwrap();
    mode(0o000);
    let lines = w.prompt(S1, "msg_1", ASK);
    mode(0o755);
    assert_eq!((lines, w.log_of("unread").len(), w.read("opencode-unread")), (vec![], 1, String::new()));
}

#[test]
fn a_session_can_be_turned_off_while_the_whole_server_is_off() {
    let mut w = planted("off-twice");
    w.session(S1);
    w.set("MONOT", "0");
    assert_eq!(notices(&w.hook("off", S1, json!({}))), [SESSION_OFF]);
    w.set("MONOT", "");
    assert_eq!(w.prompt(S1, "msg_1", ASK), Vec::<Value>::new());
}

#[test]
fn a_broken_input_ends_well_and_logs_the_error() {
    let w = World::new("errors");
    for input in ["not json\n", "", "{\"session_id\": \"../x\"}\n"] {
        assert_eq!(w.run(&["recall", "--opencode"], input), "{}\n", "{input:?}");
    }
    let errors = w.log_of("error");
    assert_eq!(errors.len(), 3, "{errors:?}");
    assert!(errors.iter().all(|e| e["cmd"] == "recall" && e["coding_agent"] == "opencode"), "{errors:?}");
}

#[test]
fn monot_off_ends_monot_in_this_session_and_its_forks_and_in_no_other() {
    let w = planted("off");
    w.write("extract.toml", "extract = true\npick = false\n");
    w.session(S1);
    w.live(S1, 0, ASK, "Because the partner drops them.");
    assert_eq!(w.entry(S1)["coding_agent"], "opencode");
    let record = w.record("feat--x");
    assert_eq!(notices(&w.hook("off", S1, json!({}))), [SESSION_OFF]);
    assert_eq!(w.entry(S1), Value::Null, "the queue drops it");
    assert_eq!(w.live(S1, 1, "which ticket is that", "ABC-12."), Vec::<Value>::new());
    assert_eq!((w.entry(S1), w.record("feat--x")), (Value::Null, record));
    let fork = "ses_00000000000000000000000003";
    w.session(fork);
    w.change(fork, "fork_session_id", S1);
    assert_eq!(w.prompt(fork, "msg_f", ASK), Vec::<Value>::new());
    w.session(S2);
    let other = w.prompt(S2, &prompt_id(S2, 0), ASK);
    assert!(texts(&other).contains("Claude Code retries the export twice"), "{other:?}");
    assert!(!notices(&other).iter().any(|n| n.contains("has not read")), "{other:?}");
}

#[test]
fn a_resumed_a_forked_and_a_compacted_session_each_start_once_as_what_they_are() {
    let w = planted("sources");
    let source = |sid: &str| serde_json::from_str::<Value>(&w.read(&format!("sessions/{sid}.json"))).unwrap()["source"].clone();
    w.session(S1);
    w.turn(S1, 0, "an older turn from before Monot", &[text("Done.")]);
    let resumed = w.live(S1, 1, ASK, "Because the partner drops them.");
    assert_eq!(source(S1), "resume");
    assert!(!texts(&resumed).contains("- global/lint-first"), "as in Claude Code: {resumed:?}");
    assert!(texts(&resumed).contains("Claude Code retries the export twice"), "{resumed:?}");

    w.row(S1, "compaction", "msg_c", START + 100_000, json!({"status": "failed", "reason": "auto"}));
    assert_eq!(w.hook("handoff", S1, json!({})), [json!({"later": true})]);
    w.row(S1, "compaction", "msg_d", START + 100_001, json!({"status": "completed", "reason": "auto", "summary": "Made up."}));
    let after = w.hook("handoff", S1, json!({}));
    assert_eq!(source(S1), "compact");
    assert!(texts(&after).contains("- global/lint-first"), "the habits come back: {after:?}");
    assert_eq!(w.hook("handoff", S1, json!({})), [json!({"later": true})], "once");
    let again = w.live(S1, 2, ASK, "As I said.");
    assert!(texts(&again).contains("Claude Code retries the export twice"), "the ledger is empty again: {again:?}");

    let fork = "ses_00000000000000000000000003";
    w.session(fork);
    w.change(fork, "fork_session_id", S1);
    w.change(fork, "time_created", START + 300_000);
    w.user(fork, "msg_copy", START + 60_000, ASK);
    let forked = w.prompt(fork, "msg_f1", ASK);
    assert_eq!(source(fork), "fork");
    assert!(!texts(&forked).contains("Claude Code retries"), "the fork has the ledger of its parent: {forked:?}");
}

#[test]
fn with_opencode_monots_own_words_name_opencode_and_a_memory_keeps_its_words() {
    let w = planted("said");
    w.write("extract.toml", "extract = false\npick = false\nhot = true\n");
    let repo = format!("repos/{APP}");
    for i in 0..120 {
        w.memory(&repo, &format!("habit-{i:03}"), "preference", &format!("Habit {i:03} for this repo, written out in full so that the list grows past the hook cap"), "Body.");
    }
    let uses = json!({"address": format!("{APP}/export-retries"), "delivered": 9, "used": 5, "sessions_used": 4, "last_used": "2026-11-20"});
    w.write("uses.jsonl", &format!("{uses}\n"));
    w.write("stats/state.json", &json!({"attempted_at": 4_000_000_000_u64}).to_string());
    w.session(S1);
    let all = texts(&w.prompt(S1, &prompt_id(S1, 0), "how do the queues drain in order"));
    assert!(all.contains("tools.monot.history") && all.contains("did not fit") && all.contains("tools.monot.recall"), "{all}");
    assert!(all.contains("Claude Code retries the export twice"), "the hot cache keeps the memory's words: {all}");
    for line in all.lines().filter(|l| !l.starts_with("- ") && !l.contains("retries the export")) {
        assert!(!line.contains("mcp__") && !line.contains("Claude"), "{line}");
    }
}

#[test]
fn a_home_with_only_opencode_runs_every_hook_and_creates_no_folder_of_another_agent() {
    let w = World::new("only");
    w.session(S1);
    w.live(S1, 0, ASK, "Because the partner drops them.");
    w.hook("deliver", S1, json!({"tool": "shell", "tool_input": {"command": "ls"}, "status": "completed"}));
    w.hook("extract", S1, json!({}));
    assert!(w.monot().join(format!("sessions/{S1}.json")).exists(), "the hooks ran");
    assert_eq!(w.read("opencode-path"), format!("{}\n", w.db.display()));
    std::thread::sleep(std::time::Duration::from_millis(300));
    assert!(!w.home.join(".claude").exists() && !w.home.join(".codex").exists());
    assert!(w.log_of("error").is_empty(), "{:?}", w.log_of("error"));
}

#[test]
fn a_prompt_that_a_program_types_gets_no_recall_no_record_and_no_pick() {
    let w = planted("wake-up");
    w.write("extract.toml", "extract = false\npick = true\n");
    w.session(S1);
    w.live(S1, 0, ASK, "Because the partner drops them.");
    let wake_up = "You have 1 orchestration message. Run `orca orchestration check --terminal term_made_up`.";
    assert_eq!(w.prompt(S1, &prompt_id(S1, 1), wake_up), Vec::<Value>::new());
    assert_eq!(w.prompt(S1, &prompt_id(S1, 2), "<task-notification>done</task-notification>"), Vec::<Value>::new());
    let reasons: Vec<Value> = w.log_of("skipped").iter().map(|e| e["reason"].clone()).collect();
    assert_eq!(reasons, ["wake_up", "notification"]);
}

#[test]
fn a_hook_starts_its_jobs_with_no_claude_variable_and_leaves_model_jobs_to_the_plugin() {
    let mut w = planted("jobs");
    w.write("extract.toml", "extract = true\npick = true\n");
    for (k, v) in [("CLAUDE_PROJECT_DIR", "/private/tmp/claude-1/x"), ("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")] {
        w.set(k, v);
    }
    w.session(S1);
    let first = w.prompt(S1, &prompt_id(S1, 0), ASK);
    let jobs: Vec<&Value> = first.iter().filter(|l| l["job"].is_array()).collect();
    assert_eq!(jobs[0]["job"], json!(["extract", "--job"]), "{jobs:?}");
    assert_eq!((&jobs[1]["job"], &jobs[1]["input"]["session_id"]), (&json!(["pick", "--job"]), &json!(S1)), "{jobs:?}");
    assert_eq!(jobs[1]["input"]["coding_agent"], "opencode", "the job learns the coding agent from its input");
    assert_eq!(w.log_of("recall").len(), 1, "Claude Code's variables do not skip an OpenCode session");
}
