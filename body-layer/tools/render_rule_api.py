"""Generate the standalone browser reference from config/rules/API.md."""

import argparse
import re
from html import escape
from pathlib import Path
from string import Template

from markdown_it import MarkdownIt
from markdown_it.token import Token
from render_triggers import render_table

RULES = Path(__file__).resolve().parents[1] / "config" / "rules"
TEMPLATE = Path(__file__).with_name("rule_api_template.html")
SIGNATURE = re.compile(r"([a-zA-Z_]\w*(?:[.:]\w+)?)\(")


def heading_slug(title: str) -> str:
    """Match the Markdown reference's fragment spelling for its headings."""
    return re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")


def link(label: str, fragment: str) -> str:
    return f'<a href="#{escape(fragment, quote=True)}">{escape(label)}</a>'


def add_signature_links(heading: Token) -> list[str]:
    children: list[Token] = []
    members: list[str] = []
    for child in heading.children or []:
        match = SIGNATURE.match(child.content) if child.type == "code_inline" else None
        if match is None:
            children.append(child)
            continue
        name = match[1]
        opening = Token("link_open", "a", 1)
        opening.attrSet("id", name)
        opening.attrSet("href", f"#{name}")
        children.extend((opening, child, Token("link_close", "a", -1)))
        members.append(name)
    heading.children = children
    return members


def render() -> str:
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    source = (RULES / "API.md").read_text(encoding="utf-8")
    tokens = markdown.parse(
        source.replace("<!-- cockpit trigger table -->", render_table())
    )
    sections: list[tuple[str, str]] = []
    members: list[str] = []
    for index, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        heading = tokens[index + 1]
        slug = heading_slug(heading.content)
        token.attrSet("id", slug)
        if token.tag == "h2":
            sections.append((heading.content, slug))
        if token.tag in {"h3", "h4"}:
            members.extend(add_signature_links(heading))

    section_links = "\n".join(f"      {link(title, slug)}" for title, slug in sections)
    member_links = "\n".join(
        f"          <li>{link(name, name)}</li>"
        for name in sorted(members, key=str.casefold)
    )
    section_start = next(
        index for index, token in enumerate(tokens) if token.tag == "h2"
    )
    template = Template(TEMPLATE.read_text(encoding="utf-8"))
    return template.substitute(
        sections=section_links,
        members=member_links,
        intro=markdown.renderer.render(tokens[:section_start], markdown.options, {}),
        content=markdown.renderer.render(tokens[section_start:], markdown.options, {}),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="fail if API.html needs regeneration"
    )
    args = parser.parse_args()
    output = RULES / "API.html"
    rendered = render()
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != rendered:
            parser.exit(
                1, "Lua rule API HTML is out of date. Rerun tools/render_rule_api.py.\n"
            )
    else:
        output.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
