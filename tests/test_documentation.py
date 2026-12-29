"""The documentation must stay true: its configurations are accepted, and its links lead somewhere."""

import re
from pathlib import Path

import pytest

from yesgate.config import parse

ROOT = Path(__file__).parent.parent
PAGES = [*sorted(ROOT.glob("*.md")), *sorted((ROOT / "docs").glob("*.md"))]


def anchors(page: Path) -> set[str]:
    """The addresses that GitHub gives to the titles of a page."""
    titles = re.findall(r"^#+ (.+)$", re.sub(r"^```.*?^```", "", page.read_text("utf-8"), flags=re.M | re.S), re.M)
    return {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in titles}


def configurations():
    for page in PAGES:
        for number, block in enumerate(re.findall(r"^```toml\n(.*?)^```", page.read_text("utf-8"), re.M | re.S), 1):
            yield pytest.param(block, id=f"{page.name}-{number}")


@pytest.mark.parametrize("block", list(configurations()))
def test_each_configuration_is_accepted(block):
    config = parse(block)
    assert config.folders or config.actions


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_each_local_link_leads_somewhere(page):
    text = page.read_text("utf-8")
    for link in re.findall(r'\]\((?!https?://|mailto:)([^)]+)\)|src="([^"]+)"', text):
        path, _, anchor = (link[0] or link[1]).partition("#")
        target = (page.parent / path).resolve() if path else page
        assert target.exists(), f"{page.name}: {path}"
        assert not anchor or anchor in anchors(target), f"{page.name}: #{anchor}"
