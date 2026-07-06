from pathlib import Path

from agent_demo.review.diff import (
    annotate_for_prompt,
    load_diffs,
    read_diff_input,
    split_diff,
)

FIXTURES = Path(__file__).resolve().parents[1] / "evals" / "fixtures" / "diffs"

TWO_FILE_DIFF = """\
diff --git a/src/a.ts b/src/a.ts
index 111..222 100644
--- a/src/a.ts
+++ b/src/a.ts
@@ -1,2 +1,3 @@
 const x = 1;
+const y = 2;
 const z = 3;
diff --git a/src/b.ts b/src/b.ts
index 333..444 100644
--- a/src/b.ts
+++ b/src/b.ts
@@ -1 +1,2 @@
 export const q = 0;
+export const r = 1;
"""


def test_split_multi_file_diff():
    files = split_diff(TWO_FILE_DIFF)
    assert [f.path for f in files] == ["src/a.ts", "src/b.ts"]


def test_added_lines_excludes_header():
    a = split_diff(TWO_FILE_DIFF)[0]
    assert a.added_lines == ["const y = 2;"]


def test_new_file_path_from_dev_null_diff():
    diff = (
        "diff --git a/src/new.ts b/src/new.ts\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/src/new.ts\n"
        "@@ -0,0 +1 @@\n"
        "+export const hi = 1;\n"
    )
    (only,) = split_diff(diff)
    assert only.path == "src/new.ts"
    assert only.added_lines == ["export const hi = 1;"]


def test_empty_input_yields_no_sections():
    assert split_diff("") == []


def test_load_single_fixture_file():
    files = load_diffs(FIXTURES / "01-user-search.diff")
    assert len(files) == 1
    assert files[0].path == "src/routes/users.ts"


def test_load_directory_concatenates_all_diffs():
    files = load_diffs(FIXTURES)
    paths = {f.path for f in files}
    # 5 single-file diffs + 06-confidence-scoring.diff (4 files) = 9 sections.
    assert len(files) == 9
    assert "src/services/payment-gateway.ts" in paths
    assert "README.md" in paths
    assert "src/db/schema/observations.ts" in paths


def test_annotate_lists_files_and_preserves_diff():
    annotated = annotate_for_prompt(TWO_FILE_DIFF)
    assert "src/a.ts" in annotated
    assert "src/b.ts" in annotated
    assert "+const y = 2;" in annotated


def test_read_diff_input_missing_path_raises():
    import pytest

    with pytest.raises(FileNotFoundError):
        read_diff_input(FIXTURES / "does-not-exist.diff")
