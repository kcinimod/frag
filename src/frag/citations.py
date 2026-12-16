"""Read visible citation excerpts from the original at its verified locators."""

import re
from html.parser import HTMLParser
from typing import Any

from frag.income_html import HTMLVisibility, is_statement_heading, original_span
from frag.store import SourceError
from frag.verification import REFERENCE

CELL_END = re.compile(r"</(?:td|th)\s*>", re.IGNORECASE)
INLINE_FACT_TAG = re.compile(r"""<ix:nonfraction\s+(?:[^>'"]|"[^"]*"|'[^']*')*>""", re.I)
BLOCK_TAGS = {"div", "p", "tr", "h1", "h2", "h3", "li", "xbrli:identifier", "xbrli:startdate", "xbrli:enddate"}
FISCAL_CALENDAR_CITATION = "fiscal-calendar"


def has_citable_amount(fact: dict[str, Any]) -> bool:
    return fact["normalized_amount"] is not None and bool(
        fact["currency"] and fact["scale"] and fact["locators"].get("value")
    )


def statement_period_citation(source: dict[str, Any]) -> dict[str, Any]:
    statement = source["statement_periods"]
    *earlier, last = sorted(statement["period_headers"].items())
    prefixes = statement.get("date_prefixes", {})
    period_context = {}
    for year, locator in earlier:
        if year in prefixes:
            period_context[f"date_prefix_{year}"] = prefixes[year]
        period_context[f"year_{year}"] = locator
    if last[0] in prefixes:
        period_context[f"date_prefix_{last[0]}"] = prefixes[last[0]]
    annual = statement["annual_header"]
    focus = statement.get("fiscal_year_focus")
    additional = {
        f"annual_header_{year}_{index}": locator
        for year, headers in sorted(statement.get("additional_annual_headers", {}).items())
        for index, locator in enumerate(headers, 1)
    }
    return {
        "id": "statement-periods", "title": "Consolidated revenue statement periods",
        "locator": last[1],
        "context_locators": {
            "statement_heading": statement["heading"],
            "metric_label": statement["metric_label"],
            **({"annual_header": annual} if annual not in statement["period_headers"].values() else {}),
            **({"fiscal_year_focus": focus} if focus else {}),
            **additional,
            **period_context,
        },
    }


def revenue_cell_citation(
    fact: dict[str, Any], citation_id: str, *, include_statement_context: bool = False,
    include_inline_concept: bool = False,
) -> dict[str, Any]:
    year = fact["reporting_period"]["fiscal_year"]
    locators = fact["locators"]
    keys: tuple[str, ...] = ("metric_label", "year_header", "unit_header")
    if "currency_symbol" in locators:
        keys = ("statement_heading", "metric_label", "annual_header", "year_header",
                "unit_header", "currency_symbol", "currency_measure")
    elif include_statement_context:
        keys = ("statement_heading", "annual_header", "currency_measure", *keys)
    keys = (*(key for key in ("cover_registrant", "cover_incorporation", "statement_issuer") if key in locators), *keys)
    if "date_prefix" in locators:
        index = keys.index("year_header")
        keys = (*keys[:index], "date_prefix", *keys[index:])
    explicit_label = fact.get("explicit_fiscal_label", False)
    if explicit_label:
        keys = tuple(key for key in keys if key != "annual_header")
    if "fiscal_year_focus" in locators and ("date_prefix" in locators or explicit_label):
        keys = (*keys, "fiscal_year_focus", "inline_context")
    elif fact.get("include_inline_period_citation"):
        keys = (*keys, "inline_context")
    if include_inline_concept:
        keys = (*keys, "inline_fact")
    return {
        "id": citation_id,
        "title": f'FY{year} {fact["metric_label"]} cell',
        "locator": fact["locators"]["value"],
        "context_locators": {
            **{key: locators.get(key) for key in keys},
            **{f"annual_header_part_{index}": locator
               for index, locator in enumerate(fact.get("additional_annual_headers", ()), 1)},
        },
    }


def fiscal_calendar_citation(operands: list[dict[str, Any]]) -> dict[str, Any] | None:
    contexts = {
        f'FY{fact["reporting_period"]["fiscal_year"]}': fact["locators"].get("inline_context")
        for fact in operands
    }
    if not all(contexts.values()):
        return None
    return {
        "id": FISCAL_CALENDAR_CITATION, "title": "Fiscal calendar · Original reporting periods",
        "period_contexts": contexts,
    }


class _ExcerptText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inline_concept: str | None = None
        self.parts: list[str] = []
        self.ignored: str | None = None
        self.visibility = HTMLVisibility()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "ix:nonfraction":
            self.inline_concept = dict(attrs).get("name")
        if not self.ignored:
            if tag in {"script", "style"}:
                self.ignored = tag
            else:
                self.visibility.start(tag, dict(attrs))
                if not self.visibility.hidden and (tag == "br" or tag in BLOCK_TAGS):
                    self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.ignored:
            if tag == self.ignored:
                self.ignored = None
        elif self.visibility.hidden:
            self.visibility.end(tag)
        elif tag in {"td", "th"}:
            self.parts.append(" ")
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.ignored and not self.visibility.hidden:
            self.parts.append(data)

    @property
    def text(self) -> str:
        paragraphs = [" ".join(line.split()) for line in "".join(self.parts).splitlines()]
        return "\n".join(line for line in paragraphs if line)


def citation_text(original: bytes, source_hash: str, citation: dict[str, Any]) -> str:
    return citation_lines(original.decode("utf-8-sig").split("\n"), source_hash, citation)


def citation_lines(lines: list[str], source_hash: str, citation: dict[str, Any]) -> str:
    heading = f'{citation["title"]}\nSource SHA-256 · {source_hash}\n'
    if "period_contexts" in citation:
        excerpts = [
            f"{year} · {_position(context)}\n{_context_text(lines, 'inline_context', context)}"
            for year, context in citation["period_contexts"].items()
        ]
        return heading + "\n" + "\n\n".join(excerpts) + "\n"
    locator = citation["locator"]
    if "table_locators" in citation:
        table = _fragment_at(lines, locator)
        context = citation["table_locators"]
        statement_locator = context["statement_heading"]
        statement = _context_text(lines, "statement_heading", statement_locator)

        def in_scope(header: dict[str, int]) -> bool:
            if "table" in header:
                return bool(header["table"] == locator["table"])
            if not citation.get("allow_scoped_headers") or not (
                (statement_locator["line"], statement_locator["character"])
                < (header["line"], header["character"]) < (locator["line"], locator["character"])
            ):
                return False
            try:
                surrounding = original_span(lines, statement_locator, locator)
            except ValueError:
                return False
            return re.search(r"<table[\s>]", surrounding, re.IGNORECASE) is None

        if (not re.match(r"<table[\s>]", table, re.IGNORECASE)
                or not is_statement_heading(statement)
                or not all(in_scope(context[key]) for key in ("annual_header", "unit_header"))):
            raise SourceError("The statement table cannot be opened at its verified locators.")
        annual, unit = (_context_text(lines, key, context[key]) for key in ("annual_header", "unit_header"))
        if not annual or not unit:
            raise SourceError("The statement table headers are unavailable.")
        return f"{heading}{_position(locator)} · table {locator['table']}\n\n{statement}\n{annual}\n{unit}\n"
    if "context_locators" in citation:
        context = citation["context_locators"]
        excerpt = "\n".join([
            *(_context_text(lines, key, position) for key, position in context.items() if position),
            _cell_text(lines, locator),
        ])
        coordinates = ", ".join(
            f"{key} {locator[key]}"
            for key in ("table", "row", "cell", "column")
            if key in locator
        )
        return f"{heading}{_position(locator)} · {coordinates}\n\n{excerpt}\n"
    if citation.get("original_element"):
        element_kind = citation.get("element_kind", "fiscal_year_focus" if locator.get("fiscal_year_focus") else "disclosure")
        excerpt = _context_text(lines, element_kind, locator)
        if not excerpt:
            raise SourceError("The disclosure has no visible text at its original locator.")
        return f"{heading}{_position(locator)}\n\n{excerpt}\n"
    start, end = locator["start"], locator["end_exclusive"]
    excerpt = disclosure_span_text(lines, locator)
    if source_hash == REFERENCE["identity"]["source_hash"]:
        for line in REFERENCE["citation_heading_lines"].get(citation["id"], []):
            heading += f"{_visible_text(lines[line - 1])} · HTML line {line}\n"
    return f"{heading}{_position(start)} to {_position(end)} (exclusive)\n\n{excerpt}\n"


def disclosure_span_text(lines: list[str], locator: dict[str, Any]) -> str:
    """Reopen a bounded original disclosure span and read its visible text."""
    try:
        excerpt = _visible_text(original_span(lines, locator["start"], locator["end_exclusive"]))
    except ValueError as exc:
        raise SourceError("Unsupported disclosure locator.") from exc
    if not excerpt:
        raise SourceError("The disclosure has no visible text at its verified locator.")
    return excerpt


def _position(locator: dict[str, int]) -> str:
    return f'HTML line {locator["line"]}, character {locator["character"]}'


def _fragment_at(lines: list[str], locator: dict[str, int]) -> str:
    line, character = locator.get("line"), locator.get("character")
    if (type(line) is not int or type(character) is not int
            or not 1 <= line <= len(lines) or not 1 <= character <= len(lines[line - 1])):
        raise SourceError("The citation position is outside the preserved original.")
    return lines[line - 1][character - 1:]


def _cell_text(lines: list[str], locator: dict[str, int]) -> str:
    fragment = _fragment_at(lines, locator)
    if not re.match(r"<(?:td|th)[\s>]", fragment, re.IGNORECASE):
        raise SourceError("The statement cell cannot be opened at its verified locator.")
    return _bounded_text(lines, locator, fragment, CELL_END)


def _context_text(lines: list[str], key: str, locator: dict[str, int]) -> str:
    if "cell" in locator:
        return _cell_text(lines, locator)
    fragment = _fragment_at(lines, locator)
    if key == "inline_fact":
        tag = INLINE_FACT_TAG.match(fragment)
        if tag is None:
            tag = INLINE_FACT_TAG.match("\n".join([fragment, *lines[locator["line"]:]]))
        if tag:
            parser = _ExcerptText()
            parser.feed(tag[0])
            if parser.inline_concept:
                return f"Inline XBRL concept · {parser.inline_concept}"
        raise SourceError("The revenue concept cannot be opened at its verified locator.")
    if key == "statement_heading" and re.match(r"<(?:td|th)[\s>]", fragment, re.IGNORECASE):
        return _cell_text(lines, locator)
    tags = {"currency_measure": "xbrli:measure", "inline_context": "xbrli:context",
            "cover_registrant": "ix:nonnumeric", "cover_incorporation": "ix:nonnumeric",
            "fiscal_year_focus": "ix:nonnumeric", "fiscal_period_focus": "ix:nonnumeric",
            "cover_period_end": "ix:nonnumeric", "cover_cik": "ix:nonnumeric",
            "cover_form": "ix:nonnumeric"}.get(
        key, "div|p|h[1-6]|caption|span",
    )
    start = re.match(rf"<({tags})[\s>]", fragment, re.IGNORECASE)
    boundary = r"|(?=<table[\s>])" if key in {"unit_header", "statement_heading"} else ""
    if not start:
        raise SourceError("The statement context cannot be opened at its verified locator.")
    end = re.compile(rf"</{start[1]}\s*>{boundary}", re.IGNORECASE)
    text = _bounded_text(lines, locator, fragment, end)
    return f"Filing fiscal year focus · FY{text}" if key == "fiscal_year_focus" else text


def _bounded_text(
    lines: list[str], locator: dict[str, int], first_line: str, boundary: re.Pattern[str],
) -> str:
    if end := boundary.search(first_line):
        return _visible_text(first_line[:end.end()])
    parts = [first_line]
    for line in lines[locator["line"]:]:
        if end := boundary.search(line):
            parts.append(line[:end.end()])
            return _visible_text("\n".join(parts))
        parts.append(line)
    raise SourceError("The statement evidence has no closing boundary in the original.")


def _visible_text(fragment: str) -> str:
    parser = _ExcerptText()
    parser.feed(fragment)
    parser.close()
    return parser.text
