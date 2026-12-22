import pytest
from unittest.mock import MagicMock, patch
import os
import hou
from node_manager import utils

def test_get_manager():
    with patch("node_manager.manager.NodeManager.instance", new=MagicMock()) as mock_instance:
        assert utils.get_manager() == mock_instance
    
    with patch("node_manager.manager.NodeManager.instance", new=None):
        assert utils.get_manager() is None

def test_display_message_no_ui():
    with patch("hou.isUIAvailable", return_value=False):
        assert utils.display_message("test message") is None
        
        # Test different severities for logging coverage
        utils.display_message("error message", severity=hou.severityType.Error)
        utils.display_message("warning message", severity=hou.severityType.Warning)
        utils.display_message("fatal message", severity=hou.severityType.Fatal)

def test_display_message_with_ui():
    if not hasattr(hou, "ui"):
        hou.ui = MagicMock()
    with patch("hou.isUIAvailable", return_value=True):
        with patch("hou.ui.displayMessage", return_value=0) as mock_display:
            assert utils.display_message("test message") == 0
            mock_display.assert_called_once()

def test_is_released():
    with patch.dict("node_manager.config.node_manager_config", {"released_locations": ["/released"]}):
        assert utils.is_released("/released/my.hda") is True
        assert utils.is_released("/work/my.hda") is False

def test_expand_namespaces():
    with patch("getpass.getuser", return_value="jon"):
        assert utils.expand_namespaces(["dev.{user}", "prod"]) == ["dev.jon", "prod"]
