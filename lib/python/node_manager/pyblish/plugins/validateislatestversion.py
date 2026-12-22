#!/usr/bin/env python

"""Validate version."""

import pyblish.api

from node_manager import utils
from node_manager.nodetypename import NodeTypeName
from node_manager.utils import nodeutils


class ValidateIsLatestVersion(pyblish.api.InstancePlugin):
    """Pyblish plugin to validate if the collected node is the latest version."""

    order = pyblish.api.ValidatorOrder
    label = "Houdini HDA - Is latest version"
    families = ["node_manager"]

    def process(self, instance):
        """Pyblish process method.

        Args:
            instance(pyblish.plugin.Instance): The pyblish instance being processed.

        Raises:
            RuntimeError: Node unlocked or has unsaved changes.
        """
        node = instance.data["publish_node"]
        assert node, "No publish node found."

        definition = nodeutils.definition_from_node(node.path())
        nodetype = utils.get_manager().nodetype_from_definition(definition)
        if nodetype and not nodetype.is_latest(
            NodeTypeName.from_definition(definition).version
        ):
            raise RuntimeError(
                "{node} is not the latest version. Make sure to match the latest "
                "version or have a higher version then the lastest version before "
                "publishing.".format(node=node.type().name())
            )
