# Node Manager

Tracks, edits and releases the digital assets (HDAs) that a studio uses in Houdini.

## Naming

**Node type name**:
The full name that identifies a node type within its category, made of an optional namespace, a name and an optional node version, such as `ns::box::1.2`.
_Avoid_: Definition name, HDA name

**Namespace**:
The optional first part of a node type name, which keeps nodes from different sources apart.

**Unversioned node**:
A node type whose name has no node version, such as `ns::box`. It ranks below every versioned node of the same name.

## Editing

**Working copy**:
The definition file an artist is changing, before it is released.
_Avoid_: Editable node, edit definition

**Unlocked node**:
A node in the scene whose contents can be changed separately from its definition. It may hold changes that haven't been saved to its working copy, and has to be saved and locked before it can be published.
_Avoid_: Unsaved node, editable node

**Backup**:
A dated copy of a working copy that was discarded or published, or of a release that was replaced. Backups are never overwritten.

## Versions

**Node version**:
The version inside a node type name, made only of digits and periods. Normally `major.minor`.
_Avoid_: HDA version, release version

**Release version**:
The version of a whole repo, which goes up each time any node in it is released. It is independent of every node version.
_Avoid_: Package version, node version

## Visibility

**Hidden node**:
A node that is loaded but not offered to artists. Listing a node type name without a version hides every version of it, and listing one with a version hides only that version.
_Avoid_: ophide, disabled node
