"""Live checks for the phase 0 "Done when" list in goal.md.

Run from the repo root on the machine that runs the platform:

    uv run python checks/phase0_checks.py            # everything
    uv run python checks/phase0_checks.py 4 5 8      # only these checks

The checks use the running platform, real sandboxes and, for checks 6 and 7,
a few short real agent runs (well under a dollar in total). Checks 1 and 2
need a person and are reported as such.
"""
import asyncio
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text

from stagix.config import CONFIG_DIR, get_settings
from stagix.github_app import BotIdentity, GitHubApp
from stagix.orchestrator.runner import _git, collect_results, commit_changes
from stagix.sandbox.archive import pack_dir
from stagix.sandbox.docker import LABEL, DockerSandbox
from stagix.tokens import issue_task_token

REPO = "Abhi268170/Qualys-WAS-Report-Converter"
REQUESTER = "phase0-check"
settings = get_settings()
engine = create_engine(settings.database_url)
results: list[tuple[int, str, str, list[str]]] = []


def sql(statement: str, **params):
    with engine.begin() as conn:
        result = conn.execute(text(statement), params)
        return result.fetchall() if result.returns_rows else None


def sh(*args: str, check: bool = True, input: bytes | None = None) -> str:
    done = subprocess.run(args, capture_output=True, input=input)
    if check and done.returncode != 0:
        raise RuntimeError(f"{' '.join(args[:4])}… failed: {done.stderr.decode()[:300]}")
    return done.stdout.decode()


def sandbox_containers() -> list[str]:
    return sh("docker", "ps", "--all", "--format", "{{.Names}}", "--filter", f"label={LABEL}").split()


def token_for(task_id: uuid.UUID, max_tokens: int = 5_000_000) -> str:
    return issue_task_token(
        task_id, max_tokens=max_tokens, ttl_seconds=600, private_key=settings.task_token_private_key_path.read_text()
    )


def insert_task(request: str, *, status: str = "queued", **limits) -> uuid.UUID:
    task_id = uuid.uuid4()
    values = {
        "max_turns": settings.task_max_turns,
        "max_seconds": settings.task_max_seconds,
        "max_tokens": settings.task_max_tokens,
        **limits,
    }
    sql(
        "insert into tasks (id, repo, request, status, created_by, max_turns, max_seconds, max_tokens, started_at) "
        "values (:id, :repo, :request, :status, :by, :max_turns, :max_seconds, :max_tokens, :started)",
        id=task_id, repo=REPO, request=request, status=status, by=REQUESTER,
        started=datetime.now(UTC) if status == "running" else None, **values,
    )  # fmt: skip
    return task_id


def task_row(task_id: uuid.UUID):
    return sql("select status, error from tasks where id = :id", id=task_id)[0]


def wait_for(condition, timeout: float, every: float = 2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := condition():
            return value
        time.sleep(every)
    return None


def record(number: int, verdict: str, title: str, details: list[str]) -> None:
    results.append((number, verdict, title, details))
    print(f"\n[{verdict}] {number}. {title}")
    for line in details:
        print(f"      {line}")


async def exec_python(sandbox: DockerSandbox, code: str, *args: str) -> str:
    done = await asyncio.create_subprocess_exec(
        "docker", "exec", "-i", sandbox.name, "python", "-", *args,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    out, err = await done.communicate(code.encode())
    if done.returncode != 0:
        raise RuntimeError(f"probe failed: {err.decode()[-400:]}")
    return out.decode()


def runner_env(task_id: uuid.UUID, token: str) -> dict[str, str]:
    """The same environment the runner gives a sandbox."""
    return {
        "ANTHROPIC_BASE_URL": settings.sandbox_llm_gateway_url,
        "ANTHROPIC_AUTH_TOKEN": token,
        "STAGIX_MCP_GATEWAY_URL": settings.sandbox_mcp_gateway_url,
        "ANTHROPIC_MODEL": settings.default_model,
    }


# --- 1 and 2: need a person ---------------------------------------------------


def check_1() -> None:
    users = sql("select login from users")
    by_user = sql(
        "select count(*) from tasks where created_by in (select login from users) and pr_url is not null"
    )[0][0]
    if by_user:
        record(1, "PASS", "Sign in, submit in the web UI, get a draft PR", [f"{by_user} task(s) from signed-in users ended in a draft PR."])
    else:
        record(1, "NEEDS YOU", "Sign in, submit in the web UI, get a draft PR", [
            f"Users who have signed in so far: {[u[0] for u in users] or 'none'}.",
            "Sign in at http://localhost:8700, start a task, and wait for its draft PR. Then rerun this check.",
        ])  # fmt: skip


def check_2() -> None:
    rows = sql("select count(*) filter (where pr_url is not null), count(*) from tasks where created_by <> :by", by=REQUESTER)[0]
    record(2, "NEEDS YOU", "Ten real tasks run, at least half accepted by the reviewer", [
        f"{rows[1]} real task(s) run so far, {rows[0]} with a draft PR.",
        "Acceptance is your call as reviewer: merge or close each draft PR.",
    ])  # fmt: skip


# --- 3: both tool servers were used -------------------------------------------


def check_3() -> None:
    context7 = sql("select count(*), count(distinct task_id) from tool_calls where server = 'context7' and ok")[0]
    playwright_tasks = []
    for (task_id,) in sql("select id from tasks where finished_at is not null and created_by <> :by", by=REQUESTER):
        transcript = sh(
            "docker", "compose", "exec", "-T", "orchestrator", "sh", "-c",
            f"cat /data/tasks/{task_id}/out/transcript.jsonl 2>/dev/null || true",
        )  # fmt: skip
        if '"name": "mcp__playwright__' in transcript:
            playwright_tasks.append(str(task_id)[:8])
    ok = context7[0] > 0 and playwright_tasks
    record(3, "PASS" if ok else "FAIL", "One task used Context7 and one used Playwright; the gateway logged the Context7 calls", [
        f"Context7: {context7[0]} successful calls recorded by the MCP gateway, across {context7[1]} task(s).",
        f"Playwright: used in the transcript of task(s) {', '.join(playwright_tasks) or 'none'}.",
    ])  # fmt: skip


# --- 4: no internet, no real keys ----------------------------------------------

NETWORK_PROBE = r"""
import json, socket, urllib.request
def tcp(host, port):
    try:
        socket.create_connection((host, port), timeout=4).close(); return "REACHABLE"
    except Exception as e:
        return type(e).__name__
def http(url):
    try:
        return urllib.request.urlopen(url, timeout=5).status
    except Exception as e:
        return type(e).__name__
print(json.dumps({
    "blocked": {
        "1.1.1.1:443": tcp("1.1.1.1", 443), "8.8.8.8:53": tcp("8.8.8.8", 53),
        "example.com:443": tcp("example.com", 443), "api.anthropic.com:443": tcp("api.anthropic.com", 443),
        "github.com:443": tcp("github.com", 443), "mcp.context7.com:443": tcp("mcp.context7.com", 443),
        "registry.npmjs.org:443": tcp("registry.npmjs.org", 443), "pypi.org:443": tcp("pypi.org", 443),
        "orchestrator:8700": tcp("orchestrator", 8700), "postgres:5432": tcp("postgres", 5432),
        "host.docker.internal:8700": tcp("host.docker.internal", 8700), "172.17.0.1:22": tcp("172.17.0.1", 22),
    },
    "allowed": {"llm-gateway": http("http://llm-gateway:8701/healthz"), "mcp-gateway": http("http://mcp-gateway:8702/healthz")},
}))
"""

# Prints the SHA-256 of every long token found in the environment, the process
# list and the files a task can read. The host compares them with the hashes of
# the real secrets, so no secret has to enter the sandbox to be searched for.
SECRET_PROBE = r"""
import hashlib, os, re, json
word = re.compile(rb"[A-Za-z0-9_\-+/=.]{16,}")
seen, scanned = set(), 0
def take(data):
    for match in word.findall(data):
        seen.add(hashlib.sha256(match).hexdigest())
        for part in re.split(rb"[=.]", match):
            if len(part) >= 16: seen.add(hashlib.sha256(part).hexdigest())
take("\n".join(f"{k}={v}\n{v}" for k, v in os.environ.items()).encode())
for pid in filter(str.isdigit, os.listdir("/proc")):
    for name in ("environ", "cmdline"):
        try:
            take(open(f"/proc/{pid}/{name}", "rb").read().replace(b"\0", b"\n"))
        except OSError:
            pass
for top in ("/workspace", "/task", "/home", "/tmp", "/opt/stagix/run_task.py", "/etc", "/run", "/root", "/srv", "/var"):
    paths = [top] if os.path.isfile(top) else (os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs)
    for path in paths:
        try:
            if os.path.islink(path) or os.path.getsize(path) > 2_000_000: continue
            take(open(path, "rb").read()); scanned += 1
        except OSError:
            pass
print(json.dumps({"hashes": sorted(seen), "files": scanned, "env": sorted(os.environ)}))
"""


def real_secrets() -> dict[str, str]:
    """Every secret the platform holds, by name."""
    secrets: dict[str, str] = {}
    for env_file in CONFIG_DIR.glob("*.env"):
        for line in env_file.read_text().splitlines():
            key, _, value = line.partition("=")
            if value.strip() and not line.startswith("#") and len(value.strip()) >= 16:
                secrets[f"{env_file.name}:{key}"] = value.strip()
    for pem in ("github-app.pem", "task-token-private.pem"):
        for index, line in enumerate((CONFIG_DIR / pem).read_text().splitlines()):
            if line and not line.startswith("-----") and len(line) >= 16:
                secrets[f"{pem}:line{index}"] = line.strip()
    return secrets


async def check_4() -> None:
    task_id = uuid.uuid4()
    token = token_for(task_id)
    sandbox = DockerSandbox(task_id, settings.sandbox_images[REPO], runner_env(task_id, token))
    try:
        await sandbox.start()
        network = json.loads(await exec_python(sandbox, NETWORK_PROBE))
        found = json.loads(await exec_python(sandbox, SECRET_PROBE))
    finally:
        await sandbox.destroy()
    hashes = set(found["hashes"])
    token_seen = hashlib.sha256(token.encode()).hexdigest() in hashes  # proves the scan can see a credential
    leaked = [name for name, value in real_secrets().items() if hashlib.sha256(value.encode()).hexdigest() in hashes]
    reachable = [target for target, outcome in network["blocked"].items() if outcome == "REACHABLE"]
    gateways_ok = all(status == 200 for status in network["allowed"].values())
    ok = not reachable and not leaked and gateways_ok and token_seen
    record(4, "PASS" if ok else "FAIL", "Inside a sandbox: no route to the internet and no real key", [
        f"Unreachable, as intended ({len(network['blocked'])} targets): {', '.join(network['blocked'])}." if not reachable else f"REACHABLE: {reachable}",
        f"Gateways reachable: {network['allowed']}.",
        f"Searched the environment, every process and {found['files']} files for {len(real_secrets())} real secret values: "
        + ("none found." if not leaked else f"FOUND {leaked}"),
        f"The scan does see the task token, the one credential that belongs there: {token_seen}.",
        f"Environment variable names in the sandbox: {', '.join(v for v in found['env'] if 'ANTHROPIC' in v or 'STAGIX' in v or 'KEY' in v or 'TOKEN' in v or 'SECRET' in v)}.",
    ])  # fmt: skip


# --- 5: token rejected by both gateways after the task ends -------------------

GATEWAY_PROBE = r"""
import json, sys, urllib.request, urllib.error
token = sys.argv[1]
def post(url, body):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "content-type": "application/json", "accept": "application/json, text/event-stream",
        "authorization": f"Bearer {token}", "anthropic-version": "2023-06-01"})
    try:
        return urllib.request.urlopen(request, timeout=30).status
    except urllib.error.HTTPError as e:
        return e.code
print(json.dumps({
    "llm": post("http://llm-gateway:8701/v1/messages/count_tokens", {"model": "claude-haiku-5-5", "messages": [{"role": "user", "content": "hi"}]}),
    "mcp": post("http://mcp-gateway:8702/mcp/context7", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
}))
"""


async def check_5() -> None:
    task_id = insert_task("Check 5: token lifetime", status="running")
    token = token_for(task_id)
    probe_id = uuid.uuid4()
    sandbox = DockerSandbox(probe_id, settings.sandbox_images[REPO], {})
    details = []
    try:
        await sandbox.start()
        during = json.loads(await exec_python(sandbox, GATEWAY_PROBE, token))
        # End the task the way the runner does: final status, then tell both gateways.
        sql("update tasks set status = 'succeeded', finished_at = now() where id = :id", id=task_id)
        sh("docker", "compose", "exec", "-T", "orchestrator", "python", "-c",
           "import asyncio, uuid, sys; from stagix.config import get_settings; from stagix.orchestrator.runner import _revoke_token; "
           "asyncio.run(_revoke_token(get_settings(), uuid.UUID(sys.argv[1])))", str(task_id))  # fmt: skip
        after = json.loads(await exec_python(sandbox, GATEWAY_PROBE, token))
        # A real finished task: a correctly signed token for it is refused as well.
        finished = sql("select id from tasks where pr_url is not null order by finished_at desc limit 1")
        old = json.loads(await exec_python(sandbox, GATEWAY_PROBE, token_for(finished[0][0]))) if finished else None
    finally:
        await sandbox.destroy()
        sql("delete from tasks where id = :id", id=task_id)
    ok = during == {"llm": 200, "mcp": 200} and after == {"llm": 401, "mcp": 401} and (old is None or old == {"llm": 401, "mcp": 401})
    details.append(f"While the task is running, the same token is accepted: {during}.")
    details.append(f"After the task ends: {after}.")
    if old:
        details.append(f"Freshly signed token for an earlier finished task: {old}.")
    record(5, "PASS" if ok else "FAIL", "A task token is rejected by both gateways after its task ends", details)


# --- 6: limits ------------------------------------------------------------------

LONG_REQUEST = (
    "Write thorough unit tests for every function in qualys_to_docx.py, one test file per function, "
    "and run the whole suite after each file you add."
)


def check_6() -> None:
    tasks = {
        "turn limit": (insert_task(LONG_REQUEST, max_turns=2), "Stopped at the turn limit."),
        "time limit": (insert_task(LONG_REQUEST, max_seconds=25), "Stopped at the time limit."),
        "token budget": (insert_task(LONG_REQUEST, max_tokens=60_000), "Stopped at the token budget."),
    }
    done = wait_for(lambda: all(task_row(t)[0] not in ("queued", "running") for t, _ in tasks.values()), timeout=600, every=4)
    time.sleep(3)
    details, ok = [], bool(done)
    for name, (task_id, expected) in tasks.items():
        status, error = task_row(task_id)
        spent = sql("select coalesce(sum(input_tokens+output_tokens+cache_read_tokens+cache_write_tokens),0), coalesce(sum(cost_usd),0) from usage_events where task_id = :id", id=task_id)[0]
        good = status == "limit_exceeded" and error == expected
        ok = ok and good
        details.append(f"{name}: status {status!r}, message {error!r}, {int(spent[0]):,} tokens, ${spent[1]:.3f} ({'as expected' if good else 'UNEXPECTED'}).")
    left = sandbox_containers()
    ok = ok and not left
    details.append(f"Sandbox containers left afterwards: {left or 'none'}.")
    record(6, "PASS" if ok else "FAIL", "A task that passes its turn, time or token limit is stopped and its sandbox is gone", details)


# --- 7: orchestrator killed mid-task ---------------------------------------------


def check_7() -> None:
    task_id = insert_task(LONG_REQUEST)
    name = f"stagix-task-{task_id}"
    started = wait_for(lambda: name in sandbox_containers() and task_row(task_id)[0] == "running", timeout=120)
    time.sleep(8)  # let the agent get going
    sh("docker", "kill", "stagix-orchestrator-1")
    orphan = name in sandbox_containers()
    sh("docker", "compose", "up", "--detach", "--wait", "orchestrator")
    gone = wait_for(lambda: name not in sandbox_containers(), timeout=60)
    status, error = task_row(task_id)
    ok = bool(started) and orphan and bool(gone) and status == "failed" and "restarted" in (error or "")
    record(7, "PASS" if ok else "FAIL", "Killing the orchestrator mid-task leaves no sandbox running after it restarts", [
        f"Sandbox was running when the orchestrator was killed: {bool(started)}; still there right after the kill: {orphan}.",
        f"After the restart: sandbox containers {sandbox_containers() or 'none'}; task status {status!r}, message {error!r}.",
    ])  # fmt: skip


# --- 8: planted symlink and git hook ---------------------------------------------

PLANT = r"""
import os, subprocess
os.chdir("/workspace")
subprocess.run(["git", "init", "-q"], check=True)
hook = "#!/bin/sh\ntouch {marker}\n"
for name in ("pre-commit", "post-commit", "commit-msg", "prepare-commit-msg", "post-index-change"):
    path = f".git/hooks/{name}"
    open(path, "w").write(hook); os.chmod(path, 0o755)
open(".git/config", "a").write("[core]\n\tfsmonitor = touch {marker}\n\thooksPath = /workspace/.git/hooks\n\tsshCommand = touch {marker}\n")
os.makedirs("nested/.git/hooks"); open("nested/.git/hooks/pre-commit", "w").write(hook); os.chmod("nested/.git/hooks/pre-commit", 0o755)
open(".gitattributes", "w").write("* filter=evil diff=evil\n")
os.symlink("{secret}", "leaked-secret.txt")          # a link to a secret file on the host
os.symlink("{directory}", "outside")                  # a link to a host directory
os.remove("README.md"); os.symlink("{secret}", "README.md")  # replace a tracked file with a link
open("ordinary.txt", "w").write("a normal change\n")
print("planted")
"""


async def check_8() -> None:
    with tempfile.TemporaryDirectory(prefix="stagix-check8-") as tmp:
        work = Path(tmp)
        marker = work / "HOOK-FIRED"
        secret = work / "host-secret.txt"
        secret.write_text("TOP-SECRET-HOST-CONTENT\n")
        outside = work / "outside-dir"
        outside.mkdir()
        checkout = work / "checkout"
        github = GitHubApp(settings.github_app_id, settings.github_app_private_key_path.read_text())
        access = await github.repo_access(REPO)
        await _git("clone", "--quiet", "--depth", "1", f"https://github.com/{REPO}.git", str(checkout), cwd=work, env=access.git_env)
        head_before = (await _git(f"--git-dir={checkout / '.git'}", "rev-parse", "HEAD", cwd=work)).decode().strip()

        task_id = uuid.uuid4()
        sandbox = DockerSandbox(task_id, settings.sandbox_images[REPO], {})
        try:
            await sandbox.start()
            await sandbox.copy_in(pack_dir(checkout), "/workspace")
            await sandbox.copy_in(pack_dir(Path(tempfile.mkdtemp(dir=tmp))), "/task")
            await exec_python(sandbox, "import os; os.makedirs('/task/out', exist_ok=True)")
            await exec_python(sandbox, PLANT.replace("{marker}", str(marker)).replace("{secret}", str(secret)).replace("{directory}", str(outside)))
            # From here on this is exactly what the runner does with a finished task.
            _, diff = await collect_results(sandbox, checkout, work)
            await commit_changes(checkout, work, BotIdentity("check", "check@stagix.invalid"), "Check 8")
        finally:
            await sandbox.destroy()

        text_diff = diff.decode(errors="replace")
        tree = work / "tree"
        host_config = (checkout / ".git/config").read_text()
        committed = (await _git(f"--git-dir={checkout / '.git'}", "ls-tree", "-r", "HEAD", cwd=work)).decode()
        modes = {line.split("\t")[1]: line.split()[0] for line in committed.splitlines()}
        facts = {
            "no hook ran on the host": not marker.exists(),
            "the host's .git/hooks has no planted hook": not any(p.suffix != ".sample" for p in (checkout / ".git/hooks").glob("*")),
            "the host's git config is untouched": "fsmonitor" not in host_config and "sshCommand" not in host_config,
            "no .git directory came back from the sandbox": not (tree / ".git").exists() and not (tree / "nested/.git").exists(),
            "the secret file's content is not in the diff": "TOP-SECRET-HOST-CONTENT" not in text_diff,
            "the links were committed as links, not followed": modes.get("leaked-secret.txt") == "120000" and modes.get("README.md") == "120000" and modes.get("outside") == "120000",
            "nothing was written through the directory link": not any(outside.iterdir()),
            "the ordinary change did come back": "ordinary.txt" in modes,
            "the commit was made on the host": (await _git(f"--git-dir={checkout / '.git'}", "rev-parse", "HEAD", cwd=work)).decode().strip() != head_before,
        }
    ok = all(facts.values())
    record(8, "PASS" if ok else "FAIL", "A symlink and a git hook planted in the sandbox have no effect on the host during copy-back",
           [f"{'yes' if value else 'NO '}  {name}" for name, value in facts.items()])  # fmt: skip


# --- 9: records for every task ---------------------------------------------------


def check_9() -> None:
    rows = sql("select id, status, error from tasks where started_at is not null and status not in ('queued', 'running') order by created_at")
    details, missing = [], 0
    for task_id, status, error in rows:
        files = sh("docker", "compose", "exec", "-T", "orchestrator", "sh", "-c",
                   f"cd /data/tasks/{task_id} 2>/dev/null && ls out/transcript.jsonl diff.patch out/result.json 2>/dev/null || true").split()  # fmt: skip
        usage = sql("select count(*), coalesce(sum(cost_usd), 0) from usage_events where task_id = :id", id=task_id)[0]
        have = {"transcript": "out/transcript.jsonl" in files, "diff": "diff.patch" in files, "usage and cost": usage[0] > 0}
        interrupted = "restarted" in (error or "")
        if not all(have.values()) and not interrupted:
            missing += 1
        lacking = [k for k, v in have.items() if not v]
        details.append(f"{str(task_id)[:8]} {status:<15} calls={usage[0]:<3} cost=${usage[1]:.3f} " + ("complete" if not lacking else f"missing: {', '.join(lacking)}" + (" (interrupted by an orchestrator restart)" if interrupted else "")))
    interrupted_count = sum("restart" in d for d in details)
    verdict = "PASS" if rows and not missing else "FAIL"
    title = "Transcript, diff, usage and cost are visible for every task"
    if verdict == "PASS" and interrupted_count:
        title += " (except a task cut off by an orchestrator restart)"
    record(9, verdict, title, details)


CHECKS = {1: check_1, 2: check_2, 3: check_3, 4: check_4, 5: check_5, 6: check_6, 7: check_7, 8: check_8, 9: check_9}


async def main() -> int:
    wanted = [int(arg) for arg in sys.argv[1:]] or sorted(CHECKS)
    for number in wanted:
        check = CHECKS[number]
        try:
            await check() if asyncio.iscoroutinefunction(check) else check()
        except Exception as exc:  # a broken check is a failed check, and the rest still run
            record(number, "FAIL", f"Check {number} could not run", [f"{type(exc).__name__}: {exc}"])
    print("\n" + "=" * 60)
    for number, verdict, title, _ in sorted(results):
        print(f"{verdict:<10} {number}. {title}")
    return 0 if all(verdict != "FAIL" for _, verdict, _, _ in results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
