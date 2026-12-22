import os
from unittest.mock import MagicMock, patch

import pytest

pyblish_api = pytest.importorskip("pyblish.api")

import node_manager
from node_manager.plugins import pyblishvalidate
from node_manager.pyblish.plugins.collectdefinition import CollectDefinition
from node_manager.pyblish.plugins.runpublish import RunPublish
from node_manager.pyblish.plugins.validatechildren import ValidateChildren
from node_manager.pyblish.plugins.validateishda import ValidateIsHDA
from node_manager.pyblish.plugins.validateislatestversion import ValidateIsLatestVersion
from node_manager.pyblish.plugins.validatenamespace import ValidateNamespace
from node_manager.pyblish.plugins.validatesaved import SaveAction, ValidateSaved
from node_manager.pyblish.plugins.validatetabmenu import ValidateTabMenu


@pytest.fixture
def node():
    node = MagicMock()
    node.type().name.return_value = "test::node::1.0.0"
    return node


@pytest.fixture
def instance(node):
    instance = pyblish_api.Context().create_instance("test::node::1.0.0")
    instance.data["publish_node"] = node
    return instance


@pytest.fixture
def manager():
    manager = MagicMock()
    with patch("node_manager.utils.get_manager", return_value=manager):
        yield manager


def test_collect_definition(manager, node):
    manager.context = {"pyblish_node": node}
    context = pyblish_api.Context()
    CollectDefinition().process(context)
    assert len(context) == 1
    assert context[0].data["publish_node"] is node
    assert context[0].data["family"] == "node_manager"


def test_run_publish(manager, instance, node):
    ui = MagicMock()
    manager.context = {"pyblish_ui": ui, "pyblish_node": node}
    RunPublish().process(instance)
    manager.publish_definition.assert_called_once_with(node)
    ui.destroy.assert_called_once_with()
    assert manager.context == {"pyblish_ui": None, "pyblish_node": None}


@pytest.mark.parametrize(
    "released_locations, valid", [([], True), (["/released"], True), (["/other"], False)]
)
def test_validate_children(instance, node, config, released_locations, valid):
    config["released_locations"] = released_locations
    child = MagicMock()
    child.type().definition().libraryFilePath.return_value = "/released/child.hda"
    node.allNodes.return_value = [node, child]
    with patch("node_manager.utils.nodeutils.definition_from_node", return_value=True):
        if valid:
            ValidateChildren().process(instance)
        else:
            with pytest.raises(RuntimeError, match="invalid location"):
                ValidateChildren().process(instance)


def test_validate_is_hda(instance):
    target = "node_manager.utils.nodeutils.definition_from_node"
    with patch(target, return_value=MagicMock()):
        ValidateIsHDA().process(instance)
    with patch(target, return_value=None):
        with pytest.raises(RuntimeError, match="not a HDA"):
            ValidateIsHDA().process(instance)


def test_validate_is_latest_version(manager, instance, make_definition, tmp_path):
    definition = make_definition("test::node::1.0.0", tmp_path / "one.hda")
    nodetype = manager.nodetype_from_definition.return_value
    with patch(
        "node_manager.utils.nodeutils.definition_from_node", return_value=definition
    ):
        ValidateIsLatestVersion().process(instance)
        nodetype.is_latest.assert_called_once_with("1.0.0")

        nodetype.is_latest.return_value = False
        with pytest.raises(RuntimeError, match="not the latest version"):
            ValidateIsLatestVersion().process(instance)

        # Not part of a repo
        manager.nodetype_from_definition.return_value = None
        ValidateIsLatestVersion().process(instance)


def test_validate_namespace(instance, config):
    config["namespaces"] = ["test"]
    ValidateNamespace().process(instance)
    config["namespaces"] = ["other"]
    with pytest.raises(RuntimeError, match="Invalid namespace"):
        ValidateNamespace().process(instance)


def test_validate_saved(instance, node):
    node.isEditable.return_value = False
    ValidateSaved().process(instance)

    node.matchesCurrentDefinition.return_value = False
    with pytest.raises(RuntimeError, match="unsaved changes"):
        ValidateSaved().process(instance)

    node.isEditable.return_value = True
    with pytest.raises(RuntimeError, match="unlocked"):
        ValidateSaved().process(instance)


def test_save_action_only_runs_on_failed_instances(instance, node, tmp_path):
    path = tmp_path / "editing.hda"
    path.touch()
    definition = node.type().definition()
    definition.libraryFilePath.return_value = str(path)
    context = pyblish_api.Context()
    other_node = MagicMock()
    passed = context.create_instance("passed")
    passed.data["publish_node"] = other_node
    context.data["results"] = [
        {"plugin": ValidateSaved, "success": False, "instance": instance},
        {"plugin": ValidateSaved, "success": True, "instance": passed},
    ]
    assert ValidateSaved.actions == [SaveAction]
    SaveAction().process(context, ValidateSaved)
    # The changes are saved, rather than being thrown away
    definition.updateFromNode.assert_called_once_with(node)
    node.matchCurrentDefinition.assert_called_once_with()
    other_node.matchCurrentDefinition.assert_not_called()


def test_validate_tab_menu(instance, node):
    sections = {"Tools.shelf": MagicMock()}
    node.type().definition().sections.return_value = sections
    contents = sections["Tools.shelf"].contents
    contents.return_value = "<toolSubmenu>My Tools</toolSubmenu>"
    ValidateTabMenu().process(instance)

    contents.return_value = "<toolSubmenu>Digital Assets</toolSubmenu>"
    with pytest.raises(RuntimeError, match="Invalid toolSubmenu"):
        ValidateTabMenu().process(instance)

    contents.return_value = ""
    with pytest.raises(RuntimeError, match="No toolSubmenu"):
        ValidateTabMenu().process(instance)


@pytest.mark.xfail(
    strict=True, reason="Missing Tools.shelf isn't handled, see issue #44", raises=AttributeError
)
def test_validate_tab_menu_without_a_shelf(instance, node):
    node.type().definition().sections.return_value = {}
    with pytest.raises(RuntimeError):
        ValidateTabMenu().process(instance)


def test_pyblish_validate_plugin(manager):
    """The validate plugin finds our pyblish plugins, and launches the UI."""
    module_root = os.path.dirname(node_manager.__file__)
    manager.context = {"manager_module_root": module_root}
    with patch(
        "node_manager.pyblish.houdinipyblishui.pyblish_lite"
    ) as pyblish_lite, patch.object(pyblish_api, "register_plugin_path") as register:
        pyblishvalidate.NodeManagerPlugin().validate("node")
    register.assert_called_once_with(os.path.join(module_root, "pyblish", "plugins"))
    assert manager.context["pyblish_node"] == "node"
    assert manager.context["pyblish_ui"] is pyblish_lite.show.return_value
