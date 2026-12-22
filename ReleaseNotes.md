# Node Manager Release Notes

## Unreleased
### Features
#### Handle node names and versions in one place (https://github.com/j0nc0x/node_manager/issues/40)
- `NodeManager.edit_definition` no longer crashes when asked for a major or minor version. It uses the next unused `major.minor` version, and the first version of a node is always `1.0`. These edits aren't in the menu, where versions are still set using Houdini's digital asset controls.
- Nodes without a version can be edited. Releasing them is now blocked unless `allow_unversioned_releases` is set in the config, including any that have already been released.
- `namespace::name` is read as a node without a version, rather than one called `namespace`.
- Major version `1` is no longer confused with `10` when choosing the release version.
- The default release comment uses the node name rather than a file path.
#### Publish unlocked nodes (https://github.com/j0nc0x/node_manager/issues/39)
- Publishing an unlocked node offers to save and lock it, rather than stopping with only a log entry. The name and version are checked first.
- A message is shown when a node can't be saved, isn't a digital asset, or wasn't released.
### Bugfixes
#### Pyblish "Auto-fix" lost unsaved changes (https://github.com/j0nc0x/node_manager/issues/39)
- The action for an unlocked node is now "Save and lock". It saves the changes, where before it reset the node to its last saved definition.
#### Error when backing up definition on publish / discard (https://github.com/j0nc0x/node_manager/issues/33)
- Backups include the date and time in their name, and never replace an earlier backup.
- Nothing is discarded unless it could be backed up first.
- A problem backing up the edited file after a successful publish is shown as a warning.
- `DefaultRelease` no longer backs up the edited file twice, and names the backup of a replaced release after that release.
### Upgrading
- `ophide` entries must be full names, with or without a version. Entries that relied on matching part of a name need updating.
- Definitions with names that don't follow Houdini's rules (ie. `a::b::name::1.0` or `namespace::name::2a`) are skipped with a warning.
- Nodes without a namespace or version are now released as `Sop_name.hda` instead of `Sop_name.None.hda`. Delete any existing `.None.hda` files, otherwise both will be loaded.
- `definitionutils.uninstall_definition` no longer takes a `backup_dir`. Custom release plugins don't need to call it for the edited file, as this happens once the release has finished.
- Custom plugins need to replace the following with `node_manager.nodetypename.NodeTypeName`:
  - `utils.nodetypeutils`: `NodeTypeName.from_definition(definition)` or `NodeTypeName.parse(name, category)`.
  - `utils.node_type_index`: `NodeTypeName.index`.
  - `utils.expanded_hda_name`: `NodeTypeName.hda_name`.
  - `utils.editable_hda_path_from_components`: `NodeTypeName.editable_hda_name`.
  - `utils.release_branch_name`: `NodeTypeName.release_branch`.
  - `NodeManager.is_latest_version`: `NodeType.is_latest`.
  - `NodeManager.get_release_version`: `NodeTypeName.release_change` with `node_manager.releaseversion.next_release_version`.

## 0.4.0 (02/09/25)
### Features
#### Allow definitions to be hidden (https://github.com/j0nc0x/node_manager/issues/32)
- Standardise config loading across all Load plugins.
- Support ophide list in config files to define hidden node types.
- Hide node types rather than skip loading them.
- General tidy up of unused code.
#### Add Python-3.11 (https://github.com/j0nc0x/node_manager/issues/35)
- Added Python / Houdini version independent init.
- Call the above init from python3.11 / python3.9 pythonrc.

## 0.3.0 (25/03/24)
### Features
#### Add Pyblish Support (https://github.com/j0nc0x/node_manager/issues/18)
- Added validate plugins to handle validation workflow.
- `DefaultValidate` includes some very basic non-GUI based validation.
- `PyblishValidate` implements a Pyblish validation process along with a default set of validation plugins.
### Bugfixes
#### Tidy up logging messages for nodes with different namespaces (https://github.com/j0nc0x/node_manager/issues/16)
- Updating logger messages to be a bit more tidy.
#### Simplify Pyblish setup (https://github.com/j0nc0x/node_manager/issues/24)
- Simplify Pyblish setup by using Pyblish Lite instead of PyblishQML.
#### Include pyblish rez package and missing requirements (https://github.com/j0nc0x/node_manager/issues/27)
- Include missing package dependency.
- Include missing requirement docs.
#### Editable definition not cleaned up on release (https://github.com/j0nc0x/node_manager/issues/19)
- If not backup directory is configured use definition-dir/backup.
#### Decrease verbosity of Exclude paths log (https://github.com/j0nc0x/node_manager/issues/29)
- Make log less verbose.
#### Git / Rez Release Issues (https://github.com/j0nc0x/node_manager/issues/13)
- Use temp when cloning to avoid problems from previous release issues.

## 0.2.1 (02/02/24)
### Bugfixes
#### Logger message typo (https://github.com/j0nc0x/node_manager/issues/14)
- Correcting small typo in logger message.

## 0.2.0 (29/01/24)
### Features
#### Ignore SESI HDAs (https://github.com/j0nc0x/node_manager/issues/3)
- Ignore HDAs that reside inside the Houdini installation directory.
- Allow HDAs in other locations to be overriden by using either a config setting (`hda_exclude_path`) or an environment variable (`$NODE_MANAGER_HDA_EXCLUDE_PATH`).
- Allow all HDAs to be considered, including those excluded by the previous point by setting a config option (include_all_hdas).
### Bugfixes
#### Decrease logging verbosity - No NodeType found (https://github.com/j0nc0x/node_manager/issues/5)
- Switch `No NodeType found`. warning to debug to make it less annoying.
- Add more detail to `No NodeType found`. log message to make it more useful for debugging.
- General tidy up.
#### Discard Definition: Internal changes not reverted (https://github.com/j0nc0x/node_manager/issues/7)
- Make sure we match the current node to it's definition during the "Discard Definition" process in order that we also discard any unsaved changes.
#### Node Comment errors for locked HDAs (https://github.com/j0nc0x/node_manager/issues/9)
- Quick fix to stop an error relating to setting of node comments on nodes that live inside of a locked HDA.

## 0.1.0 (23/11/23)
- First release of NodeManager.
