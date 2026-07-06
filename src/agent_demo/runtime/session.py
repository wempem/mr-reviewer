from contextlib import ExitStack

from ..config import get_settings
from ..observability import configure
from .agent import build_agent


def run_once(prompt: str) -> None:
    settings = get_settings()
    configure(settings)
    with ExitStack() as stack:
        build_agent(settings, stack=stack)(prompt)
        print()


def run_repl() -> None:
    settings = get_settings()
    configure(settings)
    with ExitStack() as stack:
        agent = build_agent(settings, stack=stack)
        print("Agent ready. Ctrl-D or 'exit' to quit.\n")
        while True:
            try:
                user = input("you > ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not user:
                continue
            if user.lower() in {"exit", "quit"}:
                break
            agent(user)
            print()
