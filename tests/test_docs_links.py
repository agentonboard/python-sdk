import runpy
from pathlib import Path

import pytest

check_links = runpy.run_path(str(Path(__file__).parents[1] / "scripts/test_docs.py"))["check_links"]


def test_offline_links_accept_duplicate_headings_and_ignore_code():
    check_links(
        {"index.md": "# Title\n\n# Title\n\n[Good](#title-1)\n\n`[Not a link](missing.md)`"}
    )


@pytest.mark.parametrize(
    ("markdown", "message"),
    [
        ("[Missing](missing.md)", "Missing local page"),
        ("# Title\n\n[Missing](#absent)", "Missing local anchor"),
    ],
)
def test_offline_links_reject_missing_targets(markdown, message):
    with pytest.raises(AssertionError, match=message):
        check_links({"index.md": markdown})
