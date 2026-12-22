#!/usr/bin/env python

"""Default Validate Plugin."""

import logging

import hou

from node_manager import utils
from node_manager.utils import definitionutils
from node_manager.utils import nodeutils


logger = logging.getLogger(__name__)


class NodeManagerPlugin(object):
    """Default Validate Plugin."""

    name = "DefaultValidate"
    plugin_type = "validate"

    def __init__(self):
        """Initialise the DefaultValidate plugin."""
        self.manager = utils.get_manager()
        logger.debug("Initialise DefaultValidate.")

    def validate(self, current_node):
        """A very basic Houdini HDA validator.

        Args:
            current_node(hou.Node): The node to validate.        

        Returns:
            bool: True if the node is ready to release.
        """
        # Is the node a digital asset?
        if not nodeutils.is_digital_asset(current_node.path()):
            utils.display_message(
                "{path} can't be published because it isn't a digital asset that Node "
                "Manager looks after.".format(path=current_node.path()),
                severity=hou.severityType.Warning,
                title="Node Manager: Publish Node",
            )
            return False

        # Check the name first, so that nobody saves a node that can't be released
        definition = nodeutils.definition_from_node(current_node.path())
        if not self.manager.can_release(definition):
            return False

        # Is the node definition saved?
        if current_node.isEditable() and not self.save(current_node):
            return False

        logger.info("Node is ready to release.")

        # Run the publish
        self.manager.publish_definition(current_node)

    def save(self, current_node):
        """Offer to save and lock an unlocked node.

        Args:
            current_node(hou.Node): The unlocked node.

        Returns:
            bool: True if the node was saved.
        """
        choice = utils.display_message(
            "{path} is unlocked and may have unsaved changes. Save it to its definition "
            "and lock it before publishing?".format(path=current_node.path()),
            buttons=("Save and Continue", "Cancel"),
            severity=hou.severityType.Warning,
            close_choice=1,
            title="Node Manager: Publish Node",
        )
        # There is no choice without a UI, where nothing should be saved
        if choice != 0:
            logger.info("Publish cancelled, as the node is unlocked.")
            return False

        try:
            definitionutils.save_definition(current_node)
        except (hou.Error, OSError) as error:
            utils.display_message(
                "{path} couldn't be saved, so it hasn't been published. It is still "
                "unlocked with your changes.\n{error}".format(
                    path=current_node.path(), error=error
                ),
                severity=hou.severityType.Error,
                title="Node Manager: Publish Node",
            )
            return False
        return True
