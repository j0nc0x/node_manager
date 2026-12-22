"""Shared test setup.

The tests run against the real hou module when it's available (ie. through hython), and
otherwise against the stand-in found in tests/stubs.
"""

import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

try:
    import hou
except ImportError:
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
    import hou

from node_manager import config as node_manager_config
from node_manager.manager import NodeManager

HOUDINI_AVAILABLE = hasattr(hou, "applicationVersion")


def pytest_collection_modifyitems(items):
    """Skip the tests that need Houdini when it isn't available."""
    if HOUDINI_AVAILABLE:
        return
    skip = pytest.mark.skip(reason="Houdini isn't available.")
    for item in items:
        if "houdini" in item.keywords:
            item.add_marker(skip)


class FakeDefinition(object):
    """The parts of hou.HDADefinition used by the Node Manager.

    The definition is stored on disk as json, so that files can be copied, moved and
    loaded again just like a real .hda.
    """

    def __init__(self, name, path, category="Sop"):
        self._name = name
        self._path = str(path)
        self._category = category
        self.updateFromNode = MagicMock()
        self._node_type = MagicMock()
        self._node_type.allInstalledDefinitions.return_value = []

    def nodeTypeName(self):
        return self._name

    def nodeTypeCategory(self):
        category = MagicMock()
        category.name.return_value = self._category
        return category

    def nodeType(self):
        return self._node_type

    def libraryFilePath(self):
        return self._path

    def copyToHDAFile(self, path, new_name=None):
        with open(str(path), "w") as hda_file:
            json.dump(
                {"name": new_name or self._name, "category": self._category}, hda_file
            )

    @classmethod
    def from_file(cls, path):
        with open(str(path)) as hda_file:
            data = json.load(hda_file)
        return cls(data["name"], path, category=data["category"])


@pytest.fixture
def make_definition():
    """Create a definition, along with its file on disk."""

    def make(name, path, category="Sop"):
        definition = FakeDefinition(name, path, category=category)
        definition.copyToHDAFile(path)
        return definition

    return make


@pytest.fixture
def make_node():
    """Create a node in the scene that uses the given definition."""
    nodes = {}

    def make(definition, path="/obj/geo1/node1"):
        node = MagicMock()
        node.path.return_value = path
        node.type().definition.return_value = definition
        node.type().name.return_value = definition.nodeTypeName() if definition else ""
        nodes[path] = node
        return node

    with patch("hou.node", side_effect=nodes.get):
        yield make


@pytest.fixture
def houdini():
    """Replace the calls that change the Houdini session, recording them instead."""
    session = MagicMock()
    session.definitionsInFile.side_effect = lambda path: [FakeDefinition.from_file(path)]
    with patch("hou.hda.installFile", session.installFile), patch(
        "hou.hda.uninstallFile", session.uninstallFile
    ), patch("hou.hda.definitionsInFile", session.definitionsInFile):
        yield session


@pytest.fixture
def config():
    """The Node Manager config, restored after the test."""
    with patch.dict(node_manager_config.node_manager_config):
        yield node_manager_config.node_manager_config


@pytest.fixture
def repo_dir(tmp_path):
    """An empty directory based repo."""
    path = tmp_path / "my_repo"
    path.mkdir()
    (path / "config.json").write_text("{}")
    return path


@pytest.fixture
def make_manager(tmp_path, monkeypatch, config, houdini):
    """Create the Node Manager, isolated from the user's environment."""
    monkeypatch.setattr(NodeManager, "instance", None)
    monkeypatch.setenv("NODE_MANAGER_BASE", str(tmp_path / "base"))
    monkeypatch.setenv("HFS", str(tmp_path / "hfs"))
    monkeypatch.delenv("NODE_MANAGER_HDA_EXCLUDE_PATH", raising=False)
    monkeypatch.delenv("NODE_MANAGER_PLUGINS_PATH", raising=False)
    temp_dir = tmp_path / "manager_temp"
    temp_dir.mkdir()
    monkeypatch.setattr("node_manager.manager.mkdtemp", lambda prefix: str(temp_dir))

    def make(repos, load=True, **config_values):
        config.update(config_values)
        monkeypatch.setenv("NODE_MANAGER_REPOS", ",".join(str(repo) for repo in repos))
        manager = NodeManager.init()
        if load:
            manager.load()
        return manager

    return make
