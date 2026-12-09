import argparse
import ast
import collections
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

"""
Protected Paths Check (run by Nicolas before merging an agent branch)

    python scripts/check_protected_paths.py                 # the current branch against main
    python scripts/check_protected_paths.py --base <ref>

protected_paths.txt (workspace root) lists the files an agent must not change: the holdout and point-in-time guards,
the runner, the rules, the records, the guard tests, the environment. One glob per line; "append:<path>" marks a
file that may only grow at its end (docs/RESULTS_LOG.md). The check lists every changed file that matches, against
the merge base with --base and including uncommitted changes, and exits 1 when there is one. Exit 0 means the branch
touches no protected path. It is a review aid: a protected change is not wrong by itself, but only Nicolas merges it.

The list is read from the merge base (git show <base>:protected_paths.txt), not from the branch under review, so a
branch cannot unprotect a file by editing the list (audit B4, 2026-10-25). CI runs the base's copy of this script.

    python scripts/check_protected_paths.py --closure      # files protected code reaches that are neither protected nor frozen

The closure check (audit R-2, 2026-12-09): starting from every protected .py under so/, scripts/, tests/ and vm/, every
protected pipeline/*.ipynb (code cells, dropping % and ! magic lines), and every protected vm/**/*.sh and
vm/systemd/*.service, follow:
  (a) imports (including inside functions) of so.*, scripts.*, tests.*, experiments.*, plus relative imports;
  (b) bare-name imports resolving to a .py in the importing file's folder, scripts/ or tests/;
  (c) from files outside tests/ only, launched-file paths matching scripts/*.py, tests/*.py, vm/*.py or pipeline/*.ipynb
      in string constants, call arguments (folder followed by filename), and .sh/.service text.
Design folders under experiments/ other than experiments/_template/ are not followed (they are sealed by
pre-registration). Every reached file must be either protected or frozen (a helper file of an experiment whose current
helper hash is registered in records/legacy/registered_versions.csv, already content-locked by test_frozen_helpers):
otherwise an unprotected file reached by the judge, pipeline, scripts, tests or VM tools could alter what runs.
"""

# THE LIST FILE
WORKSPACE_PATH = Path(__file__).resolve().parents[1]
PROTECTED_LIST_PATH = WORKSPACE_PATH / "protected_paths.txt"


# FUNCTION: READ THE GLOBS AND THE APPEND-ONLY FILES
def read_protected_dict(list_path_in=PROTECTED_LIST_PATH):
    """
    Args:
        list_path_in (Path): protected_paths.txt

    Returns:
        dict: glob_list, append_list
    """
    # THE FILE'S TEXT
    return read_protected_text_dict(Path(list_path_in).read_text(encoding="utf-8"))


# FUNCTION: READ THE GLOBS AND THE APPEND-ONLY FILES FROM A LIST'S TEXT
def read_protected_text_dict(list_text_in):
    """
    Args:
        list_text_in (str): Content of a protected_paths.txt (the working tree's, or the base's through git show)

    Returns:
        dict: glob_list, append_list
    """
    # ONE ENTRY PER LINE; # STARTS A COMMENT
    glob_list, append_list = [], []
    for line_str in str(list_text_in).splitlines():
        entry_str = line_str.split("#", 1)[0].strip()
        if not entry_str:
            continue
        if entry_str.startswith("append:"):
            append_list.append(entry_str[len("append:"):].strip())
        else:
            glob_list.append(entry_str)
    return {"glob_list": glob_list, "append_list": append_list}


# FUNCTION: DOES A PATH MATCH A GLOB
def get_protected_bool(path_str_in, glob_list_in):
    """
    "dir/**" matches everything under dir; other globs use fnmatch on the repo-relative path.

    Args:
        path_str_in (str): Repo-relative path with forward slashes
        glob_list_in (list[str]): Globs

    Returns:
        bool: True when protected
    """
    # A FOLDER GLOB COVERS EVERY DEPTH
    for glob_str in glob_list_in:
        if glob_str.endswith("/**") and (path_str_in + "/").startswith(glob_str[:-2]):
            return True
        if fnmatch.fnmatch(path_str_in, glob_str):
            return True
    return False


# UNIFIED DIFF HUNK HEADER PATTERN (git diff -U0)
HUNK_HEADER_PATTERN = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


# FUNCTION: IS A DIFF OF AN APPEND-ONLY FILE PURELY AN APPEND AT THE END
def get_append_only_bool(diff_str_in, base_line_count_int_in=None):
    """
    Args:
        diff_str_in (str): git diff -U0 of one file
        base_line_count_int_in (int | None): Line count of the base file; when given, every + hunk must start after it

    Returns:
        bool: True when no existing line is removed/changed and no line is inserted before the base file's end
    """
    # ANY "-" LINE (OTHER THAN THE FILE HEADER) REMOVES OR CHANGES AN EXISTING LINE; ANY "+" HUNK MUST BE AFTER BASE END
    for line_str in diff_str_in.splitlines():
        if line_str.startswith("-") and not line_str.startswith("---"):
            return False
        if base_line_count_int_in is not None and line_str.startswith("@@ "):
            match = HUNK_HEADER_PATTERN.match(line_str)
            if match is None:
                return False
            old_count_int = int(match.group(2)) if match.group(2) is not None else 1
            new_start_int = int(match.group(3))
            if old_count_int > 0 or new_start_int <= base_line_count_int_in:
                return False
    return True


# FUNCTION: THE CHANGED FILES THAT ARE PROTECTED
def get_violation_list(base_str_in="main", git_func_in=None, protected_dict_in=None):
    """
    Args:
        base_str_in (str): Base ref
        git_func_in (callable | None): (args list) -> stdout str (tests)
        protected_dict_in (dict | None): Output of read_protected_dict (None = the file)

    Returns:
        list[str]: "<path>: <reason>" lines
    """
    # GIT FROM THE WORKSPACE
    def run_git(arg_list_in):
        return subprocess.check_output(["git"] + arg_list_in, cwd=str(WORKSPACE_PATH), text=True, encoding="utf-8")
    git_func = git_func_in or run_git
    merge_base_str = git_func(["merge-base", base_str_in, "HEAD"]).strip()
    if protected_dict_in is None:
        base_list_str = git_func(["show", f"{merge_base_str}:protected_paths.txt"])
        protected_dict = read_protected_text_dict(base_list_str)
    else:
        protected_dict = protected_dict_in
    changed_set = set(git_func(["diff", "--name-only", "--no-renames", merge_base_str]).split())
    changed_set |= set(git_func(["ls-files", "--others", "--exclude-standard"]).split())
    violation_list = []
    for path_str in sorted(changed_set):
        if path_str in protected_dict["append_list"]:
            try:
                base_file_str = git_func(["show", f"{merge_base_str}:{path_str}"])
                base_line_count_int = len(base_file_str.splitlines())
            except subprocess.CalledProcessError:
                base_line_count_int = 0
            if not get_append_only_bool(git_func(["diff", "-U0", merge_base_str, "--", path_str]), base_line_count_int):
                violation_list.append(f"{path_str}: append-only file has a removed, changed, or inserted line")
        elif get_protected_bool(path_str, protected_dict["glob_list"]):
            violation_list.append(f"{path_str}: protected")
    return violation_list


# ROOTS FOLLOWED BY IMPORT EDGES, FOLDERS FOLLOWED BY LAUNCHED-FILE EDGES, AND LAUNCHED-PATH PATTERN
CLOSURE_IMPORT_ROOT_SET = {"so", "scripts", "tests", "experiments"}
CLOSURE_LAUNCH_FOLDER_SET = {"scripts", "tests", "vm", "pipeline"}
CLOSURE_START_PY_FOLDER_LIST = ["so", "scripts", "tests", "vm"]
LAUNCHED_PATH_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])((?:scripts|tests|vm)/[A-Za-z0-9_/-]+\.py|pipeline/[A-Za-z0-9_/-]+\.ipynb)")


# FUNCTION: THE FILE OF A DOTTED WORKSPACE MODULE
def get_module_file_str(module_name_str_in, workspace_path_in=WORKSPACE_PATH):
    """
    Args:
        module_name_str_in (str): Dotted module name
        workspace_path_in (Path): Workspace root

    Returns:
        str | None: Repo-relative file (forward slashes), or None when it is not a workspace file
    """
    # A MODULE FILE OR A PACKAGE
    rel_str = module_name_str_in.replace(".", "/")
    for candidate_str in [rel_str + ".py", rel_str + "/__init__.py"]:
        if (Path(workspace_path_in) / candidate_str).is_file():
            return candidate_str
    return None


# FUNCTION: EXTRACT PYTHON CODE FROM A NOTEBOOK'S CODE CELLS
def get_notebook_source_str(notebook_path_in):
    """
    Parse the notebook JSON, join code cells' source, and drop lines whose first non-blank character is % or !.

    Args:
        notebook_path_in (Path): Path to a .ipynb file

    Returns:
        str: Concatenated Python source
    """
    # JOIN CODE CELLS AND DROP MAGIC / SHELL LINES
    notebook_dict = json.loads(Path(notebook_path_in).read_text(encoding="utf-8"))
    chunk_list = []
    for cell_dict in notebook_dict.get("cells", []):
        if cell_dict.get("cell_type") != "code":
            continue
        source_obj = cell_dict.get("source", [])
        cell_str = "".join(source_obj) if isinstance(source_obj, list) else str(source_obj)
        kept_list = [line_str for line_str in cell_str.splitlines() if not line_str.lstrip().startswith(("%", "!"))]
        chunk_list.append("\n".join(kept_list))
    return "\n".join(chunk_list)


# FUNCTION: RESOLVE A BARE-NAME IMPORT TO A WORKSPACE .py FILE
def get_bare_import_file_str(bare_name_str_in, importer_rel_str_in, workspace_path_in=WORKSPACE_PATH):
    """
    Check the importing file's folder, then scripts/, then tests/.

    Args:
        bare_name_str_in (str): Bare module name (no dots)
        importer_rel_str_in (str): Repo-relative path of the importing file
        workspace_path_in (Path): Workspace root

    Returns:
        str | None: Repo-relative .py path, or None when not found
    """
    # OWN FOLDER, THEN scripts/, THEN tests/
    parent_str = os.path.dirname(importer_rel_str_in).replace("\\", "/")
    own_cand_str = f"{parent_str}/{bare_name_str_in}.py" if parent_str else f"{bare_name_str_in}.py"
    for candidate_str in [own_cand_str, f"scripts/{bare_name_str_in}.py", f"tests/{bare_name_str_in}.py"]:
        if (Path(workspace_path_in) / candidate_str).is_file():
            return candidate_str
    return None


# FUNCTION: RESOLVE A RELATIVE IMPORT TO DOTTED CANDIDATE MODULE NAMES
def get_relative_import_name_list(file_rel_str_in, node_in):
    """
    Args:
        file_rel_str_in (str): Repo-relative path of the importing file
        node_in (ast.ImportFrom): Relative import node (level > 0)

    Returns:
        list[str]: Dotted candidate module names
    """
    # PACKAGE PARTS OF THE IMPORTING FILE, WALKED UP BY (level - 1)
    pkg_part_list = file_rel_str_in.split("/")[:-1]
    up_int = int(node_in.level) - 1
    if up_int > len(pkg_part_list):
        return []
    base_part_list = pkg_part_list[:len(pkg_part_list) - up_int] if up_int > 0 else list(pkg_part_list)
    if node_in.module:
        base_name_str = ".".join(base_part_list + node_in.module.split("."))
        return [base_name_str] + [f"{base_name_str}.{alias.name}" for alias in node_in.names if alias.name != "*"]
    return [".".join(base_part_list + [alias.name]) for alias in node_in.names if alias.name != "*"]


# FUNCTION: LAUNCHED-FILE PATHS FOUND IN TEXT THAT EXIST IN THE WORKSPACE
def get_text_launched_file_set(text_str_in, workspace_path_in=WORKSPACE_PATH):
    """
    Args:
        text_str_in (str): String constant or shell/service text
        workspace_path_in (Path): Workspace root

    Returns:
        set[str]: Repo-relative paths matching scripts/*.py, tests/*.py, vm/*.py or pipeline/*.ipynb
    """
    # KEEP ONLY PATHS THAT EXIST IN THE WORKSPACE
    workspace_path = Path(workspace_path_in)
    return {match_str for match_str in LAUNCHED_PATH_PATTERN.findall(text_str_in)
            if (workspace_path / match_str).is_file()}


# FUNCTION: FILES DIRECTLY REACHED FROM ONE FILE
def get_reached_file_set(file_rel_str_in, workspace_path_in=WORKSPACE_PATH):
    """
    Follow imports (a, b) and, for files outside tests/, launched-file references (c). Never follows into
    experiments/<name>/ except experiments/_template/.

    Args:
        file_rel_str_in (str): Repo-relative path of the source file
        workspace_path_in (Path): Workspace root

    Returns:
        set[str]: Repo-relative paths reached from this file
    """
    # SHELL AND SYSTEMD START FILES: TEXT PATH PATTERNS ONLY
    workspace_path = Path(workspace_path_in)
    file_path = workspace_path / file_rel_str_in
    target_set = set()
    if file_rel_str_in.endswith((".sh", ".service")):
        target_set = get_text_launched_file_set(file_path.read_text(encoding="utf-8"), workspace_path)
    elif file_rel_str_in.endswith((".py", ".ipynb")):
        source_str = (get_notebook_source_str(file_path) if file_rel_str_in.endswith(".ipynb")
                      else file_path.read_text(encoding="utf-8"))
        tree = ast.parse(source_str, filename=file_rel_str_in)
        in_tests_bool = file_rel_str_in.startswith("tests/")
        # WALK THE AST FOR IMPORTS AND (OUTSIDE tests/) LAUNCHED-FILE REFERENCES
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name_str = alias.name
                    if name_str.split(".", 1)[0] in CLOSURE_IMPORT_ROOT_SET:
                        resolved_str = get_module_file_str(name_str, workspace_path)
                    elif "." not in name_str:
                        resolved_str = get_bare_import_file_str(name_str, file_rel_str_in, workspace_path)
                    else:
                        resolved_str = None
                    if resolved_str is not None:
                        target_set.add(resolved_str)
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    for cand_name_str in get_relative_import_name_list(file_rel_str_in, node):
                        resolved_str = get_module_file_str(cand_name_str, workspace_path)
                        if resolved_str is not None:
                            target_set.add(resolved_str)
                elif node.module:
                    if node.module.split(".", 1)[0] in CLOSURE_IMPORT_ROOT_SET:
                        cand_name_list = [node.module] + [
                            f"{node.module}.{alias.name}" for alias in node.names if alias.name != "*"]
                        for cand_name_str in cand_name_list:
                            resolved_str = get_module_file_str(cand_name_str, workspace_path)
                            if resolved_str is not None:
                                target_set.add(resolved_str)
                    elif "." not in node.module:
                        resolved_str = get_bare_import_file_str(node.module, file_rel_str_in, workspace_path)
                        if resolved_str is not None:
                            target_set.add(resolved_str)
            elif not in_tests_bool and isinstance(node, ast.Constant) and isinstance(node.value, str):
                target_set.update(get_text_launched_file_set(node.value, workspace_path))
            elif not in_tests_bool and isinstance(node, ast.Call):
                for idx_int in range(len(node.args) - 1):
                    first_arg, second_arg = node.args[idx_int], node.args[idx_int + 1]
                    if (isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str)
                            and isinstance(second_arg, ast.Constant) and isinstance(second_arg.value, str)):
                        if (first_arg.value in CLOSURE_LAUNCH_FOLDER_SET
                                and second_arg.value.endswith((".py", ".ipynb"))
                                and not second_arg.value.startswith("/")
                                and ".." not in second_arg.value):
                            cand_str = f"{first_arg.value}/{second_arg.value.replace(chr(92), '/')}"
                            if (workspace_path / cand_str).is_file():
                                target_set.add(cand_str)
    # DO NOT FOLLOW INTO experiments/<name>/ EXCEPT experiments/_template/
    return {path_str for path_str in target_set
            if not (path_str.startswith("experiments/") and not path_str.startswith("experiments/_template/"))}


# FUNCTION: PROTECTED ENTRY POINTS FOR THE CLOSURE WALK
def get_closure_start_list(glob_list_in, workspace_path_in=WORKSPACE_PATH):
    """
    Collect protected .py files under so/, scripts/, tests/, vm/; protected pipeline/*.ipynb; protected vm/**/*.sh
    and vm/systemd/*.service.

    Args:
        glob_list_in (list[str]): Protected globs
        workspace_path_in (Path): Workspace root

    Returns:
        list[str]: Sorted repo-relative start files
    """
    # PROTECTED .py ENTRY POINTS
    workspace_path = Path(workspace_path_in)
    start_set = set()
    for folder_str in CLOSURE_START_PY_FOLDER_LIST:
        folder_path = workspace_path / folder_str
        if not folder_path.is_dir():
            continue
        for dir_str, _dir_list, file_list in os.walk(folder_path):
            for file_str in file_list:
                if file_str.endswith(".py") or (folder_str == "vm" and file_str.endswith(".sh")):
                    rel_str = os.path.relpath(os.path.join(dir_str, file_str), workspace_path).replace(os.sep, "/")
                    if get_protected_bool(rel_str, glob_list_in):
                        start_set.add(rel_str)
    # PROTECTED pipeline/*.ipynb AND vm/systemd/*.service
    for glob_pattern_str in ["pipeline/*.ipynb", "vm/systemd/*.service"]:
        for file_path in workspace_path.glob(glob_pattern_str):
            if file_path.is_file():
                rel_str = os.path.relpath(file_path, workspace_path).replace(os.sep, "/")
                if get_protected_bool(rel_str, glob_list_in):
                    start_set.add(rel_str)
    return sorted(start_set)


# FUNCTION: FROZEN HELPER FILES CONTENT-LOCKED BY REGISTERED VERSIONS
def get_frozen_helper_file_set(workspace_path_in=WORKSPACE_PATH):
    """
    Collect unprotected so/ helper files whose hash matches a registered version in
    records/legacy/registered_versions.csv (content-locked by test_frozen_helpers).

    Args:
        workspace_path_in (Path): Workspace root

    Returns:
        set[str]: Repo-relative paths of frozen helper files
    """
    # IMPORT INSIDE THE FUNCTION: CI'S protected-paths JOB RUNS THIS SCRIPT WITHOUT THE WORKSPACE INSTALLED
    workspace_path = Path(workspace_path_in)
    if str(WORKSPACE_PATH) not in sys.path:
        sys.path.insert(0, str(WORKSPACE_PATH))
    from so.runner import preregistration
    registered_path_str = str(workspace_path / "records" / "legacy" / "registered_versions.csv")
    frozen_set = set()
    for config_path in sorted((workspace_path / "experiments").glob("exp*/config.py")):
        config_text_str = config_path.read_text(encoding="utf-8")
        name_match = re.search(r'^EXPERIMENT_NAME = "([^"]+)"', config_text_str, re.M)
        version_match = re.search(r'^PROTOCOL_VERSION = "([^"]+)"', config_text_str, re.M)
        design_path = config_path.parent / "design.py"
        if not (name_match and version_match) or not design_path.is_file():
            continue
        _version_dict, helper_dict = preregistration.get_registered_version_tuple(
            registered_path_str, name_match.group(1))
        registered_set = helper_dict.get(version_match.group(1), set())
        if not registered_set:
            continue
        current_dict = preregistration.get_design_helper_dict(str(design_path), str(workspace_path))
        if current_dict["helper_hash"] in registered_set:
            frozen_set.update(current_dict["helper_file_list"])
    return frozen_set


# FUNCTION: CLOSURE WALK FROM EVERY PROTECTED ENTRY POINT
def get_closure_dict(glob_list_in=None, workspace_path_in=WORKSPACE_PATH, frozen_set_in=None):
    """
    Walk from every protected entry point and report reached unprotected files, reached frozen files, and the first
    parent that reached each file.

    Args:
        glob_list_in (list[str] | None): Protected globs (None = the working-tree list)
        workspace_path_in (Path): Workspace root
        frozen_set_in (set[str] | None): Frozen helper file set (None = get_frozen_helper_file_set)

    Returns:
        dict: unprotected_list, frozen_list, via_dict
    """
    # BFS FROM ALL PROTECTED ENTRY POINTS FOR DETERMINISTIC FIRST-REACH CHAINS
    workspace_path = Path(workspace_path_in)
    glob_list = (glob_list_in if glob_list_in is not None
                 else read_protected_dict(workspace_path / "protected_paths.txt")["glob_list"])
    frozen_set = set(frozen_set_in) if frozen_set_in is not None else get_frozen_helper_file_set(workspace_path)
    start_list = get_closure_start_list(glob_list, workspace_path)
    seen_set, queue = set(start_list), collections.deque(start_list)
    via_dict = {}
    while queue:
        rel_str = queue.popleft()
        for target_str in sorted(get_reached_file_set(rel_str, workspace_path)):
            if target_str not in seen_set:
                seen_set.add(target_str)
                via_dict[target_str] = rel_str
                queue.append(target_str)
    unprotected_list = sorted(
        rel_str for rel_str in seen_set if not get_protected_bool(rel_str, glob_list) and rel_str not in frozen_set)
    frozen_list = sorted(
        rel_str for rel_str in seen_set if not get_protected_bool(rel_str, glob_list) and rel_str in frozen_set)
    return {"unprotected_list": unprotected_list, "frozen_list": frozen_list, "via_dict": via_dict}


# FUNCTION: FORMAT THE CHAIN OF via_dict PARENTS FOR ONE REACHED FILE
def get_via_chain_str(path_str_in, via_dict_in):
    """
    Args:
        path_str_in (str): Reached repo-relative path
        via_dict_in (dict): path -> parent path that first reached it

    Returns:
        str: Parent chain formatted as "a <- b <- ..."
    """
    # FOLLOW via_dict PARENTS BACK TO THE START ENTRY POINT
    chain_list, visited_set = [], {path_str_in}
    cur_str = path_str_in
    while cur_str in via_dict_in:
        cur_str = via_dict_in[cur_str]
        if cur_str in visited_set:
            break
        visited_set.add(cur_str)
        chain_list.append(cur_str)
    return " <- ".join(chain_list)


# FUNCTION: UNPROTECTED, UNFROZEN FILES THAT PROTECTED CODE REACHES
def get_unprotected_closure_list(glob_list_in=None, workspace_path_in=WORKSPACE_PATH, frozen_set_in=None):
    """
    Files reached from protected entry points that are neither protected nor frozen.

    Args:
        glob_list_in (list[str] | None): Protected globs (None = the working-tree list)
        workspace_path_in (Path): Workspace root
        frozen_set_in (set[str] | None): Frozen helper file set (None = get_frozen_helper_file_set)

    Returns:
        list[str]: Repo-relative files, sorted
    """
    # DELEGATE TO get_closure_dict
    return get_closure_dict(
        glob_list_in=glob_list_in, workspace_path_in=workspace_path_in, frozen_set_in=frozen_set_in)["unprotected_list"]


# RUN
if __name__ == "__main__":
    # ARGUMENTS
    parser = argparse.ArgumentParser(description="List changed files that are protected.")
    parser.add_argument("--base", default="main", help="Base ref (default main)")
    parser.add_argument("--closure", action="store_true",
                        help="List unprotected, unfrozen files that protected code reaches")
    arg_dict = parser.parse_args()
    if arg_dict.closure:
        closure_dict = get_closure_dict()
        if closure_dict["unprotected_list"]:
            print("protected code reaches unprotected files:")
            for path_str in closure_dict["unprotected_list"]:
                print(f"  {path_str} (via {get_via_chain_str(path_str, closure_dict['via_dict'])})")
            if closure_dict["frozen_list"]:
                print("frozen helper files reached (content-locked by registered_versions.csv):")
                for path_str in closure_dict["frozen_list"]:
                    print(f"  {path_str} (via {get_via_chain_str(path_str, closure_dict['via_dict'])})")
            sys.exit(1)
        if closure_dict["frozen_list"]:
            print("frozen helper files reached (content-locked by registered_versions.csv):")
            for path_str in closure_dict["frozen_list"]:
                print(f"  {path_str} (via {get_via_chain_str(path_str, closure_dict['via_dict'])})")
        print("every file that protected code reaches is protected or frozen")
        sys.exit(0)
    violation_list = get_violation_list(arg_dict.base)
    if violation_list:
        print("protected paths changed:")
        print("\n".join(f"  {line_str}" for line_str in violation_list))
        sys.exit(1)
    print(f"no protected path changed against {arg_dict.base}")
