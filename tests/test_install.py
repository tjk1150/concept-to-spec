"""Black-box tests for the setup skill's installer: each test builds a project folder in a temp dir and runs the script.

Run from the repo root: python3 -m unittest discover -s tests
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
INSTALL = REPO / "skills" / "setup-concept-to-spec" / "scripts" / "install.py"
START = "<!-- concept-to-spec:start -->"
END = "<!-- concept-to-spec:end -->"
HOOK_EVENTS = ("Stop", "UserPromptSubmit", "SessionEnd")


def run(target, *args, path=None):
    env = None if path is None else {**os.environ, "PATH": path}
    result = subprocess.run([sys.executable, str(INSTALL), str(target), *args], capture_output=True, text=True, env=env)
    return result.returncode, result.stdout + result.stderr


def project(files=None):
    root = Path(tempfile.mkdtemp()) / "memo-app"
    root.mkdir()
    for relative, text in (files or {}).items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def read(root, relative):
    return (root / relative).read_text(encoding="utf-8")


def our_hook_commands(settings):
    return [hook["command"] for event in HOOK_EVENTS for group in settings["hooks"].get(event, [])
            for hook in group["hooks"] if "rag/hooks.py" in hook["command"]]


class FreshProject(unittest.TestCase):
    def test_installs_code_docs_hooks_scripts_and_instructions(self):
        root = project()
        code, out = run(root, "--instructions", "CLAUDE.md", "--name", "메모장")
        self.assertEqual(code, 0, out)
        for relative in ("rag/hooks.py", "rag/ledger.py", "rag/tests/test_owner_turns.py", "tools/kb/check.mjs",
                         "tools/kb/skills.mjs", "docs/decisions.tsv", "docs/open-questions.md",
                         "docs/policy/README.md", "docs/README.md"):
            self.assertTrue((root / relative).exists(), relative)
        self.assertEqual(json.loads(read(root, "project.config.json"))["name"], "메모장")
        settings = json.loads(read(root, ".claude/settings.json"))
        self.assertEqual(len(our_hook_commands(settings)), 3)
        package = json.loads(read(root, "package.json"))
        self.assertEqual(package["name"], "memo-app")
        self.assertIn("kb:gate", package["scripts"])
        self.assertEqual(package["scripts"]["test"], "npm run kb:test && npm run rag:test")
        self.assertIn("/rag/raw/", read(root, ".gitignore"))
        claude = read(root, "CLAUDE.md")
        self.assertEqual((claude.count(START), claude.count(END)), (1, 1))
        self.assertIn("## 이 프로젝트", claude)

    def test_copies_no_conversation_data_or_caches(self):
        root = project()
        run(root, "--instructions", "CLAUDE.md")
        for relative in ("rag/raw", "rag/index", "rag/ledger", "rag/hooks.log"):
            self.assertFalse((root / relative).exists(), relative)
        self.assertEqual(sorted(path.name for path in (root / "rag" / "state").iterdir()), ["setup-report.md"])
        self.assertEqual(list(root.rglob("__pycache__")), [])

    def test_the_installed_checks_pass(self):
        root = project()
        run(root, "--instructions", "CLAUDE.md", "--name", "메모장")
        check = subprocess.run(["node", "tools/kb/check.mjs", "--strict"], cwd=root, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        chain = subprocess.run(["node", "tools/kb/rag-chain.mjs", "--strict"], cwd=root, capture_output=True, text=True)
        self.assertEqual(chain.returncode, 0, chain.stdout + chain.stderr)
        tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=root / "rag",
                               capture_output=True, text=True)
        self.assertEqual(tests.returncode, 0, tests.stdout + tests.stderr)
        # setup's last step runs these tests before its turn ends; they must not use up the waiting explanation
        self.assertTrue((root / "rag" / "state" / "setup-report.md").exists())

    def test_asks_which_instructions_file_when_there_is_none(self):
        root = project()
        code, out = run(root)
        self.assertEqual(code, 2)
        self.assertIn("CLAUDE.md", out)
        self.assertIn("AGENTS.md", out)
        self.assertEqual(list(root.iterdir()), [])


class ExistingProject(unittest.TestCase):
    def setUp(self):
        self.root = project({
            "CLAUDE.md": "# My app\n\nAlways run the linter.\n",
            ".claude/settings.json": json.dumps({"permissions": {"allow": ["Bash(ls)"]}, "hooks": {
                "Stop": [{"hooks": [{"type": "command", "command": "echo stopped"}]}],
                "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo tool"}]}]}}),
            "package.json": json.dumps({"name": "my-app", "scripts": {"test": "vitest run", "build": "vite build"}}),
            ".gitignore": "node_modules/\n",
        })

    def test_merges_into_what_is_there_and_keeps_it(self):
        code, out = run(self.root, "--name", "My app")
        self.assertEqual(code, 0, out)
        claude = read(self.root, "CLAUDE.md")
        self.assertTrue(claude.startswith("# My app\n\nAlways run the linter.\n"))
        self.assertEqual(claude.count(START), 1)
        settings = json.loads(read(self.root, ".claude/settings.json"))
        self.assertEqual(settings["permissions"], {"allow": ["Bash(ls)"]})
        self.assertIn("echo stopped", json.dumps(settings["hooks"]["Stop"]))
        self.assertIn("echo tool", json.dumps(settings["hooks"]["PreToolUse"]))
        self.assertEqual(len(our_hook_commands(settings)), 3)
        package = json.loads(read(self.root, "package.json"))
        self.assertEqual(package["name"], "my-app")
        self.assertEqual(package["scripts"]["build"], "vite build")
        self.assertEqual(package["scripts"]["test"], "vitest run && npm run kb:test && npm run rag:test")
        self.assertTrue(read(self.root, ".gitignore").startswith("node_modules/\n"))

    def test_running_again_changes_nothing_twice_and_keeps_project_data(self):
        run(self.root, "--name", "My app")
        (self.root / "docs" / "decisions.tsv").write_text(read(self.root, "docs/decisions.tsv") + "D-001\t...\n",
                                                         encoding="utf-8")
        (self.root / "rag" / "raw" / "1").mkdir(parents=True)
        (self.root / "rag" / "raw" / "1" / "manifest.json").write_text("{}", encoding="utf-8")
        (self.root / "rag" / "config.py").write_text("broken\n", encoding="utf-8")
        claude = read(self.root, "CLAUDE.md").replace(START + "\n", START + "\nedited inside\n")
        (self.root / "CLAUDE.md").write_text(claude + "\n## Mine\n\nkept\n", encoding="utf-8")
        code, out = run(self.root, "--name", "Other name")
        self.assertEqual(code, 0, out)
        claude = read(self.root, "CLAUDE.md")
        self.assertEqual(claude.count(START), 1)
        self.assertNotIn("edited inside", claude)
        self.assertIn("## Mine\n\nkept", claude)
        self.assertEqual(claude.count("## 이 프로젝트"), 1)
        self.assertEqual(len(our_hook_commands(json.loads(read(self.root, ".claude/settings.json")))), 3)
        self.assertEqual(json.loads(read(self.root, "package.json"))["scripts"]["test"],
                         "vitest run && npm run kb:test && npm run rag:test")
        self.assertEqual(read(self.root, ".gitignore").count("/rag/raw/"), 1)
        self.assertIn("D-001", read(self.root, "docs/decisions.tsv"))
        self.assertTrue((self.root / "rag" / "raw" / "1" / "manifest.json").exists())
        self.assertNotEqual(read(self.root, "rag/config.py"), "broken\n")
        self.assertEqual(json.loads(read(self.root, "project.config.json"))["name"], "My app")

    def test_warns_about_shared_sections_already_written_outside_the_block(self):
        (self.root / "CLAUDE.md").write_text("# My app\n\n## 인터뷰\n\nold copy\n", encoding="utf-8")
        code, out = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertIn("## 인터뷰", out)
        self.assertIn("outside", out)

    def test_a_copied_heading_with_a_note_in_parentheses_still_counts_as_a_copy(self):
        (self.root / "CLAUDE.md").write_text("# My app\n\n## 인터뷰(D-017)\n\nold copy\n", encoding="utf-8")
        code, out = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertIn("'## 인터뷰(D-017)' outside", out)


class BrokenMarkers(unittest.TestCase):
    def test_stops_without_writing_when_only_one_marker_is_left(self):
        for left in (START, END):
            root = project({"CLAUDE.md": f"# My app\n\n{left}\nhalf a block\n"})
            code, out = run(root)
            self.assertEqual(code, 3, out)
            self.assertIn("CLAUDE.md:3", out)
            self.assertEqual(read(root, "CLAUDE.md"), f"# My app\n\n{left}\nhalf a block\n")
            self.assertFalse((root / "rag").exists())

    def test_points_at_the_first_marker_out_of_order(self):
        root = project({"CLAUDE.md": f"# My app\n{START}\n{START}\n{END}\n"})
        code, out = run(root)
        self.assertEqual(code, 3, out)
        self.assertIn("CLAUDE.md:3", out)


class NodeVersion(unittest.TestCase):
    """The checks need Node 22 or newer; the conversation hooks need only Python. A missing or old Node is a warning."""

    def fake_node(self, version):
        folder = Path(tempfile.mkdtemp())
        (folder / "node").write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
        (folder / "node").chmod(0o755)
        return f"{folder}:/usr/bin:/bin"

    def test_warns_and_still_installs_when_node_is_missing(self):
        root = project({"CLAUDE.md": "# My app\n"})
        code, out = run(root, path="/usr/bin:/bin")
        self.assertEqual(code, 0, out)
        self.assertIn("warn node was not found", out)
        self.assertTrue((root / "rag" / "hooks.py").exists())

    def test_warns_when_node_is_older_than_22(self):
        root = project({"CLAUDE.md": "# My app\n"})
        code, out = run(root, path=self.fake_node("v20.10.0"))
        self.assertEqual(code, 0, out)
        self.assertIn("warn node v20.10.0 is older than 22", out)

    def test_says_nothing_about_node_22_or_newer(self):
        root = project({"CLAUDE.md": "# My app\n"})
        code, out = run(root, path=self.fake_node("v26.14.0"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("warn node", out)


def stop_hook(root):
    """Run the installed Stop hook the way Claude Code does: event JSON on stdin, reply JSON (or nothing) on stdout."""
    event = json.dumps({"session_id": "setup-test", "cwd": str(root), "hook_event_name": "Stop"})
    result = subprocess.run([sys.executable, str(root / "rag" / "hooks.py"), "stop"], input=event, capture_output=True,
                            text=True, cwd=root)
    return result.stdout.strip()


class SetupReport(unittest.TestCase):
    """When setup ends, the first Stop hook hands Claude an explanation of what was installed and how it fits together,
    then the interview starts. It is told once."""

    def test_the_first_stop_after_setup_explains_the_install_then_the_interview(self):
        root = project()
        run(root, "--instructions", "CLAUDE.md", "--name", "메모장")
        reply = json.loads(stop_hook(root))
        self.assertEqual(reply["decision"], "block")
        reason = reply["reason"]
        for expected in ("설치", "메모장", "CLAUDE.md", "rag/raw", "docs/decisions.tsv", ".claude/settings.json",
                         "npm run kb:gate", "memo-app/", "인터뷰"):
            self.assertIn(expected, reason)
        # under the first question the owner is told how long the interview runs
        self.assertIn("Why)을 95% 파악할 때까지", reason)

    def test_the_explanation_is_told_once(self):
        root = project()
        run(root, "--instructions", "CLAUDE.md")
        self.assertTrue(stop_hook(root))
        self.assertEqual(stop_hook(root), "")
        self.assertFalse((root / "rag" / "state" / "setup-report.md").exists())

    def test_a_refresh_says_it_was_a_refresh(self):
        root = project({"CLAUDE.md": "# My app\n"})
        run(root, "--name", "My app")
        stop_hook(root)
        run(root)
        reason = json.loads(stop_hook(root))["reason"]
        self.assertIn("갱신", reason)
        self.assertIn("My app", reason)

    def test_a_refresh_after_the_interview_does_not_start_it_again(self):
        root = project({"CLAUDE.md": "# My app\n"})
        run(root, "--name", "My app")
        stop_hook(root)
        (root / "docs" / "intent").mkdir(parents=True)
        (root / "docs" / "intent" / "memo.md").write_text("# 의도\n", encoding="utf-8")
        run(root)
        reason = json.loads(stop_hook(root))["reason"]
        self.assertIn("갱신", reason)
        self.assertNotIn("인터뷰를 시작한다", reason)
        self.assertIn("인터뷰를 다시 시작하지 않는다", reason)

    def test_a_dry_run_leaves_no_explanation(self):
        root = project({"CLAUDE.md": "# My app\n"})
        run(root, "--dry-run")
        self.assertFalse((root / "rag").exists())

    def test_node_warnings_reach_the_explanation(self):
        root = project({"CLAUDE.md": "# My app\n"})
        run(root, path="/usr/bin:/bin")
        self.assertIn("node was not found", json.loads(stop_hook(root))["reason"])


AGENT_HOOK_FILES = {"codex": ".codex/hooks.json", "gemini": ".gemini/settings.json", "cursor": ".cursor/hooks.json"}
AGENT_EVENTS = {"codex": ("UserPromptSubmit", "Stop", "SessionEnd"), "gemini": ("BeforeAgent", "AfterAgent", "SessionEnd"),
                "cursor": ("beforeSubmitPrompt", "afterAgentResponse", "stop", "sessionEnd")}


def agent_commands(root, agent):
    """{event: [command, ...]} of the hooks the installer wrote for an agent, ours only."""
    hooks = json.loads(read(root, AGENT_HOOK_FILES[agent]))["hooks"]
    if agent == "cursor":
        return {event: [entry["command"] for entry in entries if "rag/hooks.py" in entry["command"]]
                for event, entries in hooks.items()}
    return {event: [hook["command"] for group in groups for hook in group["hooks"] if "rag/hooks.py" in hook["command"]]
            for event, groups in hooks.items()}


def fire(root, agent, event_name, event):
    """Run our installed hook for one event the way the agent does: through a shell, event JSON on stdin."""
    [command] = agent_commands(root, agent)[event_name]
    result = subprocess.run(command, shell=True, input=json.dumps(event, ensure_ascii=False), capture_output=True,
                            text=True, cwd=root)
    return json.loads(result.stdout) if result.stdout.strip() else None


def wait_for_save(root, seconds=20):
    """The turn-end hook starts the save in the background; wait for its conversation file."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        found = list((root / "rag" / "raw").glob("*/conversation/*.md"))
        if found:
            return found[0].read_text(encoding="utf-8")
        time.sleep(0.2)
    return ""


class OtherAgents(unittest.TestCase):
    """Codex CLI and Gemini CLI get the same hooks as Claude Code in their own files. Cursor gets the hooks that keep
    the conversation, without context per question."""

    def test_codex_gets_its_hook_file_and_nothing_for_claude_code(self):
        root = project({"AGENTS.md": "# Agents\n"})
        code, out = run(root, "--agent", "codex")
        self.assertEqual(code, 0, out)
        commands = agent_commands(root, "codex")
        self.assertEqual(sorted(commands), sorted(AGENT_EVENTS["codex"]))
        for event, action in (("UserPromptSubmit", "prompt"), ("Stop", "stop"), ("SessionEnd", "end")):
            self.assertEqual(commands[event], [f"python3 {root.resolve() / 'rag' / 'hooks.py'} {action} codex"])
        self.assertFalse((root / ".claude").exists())
        self.assertFalse((root / ".codex" / "config.toml").exists())
        self.assertIn("/rag/sessions/", read(root, ".gitignore"))

    def test_codex_is_pointed_at_claude_md_when_that_holds_the_block(self):
        root = project({"CLAUDE.md": "# My app\n", ".codex/config.toml": "[features]\nhooks = true\n"})
        code, out = run(root, "--agent", "claude", "--agent", "codex")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(our_hook_commands(json.loads(read(root, ".claude/settings.json")))), 3)
        config = read(root, ".codex/config.toml")
        self.assertTrue(config.startswith('project_doc_fallback_filenames = ["CLAUDE.md"]\n'), config)
        self.assertIn("[features]\nhooks = true\n", config)
        run(root, "--agent", "codex")
        self.assertEqual(read(root, ".codex/config.toml").count("project_doc_fallback_filenames"), 1)

    def test_gemini_gets_hooks_in_milliseconds_and_reads_the_instructions_file(self):
        root = project({"CLAUDE.md": "# My app\n",
                        ".gemini/settings.json": json.dumps({"theme": "Dark", "context": {"fileName": "GEMINI.md"}})})
        code, out = run(root, "--agent", "gemini")
        self.assertEqual(code, 0, out)
        settings = json.loads(read(root, ".gemini/settings.json"))
        self.assertEqual(settings["theme"], "Dark")
        self.assertEqual(settings["context"]["fileName"], ["GEMINI.md", "CLAUDE.md"])
        self.assertEqual(sorted(agent_commands(root, "gemini")), sorted(AGENT_EVENTS["gemini"]))
        timeouts = [hook["timeout"] for groups in settings["hooks"].values() for group in groups for hook in group["hooks"]]
        self.assertTrue(all(timeout >= 1000 for timeout in timeouts), timeouts)

    def test_cursor_gets_its_hooks_kept_beside_its_own_and_is_warned_about_what_it_lacks(self):
        root = project({"CLAUDE.md": "# My app\n", ".cursor/hooks.json": json.dumps(
            {"version": 1, "hooks": {"stop": [{"command": "./mine.sh"}]}})})
        code, out = run(root, "--agent", "cursor")
        self.assertEqual(code, 0, out)
        hooks = json.loads(read(root, ".cursor/hooks.json"))
        self.assertEqual(hooks["version"], 1)
        self.assertIn({"command": "./mine.sh"}, hooks["hooks"]["stop"])
        self.assertEqual(sorted(agent_commands(root, "cursor")), sorted(AGENT_EVENTS["cursor"]))
        self.assertIn("warn cursor", out)
        self.assertIn("AGENTS.md", out)

    def test_running_again_keeps_the_agents_already_installed_and_adds_nothing_twice(self):
        root = project({"AGENTS.md": "# Agents\n"})
        run(root, "--agent", "codex", "--agent", "gemini")
        code, out = run(root)
        self.assertEqual(code, 0, out)
        for agent in ("codex", "gemini"):
            self.assertTrue(all(len(commands) == 1 for commands in agent_commands(root, agent).values()), agent)
        self.assertFalse((root / ".claude").exists())

    def test_without_any_agent_claude_code_stays_the_default(self):
        root = project({"CLAUDE.md": "# My app\n"})
        run(root)
        self.assertTrue((root / ".claude" / "settings.json").exists())
        self.assertFalse(any((root / folder).exists() for folder in (".codex", ".gemini", ".cursor")))


class OtherAgentsKeepTheConversation(unittest.TestCase):
    """End to end in an installed project: the agent's own hook commands run with that agent's event JSON, the
    turn-end hook hands over the setup report once, and the turns reach rag/raw through the normal save."""

    def check(self, agent, prompt_event, stop_events, report_key):
        root = project({"AGENTS.md": "# Agents\n"})
        code, out = run(root, "--agent", agent, "--name", "메모장")
        self.assertEqual(code, 0, out)

        def placed(event):
            return {**event, **{key: value for key, value in (("cwd", str(root)), ("workspace_roots", [str(root)]))
                                if key in event}}

        before = fire(root, agent, prompt_event[0], placed(prompt_event[1]))
        replies = [fire(root, agent, name, placed(event)) for name, event in stop_events]
        session = next((root / "rag" / "sessions").glob("*.jsonl"))
        self.assertEqual(len(session.read_text(encoding="utf-8").splitlines()), 2)
        report = [reply for reply in replies if reply]
        self.assertEqual(len(report), 1, replies)
        reason = report[0].get("reason") or report[0].get(report_key)
        self.assertIn(AGENT_HOOK_FILES[agent], reason)
        self.assertIn("메모장", reason)
        saved = wait_for_save(root)
        self.assertIn("가입은 이메일로만 받자", saved)
        self.assertIn("D-001 로 적었습니다", saved)
        return before

    def test_codex(self):
        base = {"session_id": "codex-s1", "turn_id": "t1", "model": "m", "permission_mode": "default",
                "transcript_path": None}
        before = self.check("codex", ("UserPromptSubmit", {**base, "cwd": "", "hook_event_name": "UserPromptSubmit",
                                                           "prompt": "가입은 이메일로만 받자"}),
                            [("Stop", {**base, "cwd": "", "hook_event_name": "Stop", "stop_hook_active": False,
                                       "last_assistant_message": "D-001 로 적었습니다"})], "reason")
        self.assertEqual(before["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("additionalContext", before["hookSpecificOutput"])

    def test_gemini(self):
        base = {"session_id": "gemini-s1", "transcript_path": "/x.json", "timestamp": "2026-12-02T05:00:00Z"}
        before = self.check("gemini", ("BeforeAgent", {**base, "cwd": "", "hook_event_name": "BeforeAgent",
                                                       "prompt": "가입은 이메일로만 받자"}),
                            [("AfterAgent", {**base, "cwd": "", "hook_event_name": "AfterAgent",
                                             "prompt": "가입은 이메일로만 받자", "stop_hook_active": False,
                                             "prompt_response": "D-001 로 적었습니다"})], "reason")
        self.assertEqual(before["hookSpecificOutput"]["hookEventName"], "BeforeAgent")

    def test_cursor(self):
        base = {"conversation_id": "cursor-s1", "generation_id": "g1", "workspace_roots": []}
        before = self.check("cursor", ("beforeSubmitPrompt", {**base, "hook_event_name": "beforeSubmitPrompt",
                                                              "prompt": "가입은 이메일로만 받자"}),
                            [("afterAgentResponse", {**base, "hook_event_name": "afterAgentResponse",
                                                     "text": "D-001 로 적었습니다"}),
                             ("stop", {**base, "hook_event_name": "stop", "status": "completed", "loop_count": 0})],
                            "followup_message")
        self.assertEqual(before, {"continue": True})


class AgentsOnlyProject(unittest.TestCase):
    def test_writes_the_block_into_agents_md_and_creates_no_claude_md(self):
        root = project({"AGENTS.md": "# Agents\n"})
        code, out = run(root)
        self.assertEqual(code, 0, out)
        self.assertIn(START, read(root, "AGENTS.md"))
        self.assertFalse((root / "CLAUDE.md").exists())


if __name__ == "__main__":
    unittest.main()
