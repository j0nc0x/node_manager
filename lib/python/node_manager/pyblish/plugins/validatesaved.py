#!/usr/bin/env python

"""Validate definition is saved."""

import pyblish.api

from node_manager.pyblish.autofix import AutoFixAction
from node_manager.utils import definitionutils


class SaveAction(AutoFixAction):
    """Save and lock every node that failed."""

    label = "Save and lock"


class ValidateSaved(pyblish.api.InstancePlugin):
    """Validate if the collected node's definition is saved and ready to publish."""

    order = pyblish.api.ValidatorOrder
    label = "Houdini HDA - Saved"
    families = ["node_manager"]
    actions = [SaveAction]

    def process(self, instance):
        """Pyblish process method.

        Args:
            instance(pyblish.plugin.Instance): The pyblish instance being processed.

        Raises:
            RuntimeError: Node unlocked or has unsaved changes.
        """
        node = instance.data["publish_node"]
        assert node, "No publish node found."

        self.log.info("Validating {node} is saved.".format(node=node))
        if node.isEditable():
            raise RuntimeError(
                "Node is currently unlocked and may have unsaved changes. Save and lock "
                "it before publishing."
            )
        if not node.matchesCurrentDefinition():
            raise RuntimeError("Node has unsaved changes.")

    @staticmethod
    def auto_fix(instance, action):
        """Save the node to its definition and lock it.

        Args:
            instance(hou.Node): The Houdini node instances we are validating.
            action: The pyblish action taking place.
        """
        node = instance.data["publish_node"]
        definitionutils.save_definition(node)
