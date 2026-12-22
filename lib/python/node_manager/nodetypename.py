#!/usr/bin/env python

"""The identity of a node type: what it's called, and which version it is.

This is the only place that takes a node type name apart or puts one together. It doesn't
depend on Houdini.
"""

import dataclasses
import re
import time

from typing import Optional


VERSION_REGEX = re.compile(r"[0-9]+(\.[0-9]+)*")
SCOPE_REGEX = re.compile(r"[^/]+/[^/]+")


def version_rank(version):
    """Get a value that can be used to compare node versions.

    Trailing zeros are ignored, so 1.2 and 1.2.0 rank as equal. As in Houdini, not having
    a version ranks below everything else.

    Args:
        version(str): The node version, or None for an unversioned node.

    Returns:
        (tuple): The rank of the version.
    """
    if version is None:
        return (-1,)

    numbers = [int(number) for number in version.split(".")]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


def _major_minor(version):
    """Get the major and minor numbers of the given version."""
    numbers = [int(number) for number in version.split(".")]
    return numbers[0], numbers[1] if len(numbers) > 1 else 0


@dataclasses.dataclass(frozen=True)
class NodeTypeName(object):
    """NodeTypeName - The components of a Houdini node type name.

    The full name is formatted as [scope::][namespace::]name[::version]. The scope is the
    network that the node type is restricted to, ie. Sop/foreach.
    """

    category: str
    name: str
    namespace: Optional[str] = None
    version: Optional[str] = None
    scope: Optional[str] = None

    def __post_init__(self):
        """Check the components.

        Raises:
            ValueError: One of the components isn't valid.
        """
        for component in (self.name, self.namespace):
            if component is not None and (
                not component or "/" in component or "::" in component
            ):
                raise ValueError("Invalid node type name: {name}".format(name=self))
        if self.version is not None and not VERSION_REGEX.fullmatch(self.version):
            raise ValueError("Invalid node version: {name}".format(name=self))
        if self.scope is not None and not SCOPE_REGEX.fullmatch(self.scope):
            raise ValueError("Invalid node type scope: {name}".format(name=self))

    @classmethod
    def parse(cls, node_type_name, category):
        """Create a NodeTypeName from a full node type name.

        Args:
            node_type_name(str): The full node type name, ie. namespace::name::1.0.
            category(str): The name of the node type category, ie. Sop.

        Returns:
            (NodeTypeName): The node type name.

        Raises:
            ValueError: The name doesn't follow Houdini's naming rules.
        """
        components = node_type_name.split("::")
        scope = namespace = version = None
        if len(components) > 1 and "/" in components[0]:
            scope = components.pop(0)
        # Only a version is made of just digits and periods
        if len(components) > 1 and VERSION_REGEX.fullmatch(components[-1]):
            version = components.pop()
        if len(components) == 2:
            namespace = components.pop(0)
        if len(components) != 1:
            raise ValueError(
                "Invalid node type name: {name}".format(name=node_type_name)
            )

        return cls(category, components[0], namespace, version, scope)

    @classmethod
    def from_definition(cls, definition):
        """Create a NodeTypeName from a definition.

        Args:
            definition(hou.HDADefinition): The definition to get the name of.

        Returns:
            (NodeTypeName): The node type name.

        Raises:
            ValueError: The name doesn't follow Houdini's naming rules.
        """
        return cls.parse(
            definition.nodeTypeName(), definition.nodeTypeCategory().name()
        )

    def __str__(self):
        """Get the full node type name, as used by Houdini."""
        return self._join("::", self.scope, self.namespace, self.name, self.version)

    @staticmethod
    def _join(separator, *components):
        """Join the components, leaving out any that aren't set."""
        return separator.join(
            component for component in components if component is not None
        )

    @property
    def _file_scope(self):
        """The scope, in a form that can be used in file and branch names."""
        return self.scope.replace("/", "-") if self.scope else None

    @property
    def index(self):
        """The key for this node type, shared by all of its versions."""
        name = "{category}/{name}".format(category=self.category, name=self.name)
        return self._join("::", self.scope, self.namespace, name)

    @property
    def hda_name(self):
        """The name of the file or directory this node is released to."""
        name = self._join(
            ".", self._file_scope, self.namespace, self.name, self.version
        )
        return "{category}_{name}.hda".format(category=self.category, name=name)

    def editable_hda_name(self, timestamp):
        """Get the name of the file used to edit this node.

        Args:
            timestamp(int): The time to include, keeping the name unique.

        Returns:
            (str): The file name.
        """
        name = self._join(
            "_", self.category, self._file_scope, self.namespace, self.name
        )
        return "{name}.{timestamp}.hda".format(name=name, timestamp=timestamp)

    def release_branch(self, release_time):
        """Get the name of the git branch used to release this node.

        Args:
            release_time(time.struct_time): The time of the release.

        Returns:
            (str): The branch name.
        """
        return "release_{name}".format(
            name=self._join(
                "-",
                self.category,
                self._file_scope,
                self.namespace,
                self.name,
                self.version,
                time.strftime("%d-%m-%y-%H-%M-%S", release_time),
            )
        )

    def replace(self, **components):
        """Get a copy of this name with some of its components changed.

        Args:
            **components(str): The components to change.

        Returns:
            (NodeTypeName): The new name.

        Raises:
            ValueError: One of the new components isn't valid.
        """
        return dataclasses.replace(self, **components)

    def bump_major(self, existing):
        """Get this name with the next unused major version.

        Args:
            existing(list): The versions of this node type that already exist.

        Returns:
            (NodeTypeName): The new name.
        """
        used = {_major_minor(version)[0] for version in existing if version}
        base = self._bump_base(existing)
        if not base:
            return self.replace(version="1.0")

        major = _major_minor(base)[0] + 1
        while major in used:
            major += 1
        return self.replace(version="{major}.0".format(major=major))

    def bump_minor(self, existing):
        """Get this name with the next unused minor version.

        Args:
            existing(list): The versions of this node type that already exist.

        Returns:
            (NodeTypeName): The new name.
        """
        used = {_major_minor(version) for version in existing if version}
        base = self._bump_base(existing)
        if not base:
            return self.replace(version="1.0")

        major, minor = _major_minor(base)
        minor += 1
        while (major, minor) in used:
            minor += 1
        return self.replace(
            version="{major}.{minor}".format(major=major, minor=minor)
        )

    def _bump_base(self, existing):
        """Get the version to count up from.

        An unversioned node continues from the latest existing version. If there isn't one
        then there is nothing to count up from, and this will be the first version.
        """
        if self.version:
            return self.version
        return max(filter(None, existing), key=version_rank, default=None)

    def release_change(self, existing):
        """Get the kind of change that releasing this node would be.

        Args:
            existing(list): The versions of this node type that already exist.

        Returns:
            (str): patch if this version already exists, minor if another version with the
                same major version does, and otherwise major.
        """
        if self.version in existing:
            return "patch"
        if self.version and _major_minor(self.version)[0] in {
            _major_minor(version)[0] for version in existing if version
        }:
            return "minor"
        return "major"

    def matches(self, entry):
        """Check if this name is covered by the given entry.

        Args:
            entry(str): A node type name. Without a version it covers every version.

        Returns:
            (bool): Is this name covered by the entry?
        """
        try:
            other = self.parse(entry, self.category)
        except ValueError:
            return False
        return other.index == self.index and other.version in (None, self.version)
