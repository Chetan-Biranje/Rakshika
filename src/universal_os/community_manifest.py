"""Prepare a review-only allowlist manifest; never copy or publish source."""
import argparse
import json
import re
from pathlib import Path, PurePosixPath

SHA = re.compile(r"[0-9a-f]{40}")
ROOT = frozenset({
    "README.md", "CONTRIBUTING.md", "SECURITY.md", "pyproject.toml",
    "alembic.ini", "Dockerfile", "docker-compose.yml", ".dockerignore",
    ".gitignore", ".env.example", ".env.production.example", "LICENSE",
    "NOTICE", "LICENSE.md", "LICENSE.txt", "COPYING",
})
PREFIXES = ("src/universal_os/", "migrations/", "web/", "tests/")
EXTENSIONS = frozenset({".py", ".js", ".cjs", ".html", ".css", ".conf", ".webmanifest", ".md", ".mako"})


def proposed_path(path):
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or "\\" in path or any(part in {".", ".."} for part in path.split("/")):
        return False
    if path in ROOT:
        return True
    if path == "web/Dockerfile":
        return True
    if any(part.startswith(".") or part.lower() in {"secrets", "credentials", "commercial", "private"} for part in parts):
        return False
    return path.startswith(PREFIXES) and PurePosixPath(path).suffix in EXTENSIONS


def build_manifest(commit, tree, candidate):
    if not isinstance(candidate, str) or not SHA.fullmatch(candidate):
        raise ValueError("Exact commit SHA required.")
    if commit.get("sha") != candidate or commit.get("tree", {}).get("sha") != tree.get("sha"):
        raise ValueError("Candidate and tree metadata mismatch.")
    if not isinstance(tree.get("sha"), str) or not SHA.fullmatch(tree["sha"]):
        raise ValueError("Exact tree SHA required.")
    if tree.get("truncated") is not False or not isinstance(tree.get("tree"), list):
        raise ValueError("Complete recursive tree required.")
    included, excluded = [], []
    seen = set()
    for entry in tree["tree"]:
        path = entry["path"]
        if not isinstance(path, str) or not path or path in seen:
            raise ValueError("Invalid or duplicate tree path.")
        seen.add(path)
        if entry.get("type") == "tree":
            continue
        sha = entry.get("sha")
        if (entry.get("type") == "blob" and entry.get("mode") in {"100644", "100755"}
                and isinstance(sha, str) and SHA.fullmatch(sha) and proposed_path(path)):
            included.append({"path": path, "blob_sha": sha, "mode": entry["mode"]})
        else:
            excluded.append(path)
    return {"candidate": candidate, "tree": tree["sha"],
            "proposed_files": sorted(included, key=lambda item: item["path"]),
            "excluded_paths": sorted(excluded),
            "publication_authorized": False,
            "requires": ["approved licensing and notices", "file-by-file confidentiality review",
                         "community-only CI and packaging", "independent release review"],
            "note": "Path selection is not a content scan. Do not publish this private manifest."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--commit-json", type=Path, required=True)
    parser.add_argument("--tree-json", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = build_manifest(json.loads(args.commit_json.read_text()),
                                json.loads(args.tree_json.read_text()), args.candidate)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
