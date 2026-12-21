use crate::{extract, git, index, record, update};
use serde_json::Value;
use std::ffi::OsStr;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

pub const HELP: &str = "\
Usage: monot doctor

Checks this install and prints one line per check: ok, fail or skip. skip means the check could not run.
The checks run in this order: the monot binary on PATH, the Claude Code plugin, extract.toml, the Claude Code login,
and the repo of the current folder. A fail line ends with the fix. The command exits 1 when a check fails.
It checks each coding agent that has Monot. It changes none of Monot's files and spends no tokens.
";

#[derive(Clone, Copy, Debug, PartialEq)]
enum State {
    Ok,
    Fail,
    Skip,
}

impl State {
    fn word(self) -> &'static str {
        match self {
            State::Ok => "ok",
            State::Fail => "fail",
            State::Skip => "skip",
        }
    }
}

type Check = (State, String);

pub struct Env<'a> {
    pub path: &'a OsStr,
    pub exe: &'a Path,
    pub home: &'a Path,
    pub user_home: &'a Path,
    pub cwd: &'a Path,
    pub claude: &'a str,
}

fn ok(text: impl Into<String>) -> Check {
    (State::Ok, text.into())
}

fn fail(text: impl Into<String>) -> Check {
    (State::Fail, text.into())
}

fn skip(text: impl Into<String>) -> Check {
    (State::Skip, text.into())
}

pub fn run(env: &Env) -> (String, bool) {
    let binary = binary(env);
    let plugin = plugin(env);
    let (settings, loaded) = settings(env.home);
    let login_needed = loaded.is_none_or(|s| s.extract || s.pick);
    let checks = [
        ("binary", binary),
        ("plugin", plugin),
        ("settings", settings),
        ("login", login(env, login_needed)),
        ("repo", repo(env)),
    ];
    let text = checks
        .iter()
        .map(|(name, (state, text))| format!("{:<4} {name:<8} {text}\n", state.word()))
        .collect();
    (
        text,
        checks.iter().all(|(_, (state, _))| *state != State::Fail),
    )
}

fn is_executable(path: &Path) -> bool {
    path.metadata()
        .is_ok_and(|m| m.is_file() && m.permissions().mode() & 0o111 != 0)
}

fn find(program: &str, path: &OsStr) -> Option<PathBuf> {
    if program.contains('/') {
        return is_executable(Path::new(program)).then(|| program.into());
    }
    std::env::split_paths(path)
        .map(|dir| dir.join(program))
        .find(|p| is_executable(p))
}

fn path_line(exe: &Path) -> String {
    let dir = exe.parent().unwrap_or(exe);
    format!("export PATH=\"{}:$PATH\"", dir.display())
}

fn binary(env: &Env) -> Check {
    let Some(found) = find("monot", env.path) else {
        return fail(format!(
            "monot is not on PATH, and the plugin's hooks call monot through PATH. Add its folder to PATH in ~/.zshrc or ~/.bashrc and open a new terminal: {}",
            path_line(env.exe)
        ));
    };
    match (found.canonicalize().ok(), env.exe.canonicalize().ok()) {
        (Some(a), Some(b)) if a == b => ok(format!(
            "monot {} at {}",
            update::version(),
            found.display()
        )),
        _ => fail(format!(
            "PATH finds {} but this is {}. Remove the one on PATH, or put this folder first: {}",
            found.display(),
            env.exe.display(),
            path_line(env.exe)
        )),
    }
}

fn ask(claude: &Path, args: &[&str], secs: u64) -> Result<Value, String> {
    let (_, out) = update::run_for(
        Command::new(claude).args(args),
        None,
        Duration::from_secs(secs),
    )?;
    serde_json::from_str(&out).map_err(|_| format!("claude {} printed no JSON", args.join(" ")))
}

fn plugin(env: &Env) -> Check {
    let Some(claude) = find(env.claude, env.path) else {
        return skip("claude is not on PATH, so doctor cannot check the plugin in Claude Code");
    };
    match ask(&claude, &["plugin", "list", "--json"], 20) {
        Ok(list) => plugin_state(&list, update::VERSION),
        Err(why) => skip(format!("{why}. Run: claude plugin list")),
    }
}

fn plugin_state(list: &Value, binary: &str) -> Check {
    let Some(all) = list.as_array() else {
        return skip(
            "claude plugin list --json printed a shape Monot does not know. Run: claude plugin list",
        );
    };
    let named: Vec<&Value> = all.iter().filter(|p| p["id"] == update::PLUGIN).collect();
    let Some(found) = named
        .iter()
        .find(|p| p["enabled"] == true)
        .or(named.first())
    else {
        return fail(format!(
            "{} is not installed. Run: claude plugin marketplace add rajnandan1/monot && claude plugin install {}",
            update::PLUGIN,
            update::PLUGIN
        ));
    };
    let Some(version) = found["version"].as_str() else {
        return skip("the plugin entry has no version. Run: claude plugin list");
    };
    if found["enabled"] != true {
        return fail(format!(
            "{} {version} is installed but disabled. Run: claude plugin enable {}",
            update::PLUGIN,
            update::PLUGIN
        ));
    }
    if version == binary {
        return ok(format!(
            "{} {version} is installed and enabled in Claude Code",
            update::PLUGIN
        ));
    }
    if update::parse(version) > update::parse(binary) {
        return fail(format!(
            "plugin {version} is newer than binary {binary}. Update the binary: {}",
            crate::INSTALL
        ));
    }
    fail(format!(
        "plugin {version} does not match binary {binary}. Run: claude plugin update {}, then restart Claude Code",
        update::PLUGIN
    ))
}

fn settings(home: &Path) -> (Check, Option<extract::Settings>) {
    let path = home.join("extract.toml");
    if path.symlink_metadata().is_err() {
        return (
            ok("no extract.toml yet; the first session writes the default"),
            None,
        );
    }
    match extract::Settings::load(home) {
        Ok(s) => {
            let word = |on| if on { "on" } else { "off" };
            let text = format!(
                "model {}, extraction {}, picks {}",
                s.model,
                word(s.extract),
                word(s.pick)
            );
            (ok(text), Some(s))
        }
        Err(e) => (
            fail(format!(
                "{e}. Fix: set provider = \"claude-code\" in {}",
                path.display()
            )),
            None,
        ),
    }
}

fn login(env: &Env, needed: bool) -> Check {
    if !needed {
        return skip("extract.toml turns extraction and picks off, so nothing needs the login");
    }
    let Some(claude) = find(env.claude, env.path) else {
        return fail(
            "claude is not on PATH, and Monot calls it. Install Claude Code from https://code.claude.com, then run: claude auth login",
        );
    };
    match ask(&claude, &["auth", "status", "--json"], 10) {
        Ok(status) => login_state(&status),
        Err(why) => skip(format!("{why}. Run: claude auth status")),
    }
}

fn login_state(status: &Value) -> Check {
    match status["loggedIn"].as_bool() {
        Some(true) => ok(format!(
            "claude is logged in with {}",
            status["authMethod"].as_str().unwrap_or("an unknown method")
        )),
        Some(false) => fail("claude is not logged in. Run: claude auth login"),
        None => skip(
            "claude auth status --json printed a shape Monot does not know. Run: claude auth status",
        ),
    }
}

fn repo(env: &Env) -> Check {
    let Some(repo) = git::Repo::find(&env.cwd.to_string_lossy()) else {
        return ok("this folder is not a git repo, so there is no repo to check");
    };
    let branch = repo.branch();
    let record = match branch.as_deref() {
        None => "detached HEAD, so no handoff record".to_string(),
        Some(b) if !git::is_task(b) => {
            format!("branch {b} is trunk, which gets no handoff record by design")
        }
        Some(b)
            if record::dir(env.home, &repo.identity)
                .join(format!("{}.md", record::stem(b)))
                .is_file() =>
        {
            format!("branch {b} has a handoff record")
        }
        Some(b) => format!("branch {b} has no handoff record yet"),
    };
    let index_file = env.home.join("index.db");
    if !index_file.exists() {
        return ok(format!(
            "{}: {record}; no index yet, so no memories",
            repo.identity
        ));
    }
    let prefix = format!("{}/", repo.identity);
    let counted = index::open_for(env.home, env.user_home, Some(&repo))
        .and_then(|(ix, scopes)| ix.all(&scopes))
        .map(|all| {
            all.iter()
                .filter(|c| c.address.starts_with(&prefix))
                .count()
        });
    match counted {
        Ok(n) => ok(format!(
            "{}: {record}; {n} {}",
            repo.identity,
            if n == 1 { "memory" } else { "memories" }
        )),
        Err(e) => fail(format!(
            "cannot open the index: {e}. Fix: close other Claude Code sessions, or move {} away and Monot rebuilds it",
            index_file.display()
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::fs;

    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("monot-doctor-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn program(path: &Path) {
        fs::write(path, "#!/bin/sh\n").unwrap();
        fs::set_permissions(path, fs::Permissions::from_mode(0o755)).unwrap();
    }

    fn env<'a>(path: &'a OsStr, exe: &'a Path, home: &'a Path, cwd: &'a Path) -> Env<'a> {
        Env {
            path,
            exe,
            home,
            user_home: home,
            cwd,
            claude: "claude",
        }
    }

    #[test]
    fn binary_is_ok_when_path_finds_the_running_file() {
        let dir = scratch("binary-ok");
        program(&dir.join("monot"));
        let (state, text) = binary(&env(dir.as_os_str(), &dir.join("monot"), &dir, &dir));
        assert_eq!(state, State::Ok, "{text}");
        assert!(text.contains(&dir.join("monot").display().to_string()));
    }

    #[test]
    fn binary_fails_with_the_fix_when_path_has_no_monot() {
        let dir = scratch("binary-missing");
        let (state, text) = binary(&env(OsStr::new(""), &dir.join("monot"), &dir, &dir));
        assert_eq!(state, State::Fail);
        assert!(
            text.ends_with(&format!("export PATH=\"{}:$PATH\"", dir.display())),
            "{text}"
        );
    }

    #[test]
    fn binary_fails_with_both_paths_when_path_finds_another_file() {
        let (on_path, running) = (scratch("binary-other-a"), scratch("binary-other-b"));
        program(&on_path.join("monot"));
        program(&running.join("monot"));
        let (state, text) = binary(&env(
            on_path.as_os_str(),
            &running.join("monot"),
            &on_path,
            &on_path,
        ));
        assert_eq!(state, State::Fail);
        assert!(text.contains(&on_path.join("monot").display().to_string()));
        assert!(text.contains(&running.join("monot").display().to_string()));
    }

    #[test]
    fn plugin_state_judges_each_listing() {
        let listed = |entry: Value| {
            plugin_state(
                &json!([{"id": "other@x", "version": "9.9.9", "enabled": true}, entry]),
                "0.26.0",
            )
        };
        let state = |entry| listed(entry).0;
        assert_eq!(
            state(json!({"id": "monot@monot", "version": "0.26.0", "enabled": true})),
            State::Ok
        );
        assert_eq!(
            state(json!({"id": "monot@monot", "version": "0.26.0", "enabled": false})),
            State::Fail
        );
        assert_eq!(
            state(json!({"id": "monot@monot", "version": "0.25.0", "enabled": true})),
            State::Fail
        );
        assert!(
            listed(json!({"id": "monot@monot", "version": "0.25.0", "enabled": true}))
                .1
                .contains("claude plugin update monot@monot")
        );
        assert!(
            listed(json!({"id": "monot@monot", "version": "0.27.0", "enabled": true}))
                .1
                .contains("Update the binary")
        );
        assert!(
            listed(json!({"id": "monot@monot", "enabled": true}))
                .1
                .contains("no version")
        );
        assert_eq!(plugin_state(&json!([]), "0.26.0").0, State::Fail);
        assert!(
            plugin_state(&json!([]), "0.26.0")
                .1
                .contains("claude plugin install monot@monot")
        );
        assert_eq!(
            plugin_state(&json!({"plugins": []}), "0.26.0").0,
            State::Skip
        );
    }

    #[test]
    fn plugin_state_prefers_the_enabled_entry() {
        let list = json!([
            {"id": "monot@monot", "version": "0.20.0", "enabled": false},
            {"id": "monot@monot", "version": "0.26.0", "enabled": true},
        ]);
        assert_eq!(plugin_state(&list, "0.26.0").0, State::Ok);
    }

    #[test]
    fn login_state_judges_each_status() {
        assert_eq!(
            login_state(&json!({"loggedIn": true, "authMethod": "claude.ai"})).0,
            State::Ok
        );
        let (state, text) = login_state(&json!({"loggedIn": false}));
        assert_eq!(
            (state, text.ends_with("claude auth login")),
            (State::Fail, true)
        );
        assert_eq!(login_state(&json!({})).0, State::Skip);
    }

    #[test]
    fn settings_reads_the_file_the_loader_reads() {
        let home = scratch("settings");
        let (state, text) = settings(&home).0;
        assert_eq!(state, State::Ok);
        assert!(text.contains("first session writes the default"));

        fs::write(
            home.join("extract.toml"),
            "provider = \"claude-code\"\npick = true\nextract = false\n",
        )
        .unwrap();
        let ((state, text), loaded) = settings(&home);
        assert_eq!(state, State::Ok);
        assert_eq!(text, "model claude-sonnet-5-5, extraction off, picks on");
        assert!(loaded.is_some());

        fs::write(home.join("extract.toml"), "provider = \"openai\"\n").unwrap();
        let ((state, text), loaded) = settings(&home);
        assert_eq!(state, State::Fail);
        assert!(
            text.starts_with("unknown provider openai in extract.toml"),
            "{text}"
        );
        assert!(loaded.is_none());
    }

    #[test]
    fn login_is_skipped_when_nothing_needs_it() {
        let dir = scratch("login-skip");
        let (state, text) = login(&env(OsStr::new(""), &dir, &dir, &dir), false);
        assert_eq!(state, State::Skip);
        assert!(text.contains("nothing needs the login"));
        assert_eq!(
            login(&env(OsStr::new(""), &dir, &dir, &dir), true).0,
            State::Fail
        );
    }

    #[test]
    fn a_claude_that_prints_no_json_is_skipped() {
        let dir = scratch("claude-silent");
        program(&dir.join("claude"));
        let env = env(dir.as_os_str(), &dir, &dir, &dir);
        assert_eq!(plugin(&env).0, State::Skip);
        assert_eq!(login(&env, true).0, State::Skip);
    }

    #[test]
    fn repo_reports_the_branch_and_its_record() {
        let root = scratch("repo");
        let (home, folder) = (root.join("home"), root.join("app"));
        fs::create_dir_all(folder.join(".git/refs/heads")).unwrap();
        fs::write(
            folder.join(".git/config"),
            "[remote \"origin\"]\n\turl = git@github.com:someone/app.git\n",
        )
        .unwrap();
        let on = |branch: &str| {
            fs::write(
                folder.join(".git/HEAD"),
                format!("ref: refs/heads/{branch}\n"),
            )
            .unwrap()
        };
        let check = || repo(&env(OsStr::new(""), &folder, &home, &folder));

        assert!(
            repo(&env(OsStr::new(""), &root, &home, &root))
                .1
                .contains("not a git repo")
        );

        on("main");
        let (state, text) = check();
        assert_eq!(state, State::Ok);
        assert!(
            text.contains("trunk, which gets no handoff record by design"),
            "{text}"
        );
        assert!(text.contains("no index yet"), "{text}");

        on("fix/login");
        assert!(
            check()
                .1
                .contains("branch fix/login has no handoff record yet")
        );
        let records = home.join("repos/github.com/someone/app/handoffs");
        fs::create_dir_all(&records).unwrap();
        fs::write(
            records.join("fix--login.md"),
            "---\nbranch: fix/login\n---\n",
        )
        .unwrap();
        fs::write(
            home.join("repos/github.com/someone/app/note.md"),
            "---\nname: note\ndescription: a note\n---\nbody\n",
        )
        .unwrap();
        fs::write(home.join("index.db"), "").unwrap();
        let (state, text) = check();
        assert_eq!(state, State::Ok, "{text}");
        assert!(
            text.contains("branch fix/login has a handoff record; 1 memory"),
            "{text}"
        );
    }

    #[test]
    fn repo_fails_when_the_index_cannot_be_opened() {
        let root = scratch("repo-bad-index");
        let (home, folder) = (root.join("home"), root.join("app"));
        fs::create_dir_all(folder.join(".git")).unwrap();
        fs::write(folder.join(".git/HEAD"), "ref: refs/heads/main\n").unwrap();
        fs::create_dir_all(&home).unwrap();
        fs::write(
            home.join("index.db"),
            "this is not a database, and it is long enough to read as a header\n".repeat(80),
        )
        .unwrap();
        let (state, text) = repo(&env(OsStr::new(""), &folder, &home, &folder));
        assert_eq!(state, State::Fail);
        assert!(text.contains("cannot open the index"), "{text}");
    }
}
