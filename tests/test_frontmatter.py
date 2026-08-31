from forge_runtime.frontmatter import format_frontmatter, parse_frontmatter


def test_frontmatter_round_trip():
    text = format_frontmatter({"name": "review", "context": "fork"}, "Check the patch.")
    parsed = parse_frontmatter(text)
    assert parsed.meta == {"name": "review", "context": "fork"}
    assert parsed.body == "Check the patch."


def test_plain_markdown_has_empty_metadata():
    parsed = parse_frontmatter("# Notes\n\nhello")
    assert parsed.meta == {}
    assert parsed.body.startswith("# Notes")
