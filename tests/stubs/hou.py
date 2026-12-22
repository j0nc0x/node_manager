"""Minimal stand-in for Houdini's hou module.

Only used when the real module can't be imported (see tests/conftest.py), so that the
tests can run without a Houdini licence. It has just enough for node_manager to be
imported. Anything a test relies on should be patched by that test.
"""


class Error(Exception):
    """Stand-in for hou.Error."""


class NotAvailable(Error):
    """Stand-in for hou.NotAvailable."""


class OperationFailed(Error):
    """Stand-in for hou.OperationFailed."""


class severityType(object):
    """Stand-in for hou.severityType."""

    Message = "Message"
    ImportantMessage = "ImportantMessage"
    Warning = "Warning"
    Error = "Error"
    Fatal = "Fatal"


class paneTabType(object):
    """Stand-in for hou.paneTabType."""

    NetworkEditor = "NetworkEditor"


class nodeFlag(object):
    """Stand-in for hou.nodeFlag."""

    DisplayComment = "DisplayComment"


class nodeTypeFilter(object):
    """Stand-in for hou.nodeTypeFilter."""

    NoFilter = "NoFilter"


def _unpatched(name):
    """Build a function that fails, so that an unpatched call is never missed."""

    def function(*args, **kwargs):
        raise NotImplementedError("hou.{name} must be patched.".format(name=name))

    return function


class hda(object):
    """Stand-in for the hou.hda module."""

    installFile = staticmethod(_unpatched("hda.installFile"))
    uninstallFile = staticmethod(_unpatched("hda.uninstallFile"))
    definitionsInFile = staticmethod(_unpatched("hda.definitionsInFile"))


node = _unpatched("node")
parm = _unpatched("parm")
root = _unpatched("root")


def isUIAvailable():
    """There is never a UI without Houdini."""
    return False


def isApprentice():
    """Behave like a commercial licence."""
    return False
