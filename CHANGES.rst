############
 Change Log
############

************
 Unreleased
************

**Added**

- Added support for missing docutils roles and directives.
- Added ``--custom-directive`` and ``--custom-role`` command-line options (and matching
  ``custom_directives`` / ``custom_roles`` keys in ``[tool.docstrfmt]``) so end users
  can explicitly register custom directives and roles. Directive entries may be plain
  names or tables that opt out of the default raw handling (``raw = false``) so the
  body is reformatted as reST.
- Added support for tables with cells that span multiple rows or columns. Such
  tables are now formatted as grid tables instead of raising
  ``NotImplementedError``.
- Added support for Python 3.15.
- Add documentation at https://docstrfmt.readthedocs.io

**Fixed**

- Fixed ``TypeError`` occurring when ``include`` or ``exclude_also`` options present
  under ``[tool.black]`` in ``pyproject.toml``.
- The rows of a ``csv-table`` directive are no longer merged into a single line.
- Fixed ``IndexError`` occurring when formatting bodies with duplicate targets.
- The caption and options of the ``table`` directive are now preserved.
- Fixed directive option values that span multiple lines losing their indentation and
  breaking out of the directive.
- Fixed unnecessary backslash-space escapes around inline markup next to Unicode
  punctuation.
- Fixed the body of ``versionadded``, ``versionchanged``, ``deprecated`` and
  ``versionremoved`` directives being deleted when there is also text on the same line
  as the version.
- Fixed definition list classifiers (e.g., ``value : int``) being dropped.
- Fixed directive arguments that span multiple lines (e.g., multiple signatures in
  ``py:function``) losing their indentation and breaking out of the directive.
- Fixed ``--check`` caching files that still need formatting when more than one file
  is checked, which made the next ``--check`` run pass.
- Fixed a traceback when a single file cannot be read, for example because of its
  permissions or because it is not valid UTF-8. The error is now reported like any
  other formatting error.
- The daemon now responds with ``400 Bad Request`` and the error message in the
  response body when the input is not valid reStructuredText or the ``X-Line-Length``
  header is not an integer, instead of a generic ``500 Internal Server Error``.

********************
 2.2.1 (2026/08/28)
********************

**Fixed**

- Fixed directory exclusions skipping root files when the invocation directory
  shares an excluded name such as ``build``.
- Fixed rST width calculations for CJK/full-width and combining characters by
  using docutils column width semantics for section titles, simple tables, and
  line wrapping.

********************
 2.2.0 (2026/06/21)
********************

**Added**

- Added command-line option ``--indent-width`` (4 as default) to control
  spaces per indent level.
- Added command-line option ``--keep-blanks`` to keep extra blank lines
  between sections as they appear in source.
- Added command-line option ``--ordered-marker``.
  Default ``1`` keeps explicit numbering; ``#`` uses ``#`` auto-enumerator.

**Fixed**

- Fixed ``IndexError`` when checking attribute docstrings after ``enum.Enum`` members.
- Fixed references containing a backslash or backtick being emitted unescaped.

********************
 2.1.1 (2026/06/12)
********************

**Fixed**

- Fixed bullet lists nested inside enumerated lists being rewritten as continuing
  numeric enumerators (e.g. ``-`` items becoming ``2.``, ``3.``). The
  ``current_ordinal`` from the outer enumerated list no longer leaks into nested
  bullet lists.

********************
 2.1.0 (2026/06/07)
********************

**Added**

- Added command-line option ``--center-section-titles/--no-center-section-titles`` to
  control whether section titles with overlines are centered with a leading space.
- Added command-line option ``--bullet-list-marker`` or ``-b`` to configure the bullet
  character used for unordered lists (``-``, ``*``, or ``+``). Defaults to ``-`` for
  backward compatibility.

**Changed**

- Command-line options now take precedence over the corresponding ``pyproject.toml``
  settings consistently; previously ``section-adornments`` set in ``pyproject.toml``
  overrode an explicit ``--section-adornments``.

**Fixed**

- Fixed ``TypeError: main() missing 1 required positional argument: 'line_length'``
  with click 8.4+ when ``--pyproject-config`` is given explicitly and the
  configuration sets ``line-length``. Configuration values now flow through click's
  default map instead of being written into ``context.params``.
- Fixed handling of 'changes' directives (``deprecated``, ``versionadded``,
  ``versionchanged``, and ``versionremoved``) and will now format the description text
  within the content body of the directive.
- Fixed an issue where ``:literal:`` roles were being replaced with literal formatting
  (surrounded with double backticks) when the literal string ended with an escaped
  space or ``\n``.
- Fixed stale cache hits when formatting options change: the file cache key now
  incorporates every option that affects output (e.g., ``--section-adornments``,
  ``--bullet-list-marker``), so files reformat instead of being skipped after such
  options change.
- Single-file invocations now use the file cache; previously only runs with two or more
  files consulted and updated it.

********************
 2.0.2 (2026/02/07)
********************

**Fixed**

- Fixed resolving section adornments from pyproject.toml.

********************
 2.0.1 (2025/12/27)
********************

**Fixed**

- Fixed formatting of Python code blocks with continuation lines in docstrings.

********************
 2.0.0 (2025/11/20)
********************

**Added**

- Added support for Python 3.14.
- Added ability to skip formatting Python code blocks with the
  ``--format-python-code-blocks/--no-format-python-code-blocks`` or ``-N`` command-line
  argument.
- Added command-line option ``--section-adornments`` or ``-s`` to control section header
  adornments.
- Added command-line argument ``--preserve-adornments`` or ``-pA`` to preserve
  user-defined section adornments.

**Changed**

- Changed default section heading adornments to match the ones described at
  https://devguide.python.org/documentation/markup/#sections.

**Fixed**

- Fixed line length resolution order. The order is now: 1. Command line argument 2.
  ``pyproject.toml`` setting 3. Black config setting 4. Default of 88
- Image and Unicode substitution definitions were not being formatted correctly.
- Files specified in pyproject are now parsed correctly.
- Fixed issue when loading cache in certain environments.

**Removed**

- Removed support for Python 3.9.

*********************
 1.11.1 (2025/08/26)
*********************

**Fixed**

- Fixed an issue where footnotes were getting malformed when using auto-numbering.
- Switch to package ``roman`` for roman numeral parsing.

*********************
 1.11.0 (2025/08/15)
*********************

**Added**

- Added support for Python 3.13.
- Added support for citation role.
- Added support for doctest blocks.

**Changed**

- Relaxed pins from dependencies, keeping only the lower pins. This allows docstrfmt to
  be installed alongside other packages more easily.
- Comment blocks that do not contain new-line characters are now kept on a single output
  line.
- In Python 3.11+, use ``tomllib`` to parse ``pyproject.toml``.

**Fixed**

- Fixed handling of "Title over/underline too short" warnings.
- Fixed parsing of config options from ``pyproject.toml``.
- Fixed performance issues when executing from a directory with many files.

**Removed**

- Removed support for Python 3.8.

*********************
 1.10.0 (2025/02/25)
*********************

**Added**

- Added support for meta directive.

**Changed**

- Better line number reporting for syntax errors in Python code blocks.

**Fixed**

- When processing Python files, the file is now fully processed and all errors are
  reported at once.
- Fixed compatibility issue with Sphinx.

********************
 1.9.0 (2024/08/26)
********************

**Added**

- Added support to run using ``python -m``.

**Changed**

- Relaxed sphinx dependency.

**Fixed**

- Line length is now correctly resolved. Previously, it was always set to 88.
- Fix handling of ``.. code::`` blocks. They should now be correctly formatted to ``..
  code-block::``.

********************
 1.8.0 (2024/07/28)
********************

**Added**

- Added support for nested tables.
- Added support for arbitrary directives.
- Added support for arbitrary roles.

**Fixed**

- Incorrect import of ``dataclass``.

********************
 1.7.0 (2024/07/25)
********************

**Added**

- Added support for ``code-block`` directive.
- Added support for ``highlight`` directive.
- Added support for Sphinx metadata fields.
- Added support for Sphinx Python directives.

********************
 1.6.1 (2023/12/12)
********************

**Fixed**

- Fix incorrect blank line padding around ``:returns:`` and ``:raises:`` fields.

********************
 1.6.0 (2023/12/10)
********************

**Added**

- Added more missing roles.
- Added support for Python 3.11.
- Added support for Python 3.12.

**Changed**

- Improved field sorting and formatting.
- Improved handling of ``:param:`` and ``:type:`` fields.
- Bumped ``black``, ``docutils``, ``libcst``, ``platformdirs``, and ``sphinx`` to latest
  versions.

**Fixed**

- Fix ``:raises:`` field not supporting types.

**Removed**

- Removed support for Python 3.6.
- Removed support for Python 3.7.

********************
 1.5.1 (2022/09/01)
********************

**Fixed**

- Fix ``ImportError`` when importing from black. Pinned black to 22.8.*.

********************
 1.5.0 (2022/07/19)
********************

**Added**

- Added a flag to skip the cache.

**Fixed**

- Fix ``AttributeError`` when accessing ``rawsource`` during the handling ``Text``
  nodes.

********************
 1.4.4 (2022/02/06)
********************

**Changed**

- Bump maximum version of ``click`` from ``8.0.0`` to ``9.0.0``.
- Bump minimum version of ``black`` to ``22``.

********************
 1.4.3 (2021/11/19)
********************

**Fixed**

- An issue where docstrfmt would not properly find the ``pyproject.toml`` file.

********************
 1.4.2 (2021/11/16)
********************

**Changed**

- Switch from unmaintained ``appdirs`` to the replacement ``platformdirs``.

**Fixed**

- An issue where the summary line of docstring was incorrectly wrapped.

********************
 1.4.1 (2021/09/10)
********************

**Added**

- Add ``appdirs`` dependency.

********************
 1.4.0 (2021/07/30)
********************

**Added**

- Add Pre-commit hooks.

********************
 1.3.0 (2021/07/16)
********************

**Added**

- Add a check for blank fields and raise an error when found.
- Add ``toml`` dependency.

********************
 1.2.0 (2021/06/15)
********************

**Added**

- Add ability to specify config setting from ``pyproject.toml``.

********************
 1.1.4 (2021/05/18)
********************

**Changed**

- Use click<8.0.0 due to an issue with globbing on Windows.

**Fixed**

- Fix bug where exclude paths were not being excluded properly.

********************
 1.1.3 (2021/05/10)
********************

**Changed**

- Paths are now casted to string when parsing rst with docutils.

**Fixed**

- Fixed import error with sphinx>=4.0.0.

********************
 1.1.2 (2021/05/04)
********************

**Fixed**

- Fixed issue when `target_version` is not set in `pyproject.toml`.

********************
 1.1.1 (2021/05/04)
********************

**Added**

- Added `currentmodule`, `function`, and `py:function` directives.

**Changed**

- Updated black config parsing.

**Fixed**

- Fixed import error when parsing black config.

********************
 1.1.0 (2021/02/18)
********************

- Make docstrfmt operate in parallel when processing more than 2 files similar to
  psf/black.
- Added a caching mechanism similar to psf/black has so files that haven't changed from
  the last run won't be checked again.

********************
 1.0.3 (2021/01/23)
********************

**Added**

- Support for asynchronous functions.
- Ability to remove the blank line at the end of docstrings.

**Changed**

- Python file parsing now uses `libcst <https://libcst.readthedocs.io/en/latest>`_.
- When misformatted files are found, location info is printed with the line where the
  error is found if possible.

**Fixed**

- Bug where some raw docstrings were not being formatted.
- Bug where some syntax errors in python blocks were not caught or raised correctly.

********************
 1.0.2 (2020/12/27)
********************

**Fixed**

- Fix UnicodeEncodeError in Windows Github Actions jobs.

********************
 1.0.1 (2020/12/27)
********************

**Changed**

- Open files with ``UTF-8`` encoding.

**Fixed**

- Fix encoding/decoding errors when opening files on Windows.

********************
 1.0.0 (2020/12/26)
********************

- First official docstrfmt release!

*************************
 1.0.0.pre0 (2020/12/26)
*************************

- Forked from `dzhu/rstfmt <https://github.com/dzhu/rstfmt>`_
- Renamed to docstrfmt
- Added ability to format Python docstrings
- Switched to click for argument parsing
- Formatted code with black
- Made code easier to read
- Added more rst constructs
- Added more tests
