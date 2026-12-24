"""Community source proposal must never export private package or authorize publication."""
import pytest

from universal_os.community_manifest import build_manifest, proposed_path


@pytest.mark.parametrize("path", [
    "commercial/src/universal_os_commercial/admin.py", ".github/workflows/ci.yml",
    "docs/private-license-issuance.md", "src/universal_os/private/key.py",
    "src/universal_os/../private.py", "src/universal_os/token.pem",
    "src/universal_os/.env", "/README.md", "src/universal_os/credentials/config.py",
])
def test_exclude_private_paths(path):
    assert not proposed_path(path)


def test_manifest_excludes_symlinks_and_gitlinks():
    candidate, sha = "a" * 40, "b" * 40
    commit = {"sha": candidate, "tree": {"sha": sha}}
    entries = [
        {"path": "src/universal_os/main.py", "type": "blob", "mode": "100644", "sha": "c" * 40},
        {"path": "web/app.js", "type": "blob", "mode": "120000", "sha": "d" * 40},
        {"path": "commercial", "type": "commit", "mode": "160000", "sha": "e" * 40},
    ]
    tree = {"sha": sha, "tree": entries, "truncated": False}
    result = build_manifest(commit, tree, candidate)
    assert [item["path"] for item in result["proposed_files"]] == ["src/universal_os/main.py"]
    assert result["excluded_paths"] == ["commercial", "web/app.js"]
    assert result["publication_authorized"] is False
    with pytest.raises(ValueError):
        build_manifest(commit, {**tree, "truncated": True}, candidate)
