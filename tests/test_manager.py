import os
from unittest.mock import MagicMock, patch

import hou
import pytest

import node_manager
from node_manager import manager as manager_module
from node_manager.manager import NodeManager
from node_manager.nodetypename import NodeTypeName


@pytest.fixture
def loaded(make_manager, make_definition, repo_dir):
    """A manager with two versions of a node loaded from a single repo."""
    make_definition("test::node::1.0.0", repo_dir / "one.hda")
    make_definition("test::node::1.1.0", repo_dir / "two.hda")
    return make_manager([repo_dir])


@pytest.fixture
def read_input():
    """The dialog that asks for a release comment."""
    ui = MagicMock()
    ui.readInput.return_value = (0, "My comment")
    with patch("hou.ui", ui, create=True):
        yield ui.readInput


def test_init_returns_the_same_instance(make_manager, repo_dir):
    manager = make_manager([repo_dir], load=False)
    assert NodeManager.init() is manager


def test_load(loaded, repo_dir, houdini):
    assert list(loaded.node_repos) == ["my_repo"]
    node_type = loaded.node_repos["my_repo"].node_types["test::Sop/node"]
    assert sorted(node_type.all_versions()) == ["1.0.0", "1.1.0"]
    installed = sorted(call[0][0] for call in houdini.installFile.call_args_list)
    assert installed == [str(repo_dir / "one.hda"), str(repo_dir / "two.hda")]


def test_load_installs_definitions_from_the_edit_directory(
    make_manager, make_definition, repo_dir, houdini
):
    manager = make_manager([repo_dir])
    edit_dir = manager.context["manager_edit_dir"]
    path = os.path.join(edit_dir, "editing.hda")
    make_definition("test::node::1.0.0", path)
    open(os.path.join(edit_dir, "notes.txt"), "w").close()

    houdini.installFile.reset_mock()
    manager.load_all()
    assert [call[0][0] for call in houdini.installFile.call_args_list] == [path]


def test_base_dir_defaults_to_the_temp_dir(make_manager, repo_dir, monkeypatch):
    monkeypatch.setenv("NODE_MANAGER_BASE", "")
    manager = make_manager([repo_dir])
    temp_dir = manager.context["manager_temp_dir"]
    assert manager.get_base_dir() == temp_dir
    assert os.environ["NODE_MANAGER_BASE"] == temp_dir
    assert manager.git_dir() == os.path.join(temp_dir, "git")


def test_unknown_discover_plugin(make_manager, repo_dir):
    with pytest.raises(RuntimeError, match="Discover Plugin"):
        make_manager([repo_dir], discover_plugin="Missing")


def test_unknown_load_plugin(make_manager, repo_dir):
    with pytest.raises(RuntimeError, match="Load Plugin"):
        make_manager([repo_dir], load_plugin="Missing")


def test_get_release_repo(loaded):
    repo = loaded.node_repos["my_repo"]
    assert loaded.get_release_repo() is repo

    loaded.node_repos = {}
    with pytest.raises(RuntimeError, match="No repos found"):
        loaded.get_release_repo()

    loaded.node_repos = {"one": repo, "two": repo}
    with pytest.raises(NotImplementedError):
        loaded.get_release_repo()


def test_is_node_manager_node(loaded, make_definition, make_node, repo_dir, tmp_path):
    released = make_definition("test::node::1.0.0", repo_dir / "one.hda")
    assert loaded.is_node_manager_node(make_node(released)) is True

    # The same node type, but from somewhere else on disk
    elsewhere = make_definition("test::node::1.0.0", tmp_path / "elsewhere.hda")
    assert loaded.is_node_manager_node(make_node(elsewhere)) is False

    # In the repo, but a file that hasn't been loaded
    copied = make_definition("test::node::1.0.0", repo_dir / "copied.hda")
    node = make_node(copied)
    assert loaded.is_node_manager_node(node) is False
    assert loaded.is_node_manager_node(node, compare_path=False) is True

    # Not a digital asset
    assert loaded.is_node_manager_node(make_node(None)) is False


def test_nodetype_from_definition(loaded, make_definition, repo_dir, tmp_path):
    managed = make_definition("test::node::1.0.0", repo_dir / "one.hda")
    assert loaded.nodetype_from_definition(managed).name == "node"
    unmanaged = make_definition("test::node::1.0.0", tmp_path / "elsewhere.hda")
    assert loaded.nodetype_from_definition(unmanaged) is None
    invalid = make_definition("a::b::node::1.0.0", repo_dir / "invalid.hda")
    assert loaded.nodetype_from_definition(invalid) is None


def test_released_versions(loaded):
    name = NodeTypeName.parse("test::node", "Sop")
    assert sorted(loaded.released_versions(name)) == ["1.0.0", "1.1.0"]
    assert loaded.released_versions(name.replace(name="other")) == []


def test_edit_definition(loaded, make_definition, make_node, repo_dir):
    node = make_node(make_definition("test::node::1.1.0", repo_dir / "two.hda"))
    plugin = MagicMock()
    with patch(
        "node_manager.utils.pluginutils.get_edit_plugin", return_value=plugin
    ), patch("node_manager.utils.callbackutils.node_changed") as node_changed:
        loaded.edit_definition(node, minor=True)
    plugin.edit_definition.assert_called_once_with(node, major=False, minor=True)
    node_changed.assert_called_once_with(node)


def test_edit_definition_errors(loaded, make_definition, make_node, repo_dir):
    node = make_node(make_definition("test::node::1.1.0", repo_dir / "two.hda"))
    with pytest.raises(RuntimeError, match="both major and minor"):
        loaded.edit_definition(node, major=True, minor=True)

    loaded.edit_plugin = "Missing"
    with pytest.raises(RuntimeError, match="Edit Plugin"):
        loaded.edit_definition(node)


def test_discard_definition(loaded, make_definition, make_node, houdini, tmp_path):
    path = tmp_path / "editing.hda"
    node = make_node(make_definition("test::node::1.1.0", path))
    loaded.discard_definition(node)
    node.matchCurrentDefinition.assert_called_once_with()
    houdini.uninstallFile.assert_called_once_with(str(path))
    assert not path.exists()
    assert len(list((tmp_path / "backup").glob("editing.*.hda"))) == 1


def test_discard_definition_stops_when_the_backup_fails(
    loaded, make_definition, make_node, houdini, tmp_path
):
    path = tmp_path / "editing.hda"
    node = make_node(make_definition("test::node::1.1.0", path))
    with patch("shutil.copy2", side_effect=OSError("No space left")), patch(
        "node_manager.utils.display_message"
    ) as message:
        loaded.discard_definition(node)
    assert "No space left" in message.call_args[0][0]
    assert path.exists()
    # Unsaved changes are kept too
    node.matchCurrentDefinition.assert_not_called()
    houdini.uninstallFile.assert_not_called()


def test_discard_definition_refuses_released_nodes(
    loaded, make_definition, make_node, repo_dir
):
    path = repo_dir / "two.hda"
    node = make_node(make_definition("test::node::1.1.0", path))
    with pytest.raises(RuntimeError, match="Can't discard"):
        loaded.discard_definition(node)
    assert path.exists()


def test_prepare_publish(loaded):
    node = MagicMock()
    plugin = MagicMock()
    with patch(
        "node_manager.utils.pluginutils.get_validate_plugin", return_value=plugin
    ):
        loaded.prepare_publish(node)
        plugin.validate.return_value = False
        loaded.prepare_publish(node)
    assert plugin.validate.call_count == 2

    loaded.validate_plugin = "Missing"
    with pytest.raises(RuntimeError, match="Validate Plugin"):
        loaded.prepare_publish(node)


@pytest.mark.parametrize("answer, comment", [("My comment", "My comment"), ("", None)])
def test_publish_definition(
    loaded, make_definition, make_node, read_input, tmp_path, answer, comment
):
    path = tmp_path / "editing.hda"
    node = make_node(make_definition("test::node::1.2.0", path))
    read_input.return_value = (0, answer)
    plugin = MagicMock()
    plugin.release.return_value = True
    with patch(
        "node_manager.utils.pluginutils.get_release_plugin", return_value=plugin
    ), patch.object(loaded, "load_all") as load_all:
        loaded.publish_definition(node)
    plugin.release.assert_called_once_with(node, release_comment=comment)
    load_all.assert_called_once_with(force=True)
    assert not path.exists()


def test_publish_definition_only_removes_the_edited_file(
    loaded, make_definition, make_node, read_input, repo_dir, tmp_path
):
    """The node uses the released definition once the default release has finished."""
    path = tmp_path / "editing.hda"
    released_path = repo_dir / "Sop_test.node.1.2.0.hda"
    for _ in range(2):
        node = make_node(make_definition("test::node::1.2.0", path))
        released = MagicMock()
        released.libraryFilePath.return_value = str(released_path)
        process = loaded.get_release_repo().process_node_definition_file

        def switch(processed, node=node, released=released):
            process(processed)
            node.type().definition.return_value = released

        with patch.object(
            loaded.get_release_repo(), "process_node_definition_file", side_effect=switch
        ):
            loaded.publish_definition(node)
        assert released_path.exists()
        assert not path.exists()
    assert len(list((tmp_path / "backup").iterdir())) == 2
    assert not (repo_dir / "backup").exists()


def test_publish_definition_warns_when_the_backup_fails(
    loaded, make_definition, make_node, read_input, houdini, tmp_path
):
    path = tmp_path / "editing.hda"
    node = make_node(make_definition("test::node::1.2.0", path))
    with patch("shutil.copy2", side_effect=OSError("No space left")), patch(
        "node_manager.utils.display_message"
    ) as message:
        loaded.publish_definition(node)
    text = message.call_args[0][0]
    assert "release successful" in text and str(path) in text
    assert path.exists()
    houdini.uninstallFile.assert_called_once_with(str(path))


def test_publish_definition_when_the_plugin_removes_the_edited_file(
    loaded, make_definition, make_node, read_input, tmp_path
):
    path = tmp_path / "editing.hda"
    node = make_node(make_definition("test::node::1.2.0", path))
    plugin = MagicMock()
    plugin.release.side_effect = lambda *args, **kwargs: path.unlink() or True
    with patch(
        "node_manager.utils.pluginutils.get_release_plugin", return_value=plugin
    ), patch("node_manager.utils.display_message") as message:
        loaded.publish_definition(node)
    message.assert_called_once_with(
        "HDA release successful!", title="Node Manager: Publish HDA"
    )


def test_publish_definition_keeps_the_edit_when_the_release_fails(
    loaded, make_definition, make_node, read_input, tmp_path
):
    path = tmp_path / "editing.hda"
    node = make_node(make_definition("test::node::1.2.0", path))
    plugin = MagicMock()
    plugin.release.return_value = False
    with patch(
        "node_manager.utils.pluginutils.get_release_plugin", return_value=plugin
    ), patch("node_manager.utils.display_message") as message:
        loaded.publish_definition(node)
    assert path.exists()
    text = message.call_args[0][0]
    assert "Nothing was released" in text and str(path) in text


@pytest.mark.parametrize(
    "name, allowed, asked",
    [
        ("test::node", False, False),
        ("test::node", True, True),
        ("a::b::node::1.0", True, False),
    ],
)
def test_publish_definition_checks_the_name(
    loaded, make_definition, make_node, read_input, config, tmp_path, name, allowed, asked
):
    config["allow_unversioned_releases"] = allowed
    read_input.return_value = (1, "")
    node = make_node(make_definition(name, tmp_path / "editing.hda"))
    with patch("node_manager.utils.display_message") as message:
        loaded.publish_definition(node)
    assert read_input.called is asked
    assert message.called is not asked
    if name == "test::node" and not allowed:
        assert "test::node::2.0" in message.call_args[0][0]


def test_publish_definition_cancelled(
    loaded, make_definition, make_node, read_input, tmp_path
):
    read_input.return_value = (1, "")
    node = make_node(make_definition("test::node::1.2.0", tmp_path / "editing.hda"))
    with patch("node_manager.utils.pluginutils.get_release_plugin") as get_plugin:
        loaded.publish_definition(node)
    get_plugin.assert_not_called()


def test_publish_definition_unknown_plugin(
    loaded, make_definition, make_node, read_input, tmp_path
):
    loaded.release_plugin = "Missing"
    node = make_node(make_definition("test::node::1.2.0", tmp_path / "editing.hda"))
    with pytest.raises(RuntimeError, match="Release Plugin"):
        loaded.publish_definition(node)


@pytest.mark.xfail(
    strict=True, reason="null_decorator returns None, see issue #44", raises=TypeError
)
def test_null_decorator_returns_the_function():
    assert manager_module.null_decorator(lambda: "result")() == "result"


def test_deferred_decorator_decorates_once():
    decorator = MagicMock(side_effect=lambda function: function)
    get_decorator = MagicMock(return_value=decorator)

    @manager_module.deferred_decorator(get_decorator)
    def add(one, two):
        return one + two

    decorator.assert_not_called()
    assert add(1, two=2) == 3
    assert add(3, two=4) == 7
    decorator.assert_called_once()


def test_deferred_decorator_without_a_decorator():
    decorator = manager_module.deferred_decorator(lambda: None)
    assert decorator is manager_module.null_decorator


@pytest.mark.parametrize(
    "background, ui, thread, expected",
    [
        (False, True, True, "foreground"),
        (True, False, True, "foreground"),
        (True, True, False, "foreground"),
        (True, True, True, "background"),
    ],
)
def test_initialise_node_manager(config, background, ui, thread, expected):
    config["background"] = background
    with patch("hou.isUIAvailable", return_value=ui), patch.object(
        manager_module, "do_work_in_background_thread", MagicMock() if thread else None
    ), patch.object(
        manager_module, "initialise_in_background"
    ) as in_background, patch.object(
        manager_module, "initialise_in_foreground"
    ) as in_foreground:
        manager_module.initialise_node_manager()
    assert in_background.called is (expected == "background")
    assert in_foreground.called is (expected == "foreground")


def test_initialise(make_manager, repo_dir, monkeypatch):
    monkeypatch.setenv("NODE_MANAGER_REPOS", str(repo_dir))
    with patch("logging.basicConfig"):
        node_manager.initialise()
    assert list(NodeManager.instance.node_repos) == ["my_repo"]
