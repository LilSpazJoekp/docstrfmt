import logging
import pickle

import black
import pytest
from docutils import nodes
from docutils.parsers.rst import Directive, directives
from docutils.utils import new_document

from docstrfmt.docstrfmt import (
    FormatContext,
    Formatters,
    UnknownNodeTransformer,
    _clip_to_width,
)

from docstrfmt import Manager, rst_extras
from docstrfmt.rst_extras import register_custom
from tests import node_eq

test_lengths = [8, 13, 34, 55, 89, 144, 72]


def _entry(text, **attrs):
    node = nodes.entry("", nodes.paragraph(text=text))
    node.attributes.update(attrs)
    return node


def _span_attributes(doc):
    """Return the (morerows, morecols) pair of every table entry in the document."""
    return [
        (entry.get("morerows", 0), entry.get("morecols", 0))
        for entry in doc.findall(nodes.entry)
    ]


def test_add_directive_reuses_wrappers_only_for_same_base_and_options():
    """A wrapper is shared only by registrations with the same base class and options."""
    first = type("SameName", (Directive,), {})
    second = type("SameName", (Directive,), {"has_content": True})
    rst_extras.add_directive("wrapper-cache-a", first)
    rst_extras.add_directive("wrapper-cache-b", second)
    rst_extras.add_directive("wrapper-cache-c", first, raw=False)
    rst_extras.add_directive("wrapper-cache-d", first)
    a, b, c, d = (
        directives._directives[f"wrapper-cache-{suffix}"] for suffix in "abcd"
    )
    assert a is d
    assert len({a, b, c}) == 3
    assert a.__bases__ == (first,)
    assert b.__bases__ == (second,)
    assert c.__bases__ == (first,)
    assert a.raw
    assert not c.raw
    for wrapper in (a, b, c):
        assert getattr(rst_extras, wrapper.__name__) is wrapper


def test_clip_to_width():
    """Clipping counts display columns, not code points."""
    assert _clip_to_width("abc", 5) == "abc"
    assert _clip_to_width("abcdef", 3) == "abc"
    assert _clip_to_width("中文中文", 5) == "中文"
    assert _clip_to_width("e\u0301x", 1) == "e\u0301"


def test_custom_directive_names_are_case_insensitive():
    """docutils looks directives up lowercased, so ``MyDir`` must still register."""
    manager = Manager(
        black_config=black.Mode(),
        current_file="<in>",
        custom_directives=[{"name": "MixedCase", "raw": False}],
        reporter=logging.getLogger(__name__),
    )
    src = ".. mixedcase::\n\n   -   one\n\n.. MIXEDCASE::\n\n   -   two\n"
    output = manager.format_node(80, manager.parse_string(src))
    assert output == ".. mixedcase::\n\n    - one\n\n.. MIXEDCASE::\n\n    - two\n"


def test_custom_directive_option_changes_take_effect():
    """Registering a custom directive again with other options must not reuse the old one."""
    register_custom([{"name": "callout-options", "raw": True}])
    raw_wrapper = directives._directives["callout-options"]
    register_custom([{"name": "callout-options", "raw": False}])
    formatted_wrapper = directives._directives["callout-options"]
    register_custom([{"has_content": False, "name": "callout-options"}])
    no_content_wrapper = directives._directives["callout-options"]
    register_custom([{"name": "callout-options", "raw": True}])
    assert raw_wrapper.raw
    assert not formatted_wrapper.raw
    assert not no_content_wrapper.has_content
    assert directives._directives["callout-options"] is raw_wrapper


@pytest.mark.parametrize(
    "source",
    [
        "value : int\n    The value.\n",
        "value : int : optional\n    The value.\n",
        "``value`` : :class:`int`\n    The value.\n",
        "``a``\\ ``b`` : int\n    The value.\n",
        ".. py:class:: Foo\n\n    value : int\n        The value.\n",
    ],
)
def test_definition_list_classifiers_are_kept(manager, source):
    """Classifiers after a definition list term must not be dropped."""
    assert manager.format_node(80, manager.parse_string(source)) == source


@pytest.mark.parametrize(
    "node_class", [rst_extras.directive, rst_extras.ref_role, rst_extras.role]
)
def test_docstrfmt_nodes_drop_live_objects_when_pickled(node_class):
    """Sphinx pickles doctrees, which fails on the live directive and role objects."""

    def live_object():  # local functions cannot be pickled
        pass

    node = node_class("", directive=live_object, role=live_object, text="kept")
    restored = pickle.loads(pickle.dumps(node))
    assert isinstance(restored, node_class)
    assert restored.attributes["text"] == "kept"
    assert "directive" not in restored.attributes
    assert "role" not in restored.attributes
    assert node.attributes["directive"] is live_object
    assert node.attributes["role"] is live_object


def test_duplicate_targets_roundtrip(manager):
    """Regression test for #176.

    A target that duplicates an existing name with the same URI is only reported by
    docutils at INFO level, so formatting continued and raised an IndexError because the
    duplicate's name lives in ``dupnames`` instead of ``names``.

    """
    text = (
        "*****\n"
        "Title\n"
        "*****\n"
        "\n"
        "Some content with `external link <https://example.com/>`_.\n"
        "\n"
        ".. toctree::\n"
        "   :caption: Project\n"
        "   :hidden:\n"
        "\n"
        "   changelog\n"
        "   Source Code <https://github.com/example/>\n"
        "\n"
        ".. _external link: https://example.com/\n"
        ".. _pip: https://github.com/pypa/pip\n"
        ".. _pip: https://github.com/pypa/pip\n"
    )
    doc = manager.parse_string(text, file="<test>")
    output = manager.format_node(120, doc)
    assert output.count(".. _external link: https://example.com/") == 1
    assert output.count(".. _pip: https://github.com/pypa/pip") == 2
    doc2 = manager.parse_string(output, file="<test>")
    output2 = manager.format_node(120, doc2)
    assert node_eq(doc, doc2)
    assert output == output2


@pytest.mark.parametrize("length", test_lengths)
def test_formatting(manager, length):
    file = "tests/test_files/test_file.rst"
    with open(file, encoding="utf-8") as f:
        test_string = f.read()
    doc = manager.parse_string(test_string, file=file)
    output = manager.format_node(length, doc)
    doc2 = manager.parse_string(output, file=file)
    output2 = manager.format_node(length, doc2)
    assert node_eq(doc, doc2)
    assert output == output2


def test_get_error_message_empty_paragraph(manager):
    sm = nodes.system_message("", type="WARNING")
    sm.append(nodes.paragraph())
    assert manager._get_error_message(sm) == ""


def test_get_error_message_no_children(manager):
    sm = nodes.system_message("", level=2, source="src", type="WARNING")
    assert manager._get_error_message(sm) == "src:: (WARNING/2) "


def test_get_error_message_normal(manager):
    sm = nodes.system_message("", type="WARNING")
    sm.append(nodes.paragraph("", "the message"))
    assert manager._get_error_message(sm) == "the message"


def test_grid_table_combining_characters(manager):
    """Combining marks ride on the preceding character instead of taking a slot."""
    rows = [
        nodes.row("", _entry("A"), _entry("B")),
        nodes.row("", _entry("e\u0301 x", morecols=1)),
    ]
    context = FormatContext(30, "<test_file>", manager)
    formatters = Formatters(manager)
    lines = list(formatters._render_grid_table(context, rows, 2, 0))
    assert lines == [
        "+---+---+",
        "| A | B |",
        "+---+---+",
        "| e\u0301 x   |",
        "+-------+",
    ]


def test_grid_table_malformed_spans(manager):
    """A grid table whose spans or entry counts don't fit the grid still renders."""
    rows = [
        nodes.row("", _entry("A", morecols=5), nodes.comment("", "ignored")),
        nodes.row("", _entry("B", morerows=5), _entry("C"), _entry("extra")),
    ]
    context = FormatContext(30, "<test_file>", manager)
    formatters = Formatters(manager)
    lines = list(formatters._render_grid_table(context, rows, 2, 0))
    assert lines == [
        "+-------+",
        "| A     |",
        "+---+---+",
        "| B | C |",
        "+---+---+",
    ]


def test_grid_table_overlapping_spans(manager):
    """A colspan that would overwrite an earlier rowspan is shrunk to fit."""
    rows = [
        nodes.row("", _entry("A"), _entry("B", morerows=1), _entry("C")),
        nodes.row("", _entry("D", morecols=2), _entry("E")),
    ]
    context = FormatContext(30, "<test_file>", manager)
    formatters = Formatters(manager)
    lines = list(formatters._render_grid_table(context, rows, 3, 0))
    assert lines == [
        "+---+---+---+",
        "| A | B | C |",
        "+---+   +---+",
        "| D |   | E |",
        "+---+---+---+",
    ]


@pytest.mark.parametrize("length", test_lengths)
def test_grid_table_spans(manager, length):
    """Grid tables with rowspan/colspan round-trip through the formatter."""
    file = "tests/test_files/span_tables.rst"
    with open(file, encoding="utf-8") as f:
        test_string = f.read()
    doc = manager.parse_string(test_string, file=file)
    output = manager.format_node(length, doc)
    doc2 = manager.parse_string(output, file=file)
    output2 = manager.format_node(length, doc2)
    assert node_eq(doc, doc2)
    assert output == output2
    # node_eq ignores span attributes, so check the geometry survived explicitly.
    spans = _span_attributes(doc)
    assert any(morerows or morecols for morerows, morecols in spans)
    assert _span_attributes(doc2) == spans


def test_manager_registers_custom_directives_and_roles():
    manager = Manager(
        black_config=black.Mode(),
        current_file="<in>",
        custom_directives=[
            "raw_default",
            {"has_content": True, "name": "formatted_body", "raw": False},
        ],
        custom_roles=["mycolor"],
        reporter=logging.getLogger(__name__),
    )
    src = (
        ".. raw_default:: arg\n"
        "   :opt: val\n"
        "\n"
        "   raw body\n"
        "\n"
        ".. formatted_body::\n"
        "\n"
        "   -   item one\n"
        "   -   item two\n"
        "\n"
        "Text with :mycolor:`red` in it.\n"
    )
    output = manager.format_node(80, manager.parse_string(src))
    assert output == (
        ".. raw_default:: arg\n"
        "    :opt: val\n"
        "\n"
        "    raw body\n"
        "\n"
        ".. formatted_body::\n"
        "\n"
        "    - item one\n"
        "    - item two\n"
        "\n"
        "Text with :mycolor:`red` in it.\n"
    )


def test_pre_process_reports_childless_system_message(manager):
    from docstrfmt.exceptions import InvalidRstErrors

    doc = new_document("<test>", manager.settings)
    sm = nodes.system_message("", level=2, source="src", type="WARNING")
    doc.append(sm)

    with pytest.raises(InvalidRstErrors) as excinfo:
        manager._pre_process(doc, 0, 1)
    assert len(excinfo.value.errors) == 1
    assert excinfo.value.errors[0].message == "src:: (WARNING/2) "


def test_register_adornments_skips_empty_title_line(manager):
    doc = new_document("<test>", manager.settings)
    section = nodes.section()
    title = nodes.title(text="Section")
    title.line = 2
    section.append(title)
    doc.append(section)

    manager._register_adornments(["Some text", "", "More text"], doc)

    assert "adornment-character" not in section.attributes


def test_register_custom_rejects_bad_spec():
    with pytest.raises(ValueError, match="non-empty 'name'"):
        register_custom(custom_directives=[{}])
    with pytest.raises(ValueError, match="unsupported custom directive spec"):
        register_custom(custom_directives=[42])
    with pytest.raises(ValueError, match="names must be non-empty strings"):
        register_custom(custom_directives=[""])
    with pytest.raises(ValueError, match="'raw' must be a boolean"):
        register_custom(custom_directives=[{"name": "d", "raw": "no"}])
    with pytest.raises(ValueError, match="'required_arguments' must be a non-negative"):
        register_custom(custom_directives=[{"name": "d", "required_arguments": "2"}])
    with pytest.raises(ValueError, match="'optional_arguments' must be a non-negative"):
        register_custom(custom_directives=[{"name": "d", "optional_arguments": -1}])
    with pytest.raises(ValueError, match="unknown option"):
        register_custom(custom_directives=[{"bogus": 1, "name": "d"}])
    with pytest.raises(ValueError, match="custom role names must be non-empty"):
        register_custom(custom_roles=[""])
    with pytest.raises(ValueError, match="custom role names must be non-empty"):
        register_custom(custom_roles=[{"name": "r"}])
    # A bare string must not be iterated character by character.
    with pytest.raises(ValueError, match="custom_directives must be a list"):
        register_custom(custom_directives="dir")
    with pytest.raises(ValueError, match="custom_roles must be a list"):
        register_custom(custom_roles="role")
    with pytest.raises(ValueError, match="custom_roles must be a list"):
        Manager(
            black_config=black.Mode(),
            current_file="<in>",
            custom_roles="role",
            reporter=logging.getLogger(__name__),
        )


def test_substitution_definition_falls_back_to_dupnames(manager):
    text = ".. |target| image:: pic.png"
    doc = manager.parse_string(text)
    sub = next(iter(doc.findall(nodes.substitution_definition)))
    sub.attributes["names"] = []
    sub.attributes["dupnames"] = ["target"]

    ctx = FormatContext(current_file="<test>", manager=manager, width=80)
    assert list(manager.formatters.substitution_definition(sub, ctx)) == [
        ".. |target| image:: pic.png"
    ]


def test_substitution_definition_handles_missing_names(manager):
    text = ".. |target| image:: pic.png\n   :alt: target"
    doc = manager.parse_string(text)
    sub = next(iter(doc.findall(nodes.substitution_definition)))
    sub.attributes["names"] = []
    sub.attributes["dupnames"] = []

    ctx = FormatContext(current_file="<test>", manager=manager, width=80)
    assert list(manager.formatters.substitution_definition(sub, ctx)) == [
        ".. |target| image:: pic.png",
        "    :alt: target",
    ]


def test_target_formatter_anonymous(manager):
    target = nodes.target()
    target.attributes["names"] = []
    target.attributes["anonymous"] = 1
    target.attributes["refuri"] = "https://example.com"
    parent = nodes.section()
    parent.append(target)

    ctx = FormatContext(current_file="<test>", manager=manager, width=80)
    assert list(manager.formatters.target(target, ctx)) == [
        ".. __: https://example.com"
    ]


def test_target_formatter_falls_back_to_dupnames(manager):
    target = nodes.target()
    target.attributes["names"] = []
    target.attributes["dupnames"] = ["mytarget"]
    target.attributes["refuri"] = "https://example.com"
    parent = nodes.section()
    parent.append(target)

    ctx = FormatContext(current_file="<test>", manager=manager, width=80)
    assert list(manager.formatters.target(target, ctx)) == [
        ".. _mytarget: https://example.com"
    ]


def test_target_formatter_skips_unnamed_target(manager):
    target = nodes.target()
    target.attributes["names"] = []
    target.attributes["dupnames"] = []
    target.attributes["refuri"] = "https://example.com"
    parent = nodes.section()
    parent.append(target)

    ctx = FormatContext(current_file="<test>", manager=manager, width=80)
    assert list(manager.formatters.target(target, ctx)) == []


def test_unknown_node_transformer_skips_empty_system_message(manager):
    doc = new_document("<test>", manager.settings)
    sm = nodes.system_message("", type="WARNING")
    sm.append(nodes.paragraph())
    doc.append(sm)

    UnknownNodeTransformer(doc).apply()
