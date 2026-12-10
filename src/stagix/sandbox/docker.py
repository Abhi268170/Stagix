"""A sandbox as a hardened Docker container.

Nothing from the host is mounted into it. Files go in and out as tar streams
through `docker exec`, and every writable path is a size-capped tmpfs.
"""
import asyncio
import logging
import uuid

from stagix.sandbox.archive import UnsafeArchive

log = logging.getLogger("stagix.sandbox")

LABEL = "stagix.task"
NETWORK = "stagix-sandbox"
HARNESS = ["/opt/stagix/venv/bin/python", "/opt/stagix/run_task.py"]


class SandboxError(Exception):
    """A docker command for the sandbox failed."""


async def _docker(*args: str, stdin: bytes | None = None, max_output: int | None = None) -> bytes:
    process = await asyncio.create_subprocess_exec(
        "docker",
        *args,
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    if max_output is None:
        stdout, stderr = await process.communicate(stdin)
    else:
        chunks, size = [], 0
        while chunk := await process.stdout.read(1024 * 1024):
            size += len(chunk)
            if size > max_output:
                process.kill()
                await process.wait()
                raise UnsafeArchive(f"sandbox sent more than {max_output} bytes")
            chunks.append(chunk)
        stdout, stderr = b"".join(chunks), await process.stderr.read()
        await process.wait()
    if process.returncode != 0:
        raise SandboxError(f"docker {args[0]} failed: {stderr.decode(errors='replace').strip()[:500]}")
    return stdout


class DockerSandbox:
    def __init__(self, task_id: uuid.UUID, image: str, env: dict[str, str]) -> None:
        self.task_id = task_id
        self.name = f"stagix-task-{task_id}"
        self._image = image
        self._env = env

    async def start(self) -> None:
        env_args = [arg for key, value in self._env.items() for arg in ("--env", f"{key}={value}")]
        await _docker(
            "run", "--detach", "--name", self.name, "--label", f"{LABEL}={self.task_id}",
            "--network", NETWORK,
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", "1000:1000", "--pids-limit", "512", "--memory", "4g", "--cpus", "2",
            "--tmpfs", "/workspace:exec,uid=1000,gid=1000,size=1g",
            "--tmpfs", "/task:uid=1000,gid=1000,size=64m",
            "--tmpfs", "/tmp:exec,size=512m",
            "--tmpfs", "/home/agent:uid=1000,gid=1000,size=256m",
            *env_args,
            self._image, "sleep", "infinity",
        )  # fmt: skip

    async def copy_in(self, archive: bytes, destination: str) -> None:
        await _docker("exec", "--interactive", self.name, "tar", "-x", "-C", destination, stdin=archive)

    async def copy_out(self, path: str, *, max_bytes: int) -> bytes:
        """A tar of a sandbox directory. The result is untrusted; unpack it with safe_extract."""
        return await _docker(
            "exec", self.name, "tar", "-c", "-C", path, "--exclude=./.git", ".", max_output=max_bytes
        )

    async def run_harness(self, *, timeout: float) -> tuple[int | None, bytes]:
        """Run the agent. Returns (exit code, combined output); the exit code is None on timeout."""
        process = await asyncio.create_subprocess_exec(
            "docker", "exec", self.name, *HARNESS,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )  # fmt: skip
        try:
            output, _ = await asyncio.wait_for(process.communicate(), timeout)
            return process.returncode, output[-200_000:]
        except TimeoutError:
            process.kill()
            await process.wait()
            await self.stop_processes()
            return None, b""

    async def stop_processes(self) -> None:
        """Kill everything the agent started, but keep the container so its files can be read."""
        try:
            # Signals every process except the container's own first process, which ignores it.
            await _docker("exec", self.name, "sh", "-c", "kill -9 -1")
        except SandboxError:
            pass  # the shell that sent the signal is killed by it too

    async def destroy(self) -> None:
        try:
            await _docker("rm", "--force", "--volumes", self.name)
        except SandboxError as exc:
            log.error("could not remove sandbox %s: %s", self.name, exc)


async def destroy_leftover_sandboxes() -> int:
    """Remove every sandbox container, running or not. Used when the orchestrator starts."""
    ids = (await _docker("ps", "--all", "--quiet", "--filter", f"label={LABEL}")).split()
    if ids:
        await _docker("rm", "--force", "--volumes", *(i.decode() for i in ids))
    return len(ids)
