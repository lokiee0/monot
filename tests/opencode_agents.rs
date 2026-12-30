//! The coding agents beside each other: what one leaves for the others, and a session that two of them wrote down.
mod opencode;

use opencode::*;
use serde_json::json;

const ASK: &str = "give the walrus export times in IST";

/// OpenCode's Claude Agent provider runs Claude Code, which writes its own transcript of the same session.
fn written_twice(w: &World) {
    w.session(S1);
    w.turn(S1, 0, ASK, &[text("Done with the walrus export.")]);
    w.claude_transcript("cccccccc-0000-4000-8000-000000000001", "opencode", "2026-01-05T10:00:00.000Z", ASK, "Done with the walrus export.");
}

#[test]
fn a_session_of_the_claude_agent_provider_is_listed_once_as_an_opencode_session() {
    let w = World::new("twice-history");
    w.install(true, false, true);
    written_twice(&w);
    w.claude_transcript("cccccccc-0000-4000-8000-000000000002", "cli", "2026-01-06T10:00:00.000Z", "the running session", "Yes.");
    let mut m = Mcp::start(&w, &["mcp"]);
    let list = m.tool("", "history", json!({}));
    assert_eq!(list, format!("{S1} (OpenCode) 2026-01-05T10:00:00Z no-branch: {ASK}"));
    let hits = m.tool("", "history", json!({"query": "walrus"}));
    assert_eq!(hits.lines().count(), 1, "{hits}");
    assert!(hits.starts_with(&format!("{S1} (OpenCode) turn 0 ")), "{hits}");
}

#[test]
fn without_monot_in_opencode_the_copy_of_claude_code_is_the_one_that_history_shows() {
    let w = World::new("once-claude");
    w.install(true, false, false);
    written_twice(&w);
    w.claude_transcript("cccccccc-0000-4000-8000-000000000002", "cli", "2026-01-06T10:00:00.000Z", "the running session", "Yes.");
    let list = Mcp::start(&w, &["mcp"]).tool("", "history", json!({}));
    assert_eq!(list, format!("cccccccc-0000-4000-8000-000000000001 2026-01-05T10:00:00Z feat/x: {ASK}"));
    // `/monot off` still counts after the user removed the plugin.
    w.write(&format!("off/{S1}"), "");
    assert_eq!(Mcp::start(&w, &["mcp"]).tool("", "history", json!({})), "No session has a transcript.");
}

#[test]
fn the_copy_of_claude_code_stays_when_monot_cannot_read_opencodes_sessions() {
    let w = World::new("twice-unread");
    w.install(true, false, true);
    written_twice(&w);
    w.claude_transcript("cccccccc-0000-4000-8000-000000000002", "cli", "2026-01-06T10:00:00.000Z", "the running session", "Yes.");
    w.sql("ALTER TABLE session_message RENAME TO session_event", []);
    let list = Mcp::start(&w, &["mcp"]).tool("", "history", json!({}));
    assert!(list.starts_with("cccccccc-0000-4000-8000-000000000001 "), "{list}");
    // The copy may be that of a session where Monot is off.
    w.write(&format!("off/{S2}"), "");
    assert_eq!(Mcp::start(&w, &["mcp"]).tool("", "history", json!({})), "No session has a transcript.");
}

#[test]
fn only_a_plugin_entry_of_opencodes_settings_says_that_monot_is_in_it() {
    let cases = [
        (r#"{"plugins": ["github:rajnandan1/monot#main"]}"#, true),
        ("{\n  // \"none\"\n  \"$schema\": \"https://opencode.ai/config.json\", /* one */\n  \"plugins\": [\"a\", {\"package\": \"github:rajnandan1/monot\"}, ], // two\n}", true),
        ("{\"plugins\": [\"a\" /* , \"github:rajnandan1/monot\" */]} // github:rajnandan1/monot was here", false),
        (r#"{"plugins": ["-github:rajnandan1/monot"]}"#, false),
        (r#"{"plugin": ["a", ["github:rajnandan1/monot", {}]]}"#, true),
        (r#"{"plugins": ["-monot"], "plugin": ["github:rajnandan1/monot#main"]}"#, false),
        (r#"{"plugins": ["-*", "github:rajnandan1/monot#main"]}"#, true),
        (r#"{"plugins": [], "instructions": ["https://github.com/rajnandan1/monot"]}"#, false),
    ];
    for (n, (settings, installed)) in cases.into_iter().enumerate() {
        let w = World::new(&format!("settings-{n}"));
        w.install(true, false, true);
        std::fs::write(w.home.join(".config/opencode/opencode.jsonc"), settings).unwrap();
        w.session(S1);
        w.turn(S1, 0, ASK, &[text("Done.")]);
        let list = Mcp::start(&w, &["mcp"]).tool("", "history", json!({}));
        assert_eq!(list.contains(S1), installed, "{settings}: {list}");
    }
}

#[test]
fn claude_code_does_not_offer_to_import_a_session_of_the_claude_agent_provider() {
    let w = World::new("twice-import");
    w.install(true, false, true);
    written_twice(&w);
    let input = json!({"session_id": "now", "cwd": w.folder, "source": "startup", "hook_event_name": "SessionStart"});
    let out = w.run(&["handoff"], &input.to_string());
    assert!(!out.contains("Monot has not read"), "{out}");
}

const GOAL: &str = "Build the walrus export for ABC-12, please do it step by step";
const CLAUDE: &str = "aaaaaaaa-0000-4000-8000-000000000001";

fn world(name: &str) -> World {
    let w = World::new(name);
    w.write("extract.toml", "extract = false\npick = false\n");
    w
}

/// One prompt in Claude Code and what it gets, then the answer and the end of the turn.
fn in_claude_code(w: &World, n: i64, ask: &str, answer: &str) -> String {
    let path = w.home.join(format!("{CLAUDE}.jsonl"));
    let input = json!({"session_id": CLAUDE, "transcript_path": path, "cwd": w.folder, "hook_event_name": "SessionStart", "source": "startup"});
    if n == 0 {
        w.run(&["handoff"], &input.to_string());
    }
    let mut prompt = input.clone();
    (prompt["hook_event_name"], prompt["prompt"], prompt["prompt_id"]) = (json!("UserPromptSubmit"), json!(ask), json!(format!("p{n}")));
    let out = w.run(&["recall"], &prompt.to_string());
    let lines = std::fs::read_to_string(&path).unwrap_or_default();
    let user = json!({"type": "user", "uuid": format!("{n}u"), "message": {"role": "user", "content": ask}});
    let said = json!({"type": "assistant", "uuid": format!("{n}a"), "message": {"id": format!("m{n}"), "role": "assistant", "content": [text(answer)]}});
    std::fs::write(&path, format!("{lines}{user}\n{said}\n")).unwrap();
    let mut job = input;
    (job["hook_event_name"], job["last_assistant_message"]) = (json!("Stop"), json!(answer));
    job["transcript_len"] = json!(std::fs::metadata(&path).unwrap().len());
    w.run(&["capture", "--job"], &job.to_string());
    serde_json::from_str::<serde_json::Value>(&out).map_or(String::new(), |v| v["hookSpecificOutput"]["additionalContext"].as_str().unwrap_or("").into())
}

/// Who the first line of a pushed record names: `an earlier`, `an OpenCode` or `a Claude Code`.
fn by(text: &str) -> &str {
    let Some((_, record)) = text.split_once("Handoff record for branch feat/x, last written ") else { return "" };
    record.split_once(" by ").and_then(|(_, r)| r.split_once(" session on this task")).map_or("", |(who, _)| who)
}

#[test]
fn a_branch_goes_from_claude_code_to_opencode_and_back_to_the_same_open_session() {
    let w = world("there-and-back");
    in_claude_code(&w, 0, GOAL, "Step 1 done.");
    w.session(S1);
    let there = texts(&w.live(S1, 0, "go on with ABC-12", "Step 2 done, code QZ7."));
    assert!(by(&there) == "a Claude Code" && there.contains("Step 1 done."), "{there}");
    assert!(w.record("feat--x").contains("\nanswered_by: opencode\n---\n"), "{}", w.record("feat--x"));
    let back = in_claude_code(&w, 1, "what is next?", "Linter is clean.");
    assert!(by(&back) == "an OpenCode" && back.contains("QZ7"), "{back}");
    let again = texts(&w.live(S1, 1, "what did we change since?", "The linter."));
    assert!(by(&again) == "a Claude Code" && again.contains("Linter is clean."), "{again}");
    assert_eq!(texts(&w.live(S1, 2, "run the linter once more", "Still clean.")), "", "nobody else answered");
}

#[test]
fn a_new_session_on_the_branch_gets_the_record_of_the_last_opencode_session_when_its_prompt_names_the_ticket() {
    let w = world("next-session");
    w.session(S1);
    w.live(S1, 0, GOAL, "Step 1 done, opened PR #41.");
    w.session(S2);
    let next = texts(&w.live(S2, 1, "go on with ABC-12", "Step 2 done."));
    assert!(by(&next) == "an earlier" && next.contains("#41"), "{next}");
}

#[test]
fn a_forked_session_that_never_had_the_record_gets_the_other_programs_answer() {
    let w = world("fork-return");
    w.session(S1);
    w.prompt(S1, "msg_0", "hello there");
    in_claude_code(&w, 0, GOAL, "Step 1 done.");
    w.session(S2);
    w.change(S2, "fork_session_id", S1);
    let forked = texts(&w.prompt(S2, "msg_f", "what is next?"));
    assert_eq!(by(&forked), "a Claude Code", "{forked}");
}

#[test]
fn a_suggested_line_goes_into_the_file_that_each_program_with_monot_reads() {
    const C: &str = "CLAUDE.md";
    const G: &str = "AGENTS.md";
    let folders: [(&str, &[&str]); 4] = [("neither", &[]), ("agents", &[G]), ("claude", &[C]), ("separate", &[G, C])];
    // OpenCode reads CLAUDE.md where no AGENTS.md is.
    let table: [(bool, [&[&str]; 4]); 2] = [(false, [&[G], &[G], &[C], &[G]]), (true, [&[G], &[G], &[C], &[C, G]])];
    for (claude, cells) in table {
        for ((folder, files), want) in folders.iter().zip(cells) {
            let name = format!("{folder}-{claude}");
            let w = world(&format!("suggest-{name}"));
            w.install(claude, false, true);
            for file in *files {
                std::fs::write(w.folder.join(file), "# made up\n").unwrap();
            }
            w.write(&format!("repos/{APP}/claude-md-suggestions.md"), "- Run the walrus linter before a push.\n");
            w.run(&["suggestions"], "");
            let out = w.run(&["suggestions", "--apply", "1"], "");
            let mut got: Vec<&str> = [C, G].into_iter().filter(|f| std::fs::read_to_string(w.folder.join(f)).is_ok_and(|t| t.contains("walrus linter"))).collect();
            got.sort_by_key(|f| want.iter().position(|w| w == f));
            assert_eq!(got, want, "{name}: {out}");
        }
    }
}

#[test]
fn a_suggested_line_for_codex_hides_no_claude_md_from_opencode() {
    let w = world("suggest-codex");
    w.install(false, true, true);
    std::fs::write(w.folder.join("CLAUDE.md"), "# made up\n").unwrap();
    w.write(&format!("repos/{APP}/claude-md-suggestions.md"), "- Run the walrus linter before a push.\n");
    w.run(&["suggestions"], "");
    let out = w.run(&["suggestions", "--apply", "1"], "");
    assert!(out.contains("Codex does not read CLAUDE.md yet.") && out.contains("project_doc_fallback_filenames"), "{out}");
    assert!(std::fs::read_to_string(w.folder.join("CLAUDE.md")).unwrap().contains("walrus linter"));
    assert!(!w.folder.join("AGENTS.md").exists(), "OpenCode reads CLAUDE.md only where no AGENTS.md is");
}

#[test]
fn opencode_gets_the_typed_rules_of_a_repo_first_and_a_left_out_rule_from_the_work_that_touches_it() {
    let w = world("rules");
    let rule = |name: &str, day: u32, by: &str, when: &str, description: &str| {
        let text = format!("---\nname: {name}\ndescription: {description}\nmetadata:\n  type: preference\nsource: s 2026-05-{day:02}T00:00:00.000Z\n{by}{when}---\n\n{description}\n");
        w.write(&format!("repos/{APP}/{name}.md"), &text);
    };
    for i in 0..80 {
        rule(&format!("filler-{i:02}"), 2 + i % 28, "by: you\n", "", &format!("Habit filler {i:02} for this repo, written out in full so that the list grows past the hook cap"));
    }
    rule("from-a-brief", 9, "by: brief\n", "", "Rule from-a-brief");
    for (name, path) in [("shell", "web"), ("folder", "infra"), ("patched", "db"), ("moved", "api"), ("edited", "docs"), ("read", "lib")] {
        rule(name, 1, "by: you\n", &format!("when: file:{path}/**\n"), &format!("Rule {name}"));
    }
    w.session(S1);
    let first = texts(&w.prompt(S1, "msg_1", "hello there"));
    assert!(first.contains(&format!("- {APP}/filler-")) && !first.contains("Rule shell") && !first.contains("Rule from-a-brief"), "{first}");
    assert!(first.contains("tools.monot.recall") && !first.contains("Claude"), "{first}");
    w.user(S1, "msg_1", START, "hello there");
    let call = |tool: &str, input: serde_json::Value| texts(&w.hook("deliver", S1, json!({"tool": tool, "tool_input": input, "status": "completed"})));
    let path = |p: &str| w.folder.join(p).display().to_string();
    let has = |out: &str, name: &str| out.contains(&format!("({APP}/{name})"));
    let out = call("shell", json!({"command": "sed -n 1,5p web/a.js"}));
    assert!(has(&out, "shell"), "{out}");
    let out = call("shell", json!({"command": "cat main.tf", "workdir": path("infra")}));
    assert!(has(&out, "folder"), "{out}");
    let patch = "*** Begin Patch\n*** Update File: db/schema.sql\n*** Move to: api/schema.sql\n@@\n-a\n+b\n*** End Patch";
    let out = call("patch", json!({"patchText": patch}));
    assert!(has(&out, "patched") && has(&out, "moved"), "{out}");
    let out = call("edit", json!({"path": path("docs/a.md"), "oldString": "a", "newString": "b"}));
    assert!(has(&out, "edited"), "{out}");
    let out = call("read", json!({"path": path("lib/a.rs")}));
    assert!(has(&out, "read"), "{out}");
    assert_eq!(call("read", json!({"path": path("lib/a.rs")})), "", "each rule comes once");

    // A subagent, and one that it starts, get the rules of the session that they work for.
    let read = |sid: &str| texts(&w.hook("deliver", sid, json!({"tool": "read", "tool_input": {"path": path("lib/a.rs")}, "status": "completed"})));
    for (sid, parent) in [(S2, S1), ("ses_00000000000000000000000003", S2)] {
        w.session(sid);
        w.change(sid, "parent_id", parent);
        let out = read(sid);
        assert!(has(&out, "read") && !has(&out, "shell"), "{out}");
        assert_eq!(read(sid), "", "each rule comes once to each subagent");
    }
    let last = "ses_00000000000000000000000004";
    w.session(last);
    w.change(last, "parent_id", S1);
    let side = |on: bool| w.change(S1, "metadata", json!({"$opencode_experimental_side": on}).to_string());
    side(true);
    assert_eq!(read(last), "", "a subagent of a side question");
    side(false);
    w.hook("off", S1, json!({}));
    assert_eq!(read(last), "", "Monot is off in the session");
}
