#!/usr/bin/env python

"""The version of a whole repo, which goes up each time a node in it is released."""

from packaging.version import parse


def next_release_version(current, change):
    """Get the release version that follows the current one.

    Args:
        current(str): The current release version.
        change(str): The kind of change being released: major, minor or patch.

    Returns:
        (str): The next release version.

    Raises:
        ValueError: Unknown kind of change.
    """
    version = parse(current)
    if change == "major":
        numbers = (version.major + 1, 0, 0)
    elif change == "minor":
        numbers = (version.major, version.minor + 1, 0)
    elif change == "patch":
        numbers = (version.major, version.minor, version.micro + 1)
    else:
        raise ValueError("Unknown change: {change}".format(change=change))

    return ".".join(str(number) for number in numbers)
