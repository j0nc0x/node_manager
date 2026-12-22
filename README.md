# Node Manager
Manage and track Houdini HDAs (and in the future, Nuke Gizmos/Snippets).

## Design
Key design factors include:
- Should feel like the user is just referencing node definitions from a directory on disk. Minimise extra steps.
- All node changes tracked through source control.
- Use standard UIs and workflows where possible.

Further design considerations [here](docs/design.md).

## Requirements
General Requirements:
- `packaging`: https://pypi.org/project/packaging/

For Git/Rez Load/Release:
- `GitPython`: https://pypi.org/project/GitPython/

For Rez Load/Release:
- `rez`: https://github.com/AcademySoftwareFoundation/rez

For Pyblish Validation:
- `pyblish lite`: https://github.com/pyblish/pyblish-lite
- `pyblish base`: https://github.com/pyblish/pyblish-base

## Install NodeManager
### Rez
The preferred installation method is through [rez](https://github.com/AcademySoftwareFoundation/rez). In order to deploy with rez:
- Clone this repository.
- Make any site specific updates to the `package.py`.
- Configure `NodeManager` using the config (see below).
- Build using `rez-build -i` and/or release using `rez-release`.

### Non-rez installation
Using rez for deployment is recommended, but the following steps can be used to install without rez:
- Clone this repository.
- Configure `NodeManager` using the config (see below).
- Update your environment with the following PATHS referencing `NodeManager` in the location we cloned it to:
  - `HOUDINI_MENU_PATH`: `<NODE_MANAGER_ROOT>/dcc/houdini/menu`.
  - `HOUDINI_PATH`: `<NODE_MANAGER_ROOT>/dcc/houdini`.
  - `PYTHONPATH`: `<NODE_MANAGER_ROOT>/lib/python`.
  
  It is likely you will want to append these paths if they alredy exist.

## Configure NodeManager
### Config File
Currently the method for configuring NodeManager is to edit the config file that is located at `<NODE_MANAGER>/lib/python/config.py`. This is currently a very low-tech solution, but allows the `node_manager_config` dictionary to be set which can be used to reflect various aspects of `NodeManager`.

Config options currently supported:
- `background (bool)`: Should the HDAs be loaded in the background thread.
- `discover_plugin (str)`: The name of the discover plugin to use. If unset use `DefaultDiscover`.
- `load_plugin (str)`: The name of the load plugin to use. If unset use `DefaultLoad`.
- `validate_plugin (str)`: The name of the validate plugin to use. If unset use `DefaultValidate`.
- `release_plugin (str)`: The name of the release plugin to use. If unset us `DefaultRelease`.
- `rez_packages_root (str)`: The main path to where rez packages are released.
- `rez_package_name (str)`: The name of the rez package used by `NodeManager`.
- `hda_exclude_path (list(str))`: A list of paths which will be ignored by `NodeManager` when identifying definitions it can work with. Note: this can also be set using the `$NODE_MANAGER_HDA_EXCLUDE_PATH` environment variable.
- `include_all_hdas (bool)`: Should the NodeManager consider all HDAs, including those excluded because they are part of the SESI installation or are excluded via either of the previous methods.
- `allow_unversioned_releases (bool)`: Can nodes without a version in their name (ie. `namespace::name`) be released? Defaults to `False`, where the node must first be saved with a version using Houdini's digital asset controls.

### Repo Config
Each repo can include a `config.json`, which supports the following option:
- `ophide (list(str))`: The node types to hide. These must be full names: `namespace::name` hides every version of a node, and `namespace::name::1.0` hides only that version. Nodes without a namespace are listed by name alone.

### Node Names
Node names follow Houdini's rules: `namespace::name::version`, where the namespace and version are optional and a version contains only digits and periods. Definitions with any other name are skipped with a warning when loading.

### Environment Variables
Some elements of the NodeManager can be configured by setting environment variables.

Currently supported variables are:
- `$NODE_MANAGER_HDA_EXCLUDE_PATH`: A `os.pathsep` separated list of paths which will be ignored by `NodeManager` when identifying definitions it can work with. Note: this can also be set using the `$NODE_MANAGER_HDA_EXCLUDE_PATH` environment variable.

### Plugin System
Node Manager supports a plugin system which can be used to configure the behaviour at different points of the workflow. The current stages where plugins operate are detailed below.

#### Discover Plugins
Discover plugins allow us to customise the way that Node Manager can find the various definition repositories that will be used to load node definitions. It then creates `NodeManager.Repo` objects based on these.

- `DefaultDiscover`: The default discover plugin. This looks for a comma-separated list of repo paths from the `NODE_MANAGER_REPOS` environment variable.

#### Edit Plugins
Edit plugins allow customisation of the way that a definition can be placed into an editable state.

- `DefaultEdit`: If the definition can be edited in it's current location leave it there, otherwise move it to the pre-defined edit directory.

#### Load Plugins
Load plugins allow us to customise the way that a Node Manager Repo loads it's definitions.

- `DefaultLoad`: Load all node definitions found in the repository path, installing the definitions into the current session and tracking them through `NodeManager`.
- `GitLoad`: Clone the Git Repository and then expand the Node Definitions found there into the temp directory. Install the definitions into the current session and keep track of them with the `NodeManager`.
- `RezLoad`: Load all node definitions found in the repository path (which should be a rez package).

#### Validate Plugins
Validation plugins allow customisation of how a definition is validated during the release.

- `DefaultValidate`: A very simple non-UI based validation covering only very basic criteria (ie. are we trying to release a HDA, and can its name be released). If the node is unlocked it offers to save and lock it first.
- `PyblishValidate`: An itegration with Pyblish allowing that to be used for validation purposes. Some basic Pyblish validation plugins are included, and these can easily be added to and extended.

#### Release Plugins
Release plugins allow customisation of the way changed node definitions can be published.

- `DefaultRelease`: Disk based release, where the node definition file is moved back to the repo it was loaded from. After completion the definition being used in the current session is switched to use the new version.
- `GitRelease`: The node definition is expanded to disk and then pushed to source control for the repo it was loaded from. After completion the defintion used in the current session is switched to use the newly commited version.
- `RezRelease`: The node definition is expanded and pushed to source control as with `GitRelease`. Following this the associated rez package is released, and the newly released HDA from there is updated in the current session.

## Tests
The tests run through `hython` when building with `rez-build -i` or releasing with `rez-release`. They can also be run at any time using `rez-test node_manager`.

Houdini isn't required to run most of the tests. Without it a minimal stand-in for the `hou` module is used (see `tests/stubs`), and any test marked with `houdini` is skipped. This is how they run on pull requests:
```
python -m pip install -r tests/requirements.txt
python -m coverage run -m pytest
python -m coverage report
```

Known bugs are covered by tests marked with `xfail`. These start to fail once the bug is fixed, at which point the marker should be removed.
