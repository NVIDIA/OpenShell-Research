# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

import importlib.util
from pathlib import Path

import pytest


SPEC = importlib.util.spec_from_file_location(
    "render_dev_notes", Path(__file__).resolve().parents[1] / "scripts/render-dev-notes.py"
)
renderer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(renderer)


@pytest.fixture
def post(tmp_path, monkeypatch):
    monkeypatch.setattr(renderer, "ROOT", tmp_path)
    path = tmp_path / "docs/dev-notes/posts/note.md"
    path.parent.mkdir(parents=True)
    (path.parent / "hero.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    (path.parent / "dark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    frontmatter = (
        "title: A note\ndate: 2026-09-28\ndescription: Summary\nauthors:\n  - ada"
        "\ncategories:\n  - Research"
    )
    body = "An introduction with **Markdown**.\n\n## Evidence\n\nKeep this prose.\n"
    path.write_text(f"---\n{frontmatter}\n---\n\n{body}")
    metadata, frontmatter, body = renderer.parse_frontmatter(path.read_text(), path)
    return {
        "path": path, "metadata": metadata, "frontmatter": frontmatter, "body": body,
        "authors": [{"name": "Ada", "github": "ada"}],
        "published": renderer.parse_date("2026-09-28", path),
    }


def test_new_post_gets_header_without_manual_markup_and_is_idempotent(post):
    original_body = post["body"]
    renderer.update_post_header(post)
    once = post["path"].read_text()
    assert once.endswith(original_body)
    assert once.count("# A note\n") == 1
    assert "dev-note-part" not in once
    assert once.count(renderer.HEADER_START) == 1
    assert once.count(renderer.BYLINE_START) == 1
    _, _, post["body"] = renderer.parse_frontmatter(once, post["path"])
    renderer.update_post_header(post)
    assert post["path"].read_text() == once


def test_series_number_appears_above_title_and_identifies_note_in_navigation(post):
    post["metadata"]["series_part"] = "2"
    header = renderer.render_post_header(post)
    card = renderer.render_card_copy(post)
    assert '<p class="dev-note-part">Part 2</p>\n\n# A note\n' in header
    assert '<h3>A note <span class="dev-note-card__part">(Part 2)</span></h3>' in card
    assert card.count("Part 2") == 1
    assert '"A note (Part 2)"' in renderer.render_nav([post])


@pytest.mark.parametrize("part", ["0", "-1", "1.5", "Part 1"])
def test_series_number_requires_a_positive_integer(post, part):
    post["metadata"]["series_part"] = part
    with pytest.raises(ValueError, match="series_part"):
        renderer.render_post_header(post)


def test_metadata_controls_order_and_escapes_subtitle_and_image_alt(post):
    post["metadata"].update(
        subtitle='Why <tools> matter & work.', hero_image="hero.svg",
        hero_image_dark="dark.svg", hero_image_alt='A "boundary" & <agent>',
    )
    result = renderer.render_post_header(post)
    assert result.index("# A note") < result.index("dev-note-deck")
    assert result.index("dev-note-deck") < result.index("<figure") < result.index(renderer.BYLINE_START)
    assert 'alt="A &quot;boundary&quot; &amp; &lt;agent&gt;"' in result
    assert 'Why &lt;tools&gt; matter &amp; work.' in result
    assert 'class="dev-note-image--dark" href="dark.svg"' in result
    assert 'class="dev-note-image--light" href="hero.svg"' in result


def test_padded_hero_keeps_original_links_and_index_artwork(post):
    post["metadata"].update(hero_image="hero.svg", hero_image_dark="dark.svg", hero_image_alt="Diagram")
    card = renderer.render_card_visual(post)
    assert "dev-note-figure--padded" not in renderer.render_post_header(post)
    post["metadata"]["hero_image_padded"] = "true"
    header = renderer.render_post_header(post)
    assert "dev-note-figure--padded" in header
    assert 'href="hero.svg"' in header and 'href="dark.svg"' in header
    assert renderer.render_card_visual(post) == card


@pytest.mark.parametrize("metadata, error", [
    ({"hero_image": "hero.svg"}, "hero_image_alt"),
    ({"hero_image_dark": "dark.svg"}, "requires hero_image"),
    ({"hero_image": "missing.svg"}, "does not exist"),
    ({"hero_image": "../../../../outside.svg"}, "must stay inside"),
])
def test_invalid_hero_metadata_has_actionable_errors(post, metadata, error):
    post["metadata"].update(metadata)
    with pytest.raises(ValueError, match=error):
        renderer.render_post_header(post)


def test_metadata_change_replaces_header_without_changing_prose(post):
    renderer.update_post_header(post)
    _, _, post["body"] = renderer.parse_frontmatter(post["path"].read_text(), post["path"])
    post["metadata"]["subtitle"] = "A new subtitle"
    post["metadata"]["hero_image"] = "hero.svg"
    post["metadata"]["hero_image_alt"] = "A boundary"
    renderer.update_post_header(post)
    result = post["path"].read_text()
    assert result.count("<figure") == 1
    assert "A new subtitle" in result
    assert result.endswith("## Evidence\n\nKeep this prose.\n")


def test_partial_header_marker_is_rejected_without_writing(post):
    original = post["path"].read_text()
    post["body"] = renderer.HEADER_START + "\nBroken header\n"
    with pytest.raises(ValueError, match="missing generated section markers"):
        renderer.update_post_header(post)
    assert post["path"].read_text() == original


def test_legacy_opening_is_not_silently_duplicated(post):
    post["body"] = "# Old title\n\nProse to preserve.\n"
    with pytest.raises(ValueError, match="front matter"):
        renderer.update_post_header(post)


@pytest.mark.parametrize("category", ["Announcements", "Research", "Case Studies", "Examples"])
def test_fixed_category_is_consistent_on_cards_and_articles(post, category):
    post["metadata"]["categories"] = [category]
    assert f"<span>{category}</span>" in renderer.render_card_copy(post)
    assert f'>{category}</a>' in renderer.render_byline(post)
    assert f"Dev Note / {category}</span>" in renderer.render_card_visual(post)


@pytest.mark.parametrize("category_frontmatter", [
    "",
    "\ncategories:",
    "\ncategories: Research",
    "\ncategories:\n  - OpenShell",
    "\ncategories:\n  - research",
    "\ncategories:\n  - Research\n  - Examples",
    "\ncategories:\n  - Research\n  - Research",
    '\ncategories:\n  - ""',
])
def test_category_errors_leave_generated_content_untouched(post, monkeypatch, category_frontmatter):
    posts_dir = post["path"].parent
    invalid_path = posts_dir / "z-invalid.md"
    frontmatter = post["frontmatter"].split("\ncategories:", 1)[0] + category_frontmatter
    invalid_path.write_text(f"---\n{frontmatter}\n---\n\nUnchanged prose.\n")
    index_path = posts_dir.parent / "index.md"
    index_path.write_text(f"{renderer.POSTS_START}\nUnchanged index.\n{renderer.POSTS_END}")
    config_path = posts_dir.parent / "zensical.toml"
    config_path.write_text(f"{renderer.NAV_START}\nUnchanged navigation.\n{renderer.NAV_END}")
    monkeypatch.setattr(renderer, "POSTS_DIR", posts_dir)
    monkeypatch.setattr(renderer, "INDEX_PATH", index_path)
    monkeypatch.setattr(renderer, "CONFIG_PATH", config_path)
    monkeypatch.setattr(renderer, "load_authors", lambda: {"ada": {"name": "Ada", "github": "ada"}})
    originals = {path: path.read_bytes() for path in [post["path"], invalid_path, index_path, config_path]}

    with pytest.raises(ValueError, match="front matter field 'categories'"):
        renderer.main()

    assert {path: path.read_bytes() for path in originals} == originals


def test_browse_filters_include_empty_categories_and_all_coauthors(post):
    post["metadata"]["authors"].append("grace")
    post["authors"].append({"name": "Grace & Co", "github": "grace"})
    result = renderer.render_browse_filters([post, post])
    for category in ["Announcements", "Research", "Case Studies", "Examples"]:
        assert f'>{category}</option>' in result
    assert result.count('value="ada"') == 1
    assert result.count('value="grace"') == 1
    assert "Grace &amp; Co" in result
    assert 'data-authors="[&quot;ada&quot;, &quot;grace&quot;]"' in renderer.render_card_filter_data(post)


def test_author_lists_use_a_serial_comma_for_three_or_more_authors():
    authors = [{"name": name, "github": name.lower()} for name in ("Ada", "Grace", "Mary")]
    assert renderer.author_label(authors[:2]) == "Authors: Ada and Grace"
    assert renderer.author_label(authors) == "Authors: Ada, Grace, and Mary"
    assert ">Ada, Grace, and Mary</span>" in renderer.render_card_authors(authors)


def test_byline_links_use_the_index_source_and_encode_author_ids(post):
    post["metadata"]["authors"] = ['ada&co']
    post["metadata"]["categories"] = ["Case Studies"]
    result = renderer.render_byline(post)
    assert 'href="../index.md?author=ada%26co"' in result
    assert 'href="../index.md?category=case-studies"' in result
