use std::fs;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::PathBuf;
use std::process::{Command, Output};
use std::sync::Mutex;

// A script that one test is still writing must not be inherited by another test's spawn (ETXTBSY).
static SPAWN: Mutex<()> = Mutex::new(());

fn scratch() -> PathBuf {
    let tmp = std::env::temp_dir();
    if !tmp.starts_with("/tmp") {
        return tmp;
    }
    let dir = PathBuf::from(std::env::var_os("HOME").unwrap()).join(".cache/monot-tests");
    fs::create_dir_all(&dir).unwrap();
    dir
}

struct Install {
    root: PathBuf,
    folder: PathBuf,
}

impl Install {
    fn new(name: &str) -> Install {
        let root = scratch().join(format!("monot-doctor-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let folder = root.join("w");
        fs::create_dir_all(folder.join(".git/refs/heads")).unwrap();
        fs::write(folder.join(".git/HEAD"), "ref: refs/heads/main\n").unwrap();
        fs::write(
            folder.join(".git/config"),
            "[remote \"origin\"]\n\turl = git@github.com:someone/app.git\n",
        )
        .unwrap();
        fs::create_dir_all(root.join("home")).unwrap();
        Install { root, folder }
    }

    fn with_monot(&self) {
        let bin = self.root.join("bin");
        fs::create_dir_all(&bin).unwrap();
        symlink(env!("CARGO_BIN_EXE_monot"), bin.join("monot")).unwrap();
    }

    fn with_claude(&self, plugin_version: &str) {
        let bin = self.root.join("claude-bin");
        fs::create_dir_all(&bin).unwrap();
        let script = format!(
            "#!/bin/sh\ncase \"$1 $2\" in\n\
             \"plugin list\") echo '[{{\"id\":\"monot@monot\",\"version\":\"{plugin_version}\",\"enabled\":true}}]' ;;\n\
             \"auth status\") echo '{{\"loggedIn\":true,\"authMethod\":\"claude.ai\"}}' ;;\n\
             *) exit 1 ;;\nesac\n"
        );
        fs::write(bin.join("claude"), script).unwrap();
        fs::set_permissions(bin.join("claude"), fs::Permissions::from_mode(0o755)).unwrap();
    }

    fn doctor(&self, path_dirs: &[&str], args: &[&str]) -> Output {
        self.doctor_in("/bin/zsh", path_dirs, args)
    }

    fn doctor_in(&self, shell: &str, path_dirs: &[&str], args: &[&str]) -> Output {
        let dirs: Vec<String> = path_dirs
            .iter()
            .map(|d| self.root.join(d).display().to_string())
            .chain(["/usr/bin".into(), "/bin".into()])
            .collect();
        Command::new(env!("CARGO_BIN_EXE_monot"))
            .arg("doctor")
            .args(args)
            .current_dir(&self.folder)
            .env_clear()
            .env("HOME", self.root.join("home"))
            .env("MONOT_HOME", self.root.join("home/.monot"))
            .env("PATH", dirs.join(":"))
            .env("SHELL", shell)
            .output()
            .unwrap()
    }
}

fn lines(out: &Output) -> Vec<String> {
    String::from_utf8_lossy(&out.stdout)
        .lines()
        .map(str::to_string)
        .collect()
}

fn line<'a>(lines: &'a [String], name: &str) -> &'a str {
    lines
        .iter()
        .find(|l| l.split_whitespace().nth(1) == Some(name))
        .unwrap_or_else(|| panic!("no {name} line in {lines:?}"))
}

fn lock() -> std::sync::MutexGuard<'static, ()> {
    SPAWN.lock().unwrap_or_else(|e| e.into_inner())
}

#[test]
fn a_healthy_install_prints_five_ok_lines_and_exits_0() {
    let _guard = lock();
    let install = Install::new("healthy");
    install.with_monot();
    install.with_claude(env!("CARGO_PKG_VERSION"));
    let out = install.doctor(&["bin", "claude-bin"], &[]);
    let lines = lines(&out);
    assert_eq!(out.status.code(), Some(0), "{lines:?}");
    assert_eq!(lines.len(), 5, "{lines:?}");
    assert!(lines.iter().all(|l| l.starts_with("ok ")), "{lines:?}");
    assert!(line(&lines, "binary").contains(env!("CARGO_PKG_VERSION")));
    assert!(
        line(&lines, "plugin").ends_with("is installed and enabled in Claude Code"),
        "{lines:?}"
    );
    assert!(line(&lines, "repo").contains("github.com/someone/app: branch main is trunk"));
    assert!(
        !install.root.join("home/.monot").exists(),
        "doctor wrote into the Monot home"
    );
}

#[test]
fn no_monot_on_path_exits_1_and_prints_the_fix() {
    let _guard = lock();
    let install = Install::new("no-monot");
    install.with_claude(env!("CARGO_PKG_VERSION"));
    let out = install.doctor(&["claude-bin"], &[]);
    let lines = lines(&out);
    assert_eq!(out.status.code(), Some(1), "{lines:?}");
    let binary = line(&lines, "binary");
    assert!(binary.starts_with("fail "), "{binary}");
    assert!(
        binary.contains("in ~/.zshrc or ~/.bashrc and open a new terminal: export PATH="),
        "{binary}"
    );
    assert!(line(&lines, "plugin").starts_with("ok "));
}

#[test]
fn a_fish_user_gets_the_fish_command_to_put_monot_on_path() {
    let _guard = lock();
    let install = Install::new("fish");
    install.with_claude(env!("CARGO_PKG_VERSION"));
    let out = install.doctor_in("/opt/homebrew/bin/fish", &["claude-bin"], &[]);
    assert_eq!(
        line(&lines(&out), "binary"),
        "fail binary   monot is not on PATH, and the plugin's hooks call monot through PATH. Add its folder to PATH and open a new terminal: fish_add_path ~/.local/bin"
    );
}

#[test]
fn an_unknown_provider_exits_1_with_the_loaders_message() {
    let _guard = lock();
    let install = Install::new("provider");
    install.with_monot();
    install.with_claude(env!("CARGO_PKG_VERSION"));
    fs::create_dir_all(install.root.join("home/.monot")).unwrap();
    fs::write(
        install.root.join("home/.monot/extract.toml"),
        "provider = \"openai\"\n",
    )
    .unwrap();
    let out = install.doctor(&["bin", "claude-bin"], &[]);
    let lines = lines(&out);
    assert_eq!(out.status.code(), Some(1), "{lines:?}");
    let settings = line(&lines, "settings");
    assert!(settings.starts_with("fail "), "{settings}");
    assert!(
        settings.contains("unknown provider openai in extract.toml"),
        "{settings}"
    );
}

#[test]
fn no_claude_on_path_does_not_crash() {
    let _guard = lock();
    let install = Install::new("no-claude");
    install.with_monot();
    let out = install.doctor(&["bin"], &[]);
    let lines = lines(&out);
    assert_eq!(out.status.code(), Some(1), "{lines:?}");
    assert_eq!(lines.len(), 5, "{lines:?}");
    assert_eq!(
        line(&lines, "plugin"),
        "skip plugin   claude is not on PATH, so doctor cannot check the plugin in Claude Code"
    );
    let login = line(&lines, "login");
    assert!(
        login.starts_with("fail ") && login.ends_with("claude auth login"),
        "{login}"
    );
}

#[test]
fn a_plugin_that_differs_from_the_binary_fails_with_the_update_command() {
    let _guard = lock();
    let install = Install::new("old-plugin");
    install.with_monot();
    install.with_claude("0.0.1");
    let out = install.doctor(&["bin", "claude-bin"], &[]);
    let lines = lines(&out);
    assert_eq!(out.status.code(), Some(1), "{lines:?}");
    let plugin = line(&lines, "plugin");
    assert!(
        plugin.starts_with("fail ") && plugin.contains("claude plugin update monot@monot"),
        "{plugin}"
    );
}

#[test]
fn help_and_unknown_arguments() {
    let _guard = lock();
    let install = Install::new("help");
    for flag in ["--help", "-h"] {
        let out = install.doctor(&[], &[flag]);
        assert_eq!(out.status.code(), Some(0));
        let help = String::from_utf8_lossy(&out.stdout);
        assert!(help.starts_with("Usage: monot doctor"));
        assert!(
            help.ends_with("It checks each coding agent that has Monot. It changes no memory or setting and spends no tokens.\n"),
            "{help}"
        );
    }
    let out = install.doctor(&[], &["--json"]);
    assert_eq!(out.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&out.stderr).contains("Usage: monot doctor"));
}
