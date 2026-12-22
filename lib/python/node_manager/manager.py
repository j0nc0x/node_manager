#!/usr/bin/env python

"""Houdini Node Manager."""

import getpass
import logging
import os
import time

from tempfile import mkdtemp

import hou

from node_manager import config
from node_manager import utils
from node_manager.nodetypename import NodeTypeName
from node_manager.utils import (
    callbackutils,
    definitionutils,
    nodeutils,
    pluginutils,
)

if hou.isUIAvailable():
    from hdefereval import do_work_in_background_thread
else:
    do_work_in_background_thread = None

logger = logging.getLogger(__name__)


class NodeManager(object):
    """Main Node Manager Class."""

    instance = None
    config = config.node_manager_config
    publish_node = None

    @classmethod
    def init(cls):
        """
        Initialise the HDAManager if it isn't already initialised, storing the instance in the class.

        Returns:
            (HDAManager): The HDAManager instance.
        """
        if cls.instance is None:
            start = time.time()
            cls.instance = cls()
            cls.instance.stats["init"] = time.time() - start
        return cls.instance

    def __init__(self):
        """Initialise the NodeManager class."""
        logger.info("Initialising Node Manager")

        self.node_repos = {}

        # Define which plugins to use.
        self.discover_plugin = self.config.get("discover_plugin")
        self.load_plugin = self.config.get("load_plugin")
        self.edit_plugin = self.config.get("edit_plugin")
        self.validate_plugin = self.config.get("validate_plugin")
        self.release_plugin = self.config.get("release_plugin")

        self.stats = {}

    def load(self):
        """Load the Node Manager."""
        self._plugins = pluginutils.import_plugins()

        self.context = {}
        self.context["manager_temp_dir"] = mkdtemp(prefix="node-manager-")
        self.context["manager_base_dir"] = self.get_base_dir()
        self.context["manager_edit_dir"] = self.get_edit_dir()
        self.context["manager_module_root"] = os.path.dirname(os.path.abspath(__file__))
        self.releases = list()
        self.node_repos = self.initialise_repos()
        start = time.time()
        self.load_all()
        self.stats["load_hdas"] = time.time() - start

    def initialise_repos(self):
        """Initialise the NodeRepos.

        Returns:
            list(NodeRepo): A list of NodeRepo objects.

        Raises:
            RuntimeError: Couldn't find Node Manager Discover Plugin.
        """
        discover_plugin = pluginutils.get_discover_plugin(
            self.discover_plugin,
        )
        if not discover_plugin:
            raise RuntimeError("Couldn't find Node Manager Discover Plugin.")

        return discover_plugin.discover()

    def get_base_dir(self):
        """Get the base directory for the Node Manager from the
        NODE_MANAGER_BASE env var.

        Returns:
            str: The base directory for the Node Manager.
        """
        base_dir = os.getenv("NODE_MANAGER_BASE")
        if not base_dir:
            base_dir = self.context.get("manager_temp_dir")
            os.environ["NODE_MANAGER_BASE"] = self.context.get("manager_temp_dir")
        return base_dir

    def get_edit_dir(self, create_on_disk=True):
        """Get the edit directory for the Node Manager.

        Args:
            create_on_disk(bool): Should the directory be created on disk if
                it doesn't exist?

        Returns:
            str: The edit directory for the Node Manager.
        """
        edit_dir = os.path.join(
            self.context.get("manager_base_dir"), "edit", getpass.getuser()
        )
        if create_on_disk:
            os.makedirs(edit_dir, exist_ok=True)
        return edit_dir

    def git_dir(self):
        """Get the git directory for the Node Manager.

        Returns:
            str: The git directory for the Node Manager.
        """
        return os.path.join(self.context.get("manager_temp_dir"), "git")

    def load_all(self, force=False):
        """Load all node definitions from the repositories."""
        for repo_name in self.node_repos:
            node_repo = self.node_repos.get(repo_name)
            node_repo.initialise_repo()
            node_repo.load_nodes(force=force)

        # Also load any definitions in the edit directory
        for node_definition_file in os.listdir(self.context.get("manager_edit_dir")):
            if node_definition_file.endswith(".hda"):
                node_definition_path = os.path.join(
                    self.context.get("manager_edit_dir"), node_definition_file
                )
                hou.hda.installFile(
                    node_definition_path,
                    oplibraries_file="Scanned Asset Library Directories",
                    force_use_assets=True,
                )
                logger.debug(
                    "Installed from Node Manager edit directory: {path}".format(
                        path=node_definition_path
                    )
                )

    def is_node_manager_node(self, current_node, compare_path=True):
        """Check if the given node is a Node Manager node.

        Args:
            current_node(hou.Node): The node to check.
            compare_path(bool, optional): Should the node path be used as an additional check?

        Returns:
            (bool): Is the node a Node Manager node?
        """
        # We can reject nodes straight away if they are not digital assets.
        if not nodeutils.is_digital_asset(
            current_node.path(),
            include_hidden=self.config.get("include_all_hdas", False)
        ):
            return False

        definition = nodeutils.definition_from_node(current_node.path())
        if not definition:
            raise RuntimeError(
                "Couldn't find definition for {node}".format(node=current_node)
            )

        nodetypeversion = self.nodetypeversion_from_definition(definition)
        logger.debug(
            "Nodetypeversion: {nodetypeversion}".format(nodetypeversion=nodetypeversion)
        )
        if not nodetypeversion:
            logger.debug("{node} is not a Node Manager node.".format(node=current_node))
            return False

        # If we are not comparing the library file path then we can consider this a match
        if not compare_path:
            logger.debug("{node} is a Node Manager node.".format(node=current_node))
            return True

        # Otherwise lets compare the definition paths on disk
        matched_definitions = [
            version
            for version in nodetypeversion
            if version.definition.libraryFilePath() == definition.libraryFilePath()
        ]
        if matched_definitions:
            logger.debug("{node} is a Node Manager node.".format(node=current_node))
            return True
        else:
            logger.debug("{node} is not a Node Manager node.".format(node=current_node))
            return False

    def nodetypeversion_from_definition(self, definition):
        """
        Retrieve the nodetypeversion for the given definition.

        Args:
            definition(hou.HDADefinition): The definition to get the NodeTypeVersion
                for.

        Returns:
            node_manager.nodetypeversion.NodeTypeVersion: The nodetypeversion
        """
        nodetype = self.nodetype_from_definition(definition)
        if nodetype:
            version = NodeTypeName.from_definition(definition).version
            return nodetype.versions.get(version)

        return None

    def nodetype_from_definition(self, definition):
        """
        Retrieve the nodetype for the given definition.

        Args:
            definition(hou.HDADefinition): The HDA definition to use when
                looking up the Node Manager nodetype.

        Returns:
            node_manager.nodetype.NodeType: The nodetype for the given definition.
        """
        logger.debug(
            "Looking up NodeManager NodeType for {definition}".format(
                definition=definition.nodeTypeName(),
            )
        )
        repo = self.repo_from_definition(definition)
        logger.debug(
            "Repo {repo} found from definition {definition}".format(
                repo=repo,
                definition=definition.nodeTypeName(),
            )
        )

        if repo:
            try:
                index = NodeTypeName.from_definition(definition).index
            except ValueError as error:
                logger.warning(error)
                return None
            return repo.node_types.get(index)

        logger.debug(
            "No NodeManager NodeType found for {definition}".format(
                definition=definition.nodeTypeName(),
            )
        )
        return None

    def repo_from_definition(self, definition):
        """
        Retrieve the HDA repo the given definition belongs to.

        Args:
            definition(hou.HDADefinition): The definition to lookup the repo from.

        Returns:
            node_manager.repo.NodeRepo: The HDA repo instance for the given definition.
        """
        logger.debug(
            "Looking up Node Manager Repo from definition: {definition}".format(
                definition=definition.nodeTypeName(),
            )
        )
        path = definition.libraryFilePath()
        repo = self.repo_from_hda_file(path)
        if repo:
            logger.info("Found repo from HDA file: {repo}".format(repo=repo))
            return repo
        logger.debug(
            "No repo found for definition after lookup based on filename: {path}".format(
                path=path,
            )
        )

    def repo_from_hda_file(self, path):
        """
        Retrieve the HDA repo the given filepath.

        Args:
            path(str): The path to lookup the repo from.

        Returns:
            node_manager.repo.NodeRepo: The HDA repo instance for the given path.
        """
        logger.debug("Checking if {path} is in a repo.".format(path=path))
        for repo_name in self.node_repos:
            repo = self.node_repos.get(repo_name)
            logger.debug("Checking repo with path: {path}".format(path=repo.context))
            if path.startswith(repo.context.get("repo_load_path")):
                return repo
        return None

    def get_release_repo(self):
        """Get the release repository for the given node.

        Returns:
            node_manager.repo.NodeRepo: The release repository.

        Raises:
            NotImplementedError: Multiple repo support not currently implemented.
            RuntimeError: No repos found.
        """
        if len(self.node_repos) > 1:
            raise NotImplementedError(
                "Multiple repo support not currently implemented."
            )

        if self.node_repos:
            return next(iter(self.node_repos.values()))

        raise RuntimeError("No repos found.")

    def released_versions(self, node_type_name):
        """
        Get the versions of a node type that have been released.

        Args:
            node_type_name(node_manager.nodetypename.NodeTypeName): The name of the node
                type. Its version is ignored.

        Returns:
            (list): The versions, which includes None if there is an unversioned node.
        """
        versions = []
        for repo in self.node_repos.values():
            nodetype = repo.node_types.get(node_type_name.index)
            if nodetype:
                versions.extend(nodetype.released_versions())
        return versions

    def edit_definition(self, current_node, major=False, minor=False):
        """Make a definition editable.

        Copy to our edit_dir with a unique name, and then add to the HDA
        manager and install to the current session.

        Args:
            current_node(hou.Node): The node to make the definition editable
            for.
            major(bool): Should the edit be a major version?
            minor(bool): Should the edit be a minor version?
        """
        path = current_node.path()
        logger.debug(
            "Edit {node} (Major: {major}, Minor: {minor})".format(
                node=current_node,
                major=major,
                minor=minor,
            )
        )
        if major and minor:
            raise RuntimeError("Can't edit definition as both major and minor.")

        edit_plugin = pluginutils.get_edit_plugin(self.edit_plugin)
        if not edit_plugin:
            raise RuntimeError("Couldn't find Node Manager Edit Plugin.")

        edit_plugin.edit_definition(current_node, major=major, minor=minor)

        # Force node callback to run
        callbackutils.node_changed(nodeutils.node_at_path(path))

    def discard_definition(self, current_node):
        """
        Discard a definition being edited by the Node manager.

        Args:
            current_node(hou.Node): The node we are attempting to discard.

        Raises:
            RuntimeError: Cant discard from read-only HDA repo.
        """
        if not self.is_node_manager_node(current_node):
            definition = nodeutils.definition_from_node(current_node.path())
            definition_path = definition.libraryFilePath()
            try:
                # Nothing should be discarded unless there is a backup
                definitionutils.backup_file(definition_path)

                # Match the current definition to discard any unsaved changes.
                current_node.matchCurrentDefinition()

                # Uninstall the definition
                definitionutils.remove_definition_file(definition_path)
            except OSError as error:
                utils.display_message(
                    "{path} couldn't be moved to a backup, so it hasn't been discarded.\n"
                    "{error}".format(path=definition_path, error=error),
                    severity=hou.severityType.Error,
                    title="Node Manager: Discard Definition",
                )
                return

            # Force node callback to run
            callbackutils.node_changed(current_node)
        else:
            raise RuntimeError("Can't discard definition from NodeManager HDA repo.")

    def prepare_publish(self, current_node):
        """
        Prepare a HDA publish using Pyblish.

        Args:
            current_node(hou.Node): The node we are attempting to publish from.
        """
        validate_plugin = pluginutils.get_validate_plugin(self.validate_plugin)
        if not validate_plugin:
            raise RuntimeError("Couldn't find Node Manager Validate Plugin.")

        if not validate_plugin.validate(current_node):
            logger.warning("Node is not ready to release.")
            return

    def can_release(self, definition):
        """
        Check that the name of the given definition allows it to be released.

        The user is told about any problem.

        Args:
            definition(hou.HDADefinition): The definition to check.

        Returns:
            (bool): Can the definition be released?
        """
        message = None
        try:
            node_type_name = NodeTypeName.from_definition(definition)
        except ValueError as error:
            message = "This node can't be published. {error}".format(error=error)
        else:
            if not node_type_name.version and not self.config.get(
                "allow_unversioned_releases", False
            ):
                suggested = node_type_name.bump_major(
                    self.released_versions(node_type_name)
                )
                message = (
                    "{name} can't be published because it doesn't have a version. Save "
                    "it with one using Houdini's digital asset controls, for example as "
                    "{suggested}.".format(name=node_type_name, suggested=suggested)
                )

        if message:
            utils.display_message(
                message,
                severity=hou.severityType.Warning,
                title="Node Manager: Publish Node",
            )
            return False
        return True

    def publish_definition(self, current_node):
        """
        Publish the definition of the given node.

        Args:
            current_node(hou.Node): The node to publish the definition for.
        """
        path = current_node.path()

        definition = nodeutils.definition_from_node(path)
        if not self.can_release(definition):
            return

        # The node switches to the released definition during the release, so keep track of
        # the file that was being edited.
        edited_path = definition.libraryFilePath()

        result = hou.ui.readInput(
            "Please enter a release comment for this node publish:",
            buttons=("Publish", "Cancel"),
            title="Node Manager: Publish Node",
        )
        if not result or result[0] == 1:
            logger.info("HDA Release cancelled by user.")
            return

        release_comment = None
        if result and result[1]:
            release_comment = result[1]

        release_plugin = pluginutils.get_release_plugin(self.release_plugin)
        if not release_plugin:
            raise RuntimeError("Couldn't find Node Manager Release Plugin.")

        success = release_plugin.release(current_node, release_comment=release_comment)

        if success:
            # Force the newly released definition to be loaded
            self.load_all(force=True)

            # Remove the editable definition
            error = self._remove_edited_file(edited_path)
            callbackutils.node_changed(nodeutils.node_at_path(path))

            # Success
            if error:
                utils.display_message(
                    "HDA release successful, but the edited file couldn't be moved "
                    "to a backup and is still at {path}.\n{error}".format(
                        path=edited_path, error=error
                    ),
                    severity=hou.severityType.Warning,
                    title="Node Manager: Publish HDA",
                )
            else:
                utils.display_message(
                    "HDA release successful!", title="Node Manager: Publish HDA"
                )
        else:
            utils.display_message(
                "Nothing was released. This can happen when the node hasn't changed "
                "since it was last released, and the log may have more details.\n"
                "The edited file is still at {path}.".format(path=edited_path),
                severity=hou.severityType.Warning,
                title="Node Manager: Publish HDA",
            )

    def _remove_edited_file(self, path):
        """
        Back up and remove a file that has now been released.

        The file is always uninstalled, so that the released definition is used.

        Args:
            path(str): The path to the file that was edited.

        Returns:
            (OSError): The reason the file couldn't be removed, otherwise None.
        """
        if not os.path.exists(path):
            logger.debug("Already removed by the release: {path}".format(path=path))
            return None

        try:
            definitionutils.backup_file(path)
            definitionutils.remove_definition_file(path)
        except OSError as error:
            hou.hda.uninstallFile(path)
            return error
        return None


def null_decorator(function):
    """A decorator that does nothing.

    Args:
        function(function): The function to decorate.
    """
    pass


def deferred_decorator(callback_returning_decorator):
    """Borrowing from SideFX: $HFS/houdini/python3.9libs/sas/localassets.py
    This decorator defers another decorator from being called until the
    decorated function is actually called.

    Args:
        callback_returning_decorator(function): A function that returns the
            decorator to be used to decorate the function.

    Returns:
        function: The decorated function.
    """
    # We can't use the nonlocal keyword until Python 3, so use a mutable
    # object to let inner functions modify items local to the closure's
    # scope.
    if callback_returning_decorator() is None:
        return null_decorator

    closure_vars = {"decorated_function": None}

    def new_decorator(function):
        def wrapper(*args, **kwargs):
            decorated_function = closure_vars["decorated_function"]
            if decorated_function is None:
                # This is the first time the decorated function has been
                # called, so compute the actual decorated function and cache
                # it.
                decorator = callback_returning_decorator()
                decorated_function = decorator(function)
                closure_vars["decorated_function"] = decorated_function

            # Call the actual decorated function.
            return decorated_function(*args, **kwargs)

        return wrapper

    return new_decorator


@deferred_decorator(lambda: do_work_in_background_thread)
def initialise_in_background():
    """Initialise the Node Manager in the Houdini background thread."""
    logger.debug("Beginning initialisation using background thread.")
    yield
    manager_instance = NodeManager.init()
    manager_instance.load()
    yield
    logger.debug("Initialisation complete.")


def initialise_in_foreground():
    """Initialise the Node Manager in the Houdini main thread."""
    logger.debug("Beginning initialisation using main thread.")
    manager_instance = NodeManager.init()
    manager_instance.load()


def initialise_node_manager():
    """Initialise the Node Manager."""
    logger.debug("Initialising Node Manager.")
    background = config.node_manager_config.get("background") and hou.isUIAvailable()
    if background and not do_work_in_background_thread:
        logger.warning(
            "Attempted to use background thread but UI not available, "
            "reverting to main thread."
        )
    if background and do_work_in_background_thread:
        initialise_in_background()
    else:
        initialise_in_foreground()
