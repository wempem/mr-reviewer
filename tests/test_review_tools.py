from agent_demo.tools.review_tools import grep, list_dir, read_file, set_repo_root


# Unwrap the @tool decorator to call the plain functions (see test_tools.py).
def _raw(fn):
    return getattr(fn, "_tool_func", fn)


_read_file = _raw(read_file)
_grep = _raw(grep)
_list_dir = _raw(list_dir)


def _make_repo(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.ts").write_text("const secret = 'sk_live_123';\nconst ok = 1;\n")
    (tmp_path / "README.md").write_text("hello\n")
    return tmp_path


def test_no_repo_root_reports_unavailable():
    set_repo_root(None)
    assert "No repository context" in _read_file("src/a.ts")


def test_read_file_returns_numbered_lines(tmp_path):
    set_repo_root(_make_repo(tmp_path))
    out = _read_file("src/a.ts")
    assert "sk_live_123" in out
    assert out.startswith("1\t")


def test_read_file_line_range(tmp_path):
    set_repo_root(_make_repo(tmp_path))
    out = _read_file("src/a.ts", 2, 2)
    assert "const ok = 1;" in out
    assert "secret" not in out


def test_path_escape_is_refused(tmp_path):
    set_repo_root(_make_repo(tmp_path))
    assert "Refusing" in _read_file("../../../etc/passwd")


def test_grep_finds_matches(tmp_path):
    set_repo_root(_make_repo(tmp_path))
    out = _grep("sk_live_")
    assert "src/a.ts:1" in out


def test_grep_no_match(tmp_path):
    set_repo_root(_make_repo(tmp_path))
    assert "No matches" in _grep("this_string_is_absent")


def test_list_dir(tmp_path):
    set_repo_root(_make_repo(tmp_path))
    out = _list_dir(".")
    assert "src/" in out
    assert "README.md" in out
