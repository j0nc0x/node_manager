import dataclasses
import os
import time

import hou
import pytest

from node_manager.nodetypename import NodeTypeName, version_rank
from node_manager.releaseversion import next_release_version


def parse(name):
    return NodeTypeName.parse(name, "Sop")


@pytest.mark.parametrize(
    "full_name, scope, namespace, name, version, index, hda_name",
    [
        ("box", None, None, "box", None, "Sop/box", "Sop_box.hda"),
        ("box::2.0", None, None, "box", "2.0", "Sop/box", "Sop_box.2.0.hda"),
        ("ns::box", None, "ns", "box", None, "ns::Sop/box", "Sop_ns.box.hda"),
        ("ns::box::1", None, "ns", "box", "1", "ns::Sop/box", "Sop_ns.box.1.hda"),
        (
            "org.ns::box::1.2.3", None, "org.ns", "box", "1.2.3",
            "org.ns::Sop/box", "Sop_org.ns.box.1.2.3.hda",
        ),
        (
            "Sop/foreach::box", "Sop/foreach", None, "box", None,
            "Sop/foreach::Sop/box", "Sop_Sop-foreach.box.hda",
        ),
        (
            "Sop/foreach::ns::box::1.0", "Sop/foreach", "ns", "box", "1.0",
            "Sop/foreach::ns::Sop/box", "Sop_Sop-foreach.ns.box.1.0.hda",
        ),
    ],
)
def test_parse(full_name, scope, namespace, name, version, index, hda_name):
    parsed = parse(full_name)
    assert (parsed.scope, parsed.namespace, parsed.name, parsed.version) == (
        scope, namespace, name, version,
    )
    assert str(parsed) == full_name
    assert parsed.index == index
    assert parsed.hda_name == hda_name


@pytest.mark.parametrize(
    "name",
    ["", "::", "::box", "box::", "a::b::box::1.0", "ns::box::2a", "ns::box::1.", "a/b",
     "a/b/c::box"],
)
def test_parse_invalid(name):
    with pytest.raises(ValueError):
        parse(name)


def test_from_definition(make_definition, tmp_path):
    check_from_definition(
        make_definition("test::test_sop_node::1.0.0", tmp_path / "node.hda")
    )


@pytest.mark.houdini
def test_from_definition_houdini():
    hda_path = os.path.join(
        os.path.dirname(__file__), "hda", "test_test_sop_node_1_0_0.hda"
    )
    check_from_definition(hou.hda.definitionsInFile(hda_path)[0])


def check_from_definition(definition):
    name = NodeTypeName.from_definition(definition)
    assert str(name) == definition.nodeTypeName()
    assert name.category == definition.nodeTypeCategory().name()


def test_replace():
    name = parse("test::node::1.0")
    assert str(name.replace(namespace="new")) == "new::node::1.0"
    assert str(name.replace(name="new")) == "test::new::1.0"
    assert str(name.replace(version="2.0")) == "test::node::2.0"
    assert str(name.replace(version=None)) == "test::node"
    assert str(name) == "test::node::1.0"
    with pytest.raises(ValueError):
        name.replace(version="new")
    with pytest.raises(ValueError):
        name.replace(name="a::b")
    with pytest.raises(ValueError):
        name.replace(scope="foreach")
    with pytest.raises(dataclasses.FrozenInstanceError):
        name.version = "2.0"


def test_editable_hda_name():
    assert parse("ns::box::1.2").editable_hda_name(123) == "Sop_ns_box.123.hda"
    assert parse("box").editable_hda_name(123) == "Sop_box.123.hda"
    assert parse("Sop/for::box").editable_hda_name(1) == "Sop_Sop-for_box.1.hda"


def test_release_branch():
    now = time.gmtime(0)
    stamp = "01-01-70-00-00-00"
    assert parse("ns::box::1.2").release_branch(now) == "release_Sop-ns-box-1.2-" + stamp
    assert parse("box").release_branch(now) == "release_Sop-box-" + stamp


@pytest.mark.parametrize(
    "current, existing, major, minor",
    [
        ("::1.2", ["1.2"], "2.0", "1.3"),
        ("::1.2.3", ["1.2.3"], "2.0", "1.3"),  # The patch is dropped
        ("::1", [], "2.0", "1.1"),
        ("::1.2", ["1.2", "1.3"], "2.0", "1.4"),  # Skip what already exists
        ("::1.2", ["1.2", "1.3.0"], "2.0", "1.4"),
        ("::1.2", ["1.2", "2.1"], "3.0", "1.3"),
        ("::1.2", ["1.2", "10.0", None], "2.0", "1.3"),
        ("", [], "1.0", "1.0"),  # The first version is always 1.0
        ("", [None], "1.0", "1.0"),
        ("", [None, "1.0"], "2.0", "1.1"),  # Otherwise follow the latest
        ("", ["1.9", "1.10"], "2.0", "1.11"),
    ],
)
def test_bump(current, existing, major, minor):
    name = parse("ns::box" + current)
    assert str(name.bump_major(existing)) == "ns::box::" + major
    assert str(name.bump_minor(existing)) == "ns::box::" + minor


@pytest.mark.parametrize(
    "name, existing, expected",
    [
        ("box::1.0", ["1.0"], "patch"),
        ("box", [None], "patch"),
        ("box::1.1", ["1.0"], "minor"),
        ("box::1.2", ["1.2.0"], "minor"),
        ("box::2.0", ["1.0"], "major"),
        ("box::1.0", ["10.0"], "major"),
        ("box::1.0", [], "major"),
        ("box::1.0", [None], "major"),
        ("box", ["1.0"], "major"),
    ],
)
def test_release_change(name, existing, expected):
    assert parse(name).release_change(existing) == expected


@pytest.mark.parametrize(
    "entry, expected",
    [
        ("ns::box", True),
        ("ns::box::1.0", True),
        ("ns::box::1.1", False),
        ("box", False),
        ("ns", False),
        ("ns::bo", False),
        ("other::box", False),
        ("not::a::valid::name", False),
    ],
)
def test_matches(entry, expected):
    assert parse("ns::box::1.0").matches(entry) is expected


def test_version_rank():
    versions = ["10.0", "1.2.1", None, "1.10", "0", "1.2"]
    assert sorted(versions, key=version_rank) == [
        None, "0", "1.2", "1.2.1", "1.10", "10.0",
    ]
    assert version_rank("1.2") == version_rank("1.2.0")


def test_next_release_version():
    assert next_release_version("3.4.5", "major") == "4.0.0"
    assert next_release_version("3.4.5", "minor") == "3.5.0"
    assert next_release_version("3.4.5", "patch") == "3.4.6"
    with pytest.raises(ValueError):
        next_release_version("3.4.5", "other")
