import ast
import os
import subprocess
import sys
import textwrap

import black
from pathlib import Path

import pytest
from click.testing import CliRunner

try:
    import tomllib as toml
except ImportError:  # pragma: no cover
    import tomli as toml
from black import DEFAULT_LINE_LENGTH
from docutils.core import publish_doctree
from docutils.utils import column_width

from docstrfmt.main import _format_file, main

NON_NATIVE_NEWLINE = "\r\n" if os.linesep == "\n" else "\n"

test_files = [
    "tests/test_files",
    "**/*.rst",
    "**/*.py",
    "tests/test_files/test_file.rst",
    "tests/test_files/py_file.py",
]

test_line_length = [13, 34, 55, 72, 89, 144]


def test_block_quote_attribution(runner):
    source = "Text before.\n\n    A block quote.\n\n    -- Somebody Quotable\n"
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == source


@pytest.mark.parametrize("marker", ["-", "*"])
def test_bullet_list_marker(runner, marker):
    bullet_input = "* item one\n* item two\n* item three\n"
    args = ["-b", marker, "-"]
    result = runner.invoke(main, args=args, input=bullet_input)
    assert result.exit_code == 0
    expected = f"{marker} item one\n{marker} item two\n{marker} item three\n"
    assert result.output == expected


def test_bullet_list_marker_default(runner):
    bullet_input = "* item one\n* item two\n"
    args = ["-"]
    result = runner.invoke(main, args=args, input=bullet_input)
    assert result.exit_code == 0
    assert result.output == "- item one\n- item two\n"


@pytest.mark.parametrize("file", test_files)
def test_cache(runner, file):
    args = [
        "-e",
        "tests/test_files/error_files/",
        "-e",
        "tests/test_files/test_encoding.rst",
        "-l",
        80,
        file,
    ]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.endswith("were reformatted.\nDone! 🎉\n")

    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.endswith("was checked.\nDone! 🎉\n")


def test_cache_invalidated_by_formatting_options(runner):
    # Two files are used so that the parallel code path runs.
    files = ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"]
    args = ["-l", 80, *files]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.endswith("were reformatted.\nDone! 🎉\n")

    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.endswith("was checked.\nDone! 🎉\n")

    # Changing an option that affects output must invalidate the cache; the files
    # need reformatting under the new section adornments.
    result = runner.invoke(main, args=[*args, "-s", "|=-^\"'~+.`_:#*"])
    assert result.exit_code == 0
    assert result.output.endswith("were reformatted.\nDone! 🎉\n")


def test_cache_single_file(runner):
    file = "tests/test_files/test_file.rst"
    args = ["-l", 80, file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.endswith("were reformatted.\nDone! 🎉\n")

    # Corrupt the formatting while preserving mtime and size so that a cache hit
    # is distinguishable from a re-process: only a cache hit skips the file.
    stat = os.stat(file)
    with open(file, encoding="utf-8") as f:
        content = f.read()
    assert "\n- " in content
    with open(file, "w", encoding="utf-8") as f:
        f.write(content.replace("\n- ", "\n* ", 1))
    os.utime(file, (stat.st_atime, stat.st_mtime))

    result = runner.invoke(main, args=["-c", *args])
    assert result.exit_code == 0
    assert result.output.endswith("was checked.\nDone! 🎉\n")


@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
def test_call(file):
    args = ["-c", "-l", "80", file]
    result = subprocess.run(
        [sys.executable, "-m", "docstrfmt", *args],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 1
    assert result.stderr == (
        f"File '{os.path.abspath(file)}' could be reformatted.\n1 out of 1 file could"
        " be reformatted.\nDone! 🎉\n"
    )


@pytest.mark.parametrize(
    ("checkout_name", "source_parent", "exclude_checkout", "expected"),
    [
        ("build", ".", False, "1 file was checked.\nDone! 🎉\n"),
        ("source", "build", False, "0 files was checked.\nDone! 🎉\n"),
        ("source", ".", True, "0 files was checked.\nDone! 🎉\n"),
    ],
    ids=["checkout-root", "excluded-child", "absolute-root"],
)
def test_call_build_directory_exclusion(
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    checkout_name: str,
    source_parent: str,
    exclude_checkout: bool,
    expected: str,
) -> None:
    checkout = Path.cwd() / checkout_name
    checkout.mkdir()
    source = checkout / source_parent / "CHANGELOG.rst"
    source.parent.mkdir(exist_ok=True)
    source.write_text("Text.\n", encoding="utf-8")
    monkeypatch.chdir(checkout)

    args = ["--ignore-cache"]
    if exclude_checkout:
        args.extend(["--exclude", str(checkout)])
    result = runner.invoke(main, args=[*args, str(source.relative_to(checkout))])

    assert result.exit_code == 0
    assert result.output == expected


def test_captioned_grid_table_respects_line_length(runner):
    """A captioned table keeps its options and is laid out for the indented width."""
    source = (
        ".. table:: Caption\n"
        "    :name: my-table\n"
        "    :class: fancy\n"
        "    :align: center\n"
        "    :width: 80%\n"
        "    :widths: 10 20\n"
        "\n"
        "    +-------------------------------+-------------------------------+\n"
        "    | first column with some words  | second column with some words |\n"
        "    +-------------------------------+-------------------------------+\n"
        "    | a spanning cell with a fairly long sentence inside it to wrap |\n"
        "    +---------------------------------------------------------------+\n"
    )
    expected = (
        ".. table:: Caption\n"
        "    :name: my-table\n"
        "    :class: fancy\n"
        "    :align: center\n"
        "    :width: 80%\n"
        "    :widths: 10 20\n"
        "\n"
        "    +----------------+-----------------+\n"
        "    | first column   | second column   |\n"
        "    | with some      | with some words |\n"
        "    | words          |                 |\n"
        "    +----------------+-----------------+\n"
        "    | a spanning cell with a fairly    |\n"
        "    | long sentence inside it to wrap  |\n"
        "    +----------------------------------+\n"
    )

    result = runner.invoke(main, args=["-l", "40", "-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected
    assert all(len(line) <= 40 for line in result.output.splitlines())


def test_captioned_table_inline_markup(runner):
    """Inline markup in a table caption is preserved on the directive line."""
    source = (
        ".. table:: A caption with *emphasis* and ``literal``\n"
        "\n"
        "    +---+---+\n"
        "    | A | B |\n"
        "    +---+---+\n"
        "    | C span|\n"
        "    +-------+\n"
    )
    expected = (
        ".. table:: A caption with *emphasis* and ``literal``\n"
        "\n"
        "    +---+----+\n"
        "    | A | B  |\n"
        "    +---+----+\n"
        "    | C span |\n"
        "    +--------+\n"
    )

    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected


@pytest.mark.parametrize(
    "file,expected",
    [
        (
            ".. deprecated:: 1.0 This was deprecated in version 1.0.",
            ".. deprecated:: 1.0\n\n    This was deprecated in version 1.0.\n",
        ),
        (
            ".. versionadded:: 1.0 This was added in version 1.0.",
            ".. versionadded:: 1.0\n\n    This was added in version 1.0.\n",
        ),
        (
            ".. versionchanged:: 1.0 This was changed in version 1.0.",
            ".. versionchanged:: 1.0\n\n    This was changed in version 1.0.\n",
        ),
        (
            ".. versionremoved:: 1.0 This was removed in version 1.0.",
            ".. versionremoved:: 1.0\n\n    This was removed in version 1.0.\n",
        ),
        (
            ".. versionchanged:: 1.0 This was changed\n   in version 1.0.\n\n"
            "   This is the body.\n\n   - item\n",
            ".. versionchanged:: 1.0\n\n    This was changed in version 1.0.\n\n"
            "    This is the body.\n\n    - item\n",
        ),
    ],
)
def test_changes(runner, file, expected):
    args = ["-"]
    result = runner.invoke(main, args=args, input=file)
    assert result.exit_code == 0
    assert result.output == expected


@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
def test_check(runner, file):
    args = ["-c", "-l", 80, os.path.abspath(file)]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 1
    assert result.output.endswith(
        "could be reformatted.\n1 out of 1 file could be reformatted.\nDone! 🎉\n",
    )


def test_check_does_not_cache_misformatted_files(runner):
    # Two files are used so that the parallel code path runs.
    files = ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"]
    args = ["-c", "-l", 80, *files]
    for _ in range(2):
        result = runner.invoke(main, args=args)
        assert result.exit_code == 1
        assert result.output == "2 out of 2 files could be reformatted.\nDone! 🎉\n"


@pytest.mark.parametrize(
    "block_type,expected_block_type",
    [
        ("::", "::"),
        (".. code:: sh", ".. code-block:: sh"),
        (".. code:: python", ".. code-block:: python"),
        (".. code-block::", ".. code-block::"),
        (".. code-block:: java", ".. code-block:: java"),
    ],
)
def test_code_to_codeblock(runner, block_type, expected_block_type):
    file = f"{block_type}\n\n    name = ''"
    args = ["-"]
    result = runner.invoke(main, args=args, input=file)
    assert result.exit_code == 0
    name_value = '""' if "python" in file else "''"
    assert result.output == f"{expected_block_type}\n\n    name = {name_value}\n"


def test_comment_preserve_single_line(runner):
    file = "..  A comment in a single line is not placed on the next one.\n"
    fixed = ".. A comment in a single line is not placed on the next one.\n"
    args = ["-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_custom_directive_and_role_from_cli(runner):
    src = ".. mydirective:: arg\n   :opt: val\n\n   raw body\n\nHello :mycolor:`red`.\n"
    args = [
        "--custom-directive",
        "mydirective",
        "--custom-role",
        "mycolor",
        "-",
    ]
    result = runner.invoke(main, args=args, input=src)
    assert result.exit_code == 0
    assert result.output == (
        ".. mydirective:: arg\n    :opt: val\n\n    raw body\n\nHello :mycolor:`red`.\n"
    )


def test_custom_directive_and_role_from_pyproject(tmp_path, runner):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.docstrfmt]
            custom_directives = ["fromtoml"]
            custom_roles = ["colored"]
            """
        ).lstrip(),
        encoding="utf-8",
    )
    src = ".. fromtoml:: arg\n\n   body\n\nSee :colored:`this`.\n"
    args = ["-p", str(pyproject), "-"]
    result = runner.invoke(main, args=args, input=src)
    assert result.exit_code == 0
    assert result.output == (".. fromtoml:: arg\n\n    body\n\nSee :colored:`this`.\n")


def test_custom_directive_cli_does_not_override_pyproject(tmp_path, runner):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.docstrfmt]
            custom_directives = [
                { name = "wrapme", raw = false, has_content = true },
            ]
            custom_roles = ["colored", "colored"]
            """
        ).lstrip(),
        encoding="utf-8",
    )
    src = ".. wrapme::\n\n   -   item one\n\nSee :colored:`this`.\n"
    # A plain CLI name for the same directive must not downgrade the pyproject
    # table back to a raw directive (even if it differs only by case, since
    # docutils matches names case-insensitively); duplicate roles must not error.
    args = [
        "-p",
        str(pyproject),
        "--custom-directive",
        "WrapMe",
        "--custom-role",
        "Colored",
        "-",
    ]
    result = runner.invoke(main, args=args, input=src)
    assert result.exit_code == 0
    assert result.output == ".. wrapme::\n\n    - item one\n\nSee :colored:`this`.\n"


def test_custom_directive_non_raw_formats_body(tmp_path, runner):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.docstrfmt]
            custom_directives = [
                { name = "wrapme", raw = false, has_content = true },
            ]
            """
        ).lstrip(),
        encoding="utf-8",
    )
    src = ".. wrapme::\n\n   -   item one\n   -   item two\n"
    args = ["-p", str(pyproject), "-"]
    result = runner.invoke(main, args=args, input=src)
    assert result.exit_code == 0
    # The inner bullet list is reformatted (extra spaces after "-" collapse).
    assert result.output == ".. wrapme::\n\n    - item one\n    - item two\n"


def test_custom_directive_not_configured_stays_raw(runner):
    """Without a ``custom_directives`` entry, the raw fallback keeps the body verbatim.

    The paired positive test (``test_custom_directive_non_raw_formats_body``) proves
    that ``raw = false`` is what unlocks body reformatting -- so if the CLI/pyproject
    config is forgotten, the behavior silently reverts to raw. Uses a fresh directive
    name to avoid picking up module-global registrations left by other tests.

    """
    src = ".. unregdir::\n\n   -   spacey item\n   -   another\n"
    result = runner.invoke(main, args=["-"], input=src)
    assert result.exit_code == 0
    # Odd whitespace after "-" is preserved because the fallback treats the
    # body as raw. Contrast with test_custom_directive_non_raw_formats_body,
    # where the same shape collapses to "    - item one".
    assert result.output == (".. unregdir::\n\n    -   spacey item\n    -   another\n")


def test_custom_directive_rejects_bad_option_types_in_pyproject(tmp_path, runner):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.docstrfmt]
            custom_directives = [
                { name = "wrapme", raw = "no" },
            ]
            """
        ).lstrip(),
        encoding="utf-8",
    )
    result = runner.invoke(main, args=["-p", str(pyproject), "-"], input=".\n")
    assert result.exit_code == 2
    assert "ValueError: custom directive 'wrapme': 'raw' must be a boolean" in (
        result.output
    )


def test_custom_directives_rejects_non_list_in_pyproject(tmp_path, runner):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.docstrfmt]
            custom_directives = "notalist"
            """
        ).lstrip(),
        encoding="utf-8",
    )
    result = runner.invoke(main, args=["-p", str(pyproject), "-"], input=".\n")
    assert result.exit_code != 0
    assert "custom_directives" in result.output


@pytest.mark.parametrize(
    "args",
    [
        ["--custom-directive", "", "-"],
        ["--custom-role", "", "-"],
    ],
)
def test_custom_empty_name_rejected(runner, args):
    result = runner.invoke(main, args=args, input=".\n")
    assert result.exit_code == 2
    assert "must be non-empty strings" in result.output


def test_custom_invalid_config_single_file(tmp_path, runner):
    """A real file path (not stdin) must fail cleanly, not with a traceback."""
    rst = tmp_path / "doc.rst"
    rst.write_text("Title\n=====\n", encoding="utf-8")
    result = runner.invoke(main, args=["--custom-role", "", str(rst)])
    assert result.exit_code == 2
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert "ValueError: custom role names must be non-empty strings" in result.output


def test_custom_roles_rejects_non_string_in_pyproject(tmp_path, runner):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        textwrap.dedent(
            """
            [tool.docstrfmt]
            custom_roles = [1]
            """
        ).lstrip(),
        encoding="utf-8",
    )
    result = runner.invoke(main, args=["-p", str(pyproject), "-"], input=".\n")
    assert result.exit_code == 2
    assert "ValueError: custom role names must be non-empty strings" in result.output


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            ".. py:function:: first(a)\n   second(b)\n\n   Some content.\n",
            ".. py:function:: first(a)\n    second(b)\n\n    Some content.\n",
        ),
        (
            ".. py:function:: first(a)\n    second(b)\n    third(c)\n    :noindex:\n\n    Some content.\n",
            ".. py:function:: first(a)\n    second(b)\n    third(c)\n    :noindex:\n\n    Some content.\n",
        ),
    ],
)
def test_directive_multiline_arguments(runner, source, expected):
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected
    # The formatted output is stable.
    result = runner.invoke(main, args=["-"], input=expected)
    assert result.exit_code == 0
    assert result.output == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            ".. image:: a.png\n   :alt: first line\n     second line\n       third line\n   :width: 10\n",
            ".. image:: a.png\n    :alt: first line\n        second line\n          third line\n    :width: 10\n",
        ),
        (
            ".. image:: a.png\n\t:alt:\n\t\tfirst line\n\t\tsecond line\n",
            ".. image:: a.png\n    :alt: first line\n        second line\n",
        ),
        (
            ".. image:: a.png\n    :alt:\n      first line\n        second line\n",
            ".. image:: a.png\n    :alt:\n        first line\n          second line\n",
        ),
        (
            ".. image:: a.png\n    :alt:\n        first line\n      second line\n",
            ".. image:: a.png\n    :alt:\n          first line\n        second line\n",
        ),
        (
            ".. code-block:: text\n    :caption: 日本語\n     中文\n\n    code\n",
            ".. code-block:: text\n    :caption: 日本語\n        中文\n\n    code\n",
        ),
        (
            ".. image:: a.png\n    :alt:\n        日本語\n        \u3000中文\n",
            ".. image:: a.png\n    :alt:\n        日本語\n        \u3000中文\n",
        ),
        (
            "- item\n\n  .. note::\n\n      .. figure:: a.png\n          :alt: first line\n            second line\n\n          Caption\n",
            "- item\n\n  .. note::\n\n      .. figure:: a.png\n          :alt: first line\n              second line\n\n          Caption\n",
        ),
        (
            ".. |a| image:: a.png\n    :alt: first line\n     second line\n    :width: 10\n",
            ".. |a| image:: a.png\n    :alt: first line\n        second line\n    :width: 10\n",
        ),
    ],
    ids=[
        "deeper-line",
        "value-on-next-line",
        "all-deeper-than-first",
        "first-deeper",
        "wide-characters",
        "wide-space",
        "nested",
        "substitution",
    ],
)
def test_directive_multiline_options(runner, source, expected):
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected
    # The formatted output is stable.
    result = runner.invoke(main, args=["-"], input=expected)
    assert result.exit_code == 0
    assert result.output == expected


def test_docstring_reformatting_with_quotes(runner):
    file = '''
              def fun():
                  """Example class docstring example.

                  Very Long Header
                  ################

                  "This has a single quoted string in it"

                  This is an already escaped triple quote: \\"""

                  """
           '''

    fixed = '''
               def fun():
                   """Example class docstring example.

                   Very Long Header
                   \\"""\\"""\\"""\\"""\\"""\\"

                   "This has a single quoted string in it"

                   This is an already escaped triple quote: \\"""

                   """
            '''

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    ast.parse(fixed)  # check if expectation is valid Python code
    args = ["-s", '"', "-t", "py", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


@pytest.mark.parametrize("flag", [True, False])
def test_docstring_trailing_line(runner, flag):
    file = "tests/test_files/py_file.py"
    args = [
        f"--{'' if flag else 'no-'}docstring-trailing-line",
        file,
    ]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    if flag:
        assert result.output == "1 file was checked.\nDone! 🎉\n"
    else:
        assert result.output == (
            f"Reformatted '{os.path.abspath(file)}'.\n1 out of 1 file were"
            " reformatted.\nDone! 🎉\n"
        )


@pytest.mark.parametrize(
    "source,expected",
    [
        (
            ".. sectnum::\n    :depth: 2\n",
            ".. sectnum::\n    :depth: 2\n",
        ),
        (
            ".. header::\n\n    Page header text\n",
            ".. header::\n\n    Page header text\n",
        ),
        (
            ".. footer::\n\n    Page footer text\n",
            ".. footer::\n\n    Page footer text\n",
        ),
        (
            ".. topic:: A Topic\n\n    The topic   directive creates a mini-section.\n",
            ".. topic:: A Topic\n\n    The topic directive creates a mini-section.\n",
        ),
        (
            ".. sidebar:: A Sidebar\n    :subtitle: with a subtitle\n\n    Sidebars   float.\n",
            ".. sidebar:: A Sidebar\n    :subtitle: with a subtitle\n\n    Sidebars float.\n",
        ),
        (
            ".. epigraph::\n\n    An apposite   quotation.\n\n    -- Somebody Quotable\n",
            ".. epigraph::\n\n    An apposite quotation.\n\n    -- Somebody Quotable\n",
        ),
        (
            ".. highlights::\n\n    A   summary.\n",
            ".. highlights::\n\n    A summary.\n",
        ),
        (
            ".. pull-quote::\n\n    Pull-quotes   attract attention.\n",
            ".. pull-quote::\n\n    Pull-quotes attract attention.\n",
        ),
        (
            ".. compound::\n\n    Several elements::\n\n        member\n\n    and closing   text.\n",
            ".. compound::\n\n    Several elements:\n\n    ::\n\n        member\n\n    and closing text.\n",
        ),
        (
            ".. container:: custom-container\n\n    A generic   wrapper.\n",
            ".. container:: custom-container\n\n    A generic wrapper.\n",
        ),
        (
            ".. rst-class:: special-paragraph\n\nA   classed paragraph.\n",
            ".. rst-class:: special-paragraph\n\nA classed paragraph.\n",
        ),
        (
            ".. code:: python\n\n    x=1\n",
            ".. code-block:: python\n\n    x = 1\n",
        ),
        (
            '.. csv-table:: Frozen Delights!\n    :header: "Treat", "Quantity"\n    :widths: 15, 10\n\n    "Albatross", 2.99\n    "Crunchy Frog", 1.49\n',
            '.. csv-table:: Frozen Delights!\n    :header: "Treat", "Quantity"\n    :widths: 15, 10\n\n    "Albatross", 2.99\n    "Crunchy Frog", 1.49\n',
        ),
        (
            "See the `Docutils home page`_.\n\n.. _docutils home page: https://docutils.sourceforge.io/\n\n.. target-notes::\n",
            "See the `Docutils home page`_.\n\n.. _docutils home page: https://docutils.sourceforge.io/\n\n.. target-notes::\n",
        ),
    ],
)
def test_docutils_directives(runner, source, expected):
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected
    # The formatted output is stable.
    result = runner.invoke(main, args=["-"], input=expected)
    assert result.exit_code == 0
    assert result.output == expected


def test_encoding(runner):
    file = "tests/test_files/test_encoding.rst"
    args = [file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_encoding_raw_input(runner):
    file = (
        ".. note::\n\n    á Á à À â Â ä Ä ã Ã å Å æ Æ ç Ç é É è È ê Ê ë Ë í Í ì Ì î Î ï"
        " Ï ñ Ñ ó Ó ò Ò ô Ô ö Ö.\n    õ Õ ø Ø œ Œ ß ú Ú ù Ù û Û ü Ü á Á à À â Â ä Ä ã Ã"
        " å Å æ Æ ç Ç é É è È ê Ê ë Ë í Í ì.\n"
    )
    args = ["-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == file


def test_encoding_raw_output(runner):
    file = "tests/test_files/test_encoding.rst"
    args = ["-o", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert (
        result.output
        == ".. note::\n\n    á Á à À â Â ä Ä ã Ã å Å æ Æ ç Ç é É è È ê Ê ë Ë í Í ì Ì î"
        " Î ï Ï ñ Ñ ó Ó ò Ò ô Ô ö Ö.\n    õ Õ ø Ø œ Œ ß ú Ú ù Ù û Û ü Ü á Á à À â Â"
        " ä Ä ã Ã å Å æ Æ ç Ç é É è È ê Ê ë Ë í Í ì.\n"
    )


def test_encoding_stdin(runner):
    file = (
        ".. note::\n\n    á Á à À â Â ä Ä ã Ã å Å æ Æ ç Ç é É è È ê Ê ë Ë í Í ì Ì î Î ï"
        " Ï ñ Ñ ó Ó ò Ò ô Ô ö Ö.\n    õ Õ ø Ø œ Œ ß ú Ú ù Ù û Û ü Ü á Á à À â Â ä Ä ã Ã"
        " å Å æ Æ ç Ç é É è È ê Ê ë Ë í Í ì.\n"
    )
    args = ["-"]
    result = runner.invoke(main, args=args, input=file)
    assert result.exit_code == 0
    assert result.output == file


def test_exclude(runner):
    args = [
        "-e",
        "tests/test_files/",
        "-e",
        "tests/test_files/error_files/",
        "tests/test_files/",
    ]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "0 files was checked.\nDone! 🎉\n"


def test_extend_exclude(runner):
    args = [
        "-x",
        "tests/test_files/",
        "-e",
        "tests/test_files/error_files/",
        "tests/test_files/",
    ]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "0 files was checked.\nDone! 🎉\n"


def test_format_file_reports_manager_errors(tmp_path, capsys):
    """Direct callers of _format_file get an error result, not an exception."""
    rst = tmp_path / "doc.rst"
    rst.write_text("Title\n=====\n", encoding="utf-8")
    misformatted, error_count = _format_file(
        check=True,
        custom_roles=[""],
        docstring_trailing_line=True,
        file=rst,
        file_type="rst",
        format_python_code_blocks=False,
        include_txt=False,
        line_length=88,
        lock=None,
        mode=black.Mode(),
        raw_output=False,
        section_adornments=None,
    )
    assert (misformatted, error_count) == (False, 1)
    assert "ValueError: custom role names must be non-empty strings" in (
        capsys.readouterr().err
    )


@pytest.mark.parametrize("file", test_files)
def test_globbing(runner, file):
    args = [
        "-e",
        "tests/test_files/error_files/",
        "-e",
        "tests/test_files/test_encoding.rst",
        "-l",
        80,
        file,
    ]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.endswith("were reformatted.\nDone! 🎉\n")


def test_grid_table_leftover_width_goes_to_growing_columns(runner):
    """Rounding leftovers widen columns that can use the space, not fixed ones."""
    source = (
        "+----+------+------+\n"
        "| ab | ab c | de f |\n"
        "+----+------+------+\n"
        "| span across all  |\n"
        "+------------------+\n"
    )
    expected = (
        "+----+------+-----+\n"
        "| ab | ab c | de  |\n"
        "|    |      | f   |\n"
        "+----+------+-----+\n"
        "| span across all |\n"
        "+-----------------+\n"
    )

    result = runner.invoke(main, args=["-l", "19", "-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected


def test_grid_table_spans_tiny_line_length(runner):
    """A spanned grid table with more columns than the line length still renders."""
    source = (
        "+-+-+-+-+-+-+-+-+-+-+\n"
        "|a|b|c|d|e|f|g|h|i|j|\n"
        "+-+-+-+-+-+-+-+-+-+-+\n"
        "|span               |\n"
        "+-------------------+\n"
    )
    expected = (
        "+---+---+---+---+---+---+---+---+---+---+\n"
        "| a | b | c | d | e | f | g | h | i | j |\n"
        "+---+---+---+---+---+---+---+---+---+---+\n"
        "| span                                  |\n"
        "+---------------------------------------+\n"
    )

    result = runner.invoke(main, args=["-l", "4", "-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected


def test_grid_table_spans_wide_characters(runner):
    """Wide characters in spanned cells keep the borders aligned."""
    source = (
        "+------+-----+\n"
        "| 中文 | abc |\n"
        "+------+-----+\n"
        "| 中文中文   |\n"
        "+------------+\n"
    )

    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == source
    assert len({column_width(line) for line in result.output.splitlines()}) == 1


def test_include_txt(runner):
    file = "tests/test_files/test_file.txt"
    args = ["-l", 80, "-T", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == (
        f"Reformatted '{os.path.abspath(file)}'.\n1 out of 1 file were"
        " reformatted.\nDone! 🎉\n"
    )


@pytest.mark.parametrize("width", [3, 4])
def test_indent_width(runner, width):
    # A directive body, a definition list, and a directive option all use the
    # configured indentation level.
    source = (
        ".. note::\n"
        "\n"
        "      Some note text.\n"
        "\n"
        "Term\n"
        "      Definition body.\n"
        "\n"
        ".. image:: foo.png\n"
        "      :alt: alt text\n"
    )
    args = ["--indent-width", width, "-"]
    result = runner.invoke(main, args=args, input=source)
    assert result.exit_code == 0
    indent = " " * width
    expected = (
        ".. note::\n"
        "\n"
        f"{indent}Some note text.\n"
        "\n"
        "Term\n"
        f"{indent}Definition body.\n"
        "\n"
        ".. image:: foo.png\n"
        f"{indent}:alt: alt text\n"
    )
    assert result.output == expected


def test_indent_width_default(runner):
    # Without the option the default indentation level is 4 spaces.
    source = ".. note::\n\n      Some note text.\n"
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == ".. note::\n\n    Some note text.\n"


def test_indent_width_short_flag(runner):
    source = ".. note::\n\n      Some note text.\n"
    result = runner.invoke(main, args=["-w", 3, "-"], input=source)
    assert result.exit_code == 0
    assert result.output == ".. note::\n\n   Some note text.\n"


def test_inline_markup_unicode_punctuation(runner):
    """Unicode punctuation around inline markup should not need escapes."""
    source = "前文、``代码``，还有（``另一个``）。另外，a—``code``—b。\n"
    legacy_source = (
        r"前文、\ ``代码``\ ，还有（\ ``另一个``\ ）。"
        r"另外，a—\ ``code``\ —b。"
        "\n"
    )

    result = runner.invoke(main, args=["-"], input=legacy_source)
    assert result.exit_code == 0
    assert result.output == source

    doctree = publish_doctree(result.output)
    assert [
        node.astext() for node in doctree.findall() if node.tagname == "system_message"
    ] == []
    assert [
        node.astext() for node in doctree.findall() if node.tagname == "literal"
    ] == [
        "代码",
        "另一个",
        "code",
    ]

    second_pass = runner.invoke(main, args=["-"], input=result.output)
    assert second_pass.exit_code == 0
    assert second_pass.output == result.output


def test_invalid_bad_codeblock_py(runner):
    file = "tests/test_files/error_files/py_file_error_bad_codeblock.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        "SyntaxError: unterminated string literal (detected at line 2):\n\nFile"
        f' "{os.path.abspath(file)}", line 43:\nx = ["this is not valid code]\n    '
        " ^\nSyntaxError: unterminated string literal (detected at line 2):\n\nFile"
        f' "{os.path.abspath(file)}", line 53:\nx = ["this is not valid code]\n    '
        " ^\n1 file was checked.\nDone, but 2 errors occurred ❌💥❌\n"
    )


def test_invalid_doctest_parse_error_py(runner):
    file = "tests/test_files/error_files/py_file_error_doctest_parse_error.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'InvalidRstError: ERROR: File "{os.path.abspath(file)}", line 8:\n'
        "Invalid doctest block: line 1 of the doctest for <string> has an invalid option: '+INVALID'\n"
        f"Failed to format '{os.path.abspath(file)}'\n"
        "1 file was checked.\nDone, but 1 error occurred ❌💥❌\n"
    )


def test_invalid_duplicate_docstring_py(runner):
    file = "tests/test_files/error_files/py_file_error_duplicate_docstring.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'ERROR: File "{os.path.abspath(file)}", line 16:\nUnexpected'
        f' indentation.\nERROR: File "{os.path.abspath(file)}", line 31:\nUnexpected'
        " indentation.\n1 file was checked.\nDone, but 2 errors occurred ❌💥❌\n"
    )


def test_invalid_duplicate_returns_py(runner):
    file = "tests/test_files/error_files/py_file_error_duplicate_returns.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'InvalidRstError: ERROR: File "{os.path.abspath(file)}", line 10:\nMultiple'
        " `:return:` fields are not allowed. Please combine them into one.\nFailed to"
        f" format '{os.path.abspath(file)}'\n1 file was checked.\nDone, but 1 error"
        " occurred ❌💥❌\n"
    )


def test_invalid_duplicate_types_py(runner):
    file = "tests/test_files/error_files/py_file_error_duplicate_types.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'InvalidRstError: ERROR: File "{os.path.abspath(file)}", line 8:\nType hint'
        " is specified both in the field body and in the `:type:` field. Please remove"
        f" one of them.\nFailed to format '{os.path.abspath(file)}'\n1 file was"
        " checked.\nDone, but 1 error occurred ❌💥❌\n"
    )


def test_invalid_empty_doctest_block_py(runner):
    file = "tests/test_files/error_files/py_file_error_empty_doctest_block.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'InvalidRstError: ERROR: File "{os.path.abspath(file)}", line 8:\n'
        "Empty doctest block.\n"
        f"Failed to format '{os.path.abspath(file)}'\n"
        "1 file was checked.\nDone, but 1 error occurred ❌💥❌\n"
    )


def test_invalid_empty_return_py(runner):
    file = "tests/test_files/error_files/py_file_error_empty_returns.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'InvalidRstError: ERROR: File "{os.path.abspath(file)}", line 66:\nEmpty'
        " `:returns:` field. Please add a field body or omit completely.\nFailed to"
        f" format '{os.path.abspath(file)}'\n1 file was checked.\nDone, but 1 error"
        " occurred ❌💥❌\n"
    )


@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
def test_invalid_line_length(runner, file):
    args = ["-l", 3, file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 2
    expected = (
        "Usage: main [OPTIONS] [FILES]...\nTry 'main --help' for help.\n\nError: Invalid"
        " value for '-l' / '--line-length': 3 is not in the range x>=4.\n"
    )
    assert result.output.replace("main -h", "main --help") == expected


def test_invalid_multiline_types_py(runner):
    file = "tests/test_files/error_files/py_file_error_multiline_types.py"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'InvalidRstError: ERROR: File "{os.path.abspath(file)}", line 10:\nMulti-line'
        f" type hints are not supported.\nFailed to format '{os.path.abspath(file)}'\n1"
        " file was checked.\nDone, but 1 error occurred ❌💥❌\n"
    )


def test_invalid_pyproject_toml(runner):
    file = "tests/test_files/test_file.rst"
    args = [
        "-p",
        "tests/test_files/error_files/bad_pyproject.toml",
        file,
    ]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 2
    expected = (
        "Usage: main [OPTIONS] [FILES]...\nTry 'main --help' for help.\n\nError: Config"
        " key extend_exclude must be a list\n"
    )
    assert result.output.replace("main -h", "main --help") == expected


def test_invalid_rst_file(runner):
    args = ["-", "tests/test_files/test_file.rst"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 2
    assert result.output == "ValueError: stdin can not be used with other paths\n"


def test_invalid_sphinx_metadata_rst(runner):
    file = "tests/test_files/error_files/test_invalid_sphinx_metadata.rst"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'InvalidRstError: ERROR: File "{os.path.abspath(file)}", line 2:\nNon-empty Sphinx'
        " `:nocomments:` metadata field. Please remove field body or omit"
        f" completely.\nFailed to format '{os.path.abspath(file)}'\n1 file was"
        " checked.\nDone, but 1 error occurred ❌💥❌\n"
    )


def test_invalid_syntax_rst(runner):
    file = "tests/test_files/error_files/test_invalid_syntax.rst"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        "SyntaxError: unterminated string literal (detected at line 1):\n\nFile"
        f' "{os.path.abspath(file)}", line 3:\nx = ["this is not valid code]\n    '
        " ^\n1 file was checked.\nDone, but 1 error occurred ❌💥❌\n"
    )


def test_keep_blanks_between_directives(runner):
    # Extra blank lines between a directive (with a body) and a following block.
    source = ".. option:: head\n\n   text\n\n\n.. option: more\n"
    assert runner.invoke(main, args=["-"], input=source).output == (
        ".. option:: head\n\n    text\n\n.. option: more\n"
    )
    result = runner.invoke(main, args=["--keep-blanks", "-"], input=source)
    assert result.exit_code == 0
    assert result.output == ".. option:: head\n\n    text\n\n\n.. option: more\n"


def test_keep_blanks_between_enumerated_items(runner):
    source = "1. one\n\n2. two\n"
    assert runner.invoke(main, args=["-"], input=source).output == "1. one\n2. two\n"
    result = runner.invoke(main, args=["--keep-blanks", "-"], input=source)
    assert result.exit_code == 0
    assert result.output == source


def test_keep_blanks_between_list_items(runner):
    # Without the option, blank lines between list items are collapsed.
    source = "- bullet\n\n- bullet\n"
    assert runner.invoke(main, args=["-"], input=source).output == (
        "- bullet\n- bullet\n"
    )
    result = runner.invoke(main, args=["--keep-blanks", "-"], input=source)
    assert result.exit_code == 0
    assert result.output == source


def test_keep_blanks_default(runner):
    # Without the option, blank lines between list items are not preserved.
    source = "- a\n\n- b\n"
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == "- a\n- b\n"


def test_keep_blanks_multiple_blanks_before_section(runner):
    # Multiple blank lines before a section are normally collapsed to one but
    # are preserved with --keep-blanks.
    source = "text\n\n\nHeader\n======\n"
    args = ["--keep-blanks", "-pA", "--no-center-section-titles", "-"]
    assert (
        runner.invoke(
            main,
            args=["-pA", "--no-center-section-titles", "-"],
            input=source,
        ).output
        == "text\n\nHeader\n======\n"
    )
    result = runner.invoke(main, args=args, input=source)
    assert result.exit_code == 0
    assert result.output == source


def test_keep_blanks_only_adds_blanks(runner):
    # --keep-blanks must never collapse blank lines below what the default
    # formatter produces between sibling blocks.
    source = "Header\n======\n\n.. note::\n\n    A note.\n\nTail.\n"
    args = ["-pA", "--no-center-section-titles", "-"]
    default = runner.invoke(main, args=args, input=source).output
    kept = runner.invoke(main, args=["--keep-blanks", *args], input=source).output
    assert kept == default


def test_keep_blanks_only_adds_blanks_secondary(runner):
    # --keep-blanks must never collapse blank lines below what the default
    # formatter produces between sibling blocks.
    source = ".. option:: BS\n\n   .. TODO\n\n   Warns\n\n.. option:: CA\n"
    args = ["-pA", "-"]
    default = runner.invoke(main, args=args, input=source).output
    kept = runner.invoke(main, args=["--keep-blanks", *args], input=source).output
    assert kept == default


@pytest.mark.parametrize("length", test_line_length)
@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
def test_line_length(runner, length, file):
    args = ["-l", length, file]
    result = runner.invoke(main, args=args, catch_exceptions=False)
    assert result.exit_code == 0
    assert result.output == (
        f"Reformatted '{os.path.abspath(file)}'.\n1 out of 1 file were"
        " reformatted.\nDone! 🎉\n"
    )
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_line_length_resolution__black_docstrfmt_set(runner):
    # black and docstrfmt is set, should use docstrfmt value
    args = ["-p", "tests/test_files/pyproject-line-length_black+docstrfmt.toml"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.startswith("Reformatted")
    with open(args[1], "rb") as f:
        toml_config = toml.load(f)
    result = runner.invoke(
        main,
        args=args + ["-l", toml_config["tool"]["docstrfmt"]["line-length"]],
    )
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_line_length_resolution__black_set(runner):
    # black is set, should use black value
    args = ["-p", "tests/test_files/pyproject-line-length_black.toml"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.startswith("Reformatted")
    with open(args[1], "rb") as f:
        toml_config = toml.load(f)
    # should not reformat again
    result = runner.invoke(
        main,
        args=args + ["-l", toml_config["tool"]["black"]["line-length"]],
    )
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_line_length_resolution__cli_black_docstrfmt_set(runner):
    # cli, black, and docstrfmt is set, should use cli value
    args = ["-p", "tests/test_files/pyproject-line-length_black+docstrfmt.toml"]
    result = runner.invoke(main, args=args + ["-l", 125])
    assert result.exit_code == 0
    assert result.output.startswith("Reformatted")
    result = runner.invoke(main, args=args + ["-l", 126])
    assert result.exit_code == 0
    assert result.output.startswith("Reformatted")


def test_line_length_resolution__docstrfmt_set(runner):
    # docstrfmt is set, should use docstrfmt value
    args = ["-p", "tests/test_files/pyproject-line-length_docstrfmt.toml"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.startswith("Reformatted")
    with open(args[1], "rb") as f:
        toml_config = toml.load(f)
    result = runner.invoke(
        main,
        args=args + ["-l", toml_config["tool"]["docstrfmt"]["line-length"]],
    )
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_line_length_resolution__none_set(runner):
    # None is set, should default to black default
    file = "tests/test_files/pyproject-line-length_none.toml"
    args = ["-p", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"
    result = runner.invoke(main, args=args + ["-l", DEFAULT_LINE_LENGTH])
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_nested_bullet_in_enumerated_list_preserves_bullets(runner):
    """A bullet list nested inside an enumerated list must stay bulleted.

    Regression: previously the inherited ``current_ordinal`` from the outer enumerated
    list leaked into the nested bullet list, causing each ``-`` item to be rewritten as
    a continuing numeric enumerator.

    """
    source = (
        "1. First item\n"
        "\n"
        "   - Nested bullet a\n"
        "   - Nested bullet b\n"
        "\n"
        "2. Second item\n"
    )
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == source


def test_nested_enumerated_in_bullet_list_restarts_each_item(runner):
    """Enumerated lists nested under separate bullet items each restart at 1."""
    source = (
        "- First bullet\n"
        "\n"
        "  1. Nested enum\n"
        "  2. Nested enum\n"
        "\n"
        "- Second bullet\n"
        "\n"
        "  1. Another nested enum\n"
        "  2. Another nested enum\n"
    )
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == source


@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
@pytest.mark.parametrize("newline", [os.linesep, NON_NATIVE_NEWLINE])
def test_newline_preserved(runner, tmp_path, file, newline):
    with open(file, encoding="utf-8") as source_file:
        source_content = source_file.read()
    test_file_path = tmp_path / os.path.basename(file)
    with open(test_file_path, "w", encoding="utf-8", newline=newline) as test_file:
        test_file.write(source_content)

    cli_args = ["-l", 80, test_file_path.resolve().as_posix()]
    result = runner.invoke(main, args=cli_args)
    assert result.exit_code == 0
    assert result.output.endswith("1 out of 1 file were reformatted.\nDone! 🎉\n")
    with open(test_file_path, encoding="utf-8") as output_file:
        output_file.read()
        assert output_file.newlines == newline


def test_no_format_python_code_blocks(runner):
    file = ".. code-block:: python\n\n    def example_function():\n"
    args = ["-t", "rst", "-l", 80, "-r", file, "--no-format-python-code-blocks"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == file


def test_option_list(runner):
    source = (
        "-a            Output all.\n"
        "-b file       Take input from *file*.\n"
        "-c, --count   Short and long form together.\n"
        "--input=FILE  A long option with an argument.\n"
        "\n"
        "    It has two paragraphs.\n"
        "\n"
        "/V            A DOS/VMS-style option.\n"
    )
    expected = (
        "-a\n"
        "    Output all.\n"
        "\n"
        "-b file\n"
        "    Take input from *file*.\n"
        "\n"
        "-c, --count\n"
        "    Short and long form together.\n"
        "\n"
        "--input=FILE\n"
        "    A long option with an argument.\n"
        "\n"
        "    It has two paragraphs.\n"
        "\n"
        "/V\n"
        "    A DOS/VMS-style option.\n"
    )
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected
    # The formatted output is stable.
    result = runner.invoke(main, args=["-"], input=expected)
    assert result.exit_code == 0
    assert result.output == expected


def test_ordered_marker_hash_preserves_non_default_lists(runner):
    """A "#" auto-enumerator always restarts at 1, so lists that cannot be reproduced by it (a non-1 start, or a lettered sequence) keep their markers."""
    non_one_start = runner.invoke(
        main,
        args=["--ordered-marker", "#", "-"],
        input="3. Foo\n4. Bar\n",
    )
    assert non_one_start.exit_code == 0
    assert non_one_start.output == "3. Foo\n4. Bar\n"

    lettered = runner.invoke(
        main,
        args=["--ordered-marker", "#", "-"],
        input="a. Foo\nb. Bar\n",
    )
    assert lettered.exit_code == 0
    assert lettered.output == "a. Foo\nb. Bar\n"


def test_ordered_marker_hash_rewrites_numbers(runner):
    """With "--ordered-marker #" a plain arabic list starting at 1 is rewritten to use the "#" auto-enumerator, and an existing "#" list is kept as-is."""
    result = runner.invoke(
        main,
        args=["--ordered-marker", "#", "-"],
        input="1. Foo\n2. Bar\n",
    )
    assert result.exit_code == 0
    assert result.output == "#. Foo\n#. Bar\n"

    kept = runner.invoke(
        main,
        args=["--ordered-marker", "#", "-"],
        input="#. One\n#. Two\n",
    )
    assert kept.exit_code == 0
    assert kept.output == "#. One\n#. Two\n"


def test_pyproject_toml(runner):
    args = ["-p", "tests/test_files/pyproject.toml"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output.startswith("Reformatted")
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_pyproject_toml_black_discovery_keys(runner):
    args = ["-p", "tests/test_files/pyproject-black-discovery.toml"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_pyproject_toml_black_force_exclude(runner):
    args = ["-p", "tests/test_files/pyproject-force-exclude.toml"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == "1 file was checked.\nDone! 🎉\n"


def test_python_attribute_docstring_after_enum_member(runner):
    file = '''
              import enum

              class TestStrEnum(enum.Enum):
                  """Documentation for this type."""

                  FOO = enum.auto()
                  """Documentation for the FOO."""
           '''

    file = textwrap.dedent(file).lstrip()
    ast.parse(file)  # check if input is valid Python code
    args = ["-t", "py", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == file


def test_python_docstring_after_attribute_assignment(runner):
    file = '''
              class Example:
                  def method(self):
                      self.value = 1
                      """Documentation for value."""
           '''

    file = textwrap.dedent(file).lstrip()
    ast.parse(file)  # check if input is valid Python code
    args = ["-t", "py", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == file


def test_python_docstring_after_tuple_assignment(runner):
    file = '''
              A, B = (1, 2)
              """Documentation for two names."""
           '''

    file = textwrap.dedent(file).lstrip()
    ast.parse(file)  # check if input is valid Python code
    args = ["-t", "py", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == file


def test_quiet(runner):
    args = ["-q", "-l", 80, "tests/test_files/test_file.rst"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == ""


@pytest.mark.parametrize(
    "file,file_type",
    [("tests/test_files/test_file.rst", "rst"), ("tests/test_files/py_file.py", "py")],
)
def test_raw_input(runner, file, file_type):
    with open(file, encoding="utf-8") as f:
        raw_file = f.read()
    args = ["-t", file_type, "-l", 80, "-r", raw_file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    args[-1] = output = result.output
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == output


def test_raw_input_rst_error(runner):
    file = "tests/test_files/error_files/test_invalid_rst_error.rst"
    with open(file, encoding="utf-8") as f:
        raw_file = f.read()
    args = ["-t", "rst", "-r", raw_file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 1
    assert result.output == (
        'ERROR: File "<raw_input>", line 3:\nMalformed table.\nText in column margin'
        " in table line 2.\n"
    )


def test_raw_input_rst_errors_py(runner):
    file = "tests/test_files/error_files/py_file_error_invalid_rst.py"
    with open(file, encoding="utf-8") as f:
        raw_file = f.read()
    args = ["-t", "py", "-r", raw_file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 1
    assert result.output.startswith(
        'ERROR: File "<raw_input>", line 50:\nMalformed table.\nText in column margin'
        " in table line 2.\n",
    )


def test_raw_input_rst_warning(runner):
    file = "tests/test_files/error_files/test_invalid_rst_warning.rst"
    with open(file, encoding="utf-8") as f:
        raw_file = f.read()
    args = ["-t", "rst", "-r", raw_file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 1
    assert result.output == (
        'WARNING: File "<raw_input>", line 1:\nBullet list ends without a blank line;'
        " unexpected unindent.\n"
    )


@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
def test_raw_output(runner, file):
    args = ["-o", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    if file.endswith("rst"):
        assert result.output.startswith(
            ".. meta::\n"
            "    :description: Simple file to test the formatting.\n"
            "    :keywords: rSt, formatter, test\n"
            "\n"
            "###########################\n"
            " A ReStructuredText Primer",
        )
    elif file.endswith("py"):
        assert result.output.startswith('"""This is an example python file"""')
    output = result.output
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == output


def test_raw_role(runner):
    source = (
        ".. role:: raw-html(raw)\n"
        "    :format: html\n"
        "\n"
        "A raw role: :raw-html:`<b>bold</b>` here.\n"
    )
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output.endswith("A raw role: :raw-html:`<b>bold</b>` here.\n")


def test_ref_role_escapes_target(runner):
    """Test escaped targets."""
    source = (
        "the :option:`\\`v`\n\nthe :option:`a\\`b <c\\`d>`\n\nthe :option:`a\\\\b`\n"
    )
    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == source


def test_rst_error(runner):
    file = "tests/test_files/error_files/test_invalid_rst_error.rst"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'ERROR: File "{os.path.abspath(file)}", line 3:\nMalformed table.\nText in'
        " column margin in table line 2.\nFailed to format"
        f" '{os.path.abspath(file)}'\n1 file was checked.\nDone, but 1 error occurred"
        " ❌💥❌\n"
    )


def test_rst_warning(runner):
    file = "tests/test_files/error_files/test_invalid_rst_warning.rst"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'WARNING: File "{os.path.abspath(file)}", line 1:\nBullet list ends without a'
        " blank line; unexpected unindent.\nFailed to format"
        f" '{os.path.abspath(file)}'\n1 file was checked.\nDone, but 1 error occurred"
        " ❌💥❌\n"
    )


def test_rst_warning_literal_block_expected_line(runner):
    file = "tests/test_files/error_files/test_literal_block_expected_warning.rst"
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f'WARNING: File "{os.path.abspath(file)}", line 6:\nLiteral block expected;'
        " none found.\nFailed to format"
        f" '{os.path.abspath(file)}'\n1 file was checked.\nDone, but 1 error occurred"
        " ❌💥❌\n"
    )


def test_section_invalid_adornments(runner):
    file = """
              ===
              One
              ===

              Two
              ---
              Some content.
           """

    file = textwrap.dedent(file).lstrip()
    args = ["-s", "#*|=-^\"'~+.`_:# ", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 2
    assert "Section adornments must be unique" in result.output


def test_section_reformatting(runner):
    file = """
              ###
              One
              ###

              ***
              Two
              ***

              Three
              =====

              Four
              ----

              Five
              ^^^^

              Six
              \"""

              *********
              Two again
              *********

              Some content.
           """

    fixed = """
              #####
               One
              #####

              *****
               Two
              *****

              Three
              =====

              Four
              ----

              Five
              ^^^^

              Six
              \"""

              ***********
               Two again
              ***********

              Some content.
            """

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    args = ["-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


@pytest.mark.parametrize(
    ("pyproject_toml_file", "fixed"),
    [
        (
            "tests/test_files/pyproject-section-adornments.toml",
            """
                =====
                 One
                =====

                -----
                 Two
                -----

                Three
                ~~~~~

                Four
                ++++

                Five
                ....

                -----------
                 Two again
                -----------

                Some content.
                """,
        ),
        (
            "tests/test_files/pyproject-section-adornments_no_overline.toml",
            """
                One
                ===

                Two
                ---

                Three
                ~~~~~

                Four
                ++++

                Five
                ....

                Two again
                ---------

                Some content.
                """,
        ),
    ],
)
def test_section_reformatting_adornments__from_pyproject(
    runner,
    pyproject_toml_file,
    fixed,
):
    file = """
        #####
         One
        #####

        *****
         Two
        *****

        Three
        =====

        Four
        ----

        Five
        ^^^^

        ***********
         Two again
        ***********

        Some content.

    """

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    args = ["-p", pyproject_toml_file, "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_center_titles(runner):
    file = """
              ###
              One
              ###

              ***
              Two
              ***

              Three
              =====

              Some content.
           """

    fixed = """
              #####
               One
              #####

              *****
               Two
              *****

              Three
              =====

              Some content.
            """

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    args = ["-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_custom_adornments(runner):
    file = """
              ===
              One
              ===

              Two
              ---

              Three
              ~~~~~

              Four
              ++++

              Five
              ....

              Six
              '''

              Two again
              ---------

              Some content.
           """

    fixed = """
               One
               ###

               Two
               ***

               Three
               =====

               Four
               ----

               Five
               ^^^^

               Six
               \"""

               Two again
               *********

               Some content.
            """

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    args = ["-s", '#*=-^"', "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_docutils_title_width(runner):
    file = """
              ****
              示例标题
              ****

              タイトル
              ####

              Café
              =====

              Some content.
           """

    fixed = """
              **********
               示例标题
              **********

              タイトル
              ########

              Café
              ====

              Some content.
            """

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    args = ["-pA", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_insufficient_adornments(runner):
    file = """
              ===
              One
              ===

              Two
              ---

              Three
              ~~~~~
              Some content.
           """

    file = textwrap.dedent(file).lstrip()
    args = ["-s", "=:", "-r", file, "-o"]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 1
    assert "there are only 2 adornments to pick from" in result.output


def test_section_reformatting_no_center_titles(runner):
    file = """
              ###
              One
              ###

              ***
              Two
              ***

              Three
              =====

              Some content.
           """

    fixed = """
              ###
              One
              ###

              ***
              Two
              ***

              Three
              =====

              Some content.
            """

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    args = ["--no-center-section-titles", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_numpydoc(runner):
    file = '''
              def function(param1: str, param2: int) -> None:
                  """This is a docstring for a python function.

                  This is the summary.

                  Parameters
                  ----------
                  param1
                     Description for param1.
                  param2
                     Description for param2.

                  Returns
                  -------
                     Absolutely nothing.
                  """
                  pass
           '''

    fixed = '''
               def function(param1: str, param2: int) -> None:
                   """This is a docstring for a python function.

                   This is the summary.

                   Parameters
                   ----------

                   param1
                       Description for param1.

                   param2
                       Description for param2.

                   Returns
                   -------

                       Absolutely nothing.

                   """
                   pass
           '''

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    ast.parse(fixed)  # check if expectation is valid Python code
    args = ["-pA", "-t", "py", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_preserve_adornments(runner):
    file = """
              ===
              One
              ===

              Two
              ---

              Three
              ~~~~~

              Four
              ++++

              Five
              ....

              Six
              '''

              Two again
              ---------

              Some content.
           """

    fixed = """
              =====
               One
              =====

              Two
              ---

              Three
              ~~~~~

              Four
              ++++

              Five
              ....

              Six
              '''

              Two again
              ---------

              Some content.
            """

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    args = ["-pA", "-r", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_python_adornments(runner):
    file = '''
    """This is an example python file."""


    class ExampleClass:
        """This is a class docstring example.

        ###
        One
        ###

        ***
        Two
        ***

        Three
        =====

        Four
        ----

        Five
        ^^^^

        Six
        \\"""

        *********
        Two again
        *********

        Some content.

        """

    '''

    fixed = '''
    """This is an example python file."""


    class ExampleClass:
        """This is a class docstring example.

        #####
         One
        #####

        *****
         Two
        *****

        Three
        =====

        Four
        ----

        Five
        ^^^^

        Six
        \\"""

        ***********
         Two again
        ***********

        Some content.

        """

    '''

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    ast.parse(fixed)  # check if expectation is valid Python code
    args = ["-t", "py", "-or", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_section_reformatting_python_preserve_adornments(runner):
    file = '''
    """This is an example python file."""


    class ExampleClass:
        """This is a class docstring example.

        ===
        One
        ===

        Two
        ---

        Three
        ~~~~~

        Four
        ++++

        Five
        ....

        Six
        \'''

        Two again
        ---------

        Some content.

        """

    '''

    fixed = '''
    """This is an example python file."""


    class ExampleClass:
        """This is a class docstring example.

        =====
         One
        =====

        Two
        ---

        Three
        ~~~~~

        Four
        ++++

        Five
        ....

        Six
        \'''

        Two again
        ---------

        Some content.

        """

    '''

    file = textwrap.dedent(file).lstrip()
    fixed = textwrap.dedent(fixed).lstrip()
    ast.parse(fixed)  # check if expectation is valid Python code
    args = ["-pA", "-t", "py", "-or", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert result.output == fixed


def test_simple_table_cjk_width(runner):
    source = "===== =====\n中文  abc\n===== =====\n"
    expected = "==== ===\n中文 abc\n==== ===\n"

    result = runner.invoke(main, args=["-"], input=source)
    assert result.exit_code == 0
    assert result.output == expected

    doctree = publish_doctree(result.output)
    assert [
        node.astext() for node in doctree.findall() if node.tagname == "system_message"
    ] == []


@pytest.mark.parametrize(
    "file,file_type",
    [("tests/test_files/test_file.rst", "rst"), ("tests/test_files/py_file.py", "py")],
)
def test_stdin(runner, file, file_type):
    with open(file, encoding="utf-8") as f:
        raw_file = f.read()
    args = ["-t", file_type, "-l", 80, "-"]
    result = runner.invoke(main, args=args, input=raw_file)
    assert result.exit_code == 0
    output = result.output
    result = runner.invoke(main, args=args, input=output)
    assert result.exit_code == 0
    assert result.output == output


@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
def test_too_small_line_length(runner, file):
    args = ["-l", 4, file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 1
    assert result.output.startswith("ValueError: Invalid starting width")


def test_type_replaced(runner, tmp_path):
    file = "tests/test_files/error_files/py_file_type_field_removal.py"
    args = ["-o", file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert (
        result.output
        == '"""This is an example python file"""\n\n\nclass ExampleClass:\n    def'
        ' __init__(self, arg, *args, **kwargs):\n        """First doc str\n\n       '
        " :param arg: Arg\n        :param list args: Args\n        :param dict kwargs:"
        " Kwargs but with a really long description that will need to\n            be"
        " rewrapped because it is really long and won't fit in the default 88\n"
        "            characters.\n\n        :returns: Returns\n\n        :var str arg:"
        ' Arg\n\n        """\n'
    )


def test_unreadable_file_invalid_encoding(runner):
    file = os.path.abspath("tests/test_files/invalid_encoding.rst")
    with open(file, "wb") as f:
        f.write(b"Caf\xe9\n")
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output.startswith("UnicodeDecodeError: 'utf-8' codec can't decode")
    assert result.output.endswith(
        f"Failed to format '{file}'\n1 file was checked.\n"
        "Done, but 1 error occurred ❌💥❌\n"
    )


def test_unreadable_file_permission_denied(monkeypatch, runner):
    file = os.path.abspath("tests/test_files/test_file.rst")

    def deny(path, *args, **kwargs):
        if str(path) == file:
            raise PermissionError(13, "Permission denied", file)
        return open(path, *args, **kwargs)

    # Running the tests as root would ignore the file's mode, so fake the failure.
    monkeypatch.setattr("docstrfmt.main.open", deny, raising=False)
    result = runner.invoke(main, args=[file])
    assert result.exit_code == 1
    assert result.output == (
        f"PermissionError: [Errno 13] Permission denied: {file!r}\n"
        f"Failed to format '{file}'\n1 file was checked.\n"
        "Done, but 1 error occurred ❌💥❌\n"
    )


@pytest.mark.parametrize("verbose", ["-v", "-vv", "-vvv"])
@pytest.mark.parametrize(
    "file",
    ["tests/test_files/test_file.rst", "tests/test_files/py_file.py"],
)
def test_verbose(runner, verbose, file):
    args = [verbose, file]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0

    file_path = os.path.abspath(file)
    suffix = (
        f"{os.path.basename(file)}' is formatted correctly. Nice!\n1 file was"
        " checked.\nDone! 🎉\n"
    )
    if file.endswith("rst"):
        results = [
            ("File '", suffix),
            (f"Checking {file_path}\nFile '", suffix),
        ]
    else:
        results = [
            ("Docstring for module 'py_file' in file", suffix),
            (f"Checking {file_path}\nDocstring for module 'py_file' in file", suffix),
        ]
    results.append(
        (
            (
                "Checking"
                f" {file_path}\n============================================================\n-"
                " document"
            ),
            suffix,
        ),
    )
    level = verbose.count("v")
    startswith, endswith = results[level - 1]
    assert result.output.startswith(startswith)
    assert result.output.endswith(endswith)
