#!/usr/bin/env python3
"""
vm/check_imports.py (2026-11-29): every third-party module the judge and the designs import must import in the venv.

Found on 2026-11-24: `import lightgbm` failed as so_runner on so-vm (`libgomp.so.1: cannot open shared object file`;
the minimal Ubuntu Server install lacks the OpenMP runtime the Linux wheel loads), so exp01 would have crashed. The
list is not kept by hand: it is read from the import statements of so/, experiments/ and scripts/ (absolute imports
whose top-level name is neither the standard library nor the workspace's own), plus the scipy modules that sklearn
and the designs load indirectly. Standard library only; it opens no data file.

Two commands, so the scan can run as root in nico's clone and the import as so_runner (who cannot read that clone):

    python3 -I vm/check_imports.py list <workspace>          one module per line
    <venv python> -I vm/check_imports.py import <module>...  OK / FAIL per module; exit 1 on any FAIL

vm/check_vm_access.sh runs both (section "Python and packages"); vm/setup_vm.sh runs that check at its end, so the
linux-setup CI job runs it too. On GitHub's Ubuntu image libgomp1 is usually present already (it comes with GCC), so
CI shows that the check runs; the VM's own run shows that the packages import there.
"""

import ast
import importlib
import sys
from pathlib import Path

# THE FOLDERS WHOSE IMPORTS COUNT (THE JUDGE, THE DESIGNS AND THE RUN SCRIPTS)
SCAN_FOLDER_LIST = ["so", "experiments", "scripts"]
# MODULES LOADED INDIRECTLY (sklearn AND THE DESIGNS' MODELS USE SCIPY'S LINEAR ALGEBRA)
ALWAYS_LIST = ["scipy", "scipy.linalg"]
# PACKAGES WHOSE SUBMODULE IMPORTS ARE KEPT AS WRITTEN (sklearn.linear_model, ...): A PACKAGE CAN IMPORT WHILE ONE OF
# ITS SUBMODULES CANNOT
SUBMODULE_PACKAGE_SET = {"scipy", "sklearn"}


# FUNCTION: THE WORKSPACE'S OWN TOP-LEVEL NAMES (PACKAGES AND SCRIPT MODULES)
def get_local_name_set(workspace_path_in):
    """
    Args:
        workspace_path_in (Path): The workspace root

    Returns:
        set[str]: so, experiments and the stem of every .py file in scripts/ and tests/ (imported by bare name there)
    """
    # SCRIPTS IMPORT EACH OTHER BY FILE NAME (sys.path HOLDS scripts/)
    name_set = {"so", "experiments"}
    for folder_str in ["scripts", "tests"]:
        name_set |= {path.stem for path in (workspace_path_in / folder_str).glob("*.py")}
    return name_set


# FUNCTION: THE THIRD-PARTY MODULES THE WORKSPACE IMPORTS
def get_third_party_module_list(workspace_str_in):
    """
    Args:
        workspace_str_in (str): The workspace root

    Returns:
        list[str]: Sorted module names (top-level, or as written for SUBMODULE_PACKAGE_SET), with ALWAYS_LIST
    """
    # ABSOLUTE IMPORTS ONLY; RELATIVE IMPORTS ARE THE WORKSPACE'S OWN
    workspace_path = Path(workspace_str_in)
    local_set = get_local_name_set(workspace_path)
    module_set = set(ALWAYS_LIST)
    for folder_str in SCAN_FOLDER_LIST:
        for file_path in sorted((workspace_path / folder_str).rglob("*.py")):
            if ".worktrees" in file_path.parts:
                continue
            tree = ast.parse(file_path.read_text(encoding="utf-8"), str(file_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    name_list = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    name_list = [node.module]
                else:
                    continue
                for name_str in name_list:
                    top_str = name_str.split(".")[0]
                    if top_str in sys.stdlib_module_names or top_str in local_set:
                        continue
                    module_set.add(name_str if top_str in SUBMODULE_PACKAGE_SET else top_str)
    return sorted(module_set)


# FUNCTION: IMPORT EACH MODULE; ONE LINE PER MODULE
def get_import_line_list(module_list_in):
    """
    Args:
        module_list_in (list[str]): Module names

    Returns:
        tuple: (list[str] lines "OK    import <m> <version>" / "FAIL  import <m>: <error>", int failures)
    """
    # THE FIRST LINE OF THE ERROR IS ENOUGH (libgomp.so.1: cannot open shared object file ...)
    line_list, fail_int = [], 0
    for module_str in module_list_in:
        try:
            module = importlib.import_module(module_str)
        except Exception as error:  # noqa: BLE001 (any import error is a FAIL line, not a crash)
            fail_int += 1
            message_str = str(error).splitlines()[0] if str(error) else ""
            line_list.append(f"FAIL  import {module_str}: {type(error).__name__}: {message_str}")
            continue
        version_str = getattr(module, "__version__", "")
        line_list.append(f"OK    import {module_str}{' ' + version_str if isinstance(version_str, str) and version_str else ''}")
    return line_list, fail_int


# PARSE THE COMMAND
if __name__ == "__main__":
    # list <workspace> | import <module>...
    if len(sys.argv) == 3 and sys.argv[1] == "list":
        print("\n".join(get_third_party_module_list(sys.argv[2])))
        sys.exit(0)
    if len(sys.argv) >= 3 and sys.argv[1] == "import":
        result_line_list, result_fail_int = get_import_line_list(sys.argv[2:])
        print("\n".join(result_line_list))
        sys.exit(1 if result_fail_int else 0)
    print("usage: check_imports.py list <workspace> | check_imports.py import <module>...", file=sys.stderr)
    sys.exit(3)
