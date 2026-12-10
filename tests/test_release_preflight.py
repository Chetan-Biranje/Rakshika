"""Synthetic distribution prerequisites, never an authorization to release."""
import pytest

from universal_os.release_preflight import evaluate

COMMIT = "a" * 40
TREE = "b" * 40


def snapshot(edition):
    commercial = edition == "commercial"
    repo = {
        "full_name": ("Code-Raksha" if commercial else "Chetan-Biranje") + "/Universal-OS",
        "private": commercial, "visibility": "private" if commercial else "public",
    }
    paths = ["LICENSE", "pyproject.toml", "src/universal_os/main.py", "docker-compose.yml"]
    if commercial:
        paths += ["commercial/pyproject.toml", "commercial/LICENSE"]
    commit = {"sha": COMMIT, "tree": {"sha": TREE}}
    tree = {"sha": TREE, "truncated": False,
            "tree": [{"path": path, "type": "blob", "mode": "100644"} for path in paths]}
    return repo, commit, tree


@pytest.mark.parametrize("edition", ["community", "commercial"])
def test_complete_metadata_still_requires_human_review(edition):
    result = evaluate(edition, *snapshot(edition), COMMIT)
    assert result["automatic_prerequisites_pass"] is True
    assert result["release_authorized"] is False
    assert len(result["manual_gates"]) == 5


def test_public_commercial_distribution_is_blocked():
    repo, commit, tree = snapshot("commercial")
    repo.update(private=False, visibility="public")
    result = evaluate("commercial", repo, commit, tree, COMMIT)
    assert not result["automatic_prerequisites_pass"]
    assert "Repository must have private visibility." in result["blockers"]


def test_placeholder_community_and_missing_license_blocked():
    repo, commit, tree = snapshot("community")
    tree["tree"] = [{"path": "README.md", "type": "blob", "mode": "100644"}]
    result = evaluate("community", repo, commit, tree, COMMIT)
    assert not result["automatic_prerequisites_pass"]
    assert len(result["blockers"]) == 4


def test_commercial_extension_detected_in_community_even_as_symlink():
    repo, commit, tree = snapshot("community")
    tree["tree"].append({"path": "commercial/private.py", "type": "blob", "mode": "120000"})
    result = evaluate("community", repo, commit, tree, COMMIT)
    assert not result["automatic_prerequisites_pass"]


def test_incomplete_mismatched_tree_cannot_pass():
    repo, commit, tree = snapshot("community")
    tree.update(truncated=True, sha="c" * 40)
    result = evaluate("community", repo, commit, tree, COMMIT)
    assert not result["automatic_prerequisites_pass"]
    assert "Tree is not bound to the candidate commit." in result["blockers"]
    assert "Complete recursive candidate tree required." in result["blockers"]


def test_branch_name_not_exact_candidate():
    with pytest.raises(ValueError, match="40-character"):
        evaluate("community", *snapshot("community"), "main")
