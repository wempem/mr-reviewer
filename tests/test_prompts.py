from agent_demo.prompts.registry import list_versions, load_prompt


def test_latest_resolves():
    assert "assistant" in load_prompt("system", "latest").lower()


def test_versions_sorted():
    v = list_versions("system")
    assert v == sorted(v) and v[-1].startswith("v")
