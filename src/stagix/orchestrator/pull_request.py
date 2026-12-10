"""The text of the commit and pull request for a finished task."""
import re
import uuid

SIGNATURE = re.compile(r"generated with .{0,3}claude code|^co-authored-by:", re.IGNORECASE)


def branch_name(task_id: uuid.UUID) -> str:
    return f"stagix/task-{str(task_id)[:8]}"


def title_from_request(request: str, limit: int = 100) -> str:
    """The first line of the request, without Markdown heading marks."""
    for line in request.splitlines():
        text = line.strip().lstrip("#").strip()
        if text:
            return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
    return "Agent task"


def clean_summary(summary: str | None) -> str:
    """The agent's final message, without signature or attribution lines."""
    lines = [line for line in (summary or "").splitlines() if not SIGNATURE.search(line)]
    return "\n".join(lines).strip() or "The agent finished without a summary."


def pr_body(
    summary: str | None, *, task_id: uuid.UUID, requested_by: str, model: str, issue_number: int | None
) -> str:
    parts = [clean_summary(summary), "---"]
    if issue_number:
        parts.append(f"Closes #{issue_number}")
    parts.append(f"Task `{task_id}` · requested by `{requested_by}` · model `{model}`")
    return "\n\n".join(parts)


def commit_message(title: str, *, task_id: uuid.UUID, requested_by: str) -> str:
    return f"{title}\n\nTask {task_id}, requested by {requested_by}."
