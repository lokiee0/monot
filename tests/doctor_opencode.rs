//! What `monot doctor` says about Monot in OpenCode.
mod opencode;

use opencode::*;
use std::fs;

fn world(name: &str) -> World {
    let w = World::new(name);
    w.install(false, false, true);
    // The fakes that fail stand for no Claude Code and no Codex.
    for program in ["claude", "codex"] {
        fs::remove_file(w.root.join("bin").join(program)).unwrap();
    }
    fs::create_dir_all(w.home.join(".local/bin")).unwrap();
    std::os::unix::fs::symlink(env!("CARGO_BIN_EXE_monot"), w.home.join(".local/bin/monot")).unwrap();
    w
}

fn doctor(w: &World) -> (Vec<String>, i32) {
    let out = w.command(&["doctor"]).output().unwrap();
    let text = String::from_utf8(out.stdout).unwrap();
    (text.lines().map(str::to_string).collect(), out.status.code().unwrap())
}

fn line<'a>(lines: &'a [String], name: &str) -> &'a str {
    lines.iter().find(|l| l.split_whitespace().nth(1) == Some(name)).unwrap_or_else(|| panic!("no {name} line in {lines:?}"))
}

#[test]
fn only_opencode_prints_ok_lines_that_name_no_other_agent() {
    let w = world("doctor-only");
    w.session(S1);
    w.live(S1, 0, "Count the heron.", "40.");
    let (lines, code) = doctor(&w);
    assert_eq!(line(&lines, "plugin"), "ok   plugin   rajnandan1/monot is in the plugins of OpenCode");
    assert_eq!(line(&lines, "settings"), "ok   settings model each OpenCode session's own, extraction on, picks on");
    assert_eq!(line(&lines, "sessions"), "ok   sessions history searches the sessions of OpenCode");
    assert!(lines.iter().all(|l| !l.contains("Claude") && !l.contains("Codex") && !l.contains(" login ")), "{lines:?}");
    assert_eq!(code, 0, "{lines:?}");
}

#[test]
fn a_plugin_that_no_session_used_yet_is_told_how_to_start() {
    let w = world("doctor-new");
    let (lines, code) = doctor(&w);
    assert!(line(&lines, "plugin").starts_with("skip plugin   rajnandan1/monot is in the plugins of OpenCode, and no session has used it yet."), "{lines:?}");
    assert_eq!(code, 0);
}

#[test]
fn a_comment_or_another_plugin_in_the_settings_is_no_install() {
    let w = world("doctor-comment");
    let config = w.home.join(".config/opencode/opencode.jsonc");
    fs::write(&config, "{\n  // \"plugins\": [\"github:rajnandan1/monot#main\"]\n  \"plugins\": [\"github:someone/other\"]\n}\n").unwrap();
    let (lines, _) = doctor(&w);
    assert!(!lines.iter().any(|l| l.contains("OpenCode") && l.contains("ok ")), "{lines:?}");
}

#[test]
fn sessions_that_monot_cannot_read_fail_and_sessions_of_another_login_are_counted() {
    let w = world("doctor-sessions");
    for (id, active) in [("cred_old", 0), ("cred_new", 1)] {
        w.sql("INSERT INTO credential (id, integration_id, label, value, active, time_created, time_updated) VALUES (?1, 'acme', 'made up', '{}', ?2, ?2, ?2)",
              rusqlite::params![id, active]);
    }
    w.session(S1);
    w.live(S1, 0, "Count the heron.", "40.");
    w.sql("UPDATE session_message SET data = json_set(data, '$.credentialID', 'cred_old') WHERE type = 'assistant'", []);
    let (lines, code) = doctor(&w);
    let waits = "skip sessions 1 OpenCode session waits: it did not run under the login that OpenCode uses now for its model provider";
    assert_eq!((line(&lines, "sessions"), code), (waits, 0));
    w.write("opencode-unread", "2.9.0");
    let (lines, code) = doctor(&w);
    assert!(line(&lines, "sessions").starts_with("fail sessions Monot cannot read the sessions of OpenCode 2.9.0, so it stores nothing new from them."), "{lines:?}");
    assert_eq!(code, 1);
}

#[test]
fn with_each_coding_agent_the_lines_name_all_of_them() {
    let w = world("doctor-each");
    w.install(true, true, true);
    w.write("extract.toml", "pick = true\n");
    let (lines, _) = doctor(&w);
    assert_eq!(line(&lines, "sessions"), "ok   sessions history searches the sessions of Claude Code, Codex and OpenCode");
    assert!(line(&lines, "settings").contains(" and gpt-6-luna and each OpenCode session's own, "), "{lines:?}");
}
