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


def commands(page: str) -> tuple[list[str], list[str]]:
    """What a reader would type: the blocks of code in order, and the short pieces of code inside the sentences."""
    text = (ROOT / page).read_text("utf-8")
    blocks = re.findall(r"^ *```\w*\n(.*?)^ *```", text, re.M | re.S)
    return blocks, sorted(re.findall(r"`([^`\n]+)`", re.sub(r"^ *```.*?^ *```", "", text, flags=re.M | re.S)))


def pictures(page: str) -> list[str]:
    return [Path(source).name for source in re.findall(r'<img src="([^"]+)"', (ROOT / page).read_text("utf-8"))]


def test_the_french_front_page_follows_the_english_one():
    """A command changed in one language only would send some readers the wrong way."""
    assert commands("README.fr.md") == commands("README.md")
    assert pictures("README.fr.md") == pictures("README.md")
    assert "](README.fr.md)" in (ROOT / "README.md").read_text("utf-8")
    assert "](README.md)" in (ROOT / "README.fr.md").read_text("utf-8")


def test_each_french_diagram_has_its_english_twin():
    french = sorted(path.name for path in (ROOT / "docs/images/fr").iterdir())
    assert french and all((ROOT / "docs/images" / name).is_file() for name in french)
