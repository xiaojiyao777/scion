"""Problem-owned execution requirements for explicitly isolated formal runs."""

import stat
from dataclasses import dataclass
from pathlib import Path


class FormalIsolationError(RuntimeError):
    """An evaluator failure, never evidence against a solver."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class FormalSolverSpec:
    workspace_paths: tuple[str, ...]
    runtime_paths: tuple[str, ...]
    dependencies: tuple[str, ...]
    case_suffixes: tuple[str, ...]
    optional_workspace_paths: tuple[str, ...] = ("registry.yaml",)
    uses_registry: bool = False
    regression_test_support: tuple[str, ...] = ()


def require_formal_file(path, *, roots) -> Path:
    """Check the lexical path before any parser follows an input alias."""
    try:
        file = Path(path).absolute()
        allowed = (Path(root).expanduser().absolute() for root in roots if root)
        if ".." in file.parts or not any(file.is_relative_to(root) for root in allowed):
            raise FormalIsolationError("FORMAL_INPUT_OUTSIDE_ROOTS")
        if any(parent.is_symlink() for parent in file.parents):
            raise FormalIsolationError("FORMAL_INPUT_INVALID")
        info = file.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise FormalIsolationError("FORMAL_INPUT_INVALID")
        return file
    except FormalIsolationError:
        raise
    except (TypeError, ValueError, OSError, RuntimeError) as exc:
        raise FormalIsolationError("FORMAL_INPUT_INVALID") from exc


def resolve_formal_input(path, *, workspace, data_roots=()) -> Path:
    """Preserve workspace priority while checking names before canonicalization."""
    try:
        if not path or not workspace:
            raise FormalIsolationError("FORMAL_INPUT_INVALID")
        roots = tuple(
            Path(p).expanduser().absolute() for p in (workspace, *data_roots) if p
        )
        name = Path(path).expanduser()
        if name.is_absolute():
            return require_formal_file(name, roots=roots)
        for root in roots:
            candidate = root / name
            if candidate.exists() or candidate.is_symlink():
                return require_formal_file(candidate, roots=(root,))
        raise FormalIsolationError("FORMAL_INPUT_INVALID")
    except FormalIsolationError:
        raise
    except (TypeError, ValueError, OSError, RuntimeError) as exc:
        raise FormalIsolationError("FORMAL_INPUT_INVALID") from exc


def copy_formal_dependency(copier, source, path, target, *, optional=False):
    # A file replaced with a directory could otherwise copy zero bytes and
    # silently select a different registry/default in the candidate.
    item = source / path
    if optional or item.suffix:
        if not optional or item.exists() or item.is_symlink():
            require_formal_file(item, roots=(source,))
    elif not item.is_dir():
        raise FormalIsolationError("FORMAL_SOURCE_UNAVAILABLE")
    copied = copier.copy(source, path, target, optional=optional)
    if not copied and not optional:
        raise FormalIsolationError("FORMAL_SOURCE_UNAVAILABLE")
    return copied


def copy_formal_workspace(spec, copier, workspace: Path, subject: Path) -> list[str]:
    """Use exactly the same algorithm closure for solver and pytest."""
    files = []
    for path in spec.workspace_paths:
        files.extend(copy_formal_dependency(copier, workspace, path, subject))
    for path in spec.optional_workspace_paths:
        files.extend(
            copy_formal_dependency(copier, workspace, path, subject, optional=True)
        )
    if not (subject / "solver.py").is_file():
        raise FormalIsolationError("FORMAL_SOURCE_UNAVAILABLE")
    return files
