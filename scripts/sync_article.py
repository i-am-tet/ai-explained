#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html as html_lib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START_MARK = '<!-- ARTICLE_BODY_START -->'
END_MARK = '<!-- ARTICLE_BODY_END -->'
QUALITY_INTERACTIVE = '''<div class="quality-interactive" aria-labelledby="quality-interactive-title">
<h3 id="quality-interactive-title">Your quality requirements</h3>
<label for="quality-input">What do you want from your apple tree?</label>
<textarea id="quality-input" rows="4" placeholder="For example: enough sweet apples for a pot of jam"></textarea>
<button type="button" id="quality-reveal">Reveal my definition</button>
<div id="quality-definition" class="quality-definition" hidden>
<h3>My definition</h3>
<p>I want to get between 7 and 10 apples, equivalent to approximately 1 kg of peeled and chopped apples. They should be sweet enough for me to make my jam using no more than 250 g of added sugar per 1 kg of peeled apples.</p>
</div>
</div>'''


def inline_md_to_html(text: str) -> str:
    text = html_lib.escape(text)
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', text)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'\*([^*]+)\*', r'<em>\1</em>', text)
    text = re.sub(r'__([^_]+)__', r'<strong>\1</strong>', text)
    text = re.sub(r'_([^_]+)_', r'<em>\1</em>', text)
    return text


def split_table_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped.startswith('|') or not stripped.endswith('|'):
        return None
    return [cell.strip() for cell in stripped[1:-1].split('|')]


def is_table_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r':?-{3,}:?', cell) for cell in cells)


def md_to_html(markdown: str, asset_prefix: str = '') -> str:
    lines = markdown.splitlines()
    if lines and lines[0].startswith('# '):
        lines = lines[1:]
    html_blocks: list[str] = []
    paragraph: list[str] = []
    list_items: list[str] = []
    blockquote_lines: list[str] = []
    table_rows: list[list[str]] = []
    in_code = False
    code_lang = ''
    code_lines: list[str] = []
    in_raw_html = False
    raw_html_div_depth = 0
    raw_html_lines: list[str] = []
    skip_definition_paragraph = False

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            text = ' '.join(part.strip() for part in paragraph if part.strip())
            if text:
                html_blocks.append(f'<p>{inline_md_to_html(text)}</p>')
            paragraph = []

    def flush_raw_html():
        nonlocal raw_html_lines, in_raw_html, raw_html_div_depth
        if raw_html_lines:
            html_blocks.append('\n'.join(raw_html_lines))
            raw_html_lines = []
            in_raw_html = False
            raw_html_div_depth = 0

    def flush_list():
        nonlocal list_items
        if list_items:
            html_blocks.append('<ul>' + ''.join(f'<li>{inline_md_to_html(item)}</li>' for item in list_items) + '</ul>')
            list_items = []

    def flush_blockquote():
        nonlocal blockquote_lines
        if blockquote_lines:
            inner = '\n'.join(blockquote_lines)
            html_blocks.append(f'<blockquote>{inline_md_to_html(inner)}</blockquote>')
            blockquote_lines = []

    def flush_table():
        nonlocal table_rows
        if table_rows:
            headers = ''.join(
                f'<th scope="col">{inline_md_to_html(cell)}</th>'
                for cell in table_rows[0]
            )
            body = ''.join(
                '<tr>' + ''.join(f'<td>{inline_md_to_html(cell)}</td>' for cell in row) + '</tr>'
                for row in table_rows[1:]
            )
            table = f'<table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table>'
            html_blocks.append(
                f'<div class="table-wrap" role="region" aria-label="Scrollable table" tabindex="0">{table}</div>'
            )
            table_rows = []

    def flush_code():
        nonlocal code_lines, code_lang
        if code_lines:
            content = '\n'.join(code_lines)
            html_blocks.append(f'<pre><code>{html_lib.escape(content)}</code></pre>')
            code_lines = []
            code_lang = ''

    for line_index, raw_line in enumerate(lines):
        line = raw_line.rstrip()

        if in_raw_html:
            raw_html_lines.append(line)
            raw_html_div_depth += line.count('<div') - line.count('</div>')
            if raw_html_div_depth <= 0:
                flush_raw_html()
            continue

        table_cells = split_table_row(line)
        if table_rows:
            if table_cells and is_table_separator(table_cells):
                continue
            if table_cells:
                table_rows.append(table_cells)
                continue
            flush_table()
        elif table_cells and line_index + 1 < len(lines):
            next_cells = split_table_row(lines[line_index + 1])
            if next_cells and is_table_separator(next_cells):
                flush_paragraph()
                flush_list()
                flush_blockquote()
                table_rows.append(table_cells)
                continue

        if line.startswith('```'):
            flush_paragraph()
            flush_list()
            flush_blockquote()
            flush_table()
            if in_code:
                flush_code()
                in_code = False
            else:
                in_code = True
            continue

        if in_code:
            code_lines.append(line)
            continue

        if line.strip().startswith('<div'):
            raw_html_lines = [line]
            raw_html_div_depth = line.count('<div') - line.count('</div>')
            in_raw_html = True
            if raw_html_div_depth <= 0:
                flush_raw_html()
            continue

        if not line.strip():
            flush_paragraph()
            flush_list()
            flush_blockquote()
            continue

        if line.strip() == '### My definition':
            flush_paragraph()
            flush_list()
            flush_blockquote()
            skip_definition_paragraph = True
            continue

        if skip_definition_paragraph:
            skip_definition_paragraph = False
            continue

        image_match = re.fullmatch(r'!\[([^\]]*)\]\((?:<([^>]+)>|([^\)]+))\)', line.strip())
        if image_match:
            flush_paragraph()
            flush_list()
            flush_blockquote()
            image_alt = html_lib.escape(image_match.group(1))
            image_src = image_match.group(2) or image_match.group(3)
            if asset_prefix and image_src.startswith('./'):
                image_src = asset_prefix.rstrip('/') + '/' + image_src[2:]
            image_src = html_lib.escape(image_src, quote=True)
            html_blocks.append(
                f'<figure class="article-image"><img src="{image_src}" alt="{image_alt}" loading="lazy"></figure>'
            )
            continue

        if line.strip().startswith('[Illustration:') or line.strip().startswith('**Planned image filename:**'):
            continue

        if line.strip().startswith('[Interactive element:'):
            flush_paragraph()
            flush_list()
            flush_blockquote()
            html_blocks.append(QUALITY_INTERACTIVE)
            continue

        if line.startswith('> '):
            flush_paragraph()
            flush_list()
            blockquote_lines.append(line[2:].strip())
            continue

        if line.startswith('- '):
            flush_paragraph()
            flush_blockquote()
            list_items.append(line[2:].strip())
            continue

        heading_match = re.match(r'^(#{1,6}) (.*)$', line)
        if heading_match:
            flush_paragraph()
            flush_list()
            flush_blockquote()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            html_blocks.append(f'<h{level}>{inline_md_to_html(title)}</h{level}>')
            continue

        if line.strip() == '---':
            flush_paragraph()
            flush_list()
            flush_blockquote()
            html_blocks.append('<hr />')
            continue

        paragraph.append(line.strip())

    flush_paragraph()
    flush_list()
    flush_blockquote()
    flush_table()
    if in_code:
        flush_code()

    return '\n'.join(html_blocks)


def html_to_md(html_fragment: str) -> str:
    html_fragment = html_fragment.strip()
    if not html_fragment:
        return ''

    text = html_fragment
    text = text.replace('<hr />', '\n---\n')
    text = re.sub(r'</h([1-6])>', lambda m: '\n\n', text)
    text = re.sub(r'<h([1-6])[^>]*>(.*?)</h\1>', lambda m: f"\n\n{'#' * int(m.group(1))} {strip_tags(m.group(2))}\n", text, flags=re.S)
    text = re.sub(r'<blockquote[^>]*>(.*?)</blockquote>', lambda m: f"\n\n> {strip_tags(m.group(1)).replace(chr(10), ' ')}\n", text, flags=re.S)
    text = re.sub(r'<p[^>]*>(.*?)</p>', lambda m: f"\n\n{strip_tags(m.group(1))}\n", text, flags=re.S)
    text = re.sub(r'<li[^>]*>(.*?)</li>', lambda m: f"\n- {strip_tags(m.group(1))}", text, flags=re.S)
    text = re.sub(r'<ul[^>]*>', '\n', text)
    text = re.sub(r'</ul>', '\n', text)
    text = re.sub(r'<div class="mermaid-card">(.*?)</div>', lambda m: f"\n\n{m.group(0)}\n\n", text, flags=re.S)
    text = re.sub(r'<pre><code>(.*?)</code></pre>', lambda m: f"\n```\n{html_lib.unescape(strip_tags(m.group(1)))}\n```\n", text, flags=re.S)
    text = re.sub(r'<strong>(.*?)</strong>', r'**\1**', text, flags=re.S)
    text = re.sub(r'<em>(.*?)</em>', r'*\1*', text, flags=re.S)
    text = re.sub(r'<code>(.*?)</code>', r'`\1`', text, flags=re.S)
    text = re.sub(r'<[^>]+>', '', text)
    text = text.replace('&nbsp;', ' ')
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip() + '\n'


def strip_tags(value: str) -> str:
    return re.sub(r'<[^>]+>', '', value)


def update_md_from_html(md_path: Path, html_path: Path) -> None:
    html_text = html_path.read_text(encoding='utf-8')
    match = re.search(rf'{re.escape(START_MARK)}(.*?){re.escape(END_MARK)}', html_text, re.S)
    if not match:
        raise RuntimeError(f'Could not find article markers in {html_path}')
    body_html = match.group(1)
    md = html_to_md(body_html)
    md_path.write_text(md, encoding='utf-8')
    print(f'Updated {md_path} from {html_path}')


def update_html_from_md(md_path: Path, html_path: Path, asset_prefix: str = '') -> None:
    md = md_path.read_text(encoding='utf-8')
    rendered = md_to_html(md, asset_prefix)
    html_text = html_path.read_text(encoding='utf-8')
    match = re.search(rf'{re.escape(START_MARK)}(.*?){re.escape(END_MARK)}', html_text, re.S)
    if not match:
        raise RuntimeError(f'Could not find article markers in {html_path}')
    updated_html = html_text[:match.start()] + START_MARK + '\n' + rendered + '\n' + END_MARK + html_text[match.end():]
    html_path.write_text(updated_html, encoding='utf-8')
    print(f'Updated {html_path} from {md_path}')


def main() -> None:
    parser = argparse.ArgumentParser(description='Keep the markdown and HTML article in sync.')
    parser.add_argument('direction', choices=['md-to-html', 'html-to-md', 'sync'], help='Direction of the sync.')
    parser.add_argument('--markdown', type=Path, default=ROOT / 'content' / 'part-2-what-happens-to-our-data.md')
    parser.add_argument('--html', type=Path, default=ROOT / 'part-2-what-happens-to-our-data.html')
    parser.add_argument('--asset-prefix', default='', help='Prefix for relative image paths in generated HTML.')
    args = parser.parse_args()

    if args.direction in {'md-to-html', 'sync'}:
        update_html_from_md(args.markdown, args.html, args.asset_prefix)
    if args.direction in {'html-to-md', 'sync'}:
        update_md_from_html(args.markdown, args.html)


if __name__ == '__main__':
    main()
