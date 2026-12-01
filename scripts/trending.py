#!/usr/bin/env python3
"""Fetch current GitHub Trending with provenance; Python 3.10+, no packages."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


MAX_BYTES = 4 * 1024 * 1024
REPOSITORY = re.compile(r"^/?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?$")
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class SourceError(ValueError):
    """A response is not a usable trending list."""


class Node:
    def __init__(self, tag="", attrs=()):
        self.tag = tag
        self.attrs = dict(attrs)
        self.parts = []

    @property
    def text(self):
        if self.tag in {"script", "style"}:
            return ""
        return " ".join(p.text if isinstance(p, Node) else p for p in self.parts)

    def descendants(self, tag=None):
        for part in self.parts:
            if isinstance(part, Node):
                if tag is None or part.tag == tag:
                    yield part
                yield from part.descendants(tag)


class Document(HTMLParser):
    def __init__(self, content):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.stack = [self.root]
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].parts.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].parts.append(data)


def normalize(value):
    return " ".join(value.split())


def integer(value):
    value = normalize(value).replace(",", "")
    return int(value) if value.isdigit() else None


def timestamp(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            result = parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            return None
    if result.tzinfo is None:
        return None
    return result.astimezone(timezone.utc)


def iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def project(name, rank, description):
    return {
        "rank": rank, "repository": name, "url": "https://github.com/" + name,
        "description": normalize(description), "language": None,
        "stars_total": None, "stars_total_source": None,
        "stars_total_checked_at": None, "stars_in_period": None,
    }


def parse_github(content, period):
    rows, seen = [], set()
    label = {"daily": "today", "weekly": "this week", "monthly": "this month"}[period]
    for article in Document(content).root.descendants("article"):
        if "Box-row" not in article.attrs.get("class", "").split():
            continue
        heading = next(article.descendants("h2"), None)
        if heading is None:
            continue
        names = [REPOSITORY.fullmatch(a.attrs.get("href", "")) for a in heading.descendants("a")]
        match = next((m for m in names if m), None)
        if not match:
            continue
        name = "/".join(match.groups())
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        paragraph = next(article.descendants("p"), None)
        row = project(name, len(rows) + 1, paragraph.text if paragraph else "")
        for a in article.descendants("a"):
            if a.attrs.get("href", "").rstrip("/") == f"/{name}/stargazers":
                row["stars_total"] = integer(a.text)
        for span in article.descendants("span"):
            if span.attrs.get("itemprop") == "programmingLanguage":
                row["language"] = normalize(span.text)
        gain = re.search(r"([\d,]+)\s+stars\s+" + label + r"\b", normalize(article.text))
        row["stars_in_period"] = integer(gain.group(1)) if gain else None
        if row["stars_total"] is not None:
            row["stars_total_source"] = "github-trending"
        rows.append(row)
    if not rows:
        raise SourceError("GitHub returned no recognizable repository rows (page changed or blocked).")
    return rows, None


def parse_rss(content, period):
    try:
        channel = ET.fromstring(content).find("channel")
    except ET.ParseError as exc:
        raise SourceError("Response is not valid RSS XML.") from exc
    if channel is None:
        raise SourceError("RSS channel missing.")
    title = channel.findtext("title", "").casefold()
    if period not in title:
        raise SourceError(f"RSS title does not identify the requested {period} period.")
    rows, seen = [], set()
    for item in channel.findall("item"):
        link = item.findtext("link", "").strip()
        parsed = urlparse(link)
        match = REPOSITORY.fullmatch(parsed.path)
        if parsed.scheme != "https" or parsed.hostname != "github.com" or not match:
            continue
        name = "/".join(match.groups())
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        # The feed includes a full README after the first description paragraph.
        raw_description = item.findtext("description", "")
        first_paragraph = re.search(r"<p\b[^>]*>(.*?)</p>", raw_description, re.S | re.I)
        prefix = raw_description.split("<", 1)[0].strip()
        description = (prefix if prefix else Document(first_paragraph.group(1)).root.text
                       if first_paragraph else prefix)
        rows.append(project(name, len(rows) + 1, unescape(description)))
    if not rows:
        raise SourceError("RSS contains no GitHub repository links.")
    published = timestamp(channel.findtext("pubDate"))
    return rows, iso(published) if published else None


def fetch(url, timeout):
    request = Request(url, headers={"User-Agent": "github-trend-radar/0.1 (+Python urllib)"})
    with urlopen(request, timeout=timeout) as response:
        content = response.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise SourceError("Source response exceeds 4 MiB limit.")
    return content.decode("utf-8-sig", errors="replace")


def source_url(source, period):
    if source == "github":
        return f"https://github.com/trending?since={period}"
    return f"https://mshibanami.github.io/GitHubTrendingRSS/{period}/all.xml"


def load(args, now):
    attempts = []
    if args.input:
        content = args.input.read_text(encoding="utf-8-sig")
        parser = parse_github if args.source == "github" else parse_rss
        rows, updated = parser(content, args.period)
        return rows, {
            "kind": args.source, "url": source_url(args.source, args.period),
            "transport": "local-file", "retrieved_at": None,
            "source_updated_at": updated,
        }, attempts
    sources = ["github", "rss"] if args.source == "auto" else [args.source]
    for source in sources:
        url = source_url(source, args.period)
        try:
            content = fetch(url, args.timeout)
            rows, updated = (parse_github if source == "github" else parse_rss)(content, args.period)
            return rows, {
                "kind": source, "url": url, "transport": "network",
                "retrieved_at": iso(datetime.now(timezone.utc)), "source_updated_at": updated,
            }, attempts
        except (URLError, OSError, ValueError) as exc:
            attempts.append({"source": source, "url": url, "error": str(exc)})
    raise SourceError("All sources failed: " + json.dumps(attempts, ensure_ascii=False))


def freshness(source, now, max_age_hours):
    warnings = []
    if source["transport"] == "local-file":
        warnings.append("Local input: original retrieval time is unknown; processed_at is not a fetch time.")
    if source["kind"] == "rss":
        warnings.append("Third-party RSS mirror; cumulative stars and period gains are absent from this feed.")
    published = timestamp(source["source_updated_at"])
    if published is None:
        warnings.append("Source update time is unknown; freshness of the underlying ranking cannot be confirmed.")
    else:
        age = (now - published).total_seconds() / 3600
        if age > max_age_hours:
            warnings.append(f"Snapshot is {age:.1f} hours old (threshold {max_age_hours:g}); do not present it as current.")
        elif age < -1:
            warnings.append("Source timestamp is in the future; verify the clock and publisher timestamp.")
    return warnings


def select(rows, keywords, skills_only, limit):
    selected = []
    for row in rows:
        text = (row["repository"] + " " + row["description"]).casefold()
        if skills_only and not re.search(r"\bskills?\b|技能", text):
            continue
        if keywords and not any(word.casefold() in text for word in keywords):
            continue
        selected.append(row.copy())
    return selected[:limit], len(selected)


def enrich(rows, timeout):
    def one(row):
        url = "https://api.github.com/repos/" + row["repository"]
        try:
            data = json.loads(fetch(url, timeout))
            count = data.get("stargazers_count")
            if type(count) is not int or count < 0:
                raise SourceError("Missing valid stargazers_count.")
            return count, iso(datetime.now(timezone.utc)), url, None
        except (URLError, OSError, ValueError) as exc:
            return None, None, url, str(exc)
    warnings = []
    missing = [r for r in rows if r["stars_total"] is None][:20]
    with ThreadPoolExecutor(max_workers=4) as executor:
        for row, (count, checked, url, error) in zip(missing, executor.map(one, missing)):
            if error:
                warnings.append(f"Metadata unavailable for {row['repository']}: {error}")
            else:
                row.update(stars_total=count, stars_total_source=url, stars_total_checked_at=checked)
    if sum(r["stars_total"] is None for r in rows) > len(warnings):
        warnings.append("Some totals remain unknown; enrichment is capped at 20 repositories.")
    return warnings


def markdown(data):
    source = data["source"]
    lines = [f"# GitHub Trending — {data['period']}", "", f"Processed (UTC): {data['processed_at']}",
             f"Source: {source['url']}", f"Source updated (UTC): {source['source_updated_at'] or 'unknown'}",
             f"Retrieved (UTC): {source['retrieved_at'] or 'unknown (local input)'}", "",
             "Rank is source order, not a sort by star gain. Windows are platform-defined.", ""]
    if data["warnings"]:
        lines += ["## Notes", ""] + ["- " + normalize(w) for w in data["warnings"]] + [""]
    lines += [f"## Projects ({len(data['projects'])} shown / {data['source_count']} source entries)", ""]
    for row in data["projects"]:
        total = f"{row['stars_total']:,}" if row["stars_total"] is not None else "unknown"
        gain = f"{row['stars_in_period']:,}" if row["stars_in_period"] is not None else "unknown"
        # Escape source text so repository descriptions cannot inject Markdown links/images.
        description = re.sub(r"([\\`*_[\]<>!#])", r"\\\1", row["description"])
        lines += [f"{row['rank']}. [{row['repository']}]({row['url']}) — stars: {total}; period gain: {gain}",
                  f"   {description or '(No description provided)'}"]
        if row["stars_total_checked_at"]:
            lines.append(f"   Total checked separately at {row['stars_total_checked_at']}: {row['stars_total_source']}")
        lines.append("")
    if not data["projects"]:
        lines.append("No candidates matched the filters in this source snapshot.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period", choices=["daily", "weekly", "monthly"], default="weekly")
    parser.add_argument("--source", choices=["auto", "github", "rss"], default="auto")
    parser.add_argument("--input", type=Path, help="Parse a saved source without fetching a ranking.")
    parser.add_argument("--keyword", action="append", default=[], help="OR-match name/description; repeatable.")
    parser.add_argument("--skills-only", action="store_true", help="Keyword candidates, not verified Skills.")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--max-age-hours", type=float, default=48)
    parser.add_argument("--enrich", action="store_true", help="Fetch missing current totals via GitHub API.")
    parser.add_argument("--format", choices=["json", "markdown"], default="json")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.input and args.source == "auto":
        parser.error("--input requires --source github or --source rss")
    if not 1 <= args.limit <= 100 or not 0 < args.timeout <= 60 or not 0 < args.max_age_hours <= 8760:
        parser.error("Require limit 1..100, timeout >0..60, max-age-hours >0..8760.")
    now = datetime.now(timezone.utc)
    try:
        rows, source, attempts = load(args, now)
        warnings = freshness(source, now, args.max_age_hours)
        chosen, matched_count = select(rows, args.keyword, args.skills_only, args.limit)
        if args.skills_only:
            warnings.append("Skills filter is a keyword heuristic; inspect each original README before recommending compatibility.")
        if matched_count < args.limit:
            warnings.append(f"Only {matched_count} matching entries exist in this snapshot; requested {args.limit}.")
        if args.enrich:
            warnings.extend(enrich(chosen, args.timeout))
        data = {"schema_version": 1, "period": args.period, "processed_at": iso(now),
                "source": source, "source_count": len(rows), "matched_count": matched_count,
                "filters": {"keywords": args.keyword, "skills_only": args.skills_only},
                "attempts": attempts, "warnings": warnings, "projects": chosen}
        output = markdown(data) if args.format == "markdown" else json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            if args.input and args.output.resolve() == args.input.resolve():
                raise SourceError("Output must not overwrite the source input.")
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(output)
        else:
            print(output, end="")
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
