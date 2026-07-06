import argparse
import sys

from .runtime.session import run_once, run_repl


def _run_review(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="agent-demo review",
        description="Review a diff file or directory of .diff files.",
    )
    parser.add_argument("path", help="Path to a .diff file or a directory of .diff files.")
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Checked-out repo the agent may read for context (else AGENT_REPO_ROOT).",
    )
    parser.add_argument(
        "--persona",
        choices=["tech-lead", "security", "ethos"],
        default=None,
        help="Reviewer persona (else AGENT_REVIEW_PERSONA, default tech-lead).",
    )
    args = parser.parse_args(argv)

    # Imported lazily so the common CLI path doesn't pull in the review stack.
    from .config import get_settings
    from .observability import configure
    from .review.runner import review_path

    settings = get_settings()
    configure(settings)
    result = review_path(
        args.path,
        repo_root=args.repo_root,
        persona=args.persona or settings.review_persona,
    )
    print(result.model_dump_json(indent=2))


def _run_review_mr(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-demo review-mr",
        description="Review the current GitLab CI merge request and post a note.",
    )
    parser.add_argument(
        "--scope",
        choices=["auto", "full", "incremental"],
        default="auto",
        help="auto = full on first review, incremental (this commit) afterwards.",
    )
    parser.add_argument(
        "--persona",
        choices=["tech-lead", "security", "ethos"],
        default=None,
        help="Reviewer persona (else AGENT_REVIEW_PERSONA, default tech-lead).",
    )
    args = parser.parse_args(argv)

    from .config import get_settings
    from .observability import configure
    from .review.runner import review_gitlab_mr

    settings = get_settings()
    configure(settings)
    return review_gitlab_mr(scope=args.scope, persona=args.persona or settings.review_persona)


def main() -> None:
    argv = sys.argv[1:]
    # Subcommands are dispatched manually so a bare prompt isn't mistaken for an
    # unknown subcommand.
    if argv and argv[0] == "review":
        _run_review(argv[1:])
    elif argv and argv[0] == "review-mr":
        raise SystemExit(_run_review_mr(argv[1:]))
    elif argv:
        run_once(" ".join(argv))
    else:
        run_repl()


if __name__ == "__main__":
    main()
