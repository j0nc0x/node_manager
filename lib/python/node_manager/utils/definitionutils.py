#!/usr/bin/env python

"""Node manager utils."""

import logging
import os
import shutil
import time

import hou

from node_manager.nodetypename import NodeTypeName


logger = logging.getLogger(__name__)


def embedded_definition(definition):
    """
    Determine if the given hou.HDADefinition is embedded.

    Args:
        definition(hou.HDADefinition): The definition to check.

    Returns:
        (bool): Is the definition embedded.
    """
    if definition.libraryFilePath() == "Embedded":
        return True

    return False


def _remove_path(path):
    """Remove the given file, or directory if the definition is expanded."""
    if os.path.isdir(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


def backup_file(path, backup_dir=None):
    """Copy a definition file to a backup directory.

    The current time is included in the name of the backup, and an existing backup is
    never overwritten.

    Args:
        path(str): The path to the definition file.
        backup_dir(:obj:`str`,optional): The directory to keep the backup in. By default
            this is a backup directory alongside the file.

    Returns:
        (str): The path to the backup.

    Raises:
        OSError: The backup couldn't be made.
    """
    directory, file_name = os.path.split(path)
    backup_dir = backup_dir or os.path.join(directory, "backup")
    os.makedirs(backup_dir, exist_ok=True)

    name, extension = os.path.splitext(file_name)
    name = "{name}.{time}".format(name=name, time=time.strftime("%Y%m%d-%H%M%S"))
    backup_path = os.path.join(backup_dir, name + extension)
    count = 1
    while os.path.exists(backup_path):
        count += 1
        backup_path = os.path.join(
            backup_dir,
            "{name}-{count}{extension}".format(
                name=name, count=count, extension=extension
            ),
        )

    try:
        if os.path.isdir(path):
            shutil.copytree(path, backup_path)
        else:
            shutil.copy2(path, backup_path)
    except OSError:
        # Don't leave part of a backup behind
        if os.path.exists(backup_path):
            _remove_path(backup_path)
        raise

    logger.debug("{path} backed up to {backup}".format(path=path, backup=backup_path))
    return backup_path


def save_definition(node):
    """Save the contents of an unlocked node to its definition, and lock the node.

    The node is only locked once the save has worked, as locking it resets its contents
    to match the definition.

    Args:
        node(hou.Node): The node to save.

    Raises:
        OSError: The definition file is read-only.
        hou.Error: Houdini couldn't save the definition.
    """
    definition = node.type().definition()
    path = definition.libraryFilePath()
    # Houdini doesn't document what happens here, so never rely on it raising an error
    if not embedded_definition(definition) and not os.access(path, os.W_OK):
        raise PermissionError("{path} is read-only.".format(path=path))

    definition.updateFromNode(node)
    node.matchCurrentDefinition()
    logger.debug("Saved {node} to {path}".format(node=node.path(), path=path))


def remove_definition_file(path):
    """Uninstall a definition file from the current Houdini session and delete it.

    Args:
        path(str): The path to the definition file.

    Raises:
        OSError: The file couldn't be deleted, and has been installed again.
    """
    hou.hda.uninstallFile(path)
    try:
        _remove_path(path)
    except OSError:
        hou.hda.installFile(
            path,
            oplibraries_file="Scanned Asset Library Directories",
            force_use_assets=True,
        )
        raise


def uninstall_definition(definition):
    """Uninstall the given definition from the current Houdini session.

    The .hda file is moved to a backup directory alongside it. Nothing is uninstalled
    unless the backup was successful.

    Args:
        definition(hou.HDADefinition): The HDA definition to uninstall.

    Raises:
        OSError: The file couldn't be backed up or deleted.
    """
    # NOTE: Maybe error check here whether the node is a Node Manager node or not?
    path = definition.libraryFilePath()
    backup_file(path)
    remove_definition_file(path)


def cleanup_embedded_definitions(nodetype):
    """
    Cleanup any embedded definition found for the given nodetype.

    Args:
        nodetype(hou.NodeType): The nodetype to clean-up any embedded defintions for.
    """
    for definition in nodetype.allInstalledDefinitions():
        if embedded_definition(definition) and not definition.isCurrent():
            definition.destroy()
            logger.debug(
                "Embedded definition removed for {name}.".format(
                    name=nodetype.name(),
                )
            )


def create_definition_copy(
    definition, edit_dir, namespace=None, name=None, version=None
):
    """Create a copy of a node definition.

    Update the nodeTypeName if required.

    Args:
        definition(hou.HDADefinition): The node definition to copy.
        namespace(:obj:`str`,optional): The node namespace to use for the copy.
        name(:obj:`str`,optional): The node name to use for the copy.
        version(:obj:`str`,optional): The node version to use for the copy.

    Returns:
        (str): The name of the copied node.
    """
    logger.debug(
        "Creating copy of definition {definition}".format(
            definition=definition.nodeTypeName(),
        )
    )
    logger.debug(
        "Updating namespace: {namespace}, name: {name}, version: {version}".format(
            namespace=namespace,
            name=name,
            version=version,
        )
    )
    # Write the HDA to the edit_dir
    components = {"namespace": namespace, "name": name, "version": version}
    components = {key: value for key, value in components.items() if value}
    node_type_name = NodeTypeName.from_definition(definition).replace(**components)
    editable_path = os.path.join(
        edit_dir,
        node_type_name.editable_hda_name(int(time.time())),
    )
    logger.debug("Editable path: {path}".format(path=editable_path))

    # See if we are updating the NodeTypeName
    if components:
        new_name = str(node_type_name)
        logger.debug("Using new name: {new_name}".format(new_name=new_name))
    else:
        new_name = None

    definition.copyToHDAFile(editable_path, new_name=new_name)
    logger.debug("Definition saved to {path}".format(path=editable_path))

    # Install the newly written HDA
    hou.hda.installFile(
        editable_path,
        oplibraries_file="Scanned Asset Library Directories",
        force_use_assets=True,
    )

    return new_name
