#!/usr/bin/env python

"""Node manager node type."""

import logging

from node_manager import nodetypeversion
from node_manager.nodetypename import NodeTypeName, version_rank
from node_manager.utils import definitionutils


logger = logging.getLogger(__name__)


class NodeType(object):
    """NodeType - Details about Houdini NodeTypes.

    This includes a record of all available versions along with those currently loaded.
    """

    def __init__(
        self,
        manager,
        name,
        namespace,
    ):
        """
        Initialise the NodeType class.

        Args:
            manager(NodeManager): The instance of the running Node manager.
            name(str): The name of the node type.
            namespace(str): The namespace of the node type.
        """
        self.manager = manager
        self.name = name
        self.namespace = namespace
        self.versions = dict()
        logger.info(
            "Initialised NodeType: {name}".format(
                name=self.get_name(),
            )
        )

    def get_name(self, include_namespace=True):
        """
        Get the name of the node type.

        Args:
            include_namespace(:obj:`bool`,optional): Include the namespace in the name.

        Returns:
            (str): The name of the node type.
        """
        if include_namespace and self.namespace:
            return "{namespace}::{name}".format(
                namespace=self.namespace, name=self.name
            )
        else:
            return self.name

    def add_version(self, version, definition, hidden=False):
        """
        Add a new NodeType version to the manager.

        Args:
            version(str): The version to add the definition under, or None if the node is
                unversioned.
            definition(hou.HDADefinition): The definition to add.
            hidden(bool, optional): Should the definition be hidden?
        """
        logger.info(
            f"Adding version {version} for {self.get_name()}"
            f"{' <hidden>' if hidden else ''}"
        )
        install = True
        path = definition.libraryFilePath()

        node_type_version = nodetypeversion.NodeTypeVersion(
            path,
            definition=definition,
            install=install,
            hidden=hidden,
        )

        if self.versions.get(version):
            self.versions[version].append(node_type_version)
        else:
            self.versions[version] = [node_type_version]

    def remove_version(self, definition):
        """
        Remove the NodeTypeVersion for the given definition.

        Args:
            definition(hou.HDADefinition): The definition to remove the version for.

        Raises:
            RuntimeError: The version couldn't be removed.
        """
        path = definition.libraryFilePath()
        version = NodeTypeName.from_definition(definition).version

        # Get a list of nodetype definitions for the given version
        version_definitions = self.get_version(version)
        index = 0
        for node_type_version in version_definitions:
            if path == node_type_version.path:
                self.remove_version_at_index(version, index)

                # Uninstall the .hda file
                definitionutils.uninstall_definition(
                    definition, backup_dir=self.manager.context.get("backup_dir")
                )
                logger.debug(
                    "Removed Version {version} from {nodetype}".format(
                        version=version, nodetype=self.name
                    )
                )
                return
            index += 1

        raise RuntimeError("Couldn't remove version for {path}".format(path=path))

    def remove_version_at_index(self, version, index):
        """
        Given a version and an index remove the associated NodeTypeVersion.

        Args:
            version(str): The version number to remove.
            index(int): The version index to remove.

        Raises:
            RuntimeError: Invalid version or index provided.
        """
        if not self.get_version(version):
            raise RuntimeError("Version not found: {version}".format(version=version))

        if not index < len(self.get_version(version)):
            raise RuntimeError("Invalid index: {index}".format(index=index))

        # Remove the NodeTypeVersion
        del self.get_version(version)[index]

    def get_version(self, version):
        """
        Get any NodeTypeVersions for the given version.

        Args:
            version(str): The version to get the NodeTypeVersions for.

        Returns:
            (list): A list of NodeTypeVersions for the given version.
        """
        if version in self.versions:
            return self.versions.get(version)

        logger.debug(
            "Version {version} for {name} doesn't exist.".format(
                version=version, name=self.name
            )
        )
        return list()

    def all_versions(self):
        """
        Get all the versions of the node type.

        Returns:
            (dict): A dictionary of all of the versions of the node type.
        """
        return self.versions

    def released_versions(self):
        """
        Get the versions of the node type that have a definition.

        Returns:
            (list): The versions, which includes None if there is an unversioned node.
        """
        return [version for version, definitions in self.versions.items() if definitions]

    def is_latest(self, version):
        """
        Check that the node type doesn't have a later version than the one given.

        Args:
            version(str): The version to check, or None for an unversioned node.

        Returns:
            (bool): Is this the latest version?
        """
        return all(
            version_rank(version) >= version_rank(released)
            for released in self.released_versions()
        )
