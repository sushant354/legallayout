import logging
import unicodedata
from collections import Counter
from statistics import median

logger = logging.getLogger(__name__)

SEPARATOR_MIN_WIDTH_RATIO = 0.05
SEPARATOR_MAX_THICKNESS = 2.0
REGION_LIMIT_RATIO = 0.5
REGION_SLACK = 2.0
CONTINUATION_GAP_RATIO = 2.0
SIDE_BY_SIDE_OVERLAP = 0.5
SMALLER_FONT_RATIO = 0.97
MAX_MARKER_DIGITS = 3
MAX_ABBREVIATION_LETTERS = 3
OPENERS = "(["
CLOSERS = ")]"
TERMINATORS = ".:-–—"
REFERENCE_PUNCTUATION = ".,;:!?।॥۔"


def parse_bbox(value):
    try:
        return tuple(map(float, value.split(",")))
    except (AttributeError, ValueError):
        return None


def digit_of(ch):
    return unicodedata.digit(ch, None)


def canonical(ch):
    if ch.isdecimal():
        return ch
    return unicodedata.normalize("NFKD", ch)


def is_letter_like(ch):
    return unicodedata.category(ch)[0] in ("L", "M")


def is_closing(ch):
    return unicodedata.category(ch) in ("Pe", "Pf") or ch in REFERENCE_PUNCTUATION or ch in "\"'"


class Line:
    def __init__(self, tb, bbox, chars):
        self.tb = tb
        self.bbox = bbox
        self.chars = chars
        self.text = "".join(c[0] for c in chars)
        sizes = [c[2] for c in chars if c[2] > 0]
        self.size = median(sizes) if sizes else max(bbox[3] - bbox[1], 0.0)

    @property
    def top(self):
        return self.bbox[3]

    @property
    def bottom(self):
        return self.bbox[1]

    @property
    def height(self):
        return max(self.bbox[3] - self.bbox[1], 1.0)


def read_lines(tb):
    lines = []
    for textline in tb.tbox.findall(".//textline"):
        bbox = parse_bbox(textline.attrib.get("bbox"))
        if bbox is None:
            continue
        chars = []
        for el in textline.findall(".//text"):
            raw = el.text or ""
            if not raw:
                continue
            try:
                size = float(el.attrib.get("size", 0))
            except ValueError:
                size = 0.0
            chars.append((raw, parse_bbox(el.attrib.get("bbox")), size))
        if chars:
            lines.append(Line(tb, bbox, chars))
    return lines


def value_key(value):
    value = "".join(canonical(c) for c in value)
    if value and all(digit_of(c) is not None for c in value):
        return int(value)
    return None


def marker_key(chars):
    value = "".join(canonical(c[0]) for c in chars)
    return int(value), value


def parse_marker(chars):
    n = len(chars)
    i = 0
    while i < n and chars[i][0].isspace():
        i += 1
    opened = i < n and chars[i][0] in OPENERS
    if opened:
        i += 1
    j = i
    if not (j < n and digit_of(chars[j][0]) is not None):
        return None
    while j < n and digit_of(chars[j][0]) is not None:
        j += 1
    if j - i > MAX_MARKER_DIGITS:
        return None
    k = j
    closed = k < n and chars[k][0] in CLOSERS
    if closed:
        k += 1
    if opened and not closed:
        return None
    if k < n:
        c = chars[k][0]
        if c in TERMINATORS:
            if c == "." and k + 1 < n and digit_of(chars[k + 1][0]) is not None:
                return None
            k += 1
        elif c.isspace():
            pass
        elif c.isupper():
            pass
        else:
            return None
    key, value = marker_key(chars[i:j])
    content = "".join(c[0] for c in chars[k:]).strip()
    return {"key": key, "value": value, "indices": list(range(i, j)), "content": content}


def letters_before(chars, end):
    start = end
    while start > 0 and is_letter_like(chars[start - 1][0]):
        start -= 1
    return end - start


def continues_number(chars, j):
    return j + 1 < len(chars) and chars[j][0] in ".," and digit_of(chars[j + 1][0]) is not None


def short_number_before(chars, end):
    start = end
    while start > 0 and digit_of(chars[start - 1][0]) is not None:
        start -= 1
    return 0 < end - start < MAX_MARKER_DIGITS


def glued_references(lines):
    refs = []
    for line in lines:
        chars = line.chars
        n = len(chars)
        i = 0
        while i < n:
            ch = chars[i][0]
            if digit_of(ch) is not None:
                j = i
                while j < n and digit_of(chars[j][0]) is not None:
                    j += 1
                span = (i, j)
                width = j - i
                bracketed = i > 0 and chars[i - 1][0] == "[" and j < n and chars[j][0] == "]"
                glued = False
                if 0 < width <= MAX_MARKER_DIGITS and i > 0:
                    prev = chars[i - 1][0]
                    nxt = chars[j][0] if j < n else None
                    decimal = prev in ".," and short_number_before(chars, i - 1)
                    label = prev == "." and 0 < letters_before(chars, i - 1) <= MAX_ABBREVIATION_LETTERS
                    after_ok = nxt is None or nxt.isspace() or unicodedata.category(nxt)[0] == "P"
                    if (is_letter_like(prev) or is_closing(prev)) and after_ok and not decimal \
                            and not label and not continues_number(chars, j):
                        glued = True
                if bracketed and 0 < width <= MAX_MARKER_DIGITS:
                    glued = True
                if glued:
                    key, value = marker_key(chars[i:j])
                    refs.append(make_reference(line, key, value, span))
                i = j
                continue
            i += 1
    return refs


def make_reference(line, key, value, span):
    first = line.chars[span[0]][1]
    x = first[0] if first else line.bbox[0]
    return {"key": key, "value": value, "line": line, "span": span,
            "pos": (-round(line.top, 1), x)}


def separator_ys(page):
    ys = []
    for tag in ("line", "rect", "curve"):
        for el in page.page_in_xml.findall(f".//{tag}"):
            bbox = parse_bbox(el.attrib.get("bbox"))
            if bbox is None:
                continue
            x0, y0, x1, y1 = bbox
            if abs(y1 - y0) >= SEPARATOR_MAX_THICKNESS:
                continue
            if abs(x1 - x0) < SEPARATOR_MIN_WIDTH_RATIO * page.pg_width:
                continue
            y = max(y0, y1)
            if y >= REGION_LIMIT_RATIO * page.pg_height:
                continue
            if page.is_table_line(bbox) or inside_labelled_block(page, bbox):
                continue
            ys.append(y)
    return sorted(set(round(y, 1) for y in ys), reverse=True)


def inside_labelled_block(page, bbox):
    x0, y0, x1, y1 = bbox
    for tb, label in page.all_tbs.items():
        if label is None or isinstance(label, str) and label not in ("figure",):
            continue
        bx0, by0, bx1, by1 = tb.coords
        if by0 - REGION_SLACK <= y0 <= by1 + REGION_SLACK and x0 < bx1 and x1 > bx0:
            return True
    return False


def reading_order(lines):
    return sorted(lines, key=lambda l: (-round(l.top, 1), l.bbox[0]))


def vertical_overlap(a, b):
    low = max(a.bottom, b.bottom)
    high = min(a.top, b.top)
    return max(high - low, 0.0)


class Group:
    def __init__(self, tb):
        self.tbs = [tb]
        self.markers = []
        self.references = []
        self.last_bottom = tb.coords[1]
        self.x0 = tb.coords[0]
        self.x1 = tb.coords[2]
        self.line_height = None

    def attach(self, tb):
        self.tbs.append(tb)
        self.last_bottom = min(self.last_bottom, tb.coords[1])
        self.x0 = min(self.x0, tb.coords[0])
        self.x1 = max(self.x1, tb.coords[2])


class Detector:
    def __init__(self, page, protected_tbs):
        self.page = page
        self.protected = protected_tbs
        self.lines_of = {}
        self.candidates = [
            tb for tb, label in page.all_tbs.items()
            if label is None and tb not in protected_tbs and not page.is_table_line(tb.coords)
        ]
        for tb in self.candidates:
            self.lines_of[tb] = read_lines(tb)
        self.pool = reading_order([l for tb in self.candidates for l in self.lines_of[tb]])
        self.superscript_keys = {value_key(value) for value in page.get_referenced_footnote_nums()}
        self.glued = glued_references(self.pool)
        self.ref_floor = None

    def find_reference(self, key, marker_top, last_pos, taken):
        if key in self.superscript_keys:
            return {"kind": "superscript", "pos": last_pos}
        for ref in sorted(self.glued, key=lambda r: r["pos"]):
            if ref["key"] != key or id(ref) in taken:
                continue
            if last_pos is not None and ref["pos"] <= last_pos:
                continue
            if ref["line"].top <= marker_top:
                continue
            if self.ref_floor is not None and ref["line"].bottom < self.ref_floor:
                continue
            return {"kind": "glued", "ref": ref, "pos": ref["pos"]}
        return None

    def pair_bare_markers(self, region):
        partner = {}
        owned = set()
        for tb in region:
            lines = self.lines_of[tb]
            if len(lines) != 1:
                continue
            parsed = parse_marker(lines[0].chars)
            if parsed is None or parsed["content"]:
                continue
            marker_line = lines[0]
            best = None
            for other in region:
                if other is tb or other in owned or other in partner:
                    continue
                other_lines = self.lines_of[other]
                if not other_lines:
                    continue
                first = other_lines[0]
                if other.coords[0] < marker_line.bbox[2] - 1.0:
                    continue
                overlap = vertical_overlap(marker_line, first)
                if overlap < SIDE_BY_SIDE_OVERLAP * min(marker_line.height, first.height):
                    continue
                if parse_marker(first.chars) is not None and not parse_marker(first.chars)["content"]:
                    continue
                gap = other.coords[0] - marker_line.bbox[2]
                if best is None or gap < best[0]:
                    best = (gap, other)
            if best is not None:
                partner[tb] = best[1]
                owned.add(best[1])
        return partner, owned

    def collect(self, limit, separated=False):
        self.ref_floor = limit - REGION_SLACK if separated else None
        region = [tb for tb in self.candidates if tb.coords[3] <= limit + REGION_SLACK]
        region.sort(key=lambda tb: (-tb.coords[3], tb.coords[0]))
        partner, owned = self.pair_bare_markers(region)
        groups = []
        current = None
        last_key = None
        last_pos = None
        taken = set()
        for tb in region:
            if tb in owned:
                continue
            lines = self.lines_of[tb]
            if not lines:
                continue
            parsed = parse_marker(lines[0].chars)
            started = False
            if parsed is not None and (parsed["content"] or tb in partner):
                accepted = self.accept_marker(parsed, lines[0], last_key, last_pos, taken)
                if accepted is not None:
                    last_key, last_pos = parsed["key"], accepted["pos"]
                    current = Group(tb)
                    current.line_height = lines[0].height
                    if tb in partner:
                        current.attach(partner[tb])
                    self.record(current, lines[0], parsed, accepted, taken)
                    groups.append(current)
                    started = True
                    for line in lines[1:]:
                        extra = parse_marker(line.chars)
                        if extra is None or not extra["content"]:
                            continue
                        accepted = self.accept_marker(extra, line, last_key, last_pos, taken)
                        if accepted is None:
                            continue
                        last_key, last_pos = extra["key"], accepted["pos"]
                        self.record(current, line, extra, accepted, taken)
            if started:
                continue
            if current is None:
                continue
            gap = current.last_bottom - tb.coords[3]
            overlaps = tb.coords[0] <= current.x1 and tb.coords[2] >= current.x0
            if gap <= CONTINUATION_GAP_RATIO * current.line_height and overlaps:
                current.attach(tb)
            else:
                current = None
        return groups

    def accept_marker(self, parsed, line, last_key, last_pos, taken):
        key = parsed["key"]
        if last_key is not None and key <= last_key:
            return None
        return self.find_reference(key, line.top, last_pos, taken)

    def record(self, group, line, parsed, accepted, taken):
        group.markers.append((line, parsed))
        if accepted["kind"] == "glued":
            taken.add(id(accepted["ref"]))
            group.references.append((accepted["ref"], parsed))

    def body_size(self, groups):
        if not groups:
            return None
        first_top = max(l.top for g in groups for l, _ in g.markers)
        sizes = [round(l.size, 1) for l in self.pool if l.top > first_top and l.size > 0]
        return Counter(sizes).most_common(1)[0][0] if sizes else None

    def confident(self, groups, separated):
        if separated:
            return True
        body = self.body_size(groups)
        if body is None:
            return False
        sizes = [l.size for g in groups for l, _ in g.markers if l.size > 0]
        return bool(sizes) and median(sizes) <= SMALLER_FONT_RATIO * body

    def apply(self, groups):
        page = self.page
        for group in groups:
            for tb in group.tbs:
                page.all_tbs[tb] = "footnote"
            for line, parsed in group.markers:
                for idx in parsed["indices"]:
                    bbox = line.chars[idx][1]
                    if bbox is not None:
                        line.tb.footnotes_superscript[bbox] = canonical(line.chars[idx][0])
            for ref, parsed in group.references:
                line = ref["line"]
                for offset, idx in enumerate(range(ref["span"][0], ref["span"][1])):
                    bbox = line.chars[idx][1]
                    if bbox is not None and offset < len(parsed["value"]):
                        line.tb.footnotes_superscript[bbox] = parsed["value"][offset]
            self.order_marker_before_content(group)

    def order_marker_before_content(self, group):
        if len(group.tbs) < 2:
            return
        tbs = self.page.all_tbs
        keys = list(tbs.keys())
        marker_tb, content_tb = group.tbs[0], group.tbs[1]
        if keys.index(marker_tb) < keys.index(content_tb):
            return
        if abs(marker_tb.coords[3] - content_tb.coords[3]) > 2 * (group.line_height or 1.0):
            return
        items = [(k, tbs[k]) for k in keys if k is not marker_tb]
        position = [k for k, _ in items].index(content_tb)
        items.insert(position, (marker_tb, tbs[marker_tb]))
        tbs.clear()
        tbs.update(items)


def detect_unmarked_footnotes(page, protected_tbs=None):
    try:
        run(page, protected_tbs if protected_tbs is not None else set())
    except Exception as e:
        logger.warning(f"Page {getattr(page, 'pg_num', '?')}: Failed unmarked footnote detection: {e}")


def run(page, protected_tbs):
    if getattr(page, "scanned_copy", False):
        return
    if any(label == "footnote" for label in page.all_tbs.values()):
        return
    detector = Detector(page, protected_tbs)
    if not detector.candidates:
        return
    limits = [(y, True) for y in separator_ys(page)]
    limits.append((REGION_LIMIT_RATIO * page.pg_height, False))
    for limit, separated in limits:
        groups = detector.collect(limit, separated)
        if not groups or not detector.confident(groups, separated):
            continue
        detector.apply(groups)
        numbers = [parsed["value"] for g in groups for _, parsed in g.markers]
        logger.info(
            f"Page {page.pg_num}: footnotes {numbers} found without superscript markers "
            f"({'below a separator line' if separated else 'in the bottom half'})"
        )
        return
