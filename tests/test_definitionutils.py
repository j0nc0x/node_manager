import pytest
from unittest.mock import MagicMock, patch
import os
import hou
from node_manager.utils import definitionutils

def test_embedded_definition():
    mock_definition = MagicMock()
    mock_definition.libraryFilePath.return_value = "Embedded"
    assert definitionutils.embedded_definition(mock_definition) is True
    
    mock_definition.libraryFilePath.return_value = "/path/to/hda"
    assert definitionutils.embedded_definition(mock_definition) is False

def test_uninstall_definition(houdini, make_definition, tmp_path):
    path = tmp_path / "my.hda"
    with patch("time.strftime", return_value="20261222-143005"):
        for _ in range(3):
            definition = make_definition("test::node::1.0.0", path)
            definitionutils.uninstall_definition(definition)
            assert not path.exists()
    houdini.uninstallFile.assert_called_with(str(path))
    # An existing backup is never replaced
    assert sorted(backup.name for backup in (tmp_path / "backup").iterdir()) == [
        "my.20261222-143005-2.hda",
        "my.20261222-143005-3.hda",
        "my.20261222-143005.hda",
    ]

def test_uninstall_definition_when_the_backup_fails(houdini, make_definition, tmp_path):
    path = tmp_path / "my.hda"
    definition = make_definition("test::node::1.0.0", path)

    def disk_full(source, target):
        with open(target, "w") as partial:
            partial.write("part")
        raise OSError("No space left on device")

    with patch("shutil.copy2", side_effect=disk_full):
        with pytest.raises(OSError, match="No space"):
            definitionutils.uninstall_definition(definition)
    assert path.exists()
    assert list((tmp_path / "backup").iterdir()) == []
    houdini.uninstallFile.assert_not_called()

def test_remove_definition_file_installs_it_again_on_failure(houdini, tmp_path):
    path = str(tmp_path / "my.hda")
    with patch("os.remove", side_effect=OSError("Read only")):
        with pytest.raises(OSError, match="Read only"):
            definitionutils.remove_definition_file(path)
    houdini.uninstallFile.assert_called_once_with(path)
    assert houdini.installFile.call_args[0][0] == path

def test_backup_file_expanded(tmp_path):
    path = tmp_path / "my.hda"
    path.mkdir()
    (path / "contents").write_text("node")
    backup = definitionutils.backup_file(str(path), str(tmp_path / "other"))
    assert os.path.dirname(backup) == str(tmp_path / "other")
    assert os.listdir(backup) == ["contents"]
    definitionutils._remove_path(str(path))
    assert not path.exists()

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
