import re
from bisect import bisect_right

from .Utils import (
    indic_order_alternation,
    indic_judgment_alternation,
    indic_common_order_alternation,
    indic_qualified_alternation,
    indic_award_alternation,
    indic_by_the_court_alternation,
    indic_present_alternation,
)


CUSTOM_PREFIX = "re:"
GUARD_SEPARATOR = "@"
DECORATION = r'[:\-–—*]'
GAP = r'[ \t\xa0_]*'
NOTE_FRONT = rf'\n{GAP}(?:{DECORATION}{GAP})*[\[(]?{GAP}'
HEADING_NOTE = r'(?:\(.+\)|\[.+\])'
HEADING_TAIL = GAP + HEADING_NOTE + '?' + rf'(?:{GAP}{DECORATION})*' + GAP + r'(?=\n)'
LINE_TAIL = r'[^\n]*(?=\n)'


def spaced(word):
    chars = []
    for ch in word:
        if ch.isspace():
            chars.append(r'[\s_]+')
        else:
            chars.append(re.escape(ch))
    return r'[\s_]*'.join(chars)


def phrase(txt):
    return r'[\s_]+'.join(spaced(x) for x in txt.split())


PER_COURT_INITIALS = r'P[\s_]*\.?[\s_]*C[\s_]*\.?'


def qualified(qualifiers, kinds=("ORDER", "JUDGMENT", "JUDGEMENT")):
    return [f"{q} {k}".strip() for k in kinds for q in qualifiers]


def decorated_regex(alternatives, tail):
    joined = "|".join(sorted(alternatives, key=len, reverse=True))
    return rf'\n{GAP}(?:{DECORATION}{GAP})*(?:{joined})(?:{GAP}{DECORATION})*{tail}'


class PatternDef:
    def __init__(self, name, regex, flags=0, body_start=False, phrases=(), indic=(), tail=HEADING_TAIL, strict=()):
        self.name = name
        self.strict = tuple(strict)
        self.extra = ()
        self.regex = re.compile(regex, flags)
        self.body_start = body_start
        self.phrases = tuple(phrases)
        self.indic = tuple(indic)
        self.tail = tail

    def decorated(self):
        if not self.phrases and not self.indic:
            return None
        alternatives = [phrase(p) for p in self.phrases] + [fn() for fn in self.indic]
        return re.compile(decorated_regex(alternatives, self.tail), re.I)

    def variants(self):
        result = []
        decorated = self.decorated()
        if decorated is not None:
            result.append(decorated)
        if self.strict:
            result.append(re.compile(decorated_regex(list(self.strict), HEADING_TAIL), re.I))
        result.extend(re.compile(regex, re.I) for regex in self.extra)
        return result


MONTHS = 'January|February|March|April|May|June|July|August|September|October|November|December'

PATTERNS = {}


def register_pattern(name, regex, flags=0, body_start=False, phrases=(), indic=(), tail=HEADING_TAIL, strict=()):
    PATTERNS[name] = PatternDef(name, regex, flags, body_start, phrases, indic, tail, strict)
    return PATTERNS[name]


register_pattern(
    'order_start',
    r'\n[ \t:]*(ORDER|JUDGMENT|JUDGEMENT|J U D G M E N T|J U D G E M E N T|O R D E R|CAV\s*(JUDGMENT|JUDGEMNT)|COMMON\s*ORDER|Common\s+Order)[ ]*(\(.+\))?[ \t]*(:|\n)',
    phrases=qualified(("", "CAV", "COMMON", "FINAL", "INTERIM")),
    indic=(indic_order_alternation, indic_judgment_alternation, indic_common_order_alternation, indic_qualified_alternation),
)
register_pattern(
    'judgement_start',
    r'^\s*(ORDER|JUDGMENT|JUDGEMENT|J U D G M E N T|J U D G E M E N T|O R D E R)',
    phrases=qualified(("",)),
    indic=(indic_order_alternation, indic_judgment_alternation),
)
register_pattern(
    'judge_start',
    r',[ \xa0]*(((C\.|J)?(J[. \r\t]+:?|Judge:)([ ]*\(?(Oral|ORAL)\)?)?)|(J\s*\(Oral\)))[. \r\t:]*\n',
)
register_pattern(
    'judge_start2',
    r'\n[ \r\t]*.{4,25}[ \r\t]*J\.[ ]*\((ORAL|Oral)\)[. \r\t]*\n',
)
register_pattern(
    'dot_line',
    r'\n[ \t]*([-]+|[=]+|[*]+|[.]+)[ \t]*\n',
)
register_pattern(
    'facts_start',
    r'\n[ ]*((BRIEF\s+)?FACTS|(Brief\s+)?Facts|Background|(FACTUAL\s+)?BACKGROUND).*',
)
register_pattern(
    'respondent_end',
    r'respondent(s)?.*',
    flags=re.IGNORECASE,
)
register_pattern(
    'para_num_start',
    r'\n[ ]*1\.',
    body_start=True,
)
register_pattern(
    'date_end',
    r'\n(\d+[ /]+)?\d+[/.-]\d+[/.-]\d+',
)
register_pattern(
    'justice_line',
    r'JUSTICE.*',
)
register_pattern(
    'by_court',
    r'(By\s+(t|T)he\s+(c|C)ourt\s*:|BY\s+THE\s+COURT|By\s+Court\s*:|Per\s+Court\s*:).*',
    phrases=("BY THE COURT", "BY COURT", "PER COURT"),
    indic=(indic_by_the_court_alternation,),
    tail=LINE_TAIL,
    strict=(PER_COURT_INITIALS,),
)
register_pattern(
    'oral_order',
    r'((ORAL\s+(ORDER|JUDGMENT))|((ORDER|JUDGMENT)\s+\(ORAL\))).*',
    phrases=qualified(("ORAL",)) + ["ORDER (ORAL)", "JUDGMENT (ORAL)", "JUDGEMENT (ORAL)"],
    tail=LINE_TAIL,
)
register_pattern(
    'date_end_jh1',
    r'\n[ \t]*(\d*[. /\xa0]+)?\d+[/.-]\d+[/.-]\s*\d+',
)
register_pattern(
    'date_end_patna',
    r'\n[ \t]*(\d*[. /\xa0]+)\d+[ /.-]{1,2}\d+[/.-]\s*\d+',
)
register_pattern(
    'date_end_jh2',
    r'(Dated[\s:,]+(the\s+)?)\ d{1,2}\s*(th|rd|nd|st)\s+(%s)[,\s]+\d{4}\s*\n' % MONTHS,
)
register_pattern(
    'date_end_cic',
    r'\n[ ]*Dated\s*:.*',
)
register_pattern(
    'member_end',
    r'(Member|MEMBER)[ .:-]*\n',
)
register_pattern(
    'cat_member',
    r'((Member|MEMBER)\s*\((J|A)\)|(Chairman|CHAIRMAN)(\s*\((A|J)\))?|((JUDICIAL|ADMINISTRATIVE)\s+MEMBER))\s*:\s*\n',
)
register_pattern(
    'honourable_start',
    r"\n\s*(HON'BLE|HONOURABLE).{3,7}JUSTICE.*",
)
register_pattern(
    'per_coram',
    r'\n\s*(Per|Coram)\s*:\s*Justice.*',
    flags=re.IGNORECASE,
)
register_pattern(
    'per_justice',
    r',[ ]*(J|Judge|Justice|Chief Justice| C\.J\.?)([. ]+\(?(Oral|ORAL|oral)\)?)?:?[ ]*\n',
)
register_pattern(
    'per_judge',
    r'\n\s*(Per|PER).+,\s*J\s*(:\s*)?\n',
)
register_pattern(
    'present',
    r'\n\s*P\s*R\s*E\s*S\s*E\s*N\s*T\s*\n',
    phrases=("PRESENT",),
    indic=(indic_present_alternation,),
)
register_pattern(
    'resplawyer',
    r'(Public\s+Prosecutor(\s+for(\s+the)?\s+State)?|for\s+(the\s+)?respondent(s)?)[\s.]*\n',
    flags=re.IGNORECASE,
)
register_pattern(
    'petlawyer',
    r'for\s+(the\s+)?petitioner(s)?[\s.]*\n',
    flags=re.IGNORECASE,
)
register_pattern(
    'per_honable',
    r"\n\s*Per[: -]+(Hon'ble|Honourable).*",
)
register_pattern(
    'allbd_judge',
    r"\n\s*Hon'ble.+J\.\s*\n",
)
register_pattern(
    'manu_judge',
    r',\s*((C\.?)?J\.|Member\s+\((J|T|A)\))\s*\n\n',
)
register_pattern(
    'cic_info',
    r'\n[ \r]*Information\s+sought',
)
register_pattern(
    'itat_per',
    r'\n[ \r\t]*Per[ \r\t]+.*,[ \r\t]+(Judicial\s+Member|A\.?M|J\.?M|ACCOUNTANT\s+MEMBER).*',
    flags=re.IGNORECASE,
)
register_pattern(
    'cat_per',
    r'\n[ \r\t]*(Per|PER)[ \r\t]*:[ \r\t]*.*(Member|MEMBER)\s*\((A|J)\)[ \r\t:-]*\n',
)
register_pattern(
    'itat_order_start',
    r'ORDER\s*\n',
    phrases=("ORDER",),
    indic=(indic_order_alternation,),
)
register_pattern(
    'orissa_judge_start',
    r'\n\s{0,3}.{4,15},\s+J\.',
)
register_pattern(
    'common_judgment',
    r'\n\s*(:?(C\s*O\s*M\s*M\s*O\s*N)\s+(J\s*U\s*D\s*G\s*M\s*E\s*N\s*T|O\s*R\s*D\s*E\s*R))\s*(\n|:)',
    phrases=("COMMON JUDGMENT", "COMMON JUDGEMENT", "COMMON ORDER"),
    indic=(indic_common_order_alternation,),
)
register_pattern(
    'cci_order',
    r'\n\s*Order\s+under.*',
)


APOSTROPHE = "['\u2019`]?"
HONOURABLE = rf"(?:hon{APOSTROPHE}ble|honou?rable)"
JUSTICE_TITLE = rf"(?:the[ \t]+)?(?:{HONOURABLE}[ \t]+)?(?:(?:mr|mrs|ms|sri|shri|smt|dr)\.?[ \t]+)*justice\b"
ORDER_QUALIFIERS = ("", "COMMON", "FINAL", "INTERIM", "ORAL", "CAV", "EX PARTE", "DISTRIBUTION")

register_pattern(
    'order_judgment_variants',
    decorated_regex([phrase(p) for p in qualified(ORDER_QUALIFIERS)], HEADING_TAIL),
    flags=re.IGNORECASE,
    phrases=qualified(ORDER_QUALIFIERS),
    indic=(indic_order_alternation, indic_judgment_alternation, indic_common_order_alternation, indic_qualified_alternation),
)
JUDGMENT_QUALIFIERS = ("", "THE", "FINAL", "INTERIM", "CAV", "EX PARTE")
JUDGMENT_HEADINGS = qualified(JUDGMENT_QUALIFIERS, kinds=("JUDGMENT", "JUDGEMENT"))

register_pattern(
    'judgment',
    decorated_regex([phrase(p) for p in JUDGMENT_HEADINGS], HEADING_TAIL),
    flags=re.IGNORECASE,
    phrases=JUDGMENT_HEADINGS,
    indic=(indic_judgment_alternation,),
)
register_pattern(
    'per_honourable',
    rf"{NOTE_FRONT}per\b[: \t.\-]*(?:the[ \t]+)?{HONOURABLE}[^\n]*",
    flags=re.IGNORECASE,
)
register_pattern(
    'honourable_justice',
    rf"{NOTE_FRONT}(?:the[ \t]+)?{HONOURABLE}\b[^\n]{{0,60}}?justice\b[^\n]*",
    flags=re.IGNORECASE,
)
register_pattern(
    'justice_coram',
    rf"{NOTE_FRONT}(?:per|coram)\b[: \t.\-]*{JUSTICE_TITLE}[^\n]*",
    flags=re.IGNORECASE,
)


def register_extra(name, *regexes):
    PATTERNS[name].extra = PATTERNS[name].extra + tuple(regexes)


JUDGE_TITLE = r'(?:C\.[ ]?J|J{1,2}|Judge|Justice|Chief[ ]Justice)'
NOTE_END = r'[ \t]*(?:\(?oral\)?)?(?:[ \t]*[:\-\u2013\u2014*.])*[ \t]*(?=\n)'
CLOSED_JUDGE = rf',[ \xa0]*{JUDGE_TITLE}\.?[ \t]*[\]\)]{NOTE_END}'
PER_JUDGE_NOTE = rf'{NOTE_FRONT}(?:per|coram)\b[^\n]{{1,100}}?,[ \t]*{JUDGE_TITLE}\.?[ \t]*[\]\)]?{NOTE_END}'

register_extra('judge_start', CLOSED_JUDGE, PER_JUDGE_NOTE)
register_extra('per_justice', CLOSED_JUDGE, PER_JUDGE_NOTE)
register_extra('per_judge', PER_JUDGE_NOTE)


def late_start_guard(ratio):
    def guard(regex, full, match):
        if match.start() + match.end() > ratio * len(full):
            return None
        return match
    return guard


def second_occurrence_guard(ratio):
    def guard(regex, full, match):
        following = regex.search(full, match.end())
        if following and following.start() < ratio * len(full):
            return following
        return match
    return guard


GUARDS = {
    'late_start': late_start_guard(4.0 / 5),
    'second_occurrence': second_occurrence_guard(2.0 / 3),
}


def register_guard(name, guard):
    GUARDS[name] = guard


class SourceProfile:
    def __init__(self, entries, zero_start=False):
        self.entries = tuple(entries)
        self.zero_start = zero_start


DEFAULT_ORDER = (
    'oral_order', 'order_start', 'judgment', 'common_judgment', 'by_court',
    'judge_start', 'judge_start2', 'dot_line', 'facts_start', 'respondent_end',
    'para_num_start', 'date_end', 'justice_line',
)

SOURCES = {}
PREFIX_SOURCES = []


def register_source(name, entries, zero_start=False, prefix=False):
    profile = SourceProfile(entries, zero_start)
    if prefix:
        PREFIX_SOURCES.append((name, profile))
    else:
        SOURCES[name] = profile
    return profile


def guarded(entries, guard, only=None):
    result = []
    for entry in entries:
        if only is None or entry == only:
            result.append(entry + GUARD_SEPARATOR + guard)
        else:
            result.append(entry)
    return tuple(result)


register_source('default', DEFAULT_ORDER)
register_source('rajasthan', ('by_court', 'resplawyer', 'petlawyer', 'dot_line', 'respondent_end'))
register_source('gujarat', ('oral_order', 'order_start', 'dot_line'))
register_source('jharkhand', ('by_court', 'per_judge', 'date_end_jh1', 'date_end_jh2', 'oral_order', 'dot_line', 'para_num_start'))
register_source('chennai', ('common_judgment', 'oral_order', 'order_start', 'judge_start'))
register_source('delhi', ('oral_order', 'order_start', 'judge_start', 'facts_start', 'respondent_end', 'para_num_start'))
register_source('cic', ('oral_order', 'order_start', 'cic_info', 'facts_start', 'date_end_cic', 'respondent_end'))
register_source('allahabad', ('allbd_judge', 'order_start', 'judge_start', 'dot_line', 'facts_start'))
register_source('consumer_state', guarded(('per_honable', 'order_start', 'member_end', 'para_num_start', 'justice_line', 'respondent_end'), 'late_start'))
register_source('jodhpur', ('by_court', 'order_start', 'dot_line', 'honourable_start', 'judge_start', 'present'))
register_source('sebisat', ('per_justice', 'order_start', 'judge_start', 'para_num_start', 'respondent_end'))
register_source('himachal_pradesh', ('per_justice', 'oral_order', 'by_court', 'judge_start', 'order_start'))
register_source('chattisgarh', ('per_judge', 'order_start', 'judge_start', 'dot_line', 'facts_start', 'respondent_end', 'para_num_start', 'date_end', 'justice_line', 'by_court'))
register_source('manupatra', ('manu_judge', 'judgement_start', 'order_start'))
register_source('orissa', ('orissa_judge_start', 'date_end_jh1', 'date_end_jh2', 'oral_order', 'dot_line', 'para_num_start'))
register_source('cci', ('cci_order', 'oral_order', 'order_start', 'judge_start'))
register_source('patna_orders', ('per_honable', 'by_court', 'date_end_patna', 'orissa_judge_start', 'date_end_jh2', 'present', 'oral_order', 'order_start', 'date_end', 'dot_line', 'facts_start', 'judge_start', 'para_num_start'))
register_source('patna', SOURCES['patna_orders'].entries)
register_source('chattisgarhnic', SOURCES['chattisgarh'].entries)
register_source('madrasjudis', SOURCES['chennai'].entries)
register_source('amravati', ('order_judgment_variants', 'per_honourable', 'honourable_justice', 'justice_coram', 'judge_start', 'per_justice', 'respondent_end', 'para_num_start'))
BOMBAY_LEAD = ('judgment', 'oral_order', 'by_court', 'order_start')
register_source('bombay', BOMBAY_LEAD + tuple(entry for entry in DEFAULT_ORDER if entry not in BOMBAY_LEAD))
register_source('kerala', guarded(DEFAULT_ORDER, 'second_occurrence', only='order_start'))
register_source('itat', ('itat_per', 'oral_order', 'order_start', 'itat_order_start'), prefix=True)
register_source('cat', ('cat_member', 'cat_per', 'oral_order', 'order_start', 'itat_order_start'), prefix=True)
for zero_name in ('loksabha', 'debates', 'lawcomission'):
    register_source(zero_name, (), zero_start=True)


def find_source(name):
    if name in SOURCES:
        return SOURCES[name]
    for prefix, profile in PREFIX_SOURCES:
        if name.startswith(prefix):
            return profile
    return None


class PatternSlot:
    def __init__(self, label, regexes, body_start=False, guard=None):
        self.label = label
        self.regexes = tuple(regexes)
        self.body_start = body_start
        self.guard = guard

    def hit_row(self, match, full, starts):
        if self.body_start:
            index = row_of(starts, match.start() + 1) - 1
            return index if index >= 0 else None
        last = match.end() - 1
        while last > match.start() and full[last] == "\n":
            last -= 1
        return row_of(starts, last)

    def find(self, full, starts, closing_match):
        best = None
        for regex in self.regexes:
            for match in regex.finditer(full):
                if self.guard is not None:
                    match = self.guard(regex, full, match)
                    if match is None:
                        break
                index = self.hit_row(match, full, starts)
                if index is None or closing_match(index):
                    continue
                if best is None or index < best:
                    best = index
                break
        return best


def row_of(starts, position):
    return max(bisect_right(starts, position) - 1, 0)


def build_text(rows):
    starts = []
    parts = []
    offset = 0
    for row in rows:
        starts.append(offset)
        piece = "\n" + row["text"]
        parts.append(piece)
        offset += len(piece)
    return "".join(parts) + "\n", starts


def build_slot(entry):
    if isinstance(entry, re.Pattern):
        return PatternSlot(entry.pattern, [entry])
    text = entry.strip()
    if text.startswith(CUSTOM_PREFIX):
        return PatternSlot(text, [re.compile(text[len(CUSTOM_PREFIX):])])
    name, _, guard_name = text.partition(GUARD_SEPARATOR)
    if name not in PATTERNS:
        raise ValueError(
            f"header pattern '{name}' is not known. Known patterns: "
            f"{', '.join(sorted(PATTERNS))}; known sources: {', '.join(sorted(SOURCES))}; "
            f"or write a regex as '{CUSTOM_PREFIX}<regex>'."
        )
    guard = None
    if guard_name:
        if guard_name not in GUARDS:
            raise ValueError(
                f"header pattern guard '{guard_name}' is not known. "
                f"Known guards: {', '.join(sorted(GUARDS))}."
            )
        guard = GUARDS[guard_name]
    definition = PATTERNS[name]
    regexes = [definition.regex] + definition.variants()
    return PatternSlot(text, regexes, definition.body_start, guard)


def flatten(value):
    if value is None:
        return []
    if isinstance(value, (str, re.Pattern)):
        value = [value]
    tokens = []
    for item in value:
        if isinstance(item, str):
            text = item.strip()
            if text.startswith(CUSTOM_PREFIX):
                tokens.append(text)
            else:
                tokens.extend(part.strip() for part in text.split(",") if part.strip())
        else:
            tokens.append(item)
    return tokens


class HeaderPatternSpec:
    def __init__(self, slots, label, zero_start=False):
        self.slots = tuple(slots)
        self.label = label
        self.zero_start = zero_start

    @classmethod
    def from_entries(cls, entries, label, zero_start=False):
        return cls([build_slot(entry) for entry in entries], label, zero_start)

    @classmethod
    def from_value(cls, value):
        tokens = flatten(value)
        if not tokens:
            return None
        if len(tokens) == 1 and isinstance(tokens[0], str):
            name = tokens[0].partition(GUARD_SEPARATOR)[0]
            if name not in PATTERNS and not tokens[0].startswith(CUSTOM_PREFIX):
                profile = find_source(tokens[0])
                if profile is not None:
                    return cls.from_entries(profile.entries, tokens[0], profile.zero_start)
        label = ",".join(token if isinstance(token, str) else token.pattern for token in tokens)
        return cls.from_entries(tokens, label)

    def locate(self, rows, closing_match, logger=None):
        full, starts = build_text(rows)
        for slot in self.slots:
            index = slot.find(full, starts, closing_match)
            if index is not None:
                if logger is not None:
                    logger.info(
                        f"Matched header pattern '{slot.label}' ({self.label}) on row: {rows[index]['text'][:60]}"
                    )
                return index
        return None


def usage_text():
    lines = []
    lines.append("HEADER PATTERNS FOR JUDGMENTS (-t judgments)")
    lines.append("")
    lines.append("What it does")
    lines.append("  The patterns you pass are tried before the built-in tiers of detect_header_pre.")
    lines.append("  They are tried in the order given: pattern 1 over the whole document first, then")
    lines.append("  pattern 2, and so on. The first one that matches fixes where the header (pre_header)")
    lines.append("  ends. If none matches, the built-in logic runs exactly as before.")
    lines.append("  Without the option nothing changes at all. For any type but judgments it is ignored.")
    lines.append("")
    lines.append("Ways to pass it (all give the same result)")
    lines.append("  1. A source name         -hp delhi")
    lines.append("  2. A list of patterns    -hp oral_order,order_start,judge_start")
    lines.append("     (or repeat the flag   -hp oral_order -hp order_start -hp judge_start)")
    lines.append("  3. Python                Main(..., header_patterns='delhi')")
    lines.append("                           Main(..., header_patterns=['oral_order', 'order_start'])")
    lines.append("  A source name carries the source's own rules (guards, no-header sources) too.")
    lines.append("  A list is exactly what you write: use 'name@guard' to attach a guard to a pattern.")
    lines.append("")
    lines.append("Extra entries a list may hold")
    lines.append("  re:<regex>        your own regex; rows are joined as '\\n' + text, so start it with \\n")
    lines.append("                    and end it at the end of a row (a '\\n' follows every row).")
    lines.append("                    A regex with commas must be its own -hp argument.")
    lines.append("  name@guard        guard on that pattern, one of: " + ", ".join(sorted(GUARDS)))
    lines.append("                    late_start         drop the match when it lies too far into the text")
    lines.append("                                       (start + end > 4/5 of the text, the consumer_state rule)")
    lines.append("                    second_occurrence  take the next match after the first one when it lies in")
    lines.append("                                       the first 2/3 of the text (the kerala order_start rule)")
    lines.append("")
    lines.append("What every pattern also understands")
    lines.append("  The heading patterns (" + ", ".join(sorted(n for n, d in PATTERNS.items() if d.variants())) + ")")
    lines.append("  are tried together with a spaced / decorated form of the same words, the way the")
    lines.append("  built-in tiers read them: 'O R D E R', '::ORDER::', ':::JUDGMENT:::', '-::JUDGMENT::-',")
    lines.append("  'ORDER:::', 'AWARD-::', with the Indic words of detect_header_pre. A heading may carry one note in")
    lines.append("  round or square brackets, with ':' or '-' after it: 'JUDGMENT (Per X, J.)', 'JUDGMENT [ Per X, J.] :'.")
    lines.append("  The judge-line patterns (judge_start, per_justice, per_judge) also read a bracketed judge note such as")
    lines.append("  '[Per Naresh H. Patil, J.]', '(Per X, J.) :', '[Coram: X, C.J.]' (per_judge also without the brackets).")
    lines.append("  ':', '-', en/em dash and '*' count as decoration in front of and behind all of these rows:")
    lines.append("  '*ORDER*', '** JUDGMENT:**', '*[Per X, J]*', '* - [Per X, J] - *', '*P.C.*', '*(per Hon'ble Sri Justice X)*'.")
    lines.append("  by_court also reads a row that")
    lines.append("  is only 'P.C.' (any spacing, optional ':' or '-'). The extra form sits at the")
    lines.append("  same priority as the original pattern and has to end the row.")
    lines.append("  Every match is also checked like the built-in tiers: a match on a closing row (no full-width")
    lines.append("  text after it) is ignored.")
    lines.append("")
    lines.append("Where the header ends")
    lines.append("  para_num_start is a body start: the row it matches is body, the row before it ends the header.")
    lines.append("  Every other pattern ends the header at the row where the match ends, that row included.")
    lines.append("")
    lines.append("Patterns")
    for name in sorted(PATTERNS):
        definition = PATTERNS[name]
        kind = "body start" if definition.body_start else "header end"
        extra = ", extra forms (spaced/decorated, bracketed)" if definition.variants() else ""
        lines.append(f"  {name:<20} {kind}{extra}")
    lines.append("")
    lines.append("Sources")
    names = sorted(SOURCES)
    for name in names:
        profile = SOURCES[name]
        lines.append("")
        lines.append(f"  {name}")
        if profile.zero_start:
            lines.append("    no header: the whole document is judgment text")
            lines.append(f"    by name : -hp {name}")
            lines.append(f"    python  : header_patterns='{name}'")
            continue
        joined = ",".join(profile.entries)
        lines.append(f"    by name : -hp {name}")
        lines.append(f"    as list : -hp {joined}")
        lines.append(f"    python  : header_patterns={list(profile.entries)!r}")
    for prefix, profile in PREFIX_SOURCES:
        joined = ",".join(profile.entries)
        lines.append("")
        lines.append(f"  {prefix}*  (any source name starting with '{prefix}', e.g. {prefix}_mumbai)")
        lines.append(f"    by name : -hp {prefix}_mumbai")
        lines.append(f"    as list : -hp {joined}")
        lines.append(f"    python  : header_patterns={list(profile.entries)!r}")
    lines.append("")
    lines.append("Notes")
    lines.append("  The pattern texts are copied unchanged from indianlaw/utils/judgment_header.py, quirks included:")
    lines.append("  date_end_jh2 has '\\ d{1,2}' (a literal space and 'd') where '\\d{1,2}' was probably meant, so")
    lines.append("  it does not match real dates there either; itat_order_start is not anchored to a row start.")
    lines.append("  consumer_state's late_start rule uses start + end of the match, as the original does.")
    lines.append("  A pattern that matches nothing, or only on a closing row, falls through to the next one,")
    lines.append("  and when none matches the built-in tiers run.")
    lines.append("")
    lines.append("Adding a source or a pattern later")
    lines.append("  register_source(name, entries)               in source/HeaderPatterns.py")
    lines.append("  register_pattern(name, regex, flags, body_start, phrases, indic, tail)")
    lines.append("  register_guard(name, function(regex, full, match))")
    lines.append("  Nothing else changes: the name works at once as -hp NAME / header_patterns=NAME.")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    print(usage_text())
