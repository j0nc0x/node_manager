#!/usr/bin/env python

"""Edit the node definition in a separate edit directory."""

import logging
import os

import hou

from node_manager import utils
from node_manager.nodetypename import NodeTypeName
from node_manager.utils import definitionutils
from node_manager.utils import nodeutils

logger = logging.getLogger(__name__)


class NodeManagerPlugin(object):
    """Default Edit Plugin."""

    name = "DefaultEdit"
    plugin_type = "edit"

    def __init__(self):
        """Initialise the plugin."""
        self.manager = utils.get_manager()

        logger.debug("Initialise DefaultEdit.")

    def edit_definition(self, current_node, major=False, minor=False):
        """Edit the definition of the given node.

        Args:
            current_node(hou.Node): The node to edit.
            major(bool): Whether to increment the major version.
            minor(bool): Whether to increment the minor version.
        """
        logger.debug(
            "Edit {node} (Major: {major}, Minor: {minor})".format(
                node=current_node,
                major=major,
                minor=minor,
            )
        )
        definition = nodeutils.definition_from_node(current_node.path())

        try:
            node_type_name = NodeTypeName.from_definition(definition)
        except ValueError as error:
            utils.display_message(
                "This node can't be edited. {error}".format(error=error),
                severity=hou.severityType.Warning,
                title="Warning",
            )
            return

        dialog_message = (
            "You are about to edit a hda that is not the lastest version, do "
            "you want to continue?"
        )

        nodetype = self.manager.nodetype_from_definition(definition)
        outdated = nodetype and not nodetype.is_latest(node_type_name.version)
        if outdated and utils.display_message(
            dialog_message, ("Ok", "Cancel"), title="Warning"
        ):
            logger.info("Making definition editable aborted by user.")
            return

        new_version = None
        if major or minor:
            existing = self.manager.released_versions(node_type_name)
            if major:
                new_version = node_type_name.bump_major(existing).version
            else:
                new_version = node_type_name.bump_minor(existing).version
            logger.debug(
                "Editable node will be created with new version {version}".format(
                    version=new_version,
                )
            )

        # First determine if we can work where the node is currently located
        manager_node = self.manager.is_node_manager_node(current_node)
        node_editable = os.access(definition.libraryFilePath(), os.W_OK)
        directory_editable = os.access(
            os.path.dirname(definition.libraryFilePath()), os.W_OK
        )
        if (
            manager_node == False
            and node_editable == True
            and directory_editable == True
        ):
            # We can edit this definition in its current location, no need to make a copy
            logger.info("Node editable in its current location on disk.")
            edit_directory = os.path.dirname(definition.libraryFilePath())
        else:
            edit_directory = self.manager.context.get("manager_edit_dir")

        # Copy and install definition modifying the nodetypename
        updated_node_type_name = definitionutils.create_definition_copy(
            definition,
            edit_directory,
            version=new_version,
        )
        logger.debug(
            "Updated node type name: {name}".format(
                name=updated_node_type_name,
            )
        )

        if updated_node_type_name:
            # Update the node in the scene
            logger.debug(
                "Updating {node} to {name}".format(
                    node=current_node,
                    name=updated_node_type_name,
                )
            )
            current_node.changeNodeType(updated_node_type_name)

        # Clean up the old definition  if it wasn't part of repo
        definition_path = definition.libraryFilePath()
        repo = self.manager.repo_from_hda_file(definition_path)
        if not repo:
            logger.debug("Unistalling {path}".format(path=definition_path))
            hou.hda.uninstallFile(definition.libraryFilePath())
