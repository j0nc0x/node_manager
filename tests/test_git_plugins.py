"""Run the Git and Rez plugins against a git repo on disk.

Only the command line tools that come with Houdini and Rez are replaced.
"""

import json
import os
import shutil
from unittest.mock import MagicMock, patch

import git
import pytest

from node_manager.utils import pluginutils

HDA_NAME = "Sop_test.node.1.0.0.hda"
PACKAGE = 'name = "my_repo"\n\nversion = "1.2.3"\n'


class Origin(object):
    """The remote repo that is released to."""

    def __init__(self, root, branch="main"):
        self.path = root / "my_repo"
        self.bare = git.Repo.init(str(self.path), bare=True, initial_branch=branch)
        work = git.Repo.init(str(root / "work"), initial_branch=branch)
        files = {
            "config/config.json": json.dumps(
                {"version": "1.2.3", "repo_url": str(self.path)}
            ),
            "package.py": PACKAGE,
            "dcc/houdini/hda/{name}/contents".format(name=HDA_NAME): "old",
        }
        for name, contents in files.items():
            path = root / "work" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents)
        work.git.add(A=True)
        work.git.commit(m="Initial commit")
        work.create_remote("origin", str(self.path)).push(branch)
        self.branch = branch

    def read(self, path):
        return self.bare.git.show("{0}:{1}".format(self.branch, path))

    def branches(self):
        return [head.name for head in self.bare.heads]

    def tags(self):
        return [tag.name for tag in self.bare.tags]

    def messages(self):
        return self.bare.git.log(self.branch, format="%s").splitlines()


@pytest.fixture(autouse=True)
def git_environment(monkeypatch):
    """Ignore the user's git config."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv("GIT_{0}_NAME".format(role), "Test")
        monkeypatch.setenv("GIT_{0}_EMAIL".format(role), "test@example.com")


@pytest.fixture
def origin(tmp_path):
    return Origin(tmp_path / "origin")


class Commands(object):
    """Stands in for the hotl and rez-release commands."""

    def __init__(self, packages_root):
        self.packages_root = packages_root
        self.contents = "new"
        self.failing = []
        self.called = []

    def call(self, cmd):
        """Used by GitLoad to collapse a directory to a .hda file."""
        self.called.append(cmd[0])
        if cmd[0] in self.failing:
            return 1
        name = os.path.basename(cmd[2])
        node_type_name = name[len("Sop_") : -len(".hda")].replace(".", "::", 2)
        with open(cmd[3], "w") as hda_file:
            json.dump({"name": node_type_name, "category": "Sop"}, hda_file)
        return 0

    def popen(self, cmd, cwd=None, **kwargs):
        """Used by the releases to expand a .hda file, and to run rez-release."""
        self.called.append(cmd[0])
        process = MagicMock(returncode=1 if cmd[0] in self.failing else 0)
        if process.returncode:
            return process
        if cmd[0] == "hotl":
            os.makedirs(cmd[2])
            with open(os.path.join(cmd[2], "contents"), "w") as contents:
                contents.write(self.contents)
        elif cmd[0] == "rez-release" and self.packages_root:
            with open(os.path.join(cwd, "package.py")) as package:
                version = package.read().split('version = "')[1].split('"')[0]
            package_dir = self.packages_root / "my_repo" / version
            shutil.copytree(os.path.join(cwd, "config"), str(package_dir / "config"))
            hda_dir = package_dir / "dcc" / "houdini" / "hda"
            hda_dir.mkdir(parents=True)
            for name in os.listdir(os.path.join(cwd, "dcc", "houdini", "hda")):
                (hda_dir / name).write_text(self.contents)
        return process


@pytest.fixture
def commands(tmp_path):
    commands = Commands(tmp_path / "packages")
    subprocess = MagicMock()
    subprocess.call.side_effect = commands.call
    subprocess.Popen.side_effect = commands.popen
    # Plugins are imported again by the manager, so replace the module that they import
    with patch.dict("sys.modules", {"subprocess": subprocess}):
        yield commands


@pytest.fixture
def git_manager(make_manager, origin, commands):
    return make_manager([origin.path], load_plugin="GitLoad", release_plugin="GitRelease")


@pytest.fixture
def editing(make_definition, make_node, tmp_path):
    """A node that is ready to be released."""
    return make_node(make_definition("test::node::1.0.0", tmp_path / "editing.hda"))


def git_release(node, comment="My comment"):
    return pluginutils.get_release_plugin("GitRelease").release(
        node, release_comment=comment
    )


def test_git_load(git_manager):
    repo = git_manager.get_release_repo()
    assert repo.config["version"] == "1.2.3"
    assert list(repo.node_types["test::Sop/node"].versions) == ["1.0.0"]


def test_git_load_pulls_changes(git_manager, origin, tmp_path):
    work = git.Repo(str(tmp_path / "origin" / "work"))
    config_path = tmp_path / "origin" / "work" / "config" / "config.json"
    config_path.write_text('{"version": "2.0.0"}')
    work.git.commit(a=True, m="Update")
    work.remotes.origin.push("main")

    git_manager.load_all(force=True)
    assert git_manager.get_release_repo().config == {"version": "2.0.0"}


def test_git_load_hotl_failure(git_manager, commands):
    commands.failing = ["hotl"]
    with pytest.raises(RuntimeError, match="Failed to build HDA"):
        git_manager.load_all()


def test_git_load_without_any_hdas(git_manager, commands):
    clone = git_manager.get_release_repo().context["git_repo_clone"]
    shutil.rmtree(os.path.join(clone, "dcc"))
    commands.called = []
    pluginutils.get_load_plugin("GitLoad").build_repo()
    assert commands.called == []


def test_git_release(git_manager, origin, editing):
    assert git_release(editing) is True
    assert origin.read("dcc/houdini/hda/{0}/contents".format(HDA_NAME)) == "new"
    assert json.loads(origin.read("config/config.json"))["version"] == "1.2.4"
    assert origin.tags() == ["1.2.4"]
    assert "My comment" in origin.messages()
    # The release branch is cleaned up
    assert origin.branches() == ["main"]


def test_git_release_default_comment(git_manager, origin, editing):
    assert git_release(editing, comment=None) is True
    assert any(message.startswith("Updated ") for message in origin.messages())


def test_git_release_without_changes(git_manager, origin, editing, commands):
    commands.contents = "old"
    assert not git_release(editing)
    assert origin.tags() == []
    assert origin.messages() == ["Initial commit"]


def test_git_release_hotl_failure(git_manager, origin, editing, commands):
    commands.failing = ["hotl"]
    with pytest.raises(RuntimeError, match="HDA expansion"):
        git_release(editing)
    assert origin.branches() == ["main"]


@pytest.mark.xfail(
    strict=True,
    reason="Releases always merge to main, see issue #43",
    raises=(AttributeError, IndexError),
)
def test_git_release_to_another_default_branch(
    make_manager, commands, editing, tmp_path
):
    origin = Origin(tmp_path / "other_origin", branch="master")
    make_manager([origin.path], load_plugin="GitLoad", release_plugin="GitRelease")
    assert git_release(editing) is True
    assert origin.branches() == ["master"]


@pytest.fixture
def rez_manager(make_manager, make_definition, origin, commands, tmp_path):
    """A manager using the released rez package."""
    package = tmp_path / "packages" / "my_repo" / "1.2.3"
    (package / "dcc" / "houdini" / "hda").mkdir(parents=True)
    (package / "config").mkdir()
    (package / "config" / "config.json").write_text(origin.read("config/config.json"))
    make_definition(
        "test::node::1.0.0", package / "dcc" / "houdini" / "hda" / HDA_NAME
    )
    return make_manager(
        [package],
        load_plugin="RezLoad",
        release_plugin="RezRelease",
        rez_packages_root=str(tmp_path / "packages"),
        rez_package_name="my_repo",
    )


def rez_release(node, comment="My comment"):
    return pluginutils.get_release_plugin("RezRelease").release(
        node, release_comment=comment
    )


def test_rez_release(rez_manager, origin, editing, commands, tmp_path):
    assert rez_release(editing) is True
    assert commands.called == ["hotl", "rez-release"]
    assert origin.read("dcc/houdini/hda/{0}/contents".format(HDA_NAME)) == "new"
    assert 'version = "1.2.4"' in origin.read("package.py")
    assert origin.tags() == ["1.2.4"]
    assert origin.branches() == ["main"]
    # The new package is the one that gets loaded from now on
    assert rez_manager.get_release_repo().context["repo_path"] == str(
        tmp_path / "packages" / "my_repo" / "1.2.4"
    )


def test_rez_release_uses_the_default_package(
    rez_manager, origin, editing, commands, tmp_path, monkeypatch
):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    monkeypatch.setenv("REZ_NODE_MANAGER_ROOT", root)
    work = git.Repo(str(tmp_path / "origin" / "work"))
    work.git.rm("package.py")
    work.git.commit(m="Remove package")
    work.remotes.origin.push("main")

    # There is no existing version, so this starts from 0.0.0
    assert rez_release(editing, comment=None) is True
    package = origin.read("package.py")
    assert 'version = "0.0.1"' in package
    assert "<name>" not in package and "<description>" not in package


@pytest.mark.parametrize(
    "failing, message",
    [("hotl", "HDA expansion"), ("rez-release", "rez-release didn't complete")],
)
def test_rez_release_command_failure(rez_manager, editing, commands, failing, message):
    commands.failing = [failing]
    with pytest.raises(RuntimeError, match=message):
        rez_release(editing)


def test_rez_release_missing_package(rez_manager, editing, commands):
    commands.packages_root = None
    with pytest.raises(RuntimeError, match="Error when verifying the release"):
        rez_release(editing)


@pytest.mark.parametrize(
    "contents, message",
    [
        ('version = "1.0.0" "2.0.0"\n', "Invalid package.py"),
        ('name = "my_repo"\n', "Couldn't find version"),
    ],
)
def test_rez_version_from_package_errors(rez_manager, tmp_path, contents, message):
    plugin = pluginutils.get_release_plugin("RezRelease")
    package_path = tmp_path / "package.py"
    package_path.write_text(contents)
    with patch.object(plugin, "package_py_path", return_value=str(package_path)):
        with pytest.raises(RuntimeError, match=message):
            plugin.version_from_package()


@pytest.mark.xfail(
    strict=True,
    reason="RezRelease reports success without changes, see issue #43",
    raises=AssertionError,
)
def test_rez_release_without_changes(rez_manager, editing, commands):
    commands.contents = "old"
    assert not rez_release(editing)
