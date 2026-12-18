"""Moving files into and out of a sandbox as tar archives.

Everything that comes out of a sandbox is untrusted. `safe_extract` writes only
regular files, directories and symbolic links, never follows a link, never
writes outside the destination, and never restores a `.git` entry, so planted
hooks or git config cannot reach a place where the host runs git.
"""
import io
import os
import stat
import tarfile
from pathlib import Path, PurePosixPath

SANDBOX_UID = 1000
SKIPPED_NAMES = {".git"}


class UnsafeArchive(Exception):
    """The archive is too large or has too many entries."""


def pack_dir(source: Path, *, exclude_names: frozenset[str] = frozenset(SKIPPED_NAMES)) -> bytes:
    """Tar a trusted host directory for a sandbox, owned by the sandbox user."""

    def keep(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
        if exclude_names & set(PurePosixPath(info.name).parts):
            return None
        info.uid = info.gid = SANDBOX_UID
        info.uname = info.gname = ""
        return info

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        tar.add(source, arcname=".", filter=keep)
    return buffer.getvalue()


def pack_files(files: dict[str, bytes]) -> bytes:
    """Tar a few in-memory files for a sandbox."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for folder in sorted({str(PurePosixPath(name).parent) for name in files} - {"."}):
            directory = tarfile.TarInfo(folder)
            directory.type = tarfile.DIRTYPE
            directory.mode = 0o755
            directory.uid = directory.gid = SANDBOX_UID
            tar.addfile(directory)
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = 0o644
            info.uid = info.gid = SANDBOX_UID
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def _clean_parts(name: str) -> tuple[str, ...] | None:
    """Path components of a member, or None if it must be skipped."""
    path = PurePosixPath(name)
    parts = tuple(p for p in path.parts if p not in (".", ""))
    if path.is_absolute() or ".." in parts or not parts:
        return None
    if SKIPPED_NAMES & set(parts):
        return None
    return parts


def safe_extract(
    archive: bytes,
    destination: Path,
    *,
    max_bytes: int = 200 * 1024 * 1024,
    max_entries: int = 20_000,
) -> list[str]:
    """Extract an untrusted archive into an empty directory. Returns the paths that were skipped."""
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    skipped: list[str] = []
    links: list[tuple[tuple[str, ...], str]] = []
    total = 0

    def target_for(parts: tuple[str, ...]) -> Path | None:
        """The path to write, with every parent created as a real directory."""
        current = root
        for part in parts[:-1]:
            current = current / part
            if current.is_symlink() or (current.exists() and not current.is_dir()):
                return None
            current.mkdir(exist_ok=True)
        final = current / parts[-1]
        return None if final.is_symlink() else final

    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        for count, member in enumerate(tar, start=1):
            if count > max_entries:
                raise UnsafeArchive(f"more than {max_entries} entries")
            parts = _clean_parts(member.name)
            if parts is None:
                if member.name not in (".", "./"):
                    skipped.append(member.name)
                continue
            if member.issym():
                links.append((parts, member.linkname))
                continue
            if not (member.isdir() or member.isreg()):
                skipped.append(member.name)  # hard links, devices, pipes
                continue
            target = target_for(parts)
            if target is None:
                skipped.append(member.name)
                continue
            if member.isdir():
                target.mkdir(exist_ok=True)
                continue
            total += member.size
            if total > max_bytes:
                raise UnsafeArchive(f"more than {max_bytes} bytes")
            source = tar.extractfile(member)
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
            mode = 0o755 if member.mode & stat.S_IXUSR else 0o644
            with os.fdopen(os.open(target, flags, mode), "wb") as out:
                while chunk := source.read(1024 * 1024):
                    out.write(chunk)

    # Links go in last and are created as links only; nothing here ever opens their targets.
    for parts, linkname in links:
        target = target_for(parts)
        if target is None or target.exists():
            skipped.append("/".join(parts))
            continue
        os.symlink(linkname, target)
    return skipped
