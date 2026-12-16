"""Read statement tables and preserve their coordinates in the original HTML."""

import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

BASIS_NOTE_HEADING = re.compile(r"Note 1\s*:\s*Basis of Presentation", re.I)
ACCOUNTING_POLICIES_HEADING = re.compile(r"Note 2\s*:\s*Accounting Policies", re.I)
ADDITIONAL_PERIOD_LABEL = re.compile(
    r"\b[A-Za-z]+\s+\d{1,2},?\s+\d{4}\b|\b\d{4}\s*\(|\b(?:fiscal year|fy)\s*\d{4}\b", re.I,
)


class UnsupportedLayout(ValueError):
    """The statement cannot be interpreted unambiguously."""


class HTMLVisibility:
    """Track content explicitly hidden by the original markup."""

    def __init__(self) -> None:
        self._tag: str | None = None
        self._depth = 0

    @property
    def hidden(self) -> bool:
        return self._tag is not None

    def start(self, tag: str, attrs: dict[str, str | None]) -> None:
        if not self.hidden and tag not in VOID_TAGS and (
            tag in {"ix:hidden", "template"} or "hidden" in attrs
            or HIDDEN_STYLE.search(attrs.get("style") or "")
        ):
            self._tag = tag
        if tag == self._tag:
            self._depth += 1

    def end(self, tag: str) -> None:
        if tag == self._tag:
            self._depth -= 1
            if self._depth == 0:
                self._tag = None


def is_statement_heading(text: str, *, allow_short_income_heading: bool = True) -> bool:
    # The filing can split a heading across styled inline runs.
    compact = re.sub(r"\s+", "", text).casefold()
    if allow_short_income_heading and compact.removeprefix("consolidated") in {"incomestatement", "incomestatements"}:
        return True
    return compact in {
        "consolidatedstatementofincome", "consolidatedstatementsofincome",
        "statementofconsolidatedincome", "statementsofconsolidatedincome",
        "consolidatedstatementofearnings", "consolidatedstatementsofearnings",
        "consolidatedstatementofoperations", "consolidatedstatementsofoperations",
    }


def original_span(lines: list[str], start: dict[str, int], end: dict[str, int]) -> str:
    """Resolve a one-based half-open HTML span without changing the source bytes."""
    first_line, first_char = start.get("line"), start.get("character")
    last_line, last_char = end.get("line"), end.get("character")
    if (type(first_line) is not int or type(last_line) is not int
            or type(first_char) is not int or type(last_char) is not int
            or not 1 <= first_line <= last_line <= len(lines) + 1
            or first_line > len(lines) or not 1 <= first_char <= len(lines[first_line - 1]) + 1
            or (first_line, first_char) >= (last_line, last_char)):
        raise ValueError("The disclosure range is outside the preserved original.")
    last = lines[last_line - 1] if last_line <= len(lines) else ""
    if not 1 <= last_char <= len(last) + 1:
        raise ValueError("The disclosure range is outside the preserved original.")
    if first_line == last_line:
        return last[first_char - 1:last_char - 1]
    return "\n".join([
        lines[first_line - 1][first_char - 1:], *lines[first_line:last_line - 1], last[:last_char - 1],
    ])


@dataclass
class EvidenceText:
    position: tuple[int, int]
    parts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join("".join(self.parts).split())

    def locator(self) -> dict[str, int]:
        line, zero_based_character = self.position
        return {"line": line, "character": zero_based_character + 1}


@dataclass
class TextBlock(EvidenceText):
    end: tuple[int, int] | None = None
    html_id: str | None = None
    containers: tuple[tuple[int, int], ...] = ()
    tagged_amounts: list["TaggedAmount"] = field(default_factory=list)


@dataclass
class Cell(EvidenceText):
    attrs: dict[str, str | None] = field(default_factory=dict)
    inline_facts: list["InlineFact"] = field(default_factory=list)
    original_number: int | None = None
    original_row: int | None = None
    end: tuple[int, int] | None = None


@dataclass
class InlineFact(EvidenceText):
    attrs: dict[str, str | None] = field(default_factory=dict)


@dataclass
class CoverDateFact(InlineFact):
    visible: bool = True
    continuations: list[InlineFact] = field(default_factory=list)


@dataclass(frozen=True)
class TaggedAmount:
    start: int
    end: int
    concept: str
    context: str
    unit: str


@dataclass
class InlineContext:
    position: tuple[int, int]
    fields: dict[str, EvidenceText] = field(default_factory=dict)
    dimensioned: bool = False
    identifier_scheme: str | None = None
    dimensions: list[tuple[str, EvidenceText | None]] = field(default_factory=list)


@dataclass
class Table:
    number: int
    position: tuple[int, int]
    heading: EvidenceText | None
    caption: EvidenceText | None = None
    preamble: EvidenceText | None = None
    rows: list[list[Cell]] = field(default_factory=list)
    nested: bool = False
    complete: bool = False
    issuer: EvidenceText | None = None
    separate_title: bool = False
    wrapper: tuple[int, int] | None = None
    embedded_heading: bool = False
    html_id: str | None = None
    nearby: list[TextBlock] = field(default_factory=list)
    preceding_blocks: list[TextBlock] = field(default_factory=list)
    description_ids: tuple[str, ...] = ()
    footer_rows: set[int] = field(default_factory=set)
    row_sources: list[tuple[tuple[int, int], str | None]] = field(default_factory=list)
    preceding_title: Cell | None = None
    original_nearby: list[TextBlock] = field(default_factory=list)

    def locator(self) -> dict[str, int]:
        return {"table": self.number, **EvidenceText(self.position).locator()}


class StatementHTML(HTMLParser):
    """Collect physical rows without letting nested or outside cells leak into them."""

    def __init__(self, *, inventory: bool = False) -> None:
        super().__init__()
        self.tables: list[Table] = []
        self.visible_tables: list[Table] = []
        self._inventory = inventory
        self._outer_tables: list[tuple[Table, Cell | None, EvidenceText | None, InlineFact | None, int, int]] = []
        self._hidden_table_depth = 0
        self._row_number = 0
        self._row_cell_number = 0
        self._blocks_before_table = 0
        self._previous_table_end = (0, 0)
        self._containers: list[tuple[str, tuple[int, int]]] = []
        self._table_containers: set[tuple[int, int]] = set()
        self._previous_table_containers: set[tuple[int, int]] = set()
        self._footer_tables: set[int] = set()
        self._standalone_spans: list[TextBlock] = []
        self._span: TextBlock | None = None
        self._span_depth = 0
        self.unit_measures: dict[str, list[EvidenceText]] = {}
        self.contexts: dict[str, list[InlineContext]] = {}
        self.cover_facts: dict[str, list[EvidenceText]] = {}
        self.policy_blocks: list[TextBlock] = []
        self._policy_block: TextBlock | None = None
        self._policy_depth = 0
        self.blocks: list[TextBlock] = []
        self.interrupted_blocks: list[TextBlock] = []
        self.unwrapped_text: list[EvidenceText] = []
        self._cover_stack: list[InlineFact | None] = []
        self._cover_date: CoverDateFact | None = None
        self._cover_continuation: InlineFact | None = None
        self._continuation_tags: list[str] = []
        self._element_ids: Counter[str] = Counter()
        self._continuation_references: Counter[str] = Counter()
        self._root_namespaces: dict[str, str | None] | None = None
        self._namespace_declarations: dict[str, set[str | None]] = {}
        self._context: InlineContext | None = None
        self._context_field: EvidenceText | None = None
        self._context_member: EvidenceText | None = None
        self._unit: str | None = None
        self._measure: EvidenceText | None = None
        self._count = 0
        self._depth = 0
        self._table: Table | None = None
        self._cell: Cell | None = None
        self._inline_fact: InlineFact | None = None
        self._caption: EvidenceText | None = None
        self._heading: EvidenceText | None = None
        self._preamble: EvidenceText | None = None
        self._block: TextBlock | None = None
        self._block_amount: tuple[int, dict[str, str | None]] | None = None
        self._issuer: EvidenceText | None = None
        self._separate_title = False
        self._ignored: str | None = None
        self._visibility = HTMLVisibility()

    def root_qname(self, value: str | None) -> tuple[str, str] | None:
        """Resolve names with an unambiguous root binding throughout the filing."""
        prefix, _, local = (value or "").partition(":")
        namespace = (self._root_namespaces or {}).get(prefix)
        if (namespace is None or self._namespace_declarations.get(prefix) != {namespace}
                or not re.fullmatch(r"[^\W\d][\w.-]*", local)):
            return None
        return namespace, local

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        if self._ignored:
            return
        attrs = dict(attributes)
        if self._inventory:
            declarations = [(key.removeprefix("xmlns:"), value)
                            for key, value in attributes if key.startswith("xmlns:")]
            if tag == "html" and self._root_namespaces is None:
                self._root_namespaces = dict(declarations)
            for prefix, namespace in declarations:
                self._namespace_declarations.setdefault(prefix, set()).add(namespace)
        self._visibility.start(tag, attrs)
        self._start_cover_continuation(tag, attrs)
        if tag in {"script", "style"}:
            self._ignored = tag
            return
        if self._inventory and tag == "table" and self._visibility.hidden:
            self._hidden_table_depth += 1
        if self._inventory and self._table and not self._hidden_table_depth:
            # Hidden rows and cells still contribute to the original DOM coordinates.
            if tag == "tr":
                self._row_number += 1
                self._row_cell_number = 0
            elif tag in {"td", "th"} and self._table.rows:
                self._row_cell_number += 1
        if tag == "ix:nonnumeric":
            name = (attrs.get("name") or "").casefold()
            fact: InlineFact | None = None
            if name == COVER_PERIOD_END:
                fact = CoverDateFact(self.getpos(), attrs=attrs, visible=not self._visibility.hidden)
            elif name in COVER_FACTS or (self._inventory and name in FISCAL_FOCUS_FACTS):
                fact = InlineFact(self.getpos(), attrs=attrs)
            if fact is not None:
                self.cover_facts.setdefault(name, []).append(fact)
            if fact is not None or self._cover_stack:
                self._cover_stack.append(fact)
        if tag == "xbrli:unit":
            self._unit = attrs.get("id")
        elif tag == "xbrli:measure" and self._unit:
            self._measure = EvidenceText(self.getpos())
            self.unit_measures.setdefault(self._unit, []).append(self._measure)
        elif tag == "xbrli:context":
            context_id = attrs.get("id")
            if context_id:
                self._context = InlineContext(self.getpos())
                self.contexts.setdefault(context_id, []).append(self._context)
        elif self._context:
            if tag in CONTEXT_FIELDS:
                if tag in self._context.fields:
                    self._context.dimensioned = True
                self._context_field = self._context.fields[tag] = EvidenceText(self.getpos())
                if tag == "xbrli:identifier":
                    self._context.identifier_scheme = attrs.get("scheme")
            elif tag in {"xbrli:segment", "xbrli:scenario", "xbrli:instant",
                         "xbrldi:explicitmember", "xbrldi:typedmember"}:
                self._context.dimensioned = True
                if tag in {"xbrldi:explicitmember", "xbrldi:typedmember"}:
                    self._context_member = EvidenceText(self.getpos()) if tag == "xbrldi:explicitmember" else None
                    self._context.dimensions.append((attrs.get("dimension") or "", self._context_member))
        if tag == "table":
            self._count += 1
        if self._visibility.hidden:
            return
        if self._inventory and tag == "ix:nonnumeric":
            if self._policy_block:
                self._policy_depth += 1
            elif (attrs.get("name") or "").casefold() in POLICY_FACTS:
                self._policy_block = TextBlock(self.getpos())
                self._policy_depth = 1
        if self._inventory and self._depth == 0 and tag in CONTAINER_TAGS:
            self._containers.append((tag, self.getpos()))
        if self._inventory and self._depth == 0 and tag == "span":
            if self._span is None and self._block is None and attrs.get("id"):
                self._span = TextBlock(self.getpos(), html_id=attrs["id"],
                                       containers=tuple(position for _, position in self._containers))
            if self._span is not None:
                self._span_depth += 1
        if tag == "table":
            self._depth += 1
            if self._depth == 1:
                # Capture the original inter-table blocks before the legacy
                # heading and preamble rules consume a partially open block.
                preceding_blocks = []
                nearby = []
                if self._inventory:
                    preceding_blocks = [block for block in self.blocks[self._blocks_before_table:]
                                        if block.position > self._previous_table_end]
                    preceding_blocks.extend(self._standalone_spans)
                    preceding_blocks.sort(key=lambda block: block.position)
                    nearby = self.blocks[max(self._blocks_before_table, len(self.blocks) - 4):]
                    if self._block and self._block.text:
                        nearby = [*nearby[-3:], TextBlock(self._block.position, [self._block.text])]
                if (self._inventory and self._block and self._block.text
                        and self._block.position > self._previous_table_end):
                    preceding_blocks.append(TextBlock(
                        self._block.position, [self._block.text],
                        html_id=self._block.html_id, containers=self._block.containers,
                    ))
                self._table_containers = {position for _, position in self._containers}
                previous_only = self._previous_table_containers - self._table_containers
                preceding_blocks = [block for block in preceding_blocks
                                    if previous_only.isdisjoint(block.containers)]
                if self._block and (is_statement_heading(self._block.text)
                                    or (self._heading and self._is_preamble(self._block))):
                    self._finish_block()
                self._table = Table(self._count, self.getpos(), self._heading,
                                    preamble=self._preamble, issuer=self._issuer, separate_title=self._separate_title,
                                    wrapper=self._block.position if self._block and not self._block.text else None,
                                    original_nearby=nearby, preceding_blocks=preceding_blocks)
                self._row_number = self._row_cell_number = 0
                self._heading = None
                self._preamble = None
                self._issuer = None
                self._separate_title = False
            elif self._table:
                self._table.nested = True
                if self._inventory:
                    self._outer_tables.append(
                        (self._table, self._cell, self._caption, self._inline_fact,
                         self._row_number, self._row_cell_number),
                    )
                    self._table = Table(self._count, self.getpos(), None)
                    self._row_number = self._row_cell_number = 0
                    self._cell = self._caption = self._inline_fact = None
            if self._inventory and self._table:
                self._table.html_id = attrs.get("id")
                self._table.description_ids = tuple((attrs.get("aria-describedby") or "").split())
                if self._depth == 1:
                    self._table.nearby = self.blocks[max(self._blocks_before_table, len(self.blocks) - 4):]
                    if self._block and self._block.text:
                        self._table.nearby = [*self._table.nearby[-3:], TextBlock(self._block.position, [self._block.text])]
                self.visible_tables.append(self._table)
            return
        if self._depth == 0:
            if tag in BLOCK_TAGS:
                self._finish_block()
                self._block = TextBlock(self.getpos(), html_id=attrs.get("id"),
                                        containers=tuple(position for _, position in self._containers))
            elif self._inventory and self._block and tag == "ix:nonfraction":
                self._block_amount = (sum(map(len, self._block.parts)), attrs)
            return
        table = self._table
        if (self._depth != 1 and not self._inventory) or table is None:
            return
        if tag == "caption":
            self._caption = table.caption = EvidenceText(self.getpos())
        elif tag == "tfoot" and self._inventory:
            self._footer_tables.add(table.number)
        elif tag == "tr":
            self._cell = None
            table.rows.append([])
            if self._inventory:
                table.row_sources.append((self.getpos(), attrs.get("id")))
                if table.number in self._footer_tables:
                    table.footer_rows.add(len(table.rows))
        elif tag in {"td", "th"} and table.rows:
            self._cell = Cell(self.getpos(), attrs=attrs, original_number=self._row_cell_number or None,
                              original_row=self._row_number or None)
            table.rows[-1].append(self._cell)
        elif self._cell and tag == "ix:nonfraction":
            self._inline_fact = InlineFact(self.getpos(), attrs=attrs)
            self._cell.inline_facts.append(self._inline_fact)
        elif tag == "br":
            active = self._cell or self._caption
            if active:
                active.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self._ignored:
            if tag == self._ignored:
                self._ignored = None
                self._visibility.end(tag)
            return
        self._end_cover_continuation(tag)
        if tag == "ix:nonnumeric" and self._cover_stack:
            fact = self._cover_stack.pop()
            if isinstance(fact, CoverDateFact) and fact.visible and fact.attrs.get("continuedat"):
                self._cover_date = fact
        if tag == "xbrli:measure":
            self._measure = None
        elif tag == "xbrli:unit":
            self._unit = None
        elif tag == "xbrli:context":
            self._context = None
            self._context_field = None
            self._context_member = None
        elif tag in CONTEXT_FIELDS:
            self._context_field = None
        elif tag == "xbrldi:explicitmember":
            self._context_member = None
        if self._visibility.hidden:
            if tag == "table" and self._hidden_table_depth:
                self._hidden_table_depth -= 1
            self._visibility.end(tag)
            return
        if tag == "ix:nonnumeric" and self._policy_block:
            self._policy_depth -= 1
            if not self._policy_depth:
                self._policy_block.end = self.getpos()
                self.policy_blocks.append(self._policy_block)
                self._policy_block = None
        if self._inventory and self._depth == 0 and tag in CONTAINER_TAGS:
            for index in range(len(self._containers) - 1, -1, -1):
                if self._containers[index][0] == tag:
                    del self._containers[index:]
                    break
        if tag == "span" and self._depth == 0 and self._span is not None:
            self._span_depth -= 1
            if self._span_depth == 0:
                if self._span.text:
                    self._standalone_spans.append(self._span)
                self._span = None
        if tag == "tfoot" and self._table is not None:
            self._footer_tables.discard(self._table.number)
        if tag == "table" and self._depth:
            self._depth -= 1
            if self._outer_tables and self._table:
                self._table.complete = True
                (self._table, self._cell, self._caption, self._inline_fact,
                 self._row_number, self._row_cell_number) = self._outer_tables.pop()
            elif self._depth == 0 and self._table:
                self._table.complete = True
                self._finish_table()
                self._blocks_before_table = len(self.blocks)
                self._previous_table_end = self.getpos()
                self._previous_table_containers = self._table_containers
                self._standalone_spans.clear()
        elif self._depth == 1 or (self._inventory and self._depth):
            if self._inventory and self._cell and tag in {"td", "th"}:
                line, column = self.getpos()
                self._cell.end = (line, column + len(tag) + 3)
            if tag in {"ix:nonfraction", "td", "th", "tr"}:
                self._inline_fact = None
            if tag in {"td", "th", "tr"}:
                self._cell = None
            elif tag == "caption":
                self._caption = None
        elif self._depth == 0 and tag == "ix:nonfraction" and self._block and self._block_amount:
            start, attrs = self._block_amount
            self._block.tagged_amounts.append(TaggedAmount(
                start, sum(map(len, self._block.parts)), attrs.get("name") or "",
                attrs.get("contextref") or "", attrs.get("unitref") or "",
            ))
            self._block_amount = None
        elif self._depth == 0 and tag in BLOCK_TAGS:
            if self._block:
                line, column = self.getpos()
                self._block.end = (line, column + len(tag) + 3)
            self._finish_block()

    def handle_data(self, data: str) -> None:
        if self._ignored:
            return
        for fact in self._cover_stack:
            if fact is not None:
                fact.parts.append(data)
        if self._cover_continuation is not None:
            self._cover_continuation.parts.append(data)
        elif data.strip():
            self._cover_date = None
        if self._measure:
            self._measure.parts.append(data)
        if self._context_field:
            self._context_field.parts.append(data)
        if self._context_member:
            self._context_member.parts.append(data)
        if self._visibility.hidden:
            return
        if self._policy_block:
            self._policy_block.parts.append(data)
        if self._depth == 0 and self._span:
            self._span.parts.append(data)
        if self._depth == 1 or (self._inventory and self._depth):
            if self._inline_fact:
                self._inline_fact.parts.append(data)
            active = self._cell or self._caption
            if active:
                active.parts.append(data)
        elif self._depth == 0 and self._block:
            self._block.parts.append(data)
        elif self._depth == 0 and data.strip():
            if self._inventory:
                self.unwrapped_text.append(EvidenceText(self.getpos(), [data]))
            self._heading = None
            self._preamble = None
            self._issuer = None
            self._separate_title = False

    def close(self) -> None:
        super().close()
        if self._outer_tables:
            self._table = self._outer_tables[0][0]
        self._finish_table()

    def _start_cover_continuation(self, tag: str, attrs: dict[str, str | None]) -> None:
        if element_id := attrs.get("id"):
            self._element_ids[element_id] += 1
        if tag in {"ix:nonnumeric", "ix:continuation"} and (reference := attrs.get("continuedat")):
            self._continuation_references[reference] += 1
        if self._visibility.hidden:
            for fact in self._cover_stack:
                if isinstance(fact, CoverDateFact):
                    fact.visible = False
        if self._cover_date is None:
            return
        if not self._visibility.hidden:
            if self._cover_continuation is not None and tag in COVER_DATE_INLINE_TAGS:
                self._continuation_tags.append(tag)
                return
            if self._cover_continuation is None and tag == "ix:continuation":
                previous = (self._cover_date.continuations[-1] if self._cover_date.continuations
                            else self._cover_date)
                if element_id == previous.attrs.get("continuedat"):
                    self._cover_continuation = InlineFact(self.getpos(), attrs=attrs)
                    return
        self._cover_date = self._cover_continuation = None
        self._continuation_tags.clear()

    def _end_cover_continuation(self, tag: str) -> None:
        if self._cover_date is None:
            return
        continuation = self._cover_continuation
        if continuation is None and tag in COVER_DATE_INLINE_TAGS | {"ix:nonnumeric"}:
            return
        if continuation is not None:
            if self._continuation_tags and tag == self._continuation_tags[-1]:
                self._continuation_tags.pop()
                return
            if not self._continuation_tags and tag == "ix:continuation":
                self._cover_date.continuations.append(continuation)
                self._cover_continuation = None
                if not continuation.attrs.get("continuedat"):
                    self._cover_date = None
                return
        self._cover_date = self._cover_continuation = None
        self._continuation_tags.clear()

    def cover_date_continuations(self, fact: CoverDateFact) -> list[InlineFact]:
        """Return the complete, uniquely linked sequence beside the original date tag."""
        continuations = fact.continuations
        if (not continuations or "continuedat" in continuations[-1].attrs
                or any(not item.text or not (element_id := item.attrs.get("id"))
                       or self._element_ids[element_id] != 1 or self._continuation_references[element_id] != 1
                       for item in continuations)):
            return []
        return continuations

    def _finish_block(self) -> None:
        self._block_amount = None
        if self._block and self._block.text:
            previous = self.blocks[-1] if self.blocks else None
            if self._block.end is not None:
                self.blocks.append(self._block)
            elif self._inventory:
                self._block.end = self.getpos()
                self.interrupted_blocks.append(self._block)
            if is_statement_heading(self._block.text):
                self._issuer = previous
                self._heading = self._block
                self._preamble = None
                self._separate_title = False
            elif self._heading and self._preamble is None and self._is_preamble(self._block):
                self._preamble = self._block
            else:
                self._heading = self._preamble = None
                self._issuer = None
                self._separate_title = False
        self._block = None

    @staticmethod
    def _is_preamble(block: EvidenceText) -> bool:
        return block.text.casefold().startswith(("(in ", "(dollars in ", "(amounts in "))

    def _finish_table(self) -> None:
        if self._table:
            table = self._table
            cells = [cell for row in table.rows for cell in row if cell.text]
            if (table.complete and not table.nested and len(cells) == 1
                    and is_statement_heading(cells[0].text)):
                self._heading, self._separate_title = cells[0], True
            elif (table.heading is None and cells and cells[0].text.casefold() == "statement of earnings (loss)"
                  and any(cell.text.casefold().startswith("for the years ended ") for cell in cells[1:])):
                table.heading = cells[0]
                table.embedded_heading = True
                self.tables.append(table)
            elif table.heading or (
                self._table.caption and is_statement_heading(self._table.caption.text)
            ):
                self.tables.append(table)
            if table.complete and not table.nested and cells:
                heading = " ".join(cell.text for cell in cells)
                if BASIS_NOTE_HEADING.fullmatch(heading) or ACCOUNTING_POLICIES_HEADING.fullmatch(heading):
                    self.blocks.append(TextBlock(table.wrapper or table.position, [heading]))
            self._table = None
        self._cell = self._caption = None
        self._inline_fact = None


BLOCK_TAGS = {"div", "p", "h1", "h2", "h3", "h4", "h5", "h6"}
CONTAINER_TAGS = {"div", "section", "article", "main", "figure", "aside", "center", "body"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
             "param", "source", "track", "wbr"}
HIDDEN_STYLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", re.I)
CONTEXT_FIELDS = {"xbrli:identifier", "xbrli:startdate", "xbrli:enddate"}
COVER_PERIOD_END = "dei:documentperiodenddate"
COVER_DATE_INLINE_TAGS = {"b", "em", "font", "i", "small", "span", "strong", "sub", "sup", "u"}
COVER_FACTS = {"dei:documenttype", COVER_PERIOD_END, "dei:entitycentralindexkey",
               "dei:entityregistrantname", "dei:entityincorporationstatecountrycode", "dei:tradingsymbol"}
FISCAL_FOCUS_FACTS = {"dei:documentfiscalyearfocus", "dei:documentfiscalperiodfocus"}
POLICY_FACTS = {
    "us-gaap:basisofaccountingpolicypolicytextblock", "us-gaap:consolidationpolicytextblock",
    "us-gaap:revenuerecognitionpolicytextblock", "us-gaap:businesscombinationspolicy",
}


@dataclass(frozen=True)
class GridCell:
    cell: Cell
    row: int
    physical_cell: int
    columns: range

    def locator(self, table: Table, *, original_position: bool = False) -> dict[str, int]:
        row = self.cell.original_row if original_position else None
        cell_number = self.cell.original_number if original_position else None
        return {
            "table": table.number, "row": row or self.row, "cell": cell_number or self.physical_cell,
            "column": self.columns.start, **self.cell.locator(),
        }


@dataclass(frozen=True)
class GridRow:
    cells: list[GridCell]
    width: int


def statement_periods(
    table: Table, annual: GridCell, headers: dict[int, GridCell], label: GridCell,
    rows: list[list[GridCell]], *, date_prefixes: dict[int, GridCell] | None = None,
) -> dict[str, Any] | None:
    """Capture the complete displayed period inventory independently of extracted facts."""
    heading = table.caption if table.caption and is_statement_heading(table.caption.text) else table.heading
    header_rows = {entry.row for entry in headers.values()}
    if heading is None or len(headers) < 2 or len(header_rows) != 1:
        return None
    header_row = rows[next(iter(header_rows)) - 1]
    prefixes = date_prefixes or {}
    if any(entry.cell.text and entry is not annual and entry.columns.start >= label.columns.stop
           and entry not in headers.values() for entry in header_row):
        return None
    if any(entry.cell.text and entry is not annual and entry.columns.start >= label.columns.stop
           and (not any(set(entry.columns) <= set(header.columns) for header in headers.values())
                or entry not in headers.values() and entry not in prefixes.values()
                and ADDITIONAL_PERIOD_LABEL.search(entry.cell.text))
           for row in rows[:label.row] for entry in row):
        return None
    return {
        "heading": heading.locator(), "annual_header": annual.locator(table, original_position=True),
        "metric_label": label.locator(table, original_position=True),
        "period_headers": {
            str(year): header.locator(table, original_position=True) for year, header in sorted(headers.items())
        },
        **({"date_prefixes": {
            str(year): cell.locator(table, original_position=True) for year, cell in prefixes.items()
        }} if prefixes else {}),
    }


def table_grid(table: Table, *, inventory: bool = False) -> list[GridRow]:
    if not inventory and (table.nested or not table.complete):
        raise UnsupportedLayout("The income statement has nested or incomplete table markup.")
    reserved_until: dict[int, int] = {}
    grid: list[GridRow] = []
    for row_number, row in enumerate(table.rows, 1):
        placed: list[GridCell] = []
        column = 1
        for cell_number, cell in enumerate(row, 1):
            while reserved_until.get(column, 0) >= row_number:
                column += 1
            width = _span(cell, "colspan")
            height = _span(cell, "rowspan")
            columns = range(column, column + width)
            if any(reserved_until.get(slot, 0) >= row_number for slot in columns):
                raise UnsupportedLayout("Overlapping row and column spans in the income statement.")
            if height > 1:
                reserved_until.update((slot, row_number + height - 1) for slot in columns)
            placed.append(GridCell(cell, row_number, cell_number, columns))
            column += width
        last_reserved = max(
            (slot for slot, end in reserved_until.items() if end >= row_number), default=0,
        )
        grid.append(GridRow(placed, max(last_reserved, column - 1)))
    return grid


def _span(cell: Cell, kind: str) -> int:
    value = cell.attrs.get(kind, "1")
    if value is None or not re.fullmatch(r"[0-9]{1,4}", value.strip()):
        raise UnsupportedLayout(f"Invalid {kind} in the income statement.")
    span = int(value)
    if not 1 <= span <= 1000:
        raise UnsupportedLayout(f"Unsupported {kind} in the income statement.")
    return span
