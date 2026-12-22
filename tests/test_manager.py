import os
from unittest.mock import MagicMock, patch

import hou
import pytest

import node_manager
from node_manager import manager as manager_module
from node_manager.manager import NodeManager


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


def test_is_latest_version(loaded, make_definition, make_node, repo_dir, tmp_path):
    old = make_definition("test::node::1.0.0", repo_dir / "one.hda")
    latest = make_definition("test::node::1.1.0", repo_dir / "two.hda")
    unmanaged = make_definition("test::node::0.1.0", tmp_path / "elsewhere.hda")
    assert loaded.is_latest_version(make_node(old)) is False
    assert loaded.is_latest_version(make_node(latest)) is True
    assert loaded.is_latest_version(make_node(unmanaged)) is True


@pytest.mark.parametrize(
    "name, expected",
    [
        ("test::node::1.0.0", "3.4.6"),  # Existing version
        ("test::node::1.2.0", "3.5.0"),  # New minor version
        ("test::node::2.0.0", "4.0.0"),  # New major version
        ("test::other::1.0.0", "4.0.0"),  # New node type
    ],
)
def test_get_release_version(loaded, make_definition, tmp_path, name, expected):
    definition = make_definition(name, tmp_path / "editing.hda")
    assert loaded.get_release_version(definition, "3.4.5") == expected


@pytest.mark.xfail(
    strict=True, reason="Major version 1 matches 10, see issue #40", raises=AssertionError
)
def test_get_release_version_compares_the_whole_major_version(
    make_manager, make_definition, repo_dir, tmp_path
):
    make_definition("test::node::10.0.0", repo_dir / "ten.hda")
    manager = make_manager([repo_dir])
    definition = make_definition("test::node::1.0.0", tmp_path / "editing.hda")
    assert manager.get_release_version(definition, "3.4.5") == "4.0.0"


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
    assert (tmp_path / "backup" / "editing.hda").exists()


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


def test_publish_definition_keeps_the_edit_when_the_release_fails(
    loaded, make_definition, make_node, read_input, tmp_path
):
    path = tmp_path / "editing.hda"
    node = make_node(make_definition("test::node::1.2.0", path))
    plugin = MagicMock()
    plugin.release.return_value = False
    with patch(
        "node_manager.utils.pluginutils.get_release_plugin", return_value=plugin
    ):
        loaded.publish_definition(node)
    assert path.exists()


def test_publish_definition_cancelled(loaded, read_input):
    read_input.return_value = (1, "")
    with patch("node_manager.utils.pluginutils.get_release_plugin") as get_plugin:
        loaded.publish_definition(MagicMock())
    get_plugin.assert_not_called()


def test_publish_definition_unknown_plugin(loaded, read_input):
    loaded.release_plugin = "Missing"
    with pytest.raises(RuntimeError, match="Release Plugin"):
        loaded.publish_definition(MagicMock())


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
