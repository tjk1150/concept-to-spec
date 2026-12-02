"""Read a Claude Code transcript (jsonl) into visible turns, and render them to dated markdown."""
import datetime
import hashlib
import json

from config import KST
from constants import SYSTEM_PREFIXES


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def kst(timestamp):
    return datetime.datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(KST)


def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "\n".join(parts)


def owner_blocks(entry, content):
    """The owner's own text blocks of a human line, without the app notices the app put in front of them."""
    origin = entry.get("origin") if isinstance(entry.get("origin"), dict) else {}
    if entry.get("isMeta") or origin.get("kind") != "human" or not isinstance(content, list):
        return ""
    texts = [block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"]
    return "\n\n".join(text for text in texts if text.strip() and not text.lstrip().startswith(SYSTEM_PREFIXES))


def turns_of(jsonl_path):
    """Yield (uuid, timestamp, speaker, text) for each visible turn, in file order."""
    with open(jsonl_path, encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            kind, message = entry.get("type"), entry.get("message")
            queued = entry.get("attachment") if kind == "attachment" else None
            if isinstance(queued, dict) and queued.get("type") == "queued_command" and entry.get("timestamp"):
                # A message the owner typed while Claude was working is stored as a queued command, not a user line.
                # Messages from agents and the app (origin kind peer, isMeta) are not the owner's words.
                origin = queued.get("origin") if isinstance(queued.get("origin"), dict) else {}
                text = queued.get("prompt") if isinstance(queued.get("prompt"), str) else ""
                if origin.get("kind") == "human" and text.strip():
                    yield entry.get("uuid"), entry["timestamp"], "소유자", text
                continue
            if kind not in ("user", "assistant") or not isinstance(message, dict) or not entry.get("timestamp"):
                continue
            uuid, stamp = entry.get("uuid"), entry["timestamp"]
            if kind == "assistant":
                text = text_of(message.get("content"))
                for block in message.get("content") or []:
                    if block.get("type") == "tool_use" and block.get("name") == "AskUserQuestion":
                        lines = ["[질문 카드]"]
                        for question in block.get("input", {}).get("questions", []):
                            lines.append(f"- 질문: {question.get('question')}")
                            for option in question.get("options", []):
                                lines.append(f"  - 안: {option.get('label')}: {option.get('description', '')}")
                        text = (text + "\n" + "\n".join(lines)).strip()
                if text.strip():
                    yield uuid, stamp, "Claude", text
                continue
            result = entry.get("toolUseResult")
            if isinstance(result, dict) and isinstance(result.get("answers"), dict):
                answers = "\n".join(f"- {q}\n  - 답: {a}" for q, a in result["answers"].items())
                yield uuid, stamp, "소유자(질문 카드 답)", answers
                continue
            text = text_of(message.get("content"))
            if not text.strip():
                continue
            owner_text = owner_blocks(entry, message.get("content"))
            if entry.get("isCompactSummary"):
                speaker = "압축 요약"
            elif owner_text and text.lstrip().startswith(SYSTEM_PREFIXES):
                # A forked session's first line puts the app's notice before the owner's words, each in its own block.
                speaker, text = "소유자", owner_text
            elif entry.get("isMeta") or text.lstrip().startswith(SYSTEM_PREFIXES):
                speaker = "시스템"
            else:
                speaker = "소유자"
            yield uuid, stamp, speaker, text


def render(save_dir, jsonl_path):
    out_dir = save_dir / "conversation"
    out_dir.mkdir(parents=True, exist_ok=True)
    by_day, count = {}, 0
    for uuid, stamp, speaker, text in turns_of(jsonl_path):
        when = kst(stamp)
        by_day.setdefault(when.strftime("%Y-%m-%d"), []).append(
            f"## {when.strftime('%H:%M:%S')} {speaker}\n<!-- uuid: {uuid} | ts: {stamp} -->\n\n{text}\n"
        )
        count += 1
    for day, blocks in by_day.items():
        (out_dir / f"{day}.md").write_text(f"# {day} 대화 (원본에서 그대로 옮김, KST)\n\n" + "\n".join(blocks), encoding="utf-8")
    return count
