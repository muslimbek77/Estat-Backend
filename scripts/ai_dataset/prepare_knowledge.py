"""Build an offline JSONL corpus from checked-in project documentation."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import subprocess
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICE_DIRS = (
    "estat-admin",
    "estat-auth",
    "estat-core",
    "estat-gateway",
    "estat-inspector-service",
    "estat-monitoring",
    "estat-protos",
)
TEXT_SUFFIXES = {".md", ".html", ".json"}
CHUNK_CHARS = 3_000
OVERLAP_CHARS = 250
PRIVATE_KEY = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")
ACCESS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")


class VisibleHTML(HTMLParser):
    """Extract readable page text while dropping scripts and styles."""

    BLOCK_TAGS = {"address", "article", "blockquote", "br", "div", "h1", "h2", "h3", "h4", "li", "p", "pre", "section", "table", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self.hidden_depth += 1
        if not self.hidden_depth and tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self.hidden_depth:
            self.hidden_depth -= 1
        elif not self.hidden_depth and tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden_depth:
            self.parts.append(data)


def source_files():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    readmes = {"README.md", *(f"{service}/README.md" for service in SERVICE_DIRS)}
    docs = ("docs/", *(f"{service}/docs/" for service in SERVICE_DIRS))
    for name in sorted(set(tracked.decode("utf-8").split("\0"))):
        if name not in readmes and not name.startswith(docs):
            continue
        path = ROOT / name
        if (
            path.suffix.lower() in TEXT_SUFFIXES
            and path.is_file()
            and path.resolve() == path
            and not any(part.lower().startswith(".env") for part in Path(name).parts)
        ):
            yield path


def decode_source(path: Path) -> str:
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".html":
        parser = VisibleHTML()
        parser.feed(raw)
        raw = "".join(parser.parts)
    elif path.suffix.lower() == ".json":
        try:
            raw = json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
        except json.JSONDecodeError:
            pass
    raw = html.unescape(raw).replace("\x00", "")
    return re.sub(r"[ \t]+\n", "\n", raw).strip()


def split_chunks(text: str) -> list[str]:
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            boundary = max(text.rfind("\n\n", start, end), text.rfind("\n", start, end), text.rfind(" ", start, end))
            if boundary > start + CHUNK_CHARS // 2:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(end - OVERLAP_CHARS, start + 1)
    return chunks


def git_revision() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def build(output_dir: Path) -> tuple[int, int]:
    output_dir.mkdir(parents=True, exist_ok=True)
    corpus_path = output_dir / "project-knowledge.jsonl"
    manifest_path = output_dir / "manifest.json"
    entries: list[dict[str, object]] = []
    source_count = 0
    skipped_sensitive = 0

    with corpus_path.open("w", encoding="utf-8", newline="\n") as corpus:
        for path in source_files():
            raw = path.read_text(encoding="utf-8-sig")
            if PRIVATE_KEY.search(raw) or ACCESS_KEY.search(raw):
                skipped_sensitive += 1
                continue
            text = decode_source(path)
            if not text:
                continue
            relative = path.relative_to(ROOT).as_posix()
            source_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            source_count += 1
            for index, chunk in enumerate(split_chunks(text)):
                entry = {
                    "id": hashlib.sha256(f"{relative}:{index}:{source_hash}".encode()).hexdigest(),
                    "schema_version": 1,
                    "source": relative,
                    "title": path.stem.replace("-", " ").replace("_", " "),
                    "chunk_index": index,
                    "source_sha256": source_hash,
                    "text": chunk,
                }
                corpus.write(json.dumps(entry, ensure_ascii=False) + "\n")
                entries.append(entry)

    manifest = {
        "schema_version": 1,
        "dataset": "estat-project-knowledge",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_revision": git_revision(),
        "source_scope": "Git-indexed README and docs files; working tree content",
        "source_file_count": source_count,
        "record_count": len(entries),
        "skipped_sensitive_file_count": skipped_sensitive,
        "contains_business_report_rows": False,
        "files": [
            {"path": path, "sha256": digest}
            for path, digest in sorted({(str(item["source"]), str(item["source_sha256"])) for item in entries})
        ],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return source_count, len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(description="Hujjatlardan AI uchun offline JSONL bilim to‘plami yaratish")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "artifacts" / "ai-dataset",
        help="Chiqish papkasi (standart: artifacts/ai-dataset)",
    )
    args = parser.parse_args()
    source_count, record_count = build(args.output_dir.resolve())
    print(f"AI bilim to‘plami tayyor: {record_count} bo‘lak, {source_count} manba fayl")
    print(f"Natija: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
