"""Read-only prerequisite checks for separate community and commercial releases.

Input is an operator-exported GitHub repository/commit/tree snapshot. This is
not a trusted release attestation, legal review, or an artifact publisher.
"""
import argparse
import json
import re
from pathlib import Path

REPOSITORIES = {
    "community": "Chetan-Biranje/Universal-OS",
    "commercial": "Code-Raksha/Universal-OS",
}
SHA = re.compile(r"[0-9a-f]{40}")
CORE_PATHS = frozenset({"pyproject.toml", "src/universal_os/main.py", "docker-compose.yml"})
COMMERCIAL_PATHS = frozenset({"commercial/pyproject.toml", "commercial/LICENSE"})
MANUAL_GATES = (
    "Confirm distribution rights and approve the exact candidate's license and notices.",
    "Independently review the exact candidate and required CI/security results.",
    "Inspect package contents, build provenance, SBOM, and signed release artifacts.",
    "Verify edition boundaries, commercial entitlement enforcement, and payment activation.",
    "Verify installation, rollback, client acceptance, and production readiness.",
)


def evaluate(edition, repository, commit, tree, candidate_sha):
    if edition not in REPOSITORIES:
        raise ValueError("Unknown release edition.")
    if not isinstance(candidate_sha, str) or not SHA.fullmatch(candidate_sha):
        raise ValueError("Provide an exact lowercase 40-character commit SHA.")
    if not all(isinstance(value, dict) for value in (repository, commit, tree)):
        raise ValueError("Repository, commit and tree metadata must be JSON objects.")
    expected = REPOSITORIES[edition]
    blockers = []
    if repository.get("full_name") != expected:
        blockers.append("Unexpected distribution repository.")
    visibility = "public" if edition == "community" else "private"
    if (repository.get("visibility") != visibility
            or repository.get("private") is not (edition == "commercial")):
        blockers.append(f"Repository must have {visibility} visibility.")
    if commit.get("sha") != candidate_sha:
        blockers.append("Commit metadata does not match the requested candidate.")
    commit_tree = commit.get("tree")
    if (not isinstance(commit_tree, dict)
            or not isinstance(commit_tree.get("sha"), str)
            or not SHA.fullmatch(commit_tree["sha"])
            or tree.get("sha") != commit_tree["sha"]):
        blockers.append("Tree is not bound to the candidate commit.")
    entries = tree.get("tree")
    if tree.get("truncated") is not False or not isinstance(entries, list):
        blockers.append("Complete recursive candidate tree required.")
        entries = []
    paths = set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            blockers.append("Invalid tree entry.")
            continue
        if entry.get("type") == "blob" and entry.get("mode") in {"100644", "100755"}:
            paths.add(entry["path"])
    for path in sorted(CORE_PATHS - paths):
        blockers.append("Missing core distribution file: " + path)
    if not ({"LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"} & paths):
        blockers.append("Candidate lacks a root license file; distribution rights need review.")
    if edition == "community":
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                path = entry["path"]
                if path == "commercial" or path.startswith("commercial/"):
                    blockers.append("Commercial extension path is present in the community tree.")
                    break
    else:
        for path in sorted(COMMERCIAL_PATHS - paths):
            blockers.append("Missing proposed private extension file: " + path)
    return {
        "edition": edition,
        "repository": expected,
        "candidate": candidate_sha,
        "automatic_prerequisites_pass": not blockers,
        "blockers": blockers,
        "manual_gates": list(MANUAL_GATES),
        "release_authorized": False,
        "note": "Unverified snapshot checks only; a pass does not approve publishing.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", required=True, choices=sorted(REPOSITORIES))
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--repository-json", required=True, type=Path)
    parser.add_argument("--commit-json", required=True, type=Path)
    parser.add_argument("--tree-json", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(
            args.edition, json.loads(args.repository_json.read_text(encoding="utf-8")),
            json.loads(args.commit_json.read_text(encoding="utf-8")),
            json.loads(args.tree_json.read_text(encoding="utf-8")), args.candidate,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0 if result["automatic_prerequisites_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
