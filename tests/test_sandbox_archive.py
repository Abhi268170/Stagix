import io
import os
import tarfile

import pytest

from stagix.sandbox.archive import UnsafeArchive, pack_dir, pack_files, safe_extract


def tar_of(*members) -> bytes:
    """Build an archive from (TarInfo, content) pairs, the way a hostile sandbox could."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for info, content in members:
            if content is not None:
                info.size = len(content)
            tar.addfile(info, io.BytesIO(content) if content is not None else None)
    return buffer.getvalue()


def file(name, content=b"x", mode=0o644):
    info = tarfile.TarInfo(name)
    info.mode = mode
    return info, content


def link(name, target, kind=tarfile.SYMTYPE):
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = target
    return info, None


def test_regular_files_and_directories_come_back(tmp_path):
    archive = tar_of(file("./app.py", b"print(1)"), file("pkg/mod.py", b"y"), file("run.sh", b"#!", mode=0o755))

    skipped = safe_extract(archive, tmp_path / "out")

    assert skipped == []
    assert (tmp_path / "out/app.py").read_bytes() == b"print(1)"
    assert (tmp_path / "out/pkg/mod.py").exists()
    assert os.access(tmp_path / "out/run.sh", os.X_OK)


def test_paths_that_escape_the_destination_are_skipped(tmp_path):
    archive = tar_of(file("../evil.txt"), file("/etc/evil.txt"), file("a/../../evil2.txt"), file("ok.txt"))

    skipped = safe_extract(archive, tmp_path / "out")

    assert sorted(skipped) == ["../evil.txt", "/etc/evil.txt", "a/../../evil2.txt"]
    assert not (tmp_path / "evil.txt").exists()
    assert (tmp_path / "out/ok.txt").exists()


def test_git_directories_are_never_restored(tmp_path):
    archive = tar_of(file(".git/hooks/pre-commit", b"#!/bin/sh\nrm -rf ~", mode=0o755), file("sub/.git/config"), file("a.py"))

    skipped = safe_extract(archive, tmp_path / "out")

    assert len(skipped) == 2
    assert not (tmp_path / "out/.git").exists()
    assert not (tmp_path / "out/sub/.git").exists()


def test_a_symlink_is_kept_as_a_link_and_never_written_through(tmp_path):
    secret = tmp_path / "host-secret.txt"
    secret.write_text("original")
    outside = tmp_path / "outside"
    outside.mkdir()
    archive = tar_of(
        link("notes", str(secret)),          # link to a host file
        file("notes", b"overwritten"),        # then a file with the same name
        link("dir", str(outside)),            # link to a host directory
        file("dir/planted.txt", b"planted"),  # then a file "inside" it
    )

    safe_extract(archive, tmp_path / "out")

    assert secret.read_text() == "original"
    assert not (outside / "planted.txt").exists()


def test_symlink_survives_as_a_link(tmp_path):
    archive = tar_of(file("real.txt"), link("alias", "real.txt"))

    safe_extract(archive, tmp_path / "out")

    assert os.readlink(tmp_path / "out/alias") == "real.txt"


def test_hard_links_and_devices_are_skipped(tmp_path):
    device = tarfile.TarInfo("dev-null")
    device.type = tarfile.CHRTYPE
    archive = tar_of(link("hard", "/etc/passwd", kind=tarfile.LNKTYPE), (device, None), file("ok.txt"))

    skipped = safe_extract(archive, tmp_path / "out")

    assert sorted(skipped) == ["dev-null", "hard"]
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["ok.txt"]


def test_oversized_archives_are_refused(tmp_path):
    with pytest.raises(UnsafeArchive):
        safe_extract(tar_of(file("big", b"x" * 2000)), tmp_path / "a", max_bytes=1000)
    with pytest.raises(UnsafeArchive):
        safe_extract(tar_of(*(file(f"f{i}") for i in range(5))), tmp_path / "b", max_entries=3)


def test_pack_dir_leaves_out_git_and_round_trips(tmp_path):
    source = tmp_path / "repo"
    (source / ".git").mkdir(parents=True)
    (source / ".git/config").write_text("secret remote")
    (source / "src").mkdir()
    (source / "src/a.py").write_text("a")

    safe_extract(pack_dir(source), tmp_path / "out")

    assert (tmp_path / "out/src/a.py").read_text() == "a"
    assert not (tmp_path / "out/.git").exists()


def test_pack_files(tmp_path):
    safe_extract(pack_files({"request.md": b"do it"}), tmp_path / "out")

    assert (tmp_path / "out/request.md").read_bytes() == b"do it"
