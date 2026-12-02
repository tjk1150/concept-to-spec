#!/usr/bin/env python3
"""Install or refresh concept-to-spec in a project folder.

  python3 install.py <project> [--agent claude|codex|gemini|cursor ...] [--name NAME] [--finding-prefix AK ...]
                     [--instructions CLAUDE.md|AGENTS.md] [--dry-run]

Every run:
  - replaces the shared code (rag/, tools/kb/) with this skill's copy; saved conversations are never touched
  - copies the docs templates and project.config.json only when they are missing (they hold the project's data)
  - adds the hooks to each chosen agent's own file (HOOK_FILES), the scripts to package.json, the lines to .gitignore,
    each once. The agents are those given with --agent plus those already installed; Claude Code when there are none
  - points Codex (.codex/config.toml) and Gemini CLI (.gemini/settings.json) at the instructions file when they would
    not read it by default
  - writes the shared block between markers into CLAUDE.md, or AGENTS.md when only that exists
  - warns when Node is missing or older than 22 (the checks need it; the conversation hooks do not)
  - leaves rag/state/setup-report.md: what was installed and how it fits together. The next Stop hook hands it to
    Claude once, so the owner hears it before the interview starts (not on --dry-run)
Exit code 2 means neither CLAUDE.md nor AGENTS.md exists and --instructions was not given: ask which to create.
Exit code 3 means the instructions file has a start or end marker without its pair: nothing is written.
"""
import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ASSETS = SKILL / "assets"
TEMPLATES = SKILL / "templates"
START = "<!-- concept-to-spec:start -->"
END = "<!-- concept-to-spec:end -->"
CODE_DIRS = ("rag", "tools/kb")
DATA_DIRS = {"raw", "index", "ledger", "state", "sessions", "__pycache__", "node_modules"}
DATA_FILES = {"hooks.log", ".DS_Store"}
INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")
PROJECT_HEADING = "## 이 프로젝트"
NEW_INSTRUCTIONS_TITLE = "# 저장소 지침"
AGENTS = ("claude", "codex", "gemini", "cursor")
# Where each agent reads project hooks, and the template merged into it. rag/agents.py holds what the hooks then say.
HOOK_FILES = {"claude": (".claude/settings.json", "settings-hooks.json"),
              "codex": (".codex/hooks.json", "codex-hooks.json"),
              "gemini": (".gemini/settings.json", "gemini-hooks.json"),
              "cursor": (".cursor/hooks.json", "cursor-hooks.json")}
HOOK_SCRIPT = "rag/hooks.py"
TREE_WIDTH = 24  # the name column of the folder tree in templates/setup-report.md
# Codex reads AGENTS.md; this line makes it read CLAUDE.md when that file holds the block.
CODEX_CONFIG = Path(".codex") / "config.toml"
CODEX_FALLBACK_KEY = "project_doc_fallback_filenames"
CURSOR_NO_CONTEXT = ("cursor gets no RAG context per question: its prompt hook can only allow or block. Its "
                     "conversation is still saved")
NODE_MAJOR_MIN = 22  # tools/kb uses node --test and ES modules that need Node 22
SETUP_REPORT = Path("rag") / "state" / "setup-report.md"  # rag/hooks.py reads it at the next Stop, then removes it
INTENT_DIR = Path("docs") / "intent"  # holds a document once the first interview has ended
# What Claude does after telling the report, and the report's "next step", before and after the first interview.
AFTER_INTERVIEW_START = ("설명을 마치면 인터뷰를 시작한다. `interview` 스킬을 따라, 무엇을 만들고 싶은지 한두 문장으로 알려 달라고 "
                         "묻는다. 그 질문 바로 아래 줄에 이 문장을 그대로 붙인다: \"말씀해 주신 내용의 목적(Why)을 95% 파악할 "
                         "때까지 한 번에 한 질문씩 여쭙겠습니다.\" 소유자가 이미 만들 것을 말했다면 그 말로 `interview` 스킬을 "
                         "바로 시작한다.")
AFTER_INTERVIEW_DONE = ("`docs/intent/` 에 의도 문서가 이미 있으므로 인터뷰를 다시 시작하지 않는다. 설명을 마치면 소유자가 하던 "
                        "일로 돌아간다.")
NEXT_INTERVIEW_START = ("인터뷰로 무엇을 만들지 확정한다. 만들고 싶은 것을 한두 문장으로 말하면 Claude 가 한 번에 한 질문씩 "
                        "묻는다. 의도가 확정되면 결정 기록과 정책서를 쓰고 멈춘다. 구현은 새 세션에서 `docs/intent/` 의 문서를 "
                        "읽고 시작한다.")
NEXT_INTERVIEW_DONE = ("인터뷰는 이미 끝났고 의도 문서는 `docs/intent/` 에 있다. 하던 일을 이어 간다. 결정, 정책, 저장한 대화는 "
                       "새 판에서도 그대로다.")


class Installer:
    def __init__(self, target, dry_run):
        self.target = target
        self.dry_run = dry_run
        self.report = []

    def write(self, relative, text, verb):
        path = self.target / relative
        if path.exists() and path.read_text(encoding="utf-8") == text:
            return
        self.report.append(f"{verb} {relative}")
        if not self.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def write_bytes(self, relative, data):
        path = self.target / relative
        if path.exists() and path.read_bytes() == data:
            return
        self.report.append(f"{'updated' if path.exists() else 'added'} {relative}")
        if not self.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def warn(self, message):
        self.report.append(f"warn {message}")


def asset_files(folder):
    """Files under an assets folder, leaving out saved conversations and caches."""
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(ASSETS)
        if path.is_file() and not DATA_DIRS & set(relative.parts) and path.name not in DATA_FILES:
            yield relative


def copy_code(installer):
    for code_dir in CODE_DIRS:
        for relative in asset_files(ASSETS / code_dir):
            installer.write_bytes(relative, (ASSETS / relative).read_bytes())


def copy_missing_docs(installer, name, prefixes):
    for relative in asset_files(ASSETS / "docs"):
        if not (installer.target / relative).exists():
            installer.write_bytes(relative, (ASSETS / relative).read_bytes())
    config_path = installer.target / "project.config.json"
    if config_path.exists():
        installer.report.append("kept project.config.json")
        return
    config = json.loads((ASSETS / "project.config.json").read_text(encoding="utf-8"))
    config = {**config, "name": name or installer.target.name, "findingPrefixes": list(prefixes)}
    installer.write("project.config.json", json.dumps(config, ensure_ascii=False, indent=2) + "\n", "added")


def load_json(installer, relative):
    path = installer.target / relative
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SystemExit(f"{relative} is not valid JSON ({error}); fix it, then run the installer again")


def installed_agents(target):
    """Agents whose hook file already runs rag/hooks.py."""
    found = []
    for agent, (relative, _) in HOOK_FILES.items():
        path = target / relative
        if path.exists() and HOOK_SCRIPT in path.read_text(encoding="utf-8"):
            found.append(agent)
    return found


def chosen_agents(target, requested):
    """The agents asked for plus those already installed, in AGENTS order; Claude Code when there are none."""
    wanted = set(requested) | set(installed_agents(target))
    return [agent for agent in AGENTS if agent in wanted] or ["claude"]


def hook_commands(entry):
    """Commands of one hook entry: a Claude-style group ({"hooks": [...]}) or a Cursor entry ({"command": ...})."""
    if isinstance(entry.get("hooks"), list):
        return [hook.get("command", "") for hook in entry["hooks"] if isinstance(hook, dict)]
    return [entry.get("command", "")]


def is_ours(entry, tail):
    """True when every command of the entry runs our hook script for this slot (the same words after hooks.py). An
    older copy is replaced, so a project that moved gets the new path instead of a second hook."""
    commands = hook_commands(entry)
    return bool(commands) and all(HOOK_SCRIPT in command and command.endswith(tail) for command in commands)


def placed(entry, script):
    """A template entry with {hooks} replaced by the shell-quoted path of the project's hook script."""
    text = json.dumps(entry, ensure_ascii=False)
    return json.loads(text.replace("{hooks}", json.dumps(script, ensure_ascii=False)[1:-1]))


def merge_hooks(installer, agent, adjust=None):
    """Add our hooks to the agent's hook file and keep everything else in it. Claude Code finds the project through
    $CLAUDE_PROJECT_DIR; the other agents get the absolute path, since Codex sets no such variable."""
    relative, template_name = HOOK_FILES[agent]
    settings = load_json(installer, relative) or {}
    template = json.loads((TEMPLATES / template_name).read_text(encoding="utf-8"))
    script = shlex.quote(str(installer.target / HOOK_SCRIPT))
    hooks = {event: list(entries) for event, entries in settings.get("hooks", {}).items()}
    for event, entries in template["hooks"].items():
        for entry in (placed(entry, script) for entry in entries):
            tail = hook_commands(entry)[0].split("hooks.py", 1)[1]
            hooks[event] = [kept for kept in hooks.get(event, []) if not is_ours(kept, tail)] + [entry]
    defaults = {key: value for key, value in template.items() if key != "hooks"}
    merged = {**defaults, **settings, "hooks": hooks}
    merged = adjust(merged) if adjust else merged
    verb = "updated" if (installer.target / relative).exists() else "added"
    installer.write(relative, json.dumps(merged, ensure_ascii=False, indent=2) + "\n", verb)


def gemini_reads(instructions):
    """Gemini CLI reads GEMINI.md unless context.fileName names other files; add the instructions file to that list."""
    def adjust(settings):
        context = settings.get("context") if isinstance(settings.get("context"), dict) else {}
        names = context.get("fileName", "GEMINI.md")
        names = [names] if isinstance(names, str) else list(names)
        if instructions in names:
            return settings
        return {**settings, "context": {**context, "fileName": names + [instructions]}}
    return adjust


def codex_reads(installer, instructions):
    """Codex reads AGENTS.md. When CLAUDE.md holds the block, name it as Codex's fallback in the project config. A
    top-level key must come before any table, so the line goes first."""
    if instructions != "CLAUDE.md":
        return
    path = installer.target / CODEX_CONFIG
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    line = next((line for line in text.splitlines() if line.strip().startswith(CODEX_FALLBACK_KEY)), None)
    if line is None:
        installer.write(str(CODEX_CONFIG), f'{CODEX_FALLBACK_KEY} = ["{instructions}"]\n' + text,
                        "updated" if path.exists() else "added")
    elif instructions not in line:
        installer.warn(f"codex: add \"{instructions}\" to {CODEX_FALLBACK_KEY} in {CODEX_CONFIG} so Codex reads it")


def install_agents(installer, agents, instructions):
    for agent in agents:
        merge_hooks(installer, agent, gemini_reads(instructions) if agent == "gemini" else None)
    if "codex" in agents:
        codex_reads(installer, instructions)
    if "cursor" in agents:
        installer.warn(CURSOR_NO_CONTEXT)
        if instructions != "AGENTS.md":
            installer.warn(f"cursor documents AGENTS.md, not {instructions}; Cursor may not read the block")


def package_name(folder):
    return re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-") or "project"


def merge_package(installer):
    ours = json.loads((TEMPLATES / "package-scripts.json").read_text(encoding="utf-8"))
    package = load_json(installer, "package.json")
    if package is None:
        package = {"name": package_name(installer.target), "private": True, "type": "module",
                   "engines": {"node": ">=22"}, "scripts": ours}
        installer.write("package.json", json.dumps(package, ensure_ascii=False, indent=2) + "\n", "added")
        return
    scripts = dict(package.get("scripts", {}))
    for key, command in ours.items():
        if key == "test" and key in scripts:
            if "npm run kb:test" not in scripts[key]:
                scripts[key] = f"{scripts[key]} && {command}"
        else:
            scripts.setdefault(key, command)
    installer.write("package.json", json.dumps({**package, "scripts": scripts}, ensure_ascii=False, indent=2) + "\n",
                    "updated")


def merge_gitignore(installer):
    path = installer.target / ".gitignore"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    have = {line.strip() for line in text.splitlines()}
    lines = (TEMPLATES / "gitignore.txt").read_text(encoding="utf-8").splitlines()
    missing = [line for line in lines if line.strip() and not line.startswith("#") and line.strip() not in have]
    if not missing:
        return
    header = [line for line in lines if line.startswith("#")]
    addition = "\n".join(header + missing) + "\n"
    joined = (text if not text or text.endswith("\n") else text + "\n") + ("\n" if text else "") + addition
    installer.write(".gitignore", joined, "updated" if path.exists() else "added")


def instructions_file(target, requested):
    for name in INSTRUCTION_FILES:
        if (target / name).exists():
            return name
    return requested


def write_instructions(installer, name):
    path = installer.target / name
    existing = path.read_text(encoding="utf-8") if path.exists() else f"{NEW_INSTRUCTIONS_TITLE}\n"
    block = f"{START}\n{(TEMPLATES / 'claude-block.md').read_text(encoding='utf-8').rstrip()}\n{END}\n"
    if START in existing and END in existing:
        before, rest = existing.split(START, 1)
        after = rest.split(END, 1)[1].lstrip("\n")
        text = before + block + ("\n" + after if after else "")
    else:
        project = "" if PROJECT_HEADING in existing else (TEMPLATES / "project-section.md").read_text(encoding="utf-8")
        text = existing.rstrip("\n") + "\n\n" + (project + "\n" if project else "") + block
    installer.write(name, text, "updated" if path.exists() else "added")
    outside = text.replace(text[text.index(START):text.index(END)], "")
    shared = {heading_key(heading) for heading in re.findall(r"^## .+$", block, re.M)}
    for heading in re.findall(r"^## .+$", outside, re.M):
        if heading_key(heading) in shared:
            installer.warn(f"{name} has '{heading}' outside the concept-to-spec block; remove the old copy")


def check_node(installer):
    """The checks (tools/kb) need Node 22 or newer. The conversation hooks need only Python, so a missing or old Node
    is a warning, not a stop."""
    node = shutil.which("node")
    if not node:
        installer.warn(f"node was not found; npm test and npm run kb:gate need Node {NODE_MAJOR_MIN} or newer")
        return
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    match = re.match(r"v(\d+)\.", version)
    if not match or int(match.group(1)) < NODE_MAJOR_MIN:
        installer.warn(f"node {version or 'of unknown version'} is older than {NODE_MAJOR_MIN}; "
                       "npm test and npm run kb:gate need a newer Node")


def unpaired_marker(target, name):
    """'<file>:<line> <marker>' when the instructions file holds the markers in any shape but one start, then one end."""
    path = target / name
    if not path.exists():
        return None
    lines = path.read_text(encoding="utf-8").splitlines()
    found = [(number, line.strip()) for number, line in enumerate(lines, 1) if line.strip() in (START, END)]
    if not found or [marker for _, marker in found] == [START, END]:
        return None
    expected = (START, END)
    for index, (number, marker) in enumerate(found):
        if index >= len(expected) or marker != expected[index]:
            return f"{name}:{number} {marker}"
    number, marker = found[0]
    return f"{name}:{number} {marker}"


def write_setup_report(target, instructions, agents, fresh, changed, warnings):
    """Fill templates/setup-report.md for the turn-end hook. Values come from what is on disk after the install."""
    config = json.loads((target / "project.config.json").read_text(encoding="utf-8"))
    prefixes = ", ".join(f"`{prefix}`" for prefix in config.get("findingPrefixes", [])) or "없음"
    notes = "".join(f"\n- 주의: {warning}\n" for warning in warnings)
    intent = target / INTENT_DIR
    interviewed = intent.is_dir() and any(path.suffix == ".md" for path in intent.iterdir())
    files = [HOOK_FILES[agent][0] for agent in agents]
    values = {"{hook_files}": ", ".join(f"`{name}`" for name in files),
              "{hook_tree}": "\n".join(f"|-- {name.ljust(TREE_WIDTH)}훅" for name in files),
              "{hook_rows}": "\n".join(f"| `{name}` | 훅 | 설치 스크립트 | 올림 |" for name in files),
              "{mode}": "설치" if fresh else "갱신", "{name}": config.get("name") or target.name,
              "{folder}": target.name, "{instructions}": instructions, "{changed}": str(len(changed)),
              "{prefixes}": prefixes, "{warnings}": notes,
              "{after}": AFTER_INTERVIEW_DONE if interviewed else AFTER_INTERVIEW_START,
              "{next}": NEXT_INTERVIEW_DONE if interviewed else NEXT_INTERVIEW_START}
    text = (TEMPLATES / "setup-report.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(key, value)
    path = target / SETUP_REPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def heading_key(heading):
    """A heading without a trailing note in parentheses, so a hand copy titled '## 인터뷰(D-017)' matches '## 인터뷰'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", heading).strip()


def main(argv):
    parser = argparse.ArgumentParser(description="Install or refresh concept-to-spec in a project folder.")
    parser.add_argument("project")
    parser.add_argument("--agent", action="append", default=[], choices=AGENTS,
                        help="coding agent whose hooks to install (repeat for several); default: those already "
                             "installed, else claude")
    parser.add_argument("--name", help="project name for a new project.config.json")
    parser.add_argument("--finding-prefix", action="append", default=[], help="finding prefix of a reference source")
    parser.add_argument("--instructions", choices=INSTRUCTION_FILES,
                        help="file to create when the project has neither CLAUDE.md nor AGENTS.md")
    parser.add_argument("--dry-run", action="store_true", help="print what would change and write nothing")
    args = parser.parse_args(argv)
    target = Path(args.project).resolve()
    if not target.is_dir():
        raise SystemExit(f"{target} is not a folder")
    name = instructions_file(target, args.instructions)
    if not name:
        print("This project has neither CLAUDE.md nor AGENTS.md. Ask which one to create, then run again with "
              "--instructions CLAUDE.md or --instructions AGENTS.md.", file=sys.stderr)
        return 2
    broken = unpaired_marker(target, name)
    if broken:
        print(f"{broken} has no matching start or end marker. Fix or remove the leftover marker, then run again. "
              "Nothing was written.", file=sys.stderr)
        return 3
    fresh = not (target / name).exists() or START not in (target / name).read_text(encoding="utf-8")
    installer = Installer(target, args.dry_run)
    copy_code(installer)
    copy_missing_docs(installer, args.name, args.finding_prefix)
    agents = chosen_agents(target, args.agent)
    install_agents(installer, agents, name)
    merge_package(installer)
    merge_gitignore(installer)
    write_instructions(installer, name)
    check_node(installer)
    changed = [line for line in installer.report if not line.startswith(("warn", "kept"))]
    print("\n".join(installer.report) if installer.report else "nothing to change")
    print(f"{'would change' if args.dry_run else 'changed'} {len(changed)} file(s)")
    if not args.dry_run:
        warnings = [line.removeprefix("warn ") for line in installer.report if line.startswith("warn")]
        write_setup_report(target, name, agents, fresh, changed, warnings)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
