"""Export the current source tree for publication on GitLab."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

SOURCE = Path(__file__).resolve().parents[1]
GITHUB = "https://github.com/alastairherd/puritas-ontology"
GITLAB = "https://gitlab.com/alastair26/puritas-ontology"


def rewrite_docs(path):
    content = path.read_text(encoding="utf-8").replace(
        "Download all three with GitHub CLI", "Download all three from the command line"
    )
    content = content.replace(
        "https://alastairherd.github.io/puritas-ontology/", "https://puritas-ontology-058dd4.gitlab.io/"
    )
    content = re.sub(
        r"^gh release download (\S+) --repo alastairherd/puritas-ontology "
        r"--pattern '\*\.duckdb' --dir (\S+)$",
        r'mkdir -p \2\n'
        r'for database in puritas.duckdb puritas-summaries.duckdb puritas-ontology.duckdb; do\n'
        r'  curl --fail --location --output "\2/$database" \\\n'
        r'    "' + GITLAB + r'/-/releases/\1/downloads/$database"\n'
        r'done',
        content,
        flags=re.MULTILINE,
    )
    content = re.sub(r"^- \*\*GitHub Pages\.\*\*[^\n]*\n", "", content, flags=re.MULTILINE)
    path.write_text(content, encoding="utf-8")


def export(destination):
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise SystemExit("The GitLab export directory must be empty.")

    with subprocess.Popen(
        ["git", "archive", "--format=tar", "HEAD"], cwd=SOURCE, stdout=subprocess.PIPE
    ) as archive:
        with tarfile.open(fileobj=archive.stdout, mode="r|") as files:
            files.extractall(destination, filter="data")
        if archive.wait():
            raise SystemExit("Git could not export HEAD.")

    shutil.rmtree(destination / ".github")
    (destination / "scripts/export_gitlab.py").unlink()
    for name in ("README.md", "AGENTS.md"):
        rewrite_docs(destination / name)

    for path in destination.rglob("*"):
        if not path.is_file():
            continue
        content = path.read_bytes()
        if GITHUB.encode() in content:
            updated = re.sub(
                re.escape(GITHUB) + r"/releases/download/([^/]+)/",
                GITLAB + r"/-/releases/\1/downloads/",
                content.decode("utf-8"),
            )
            updated = updated.replace(f"{GITHUB}/releases/tag/", f"{GITLAB}/-/releases/")
            path.write_text(updated, encoding="utf-8")
            content = updated.encode()
        if b"alastairherd/puritas-ontology" in content.lower():
            raise SystemExit(f"GitHub repository reference remains in {path.relative_to(destination)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.destination)
