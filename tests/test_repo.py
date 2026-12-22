import json
from unittest.mock import MagicMock, patch

import pytest

from node_manager import nodetypeversion
from node_manager.nodetype import NodeType
from node_manager.repo import NodeRepo


@pytest.fixture
def repo(tmp_path, repo_dir):
    manager = MagicMock()
    manager.context = {"manager_edit_dir": str(tmp_path)}
    return NodeRepo(manager, str(repo_dir))


def test_get_repo_backup_dir(repo, repo_dir):
    backup_dir = repo_dir / ".node_manager_backup"
    assert repo.get_repo_backup_dir() == str(backup_dir)
    assert backup_dir.is_dir()
    # Already exists
    assert repo.get_repo_backup_dir() == str(backup_dir)


def test_load_config(repo, repo_dir):
    # No config path set by the load plugin
    repo.load_config()
    assert repo.config == {}

    config_path = repo_dir / "config.json"
    config_path.write_text(json.dumps({"version": "1.2.3"}))
    repo.context["config_path"] = str(config_path)
    repo.load_config()
    assert repo.config == {"version": "1.2.3"}

    config_path.unlink()
    with pytest.raises(RuntimeError, match="Config file not found"):
        repo.load_config()


def test_process_definition(repo, houdini, make_definition, tmp_path):
    repo.config = {"ophide": ["test::secret", "test::old::1.0"]}
    visible = make_definition("test::node::1.0.0", tmp_path / "visible.hda")
    hidden = make_definition("test::secret::1.0.0", tmp_path / "hidden.hda")
    repo.process_definition(visible)
    repo.process_definition(hidden)
    assert sorted(repo.node_types) == ["test::Sop/node", "test::Sop/secret"]
    visible.nodeType().setHidden.assert_called_once_with(False)
    hidden.nodeType().setHidden.assert_called_once_with(True)

    # Only hide the given version
    for version, expected in (("1.0", True), ("2.0", False)):
        definition = make_definition("test::old::" + version, tmp_path / "old.hda")
        repo.process_definition(definition)
        definition.nodeType().setHidden.assert_called_once_with(expected)


def test_process_definition_skips_invalid_names(repo, houdini, make_definition, tmp_path):
    repo.process_definition(make_definition("a::b::node::1.0", tmp_path / "one.hda"))
    assert repo.node_types == {}
    houdini.installFile.assert_not_called()


def test_process_definition_without_versions(repo, houdini, make_definition, tmp_path):
    for name in ("box", "sphere", "test::box", "test::box::1.0"):
        repo.process_definition(make_definition(name, tmp_path / "one.hda"))
    assert {
        index: node_type.released_versions()
        for index, node_type in repo.node_types.items()
    } == {"Sop/box": [None], "Sop/sphere": [None], "test::Sop/box": [None, "1.0"]}


def test_process_definition_only_hides_exact_matches(
    repo, houdini, make_definition, tmp_path
):
    repo.config = {"ophide": ["node"]}
    definition = make_definition("test::another_node::1.0.0", tmp_path / "one.hda")
    repo.process_definition(definition)
    definition.nodeType().setHidden.assert_called_once_with(False)


def test_remove_definition(repo, houdini, make_definition, tmp_path):
    first = make_definition("test::node::1.0.0", tmp_path / "one.hda")
    second = make_definition("test::node::1.0.0", tmp_path / "two.hda")
    repo.process_definition(first)
    repo.process_definition(second)
    node_type = repo.node_types["test::Sop/node"]
    repo.manager.nodetype_from_definition.return_value = node_type
    repo.manager.context["backup_dir"] = str(tmp_path / "backup")

    repo.remove_definition(first)
    assert [version.path for version in node_type.versions["1.0.0"]] == [
        str(tmp_path / "two.hda")
    ]
    assert (tmp_path / "backup" / "one.hda").exists()


def test_remove_definition_removes_empty_node_types(repo, make_definition, tmp_path):
    definition = make_definition("test::node::1.0.0", tmp_path / "one.hda")
    empty = MagicMock(versions={})
    repo.manager.nodetype_from_definition.return_value = empty
    repo.node_types["test::Sop/node"] = empty
    repo.remove_definition(definition)
    assert repo.node_types == {}

    with pytest.raises(RuntimeError, match="not found"):
        repo.remove_definition(definition)


def test_add_definition_copy(repo, houdini, make_definition, tmp_path):
    definition = make_definition("test::node::1.0.0", tmp_path / "one.hda")
    assert repo.add_definition_copy(definition) is None
    assert list(repo.node_types) == ["test::Sop/node"]

    assert repo.add_definition_copy(definition, name="other") == "test::other::1.0.0"
    assert sorted(repo.node_types) == ["test::Sop/node", "test::Sop/other"]


def test_node_type_get_name():
    assert NodeType(MagicMock(), "node", "test").get_name() == "test::node"
    assert (
        NodeType(MagicMock(), "node", "test").get_name(include_namespace=False) == "node"
    )
    assert NodeType(MagicMock(), "node", None).get_name() == "node"


def test_node_type_without_a_version(houdini, make_definition, tmp_path):
    node_type = NodeType(MagicMock(context={}), "node", None)
    definition = make_definition("node", tmp_path / "one.hda")
    node_type.add_version(None, definition)
    assert list(node_type.versions) == [None]

    node_type.remove_version(definition)
    assert node_type.released_versions() == []
    with pytest.raises(RuntimeError, match="Couldn't remove version"):
        node_type.remove_version(definition)


def test_node_type_is_latest(houdini, make_definition, tmp_path):
    node_type = NodeType(MagicMock(context={}), "node", "test")
    assert node_type.is_latest(None) is True

    node_type.add_version(None, make_definition("test::node", tmp_path / "none.hda"))
    assert node_type.is_latest(None) is True

    node_type.add_version("1.9", make_definition("test::node::1.9", tmp_path / "9.hda"))
    latest = make_definition("test::node::1.10", tmp_path / "10.hda")
    node_type.add_version("1.10", latest)
    assert node_type.is_latest(None) is False
    assert node_type.is_latest("1.9") is False
    assert node_type.is_latest("1.10") is True
    assert node_type.is_latest("1.10.0") is True

    # Versions that have been removed no longer count
    node_type.remove_version(latest)
    assert node_type.is_latest("1.9") is True


def test_node_type_remove_version_at_index_errors(houdini, make_definition, tmp_path):
    node_type = NodeType(MagicMock(), "node", "test")
    with pytest.raises(RuntimeError, match="Version not found"):
        node_type.remove_version_at_index("1.0.0", 0)

    definition = make_definition("test::node::1.0.0", tmp_path / "one.hda")
    node_type.add_version("1.0.0", definition)
    with pytest.raises(RuntimeError, match="Invalid index"):
        node_type.remove_version_at_index("1.0.0", 1)


def test_node_type_version_install_is_optional(houdini, make_definition, tmp_path):
    definition = make_definition("test::node::1.0.0", tmp_path / "one.hda")
    version = nodetypeversion.NodeTypeVersion("one.hda", definition=definition)
    assert version.installed is False
    houdini.installFile.assert_not_called()

    with patch(
        "node_manager.utils.definitionutils.cleanup_embedded_definitions"
    ) as cleanup:
        version.install_definition()
    assert version.installed is True
    cleanup.assert_called_once_with(definition.nodeType())
