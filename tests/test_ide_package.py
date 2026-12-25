"""The helper's package stands by itself.

`smcint setup` copies smcint/ide, and nothing else of smcint, to where the
task runs it from, and the task's interpreter is told to look nowhere but
there and in the standard library (SPEC D13, D17). An import of anything
else would work in a checkout and fail, or worse, be found somewhere it
should not be, in the copy.
"""
import ast
import os
import sys

from smcint.ide import version


def imports(name):
    """Every module one file of the package imports, by its full name."""
    with open(os.path.join(version.PACKAGE, name), encoding="utf-8") as file:
        tree = ast.parse(file.read())
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "%s imports relatively" % name
            found.extend("%s.%s" % (node.module, alias.name)
                         for alias in node.names)
    return found


EVERY = [(name, module) for name in version.sources()
         for module in imports(name)]


def test_the_package_has_modules_and_they_import_something():
    assert len(version.sources()) > 15 and len(EVERY) > 50


def test_nothing_in_the_package_imports_another_part_of_smcint():
    outside = [(name, module) for name, module in EVERY
               if module.split(".")[0] == "smcint"
               and module.split(".")[:2] != ["smcint", "ide"]]

    assert outside == []


def test_everything_else_it_imports_is_the_standard_library():
    foreign = [(name, module) for name, module in EVERY
               if module.split(".")[0] not in sys.stdlib_module_names
               and module.split(".")[0] != "smcint"]

    assert foreign == []


def test_the_package_has_no_folder_of_modules_that_would_not_be_copied():
    folders = [name for name in os.listdir(version.PACKAGE)
               if os.path.isdir(os.path.join(version.PACKAGE, name))
               and name != "__pycache__"]

    assert folders == []
