import os
from unittest.mock import MagicMock, call, patch

import hou
import pytest

from node_manager.utils import pluginutils


@pytest.fixture
def manager(make_manager, make_definition, repo_dir):
    make_definition("test::node::1.0.0", repo_dir / "one.hda")
    make_definition("test::node::1.1.0", repo_dir / "two.hda")
    (repo_dir / "readme.txt").write_text("Not a definition")
    return make_manager([repo_dir])


def test_discover_without_any_repos(manager, monkeypatch):
    monkeypatch.delenv("NODE_MANAGER_REPOS")
    assert pluginutils.get_discover_plugin(None).discover() == {}


def test_load_only_finds_definition_files(manager, repo_dir):
    files = pluginutils.get_load_plugin("DefaultLoad").load()
    assert sorted(files) == [str(repo_dir / "one.hda"), str(repo_dir / "two.hda")]


def test_rez_load(make_manager, make_definition, tmp_path):
    package = tmp_path / "package"
    hda_dir = package / "dcc" / "houdini" / "hda"
    hda_dir.mkdir(parents=True)
    (package / "config").mkdir()
    (package / "config" / "config.json").write_text('{"repo_url": "url"}')
    make_definition("test::node::1.0.0", hda_dir / "one.hda")

    manager = make_manager([package], load_plugin="RezLoad")
    repo = manager.get_release_repo()
    assert repo.config == {"repo_url": "url"}
    assert list(repo.node_types) == ["test::Sop/node"]


def test_edit_copies_released_definitions(
    manager, make_definition, make_node, repo_dir, houdini
):
    node = make_node(make_definition("test::node::1.1.0", repo_dir / "two.hda"))
    pluginutils.get_edit_plugin(None).edit_definition(node)
    edit_files = os.listdir(manager.context["manager_edit_dir"])
    assert len(edit_files) == 1 and edit_files[0].startswith("Sop_test_node.")
    # The released definition must be left alone
    houdini.uninstallFile.assert_not_called()
    node.changeNodeType.assert_not_called()


def test_edit_in_place(manager, make_definition, make_node, tmp_path, houdini):
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    path = work_dir / "mine.hda"
    node = make_node(make_definition("test::mine::1.0.0", path))
    pluginutils.get_edit_plugin(None).edit_definition(node)
    assert len(os.listdir(str(work_dir))) == 2
    houdini.uninstallFile.assert_called_once_with(str(path))


@pytest.mark.parametrize("choice, edited", [(0, True), (1, False)])
def test_edit_warns_about_old_versions(
    manager, make_definition, make_node, repo_dir, choice, edited
):
    node = make_node(make_definition("test::node::1.0.0", repo_dir / "one.hda"))
    with patch("node_manager.utils.display_message", return_value=choice) as message:
        pluginutils.get_edit_plugin(None).edit_definition(node)
    message.assert_called_once()
    assert bool(os.listdir(manager.context["manager_edit_dir"])) is edited


@pytest.mark.parametrize(
    "current, kwargs, expected",
    [
        ("mine::1.2.3", {"major": True}, "mine::2.0"),
        ("mine::1.2", {"minor": True}, "mine::1.3"),
        ("mine", {"major": True}, "mine::1.0"),
        ("mine", {"minor": True}, "mine::1.0"),
        # 1.0.0 and 1.1.0 are already released
        ("node::1.0.0", {"minor": True}, "node::1.2"),
        ("node", {"minor": True}, "node::1.2"),
        ("node", {"major": True}, "node::2.0"),
    ],
)
def test_edit_new_version(
    manager, make_definition, make_node, tmp_path, current, kwargs, expected
):
    definition = make_definition("test::" + current, tmp_path / "mine.hda")
    node = make_node(definition)
    pluginutils.get_edit_plugin(None).edit_definition(node, **kwargs)
    node.changeNodeType.assert_called_once_with("test::" + expected)


def test_edit_released_node_without_a_version(
    make_manager, make_definition, make_node, repo_dir
):
    node = make_node(make_definition("box", repo_dir / "one.hda"))
    manager = make_manager([repo_dir])
    pluginutils.get_edit_plugin(None).edit_definition(node)
    edit_files = os.listdir(manager.context["manager_edit_dir"])
    assert len(edit_files) == 1 and edit_files[0].startswith("Sop_box.")


def test_edit_invalid_name(manager, make_definition, make_node, tmp_path):
    node = make_node(make_definition("a::b::node::1.0", tmp_path / "mine.hda"))
    with patch("node_manager.utils.display_message") as message:
        pluginutils.get_edit_plugin(None).edit_definition(node)
    message.assert_called_once()
    assert os.listdir(manager.context["manager_edit_dir"]) == []


@pytest.fixture
def validate(manager):
    """Run the default validation, returning the messages shown and if it published."""

    def run(node, choice=None):
        with patch(
            "node_manager.utils.display_message", return_value=choice
        ) as message, patch.object(manager, "publish_definition") as publish:
            pluginutils.get_validate_plugin(None).validate(node)
        return message.call_args_list, publish.called

    return run


@pytest.fixture
def editing(make_definition, make_node, tmp_path):
    """An unlocked node that uses a working copy."""
    node = make_node(make_definition("test::node::1.2", tmp_path / "editing.hda"))
    node.isEditable.return_value = True
    return node


def test_validate_locked_node(validate, editing):
    editing.isEditable.return_value = False
    assert validate(editing) == ([], True)
    editing.type().definition().updateFromNode.assert_not_called()


def test_validate_not_a_digital_asset(validate, make_node):
    messages, published = validate(make_node(None))
    assert "isn't a digital asset" in messages[0][0][0]
    assert not published


def test_validate_saves_an_unlocked_node(validate, editing):
    # Locking the node before it is saved would lose the changes
    order = MagicMock()
    order.attach_mock(editing.type().definition().updateFromNode, "save")
    order.attach_mock(editing.matchCurrentDefinition, "lock")
    messages, published = validate(editing, choice=0)
    assert len(messages) == 1 and "unlocked" in messages[0][0][0]
    assert order.mock_calls == [call.save(editing), call.lock()]
    assert published


@pytest.mark.parametrize("choice", [1, None])
def test_validate_cancelled_or_without_a_ui(validate, editing, choice):
    _, published = validate(editing, choice=choice)
    editing.type().definition().updateFromNode.assert_not_called()
    editing.matchCurrentDefinition.assert_not_called()
    assert not published


def test_validate_checks_the_name_before_saving(validate, make_definition, make_node, tmp_path):
    node = make_node(make_definition("test::node", tmp_path / "editing.hda"))
    node.isEditable.return_value = True
    messages, published = validate(node, choice=0)
    assert len(messages) == 1 and "doesn't have a version" in messages[0][0][0]
    node.type().definition().updateFromNode.assert_not_called()
    assert not published


def test_validate_stops_when_the_save_fails(validate, editing):
    editing.type().definition().updateFromNode.side_effect = hou.OperationFailed("Oh no")
    messages, published = validate(editing, choice=0)
    assert "couldn't be saved" in messages[1][0][0]
    editing.matchCurrentDefinition.assert_not_called()
    assert not published


def test_validate_stops_when_the_file_is_read_only(validate, editing):
    with patch("os.access", return_value=False):
        messages, published = validate(editing, choice=0)
    assert "read-only" in messages[1][0][0]
    editing.type().definition().updateFromNode.assert_not_called()
    editing.matchCurrentDefinition.assert_not_called()
    assert not published


@pytest.mark.xfail(
    strict=True, reason="validate never returns True, see issue #44", raises=AssertionError
)
def test_validate_reports_success(manager, editing):
    editing.isEditable.return_value = False
    plugin = pluginutils.get_validate_plugin(None)
    with patch.object(manager, "publish_definition"):
        assert plugin.validate(editing) is True


def test_release(manager, make_definition, make_node, repo_dir, tmp_path):
    edit_path = tmp_path / "editing.hda"
    definition = make_definition("test::node::1.2.0", edit_path)
    node = make_node(definition)

    assert pluginutils.get_release_plugin(None).release(node) is True
    definition.updateFromNode.assert_called_once_with(node)
    assert (repo_dir / "Sop_test.node.1.2.0.hda").exists()
    # The edited file is dealt with once the release has finished
    assert edit_path.exists()
    versions = manager.get_release_repo().node_types["test::Sop/node"].versions
    assert "1.2.0" in versions


def test_release_backs_up_the_existing_file(
    manager, make_definition, make_node, repo_dir, tmp_path
):
    released_path = repo_dir / "Sop_test.node.1.2.0.hda"
    released_path.write_text("Previous release")
    node = make_node(make_definition("test::node::1.2.0", tmp_path / "editing.hda"))

    pluginutils.get_release_plugin(None).release(node, release_comment="Comment")
    # Releasing again must not replace the first backup
    pluginutils.get_release_plugin(None).release(node)
    backup_dir = repo_dir / ".node_manager_backup"
    backups = list(backup_dir.glob("Sop_test.node.1.2.0.*.hda"))
    assert len(backups) == len(list(backup_dir.iterdir())) == 2
    assert "Previous release" in [backup.read_text() for backup in backups]
    assert released_path.read_text() != "Previous release"
