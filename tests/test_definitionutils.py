import pytest
from unittest.mock import MagicMock, patch
import os
import shutil
import hou
from node_manager.utils import definitionutils

def test_embedded_definition():
    mock_definition = MagicMock()
    mock_definition.libraryFilePath.return_value = "Embedded"
    assert definitionutils.embedded_definition(mock_definition) is True
    
    mock_definition.libraryFilePath.return_value = "/path/to/hda"
    assert definitionutils.embedded_definition(mock_definition) is False

def test_uninstall_definition():
    mock_definition = MagicMock()
    mock_definition.libraryFilePath.return_value = "/path/to/my.hda"
    
    with patch("hou.hda.uninstallFile") as mock_uninstall:
        with patch("os.makedirs") as mock_makedirs:
            with patch("shutil.move") as mock_move:
                with patch("os.path.exists", return_value=False):
                    definitionutils.uninstall_definition(mock_definition, backup_dir="/backup")
                    mock_uninstall.assert_called_once_with("/path/to/my.hda")
                    mock_makedirs.assert_called_once_with("/backup")
                    mock_move.assert_called_once_with("/path/to/my.hda", "/backup")

                # Test without backup_dir
                mock_uninstall.reset_mock()
                mock_makedirs.reset_mock()
                mock_move.reset_mock()
                with patch("os.path.exists", return_value=True):
                    definitionutils.uninstall_definition(mock_definition)
                    mock_uninstall.assert_called_once_with("/path/to/my.hda")
                    mock_makedirs.assert_not_called()
                    mock_move.assert_called_once_with("/path/to/my.hda", "/path/to/backup")

def test_cleanup_embedded_definitions():
    mock_nodetype = MagicMock()
    mock_def1 = MagicMock()
    mock_def1.libraryFilePath.return_value = "Embedded"
    mock_def1.isCurrent.return_value = False
    
    mock_def2 = MagicMock()
    mock_def2.libraryFilePath.return_value = "/path/to/hda"
    mock_def2.isCurrent.return_value = False
    
    mock_def3 = MagicMock()
    mock_def3.libraryFilePath.return_value = "Embedded"
    mock_def3.isCurrent.return_value = True
    
    mock_nodetype.allInstalledDefinitions.return_value = [mock_def1, mock_def2, mock_def3]
    
    definitionutils.cleanup_embedded_definitions(mock_nodetype)
    mock_def1.destroy.assert_called_once()
    mock_def2.destroy.assert_not_called()
    mock_def3.destroy.assert_not_called()

def test_create_definition_copy(houdini, make_definition, tmp_path):
    definition = make_definition("test::node::1.0.0", tmp_path / "my.hda")
    edit_dir = tmp_path / "edit"
    edit_dir.mkdir()
    with patch("time.time", return_value=1):
        # No name change
        assert definitionutils.create_definition_copy(definition, str(edit_dir)) is None
        assert (edit_dir / "Sop_test_node.1.hda").exists()

        result = definitionutils.create_definition_copy(
            definition, str(edit_dir), namespace="new", version="2.0.0"
        )
    assert result == "new::node::2.0.0"
    new_path = str(edit_dir / "Sop_new_node.1.hda")
    assert houdini.installFile.call_args[0][0] == new_path
    assert houdini.definitionsInFile(new_path)[0].nodeTypeName() == result

@pytest.mark.xfail(
    strict=True, reason="An existing backup isn't handled, see issue #33", raises=shutil.Error
)
def test_uninstall_definition_with_an_existing_backup(houdini, make_definition, tmp_path):
    path = tmp_path / "my.hda"
    for _ in range(2):
        definitionutils.uninstall_definition(make_definition("test::node::1.0.0", path))
        assert not path.exists()
