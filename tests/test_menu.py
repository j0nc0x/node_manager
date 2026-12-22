import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def hdefereval():
    """hdefereval can only be imported by the Houdini GUI."""
    return MagicMock()


@pytest.fixture
def menu(hdefereval):
    sys.modules.pop("node_manager.menu", None)
    with patch.dict(sys.modules, {"hdefereval": hdefereval}):
        yield importlib.import_module("node_manager.menu")
    sys.modules.pop("node_manager.menu", None)


@pytest.fixture
def manager(menu):
    with patch.object(menu, "get_node_manager") as get_node_manager:
        yield get_node_manager.return_value


def test_get_node_manager(menu):
    with patch("node_manager.manager.NodeManager.init") as init:
        assert menu.get_node_manager() is init.return_value


@pytest.mark.parametrize("digital_asset", [True, False])
def test_display_node_manager(menu, config, digital_asset):
    config["include_all_hdas"] = True
    node = MagicMock()
    with patch(
        "node_manager.utils.nodeutils.is_digital_asset", return_value=digital_asset
    ) as is_digital_asset:
        assert menu.display_node_manager(node) is digital_asset
    is_digital_asset.assert_called_once_with(node.path(), include_hidden=True)


@pytest.mark.parametrize("managed", [True, False])
def test_display_actions(menu, manager, managed):
    manager.is_node_manager_node.return_value = managed
    assert menu.display_edit("node") is managed
    assert menu.display_discard("node") is not managed
    assert menu.display_publish("node") is not managed


def test_actions(menu, manager):
    menu.edit("node")
    manager.edit_definition.assert_called_with("node")
    menu.edit_major("node")
    manager.edit_definition.assert_called_with("node", major=True)
    menu.edit_minor("node")
    manager.edit_definition.assert_called_with("node", minor=True)
    menu.discard("node")
    manager.discard_definition.assert_called_once_with("node")
    menu.prepare_publish("node")
    manager.prepare_publish.assert_called_once_with("node")


def test_run_menu_callback(menu, hdefereval):
    menu.run_menu_callback("edit", "node")
    hdefereval.executeDeferred.assert_called_with(menu.edit, "node")

    menu.run_menu_callback("missing", "node")
    hdefereval.executeDeferred.assert_called_with(menu.menu_error, "missing")
    with pytest.raises(RuntimeError, match="missing"):
        menu.menu_error("missing")
