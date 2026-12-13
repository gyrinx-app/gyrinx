"""Cotton call-site contract.

Colon props, HTML boolean attributes, undeclared props, template tags
in attribute position, ``{% block %}`` inside an attribute, and comments
inside ``<c-vars>``. A call-site ``:prop`` is a dotted lookup: a filter,
comparison, or negation arrives empty. ``{% block name %}`` inside an
attribute is compiled as its own template, so a child block of that name
leaves the default, and an empty block renders nothing. ``{% blocktrans %}``
and ``{% blocktranslate %}`` are not that tag. A block inside ``{% verbatim %}``
stays text. An ``{% endblock %}`` with no opening block stays an
attribute-position tag. ``<c-vars>`` defaults are
Python literals, not call sites. Suppressions live in
scripts/rule_checks/allow/cotton.json: one normalised call, one violation.
A suppression that matches nothing fails. Other violations on that call
still fail. A comment inside ``<c-vars>`` is not a call, so it is not
suppressible.

Scan roots are gyrinx, n23, and n26. scripts/rule_checks/examples/ is
outside those roots.
"""

import ast
import bisect
import json
import pathlib
import re

ID = "cotton"

COMMENT = re.compile(r"\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}", re.S)
TAG = re.compile(r"<c-([\w.-]+)((?:\"[^\"]*\"|'[^']*'|[^>\"'])*?)/?>", re.S)
DYN_ATTR = re.compile(r"(?:^|\s):([\w.-]+)=")
# `:attrs="attrs"` is cotton's own attribute-proxying idiom (merges a dict of
# attributes a parent component already received), not a call-site value.
PROXY_ATTRS = {"attrs"}
# HTML boolean attributes are live when present. `:disabled="False"` and
# `disabled="False"` both emit a live attribute (Cotton dumps undeclared
# props through `{{ attrs }}`; a string "False" is also truthy in `{% if %}`).
# `<c-vars :disabled="False">` is a Python default, not HTML.
BOOLEAN_HTML_ATTRS = frozenset(
    {
        "disabled",
        "checked",
        "selected",
        "required",
        "readonly",
        "multiple",
        "autofocus",
        "hidden",
        "open",
        "inert",
        "formnovalidate",
        "novalidate",
        "autoplay",
        "controls",
        "muted",
        "loop",
        "playsinline",
        "default",
        "reversed",
        "nomodule",
        "allowfullscreen",
        "itemscope",
    }
)
_BOOLEAN_NAMES = "|".join(sorted(BOOLEAN_HTML_ATTRS))
BOOLEAN_FALSE_COLON = re.compile(
    rf"""(?:^|\s):({_BOOLEAN_NAMES})=["'](?:False|false|None|none)["']"""
)
BOOLEAN_FALSE_PLAIN = re.compile(
    rf"""(?:^|\s)(?<!:)({_BOOLEAN_NAMES})=["'](?:False|false|None|none)["']"""
)
# `disabled="{{ flag }}"` on a prop the component does not declare lands in
# {{ attrs }} and renders the attribute whatever flag is.
BOOLEAN_INTERPOLATED = re.compile(
    rf"""(?:^|\s)(?<!:)({_BOOLEAN_NAMES})=["'][^"']*\{{[{{%]"""
)
CVARS = re.compile(r"<c-vars\b(.*?)/?>", re.S)
# `{% firstof a b as name %}` stores rendered text (Django's FirstOfNode calls
# render_value_in_context). `:prop="name"` then looks like a bare path and
# passes a string, so a dataclass, form, or user arrives with no attributes.
DJANGO_COMMENT = re.compile(r"\{#.*?#\}", re.S)
# Django's {# #} does not cross a newline. A commented-out tag is not a call.
INLINE_COMMENT = re.compile(r"\{#(?:(?!#\}).)*#\}")
DJANGO_TAG = re.compile(r"\{%\s*(\w+)\b(.*?)%\}", re.S)
# These tags push a context and their end tags pop it, so a name bound inside
# one is gone after it, and a name they bind shadows an outer one. A for loop's
# {% empty %} arm renders outside the loop's context.
SCOPE_OPEN = {"with", "for", "block"}
BLOCK_END = {"endif", "endwith", "endfor", "endblock"}
AS_NAME = re.compile(r"\bas\s+([A-Za-z_]\w*)\s*$")
QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")
WITH_NAME = re.compile(r"(?:^|\s)([A-Za-z_]\w*)=")
COLON_PROP = re.compile(r"""(?:^|\s):([\w.-]+)=["']([^"']*)["']""")
# Cotton tokenises an attribute as a whole name, then a quoted value.
# `x-bind:aria-label` and Alpine `::class` are not cotton `:prop`s.
# The opening quote closes the value, so text inside another attribute
# is not a second prop. Whitespace around = is part of the token.
COTTON_ATTR = re.compile(
    r"""([^\s/"'=<>`]+)(?:\s*=\s*(?:(["'])(.*?)\2|(\S+)))?""",
    re.DOTALL,
)
DOTTED_PATH = re.compile(r"[A-Za-z_][\w]*(\.[\w]+)*")
# {% block name %} inside an attribute is compiled as its own template, so
# it is not a block of the page. {% blocktrans %} and {% blocktranslate %}
# are different tags: "block" there is not followed by whitespace.
BLOCK_TAG = re.compile(r"\{%-?\s*block\s+[^\s%]+?\s*-?%\}")
ENDBLOCK_TAG = re.compile(r"\{%-?\s*endblock(?:\s+[^\s%]+)?\s*-?%\}")
# Django's lexer: a tag does not cross a newline. Inside {% verbatim %},
# only the matching {% endverbatim %} (same name, when one was given) is a tag.
_DJANGO_TAG = re.compile(r"\{%.*?%\}")
# A <c-vars> entry is `name="default"`, `:name="expr"`, or a bare `name` with
# no default at all (n26's ui/error.html declares `name form message` that
# way); the bare form is a declaration too, or every call passing it reads as
# an undeclared prop.
VAR_NAME = re.compile(r"(?:^|\s):?([\w-]+)(?==|\s|$)")

# These props require Django objects. Without the colon, Cotton receives
# rendered text and loses object attributes such as field errors. Omitting
# the prop also fails: the component default shadows any enclosing context.
OBJECT_PROPS = {
    "form.field": "field",
    "form.cell": "field",
    "form.choices": "field",
    "form.stepper": "field",
    "form.errors": "form",
    "errors": "form",
    # A username link stringified has no `.username` for the url tag to read,
    # and the badge tag then looks up a profile on a string.
    "user-link": "user",
    "n26.user-link": "user",
}

# Search controls need a specific accessible label; generic placeholders do
# not distinguish multiple searches on a page.
NEEDS_LABEL = {"filter.query", "form.search"}


def blank_comments(src):
    """Replace comment text with spaces so a commented-out tag is not a call.

    ``{% comment %}`` may span lines. ``{# #}`` does not. Length and newlines
    stay put, so later findings keep their line numbers.
    """
    src = COMMENT.sub(_blank_kept, src)
    return INLINE_COMMENT.sub(_blank_kept, src)


def _blank_kept(match):
    return re.sub(r"[^\n]", " ", match.group(0))


def _scoped_names(tag, rest):
    """Names a scope-opening tag binds in the context it pushes."""
    # A quoted value can hold `name=` or ` as name` of its own.
    rest = QUOTED.sub('""', rest)
    if tag == "with":
        named = AS_NAME.search(rest)
        return WITH_NAME.findall(rest) + ([named.group(1)] if named else [])
    if tag == "for":
        head = re.split(r"\s+in\s+", rest, maxsplit=1)[0]
        return re.findall(r"[A-Za-z_]\w*", head)
    return []


def _reachable(bound_on, here):
    """False when a binding sits on another arm of a block still open here."""
    for mine, theirs in zip(bound_on, here, strict=False):
        if mine != theirs:
            return mine[0] != theirs[0]
    return True


def _may_be_firstof(scopes, name, here):
    """Whether `name` holds a firstof result on some path that reaches `here`.

    A binding on the arms that lead here ran before here and replaces what came
    before it. A binding inside a block that has since closed may have run.
    """
    for scope in reversed(scopes):
        held = {"outer"}
        for bound_on, bound, is_firstof in scope:
            if bound != name or not _reachable(bound_on, here):
                continue
            kind = "firstof" if is_firstof else "other"
            if here[: len(bound_on)] == bound_on:
                held = {kind}
            else:
                held.add(kind)
        if "firstof" in held:
            return True
        if "outer" not in held:
            return False
    return False


def _firstof_visible(scopes, here):
    names = {name for scope in scopes for _bound_on, name, _is_firstof in scope}
    return frozenset(name for name in names if _may_be_firstof(scopes, name, here))


def firstof_scopes(src):
    """Where a name may hold a `{% firstof ... as name %}` result.

    Returns (position, names) pairs in source order. From each position to the
    next, `names` are the names that hold a firstof result on at least one
    path that reaches there.

    Each binding records the arms of the open `{% if %}` and `{% for %}`
    blocks it sits on. A `{% with %}`, `{% for %}` or `{% block %}` drops a
    firstof made inside it at its end tag, and a name it binds shadows an outer
    firstof. Any other `... as name` tag rebinds the name from there on its own
    arm, and a firstof on a sibling arm is not seen from this one.

    `{# #}` examples are blanked first so a comment that mentions the tag does
    not count. Positions stay aligned with the source the call-site scan uses.
    """
    visible = DJANGO_COMMENT.sub(_blank_kept, src)
    arms = []  # [block number, arm number] for each open if or for
    blocks = []  # [tag, whether it pushed a scope] for each open block
    scopes = [[]]  # each: (arms, name, is_firstof) bindings in source order
    count = 0
    marks = []

    def here():
        return tuple(tuple(arm) for arm in arms)

    for match in DJANGO_TAG.finditer(visible):
        tag, rest = match.group(1), match.group(2).strip()
        if tag in ("if", "for"):
            count += 1
            arms.append([count, 0])
        if tag == "if":
            blocks.append(["if", False])
        elif tag in SCOPE_OPEN:
            scopes.append([(here(), name, False) for name in _scoped_names(tag, rest)])
            blocks.append([tag, True])
        elif tag in ("elif", "else"):
            if blocks and blocks[-1][0] == "if":
                arms[-1][1] += 1
        elif tag == "empty":
            if blocks and blocks[-1] == ["for", True]:
                scopes.pop()
                blocks[-1][1] = False
                arms[-1][1] += 1
        elif tag in BLOCK_END:
            if blocks:
                opened, pushed = blocks.pop()
                if pushed and len(scopes) > 1:
                    scopes.pop()
                if opened in ("if", "for") and arms:
                    arms.pop()
        elif named := AS_NAME.search(rest):
            scopes[-1].append((here(), named.group(1), tag == "firstof"))
        else:
            continue
        marks.append((match.end(), _firstof_visible(scopes, here())))
    return marks


def firstof_bound_at(marks, position):
    """The firstof names in scope at `position`, from firstof_scopes."""
    index = bisect.bisect_right(marks, position, key=lambda mark: mark[0])
    return marks[index - 1][1] if index else frozenset()


def _colon_prop_values(attrs):
    """Yield ``(prop, value)`` for cotton ``:prop`` attributes.

    A name has to start with one colon. ``::class`` and ``x-bind:name``
    are Alpine bindings on the same tag.
    """
    for match in COTTON_ATTR.finditer(attrs):
        key = match.group(1)
        if not key.startswith(":") or key.startswith("::"):
            continue
        value = match.group(3)
        if value is None:
            value = match.group(4) or ""
        yield key[1:], value


def _is_prop_expression(value):
    """A cotton :prop is a dotted lookup or a literal cotton evaluates.

    ``ast.literal_eval`` is what django-cotton accepts for a constant,
    list, or dict. A filter, comparison, or negation is neither.
    """
    if not value or DOTTED_PATH.fullmatch(value):
        return False
    try:
        ast.literal_eval(value)
    except ValueError, SyntaxError:
        return True
    return False


def _blank_verbatim(text):
    """Spaces out a {% verbatim %} region, including a named closer.

    Django renders the inside as text, so a {% block %} there is not a
    block of the page. A closer must repeat the opening name. An unclosed
    region stays visible. Newlines stay put.
    """
    chars = None
    verbatim_end = None
    start = None
    for match in _DJANGO_TAG.finditer(text):
        content = match.group(0)[2:-2].strip()
        if verbatim_end is not None:
            if content != verbatim_end:
                continue
            if chars is None:
                chars = list(text)
            for index in range(start, match.end()):
                if chars[index] != "\n":
                    chars[index] = " "
            verbatim_end = None
            start = None
            continue
        if content[:9] in ("verbatim", "verbatim "):
            verbatim_end = "end" + content
            start = match.start()
    if chars is None:
        return text
    return "".join(chars)


def _without_block_tags(text):
    """Drop a {% block %} and its {% endblock %} so the rest can be judged.

    An {% endblock %} with no opening block stays, so the attribute-position
    check still sees that tag.
    """
    if BLOCK_TAG.search(text) is None:
        return text
    return ENDBLOCK_TAG.sub("", BLOCK_TAG.sub("", text))


def _block_attribute_message(rel, line, name):
    return (
        f"{rel}:{line}: <c-{name}> has a {{% block %}} inside an attribute. "
        "Cotton compiles that attribute as its own template, so a child "
        "template's block of the same name leaves the default in place, "
        "and an empty block renders nothing.\n"
        "    Fix: put the block in <c-slot>, outside the attribute."
    )


def _prop_expression_message(rel, line, name, prop, value):
    shown = " ".join(value.split())
    return (
        f'{rel}:{line}: <c-{name} :{prop}="{shown}"> is not a bare dotted path '
        "or a Python literal.\n"
        "    Cotton looks a name up and evaluates a constant, list, or dict. "
        "A filter (|), comparison, or not / and / or arrives empty, and the "
        "page still returns 200.\n"
        f'    Fix: compute it in the view and pass :{prop}="name", or '
        "render text without the colon "
        '(attr="{{ value }}").'
    )


def _firstof_message(rel, line, name, prop, value):
    root = value.split(".", 1)[0]
    return (
        f'{rel}:{line}: <c-{name} :{prop}="{value}"> names a {{% firstof %}} result. '
        f"firstof stores rendered text, so this prop is a string.\n"
        f"    An object (a dataclass, a form, a user) arrives with no attributes, "
        f"and the page still returns 200.\n"
        f"    Fix: repeat the whole component inside {{% if %}} branches and pass "
        f"each original dotted path to :{prop}. Use the firstof text only in an "
        f'attribute that takes text, without the colon, such as label="{{{{ {root} }}}}".'
    )


def declared_props(component, cotton_dirs):
    """Prop names declared in <c-vars> of cotton/<component>.html, or None if absent."""
    # Cotton maps hyphens to underscores. Search each root for a direct file
    # before its directory index, using cotton_dirs order for root precedence.
    rel = component.replace(".", "/").replace("-", "_")
    for base in cotton_dirs:
        for path in (base / f"{rel}.html", base / rel / "index.html"):
            if not path.is_file():
                continue
            # Ignore doc examples before searching for the first <c-vars> tag;
            # example declarations must not allow undeclared dynamic props.
            src = blank_comments(path.read_text(encoding="utf-8", errors="replace"))
            match = CVARS.search(src)
            if not match:
                return set()
            # Quoted defaults first: a bare word inside one is a value, not a
            # name — `class="a b"` declares class, not b.
            names = re.sub(r"\"[^\"]*\"|'[^']*'", '""', match.group(1))
            return set(VAR_NAME.findall(names))
    return None


def line_of(src, pos):
    return src.count("\n", 0, pos) + 1


# django-cotton 2.9 copies `{# #}` and `{% comment %}` back into
# `{% cotton:vars %}` after a `[^>]*` scan. The vars parser is not
# comment-aware, and an HTML comment is not removed first, so `>` ends
# the tag. A quote, apostrophe, or angle bracket in the comment drops
# later declarations and the component renders empty.
_CVARS_OPEN = "<c-vars"
# Same forms as the safe rule: a note ({% comment "..." %}) and a
# whitespace-control dash ({%- comment -%}). The tag does not cross a line.
_BLOCK_COMMENT_OPEN = re.compile(r"\{%-?\s*comment\b.*?%\}")
_BLOCK_COMMENT_CLOSE = re.compile(r"\{%-?\s*endcomment\b.*?%\}")


def _comment_char_phrase(found):
    parts = []
    if "'" in found:
        parts.append("an apostrophe")
    if '"' in found:
        parts.append("a quote")
    if "<" in found or ">" in found:
        parts.append("an angle bracket")
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return f"{', '.join(parts[:-1])}, and {parts[-1]}"


def _cvars_comment_message(rel, line, found):
    return (
        f"{rel}:{line}: comment inside <c-vars> contains {_comment_char_phrase(found)}.\n"
        "    django-cotton's tokenizer can swallow later declarations and "
        "render the component empty.\n"
        "    Fix: remove the quote, apostrophe, or angle bracket, or move "
        "the comment outside <c-vars>."
    )


def _flag_cvars_comment(src, start, end, rel, problems):
    found = {char for char in "'\"<>" if char in src[start:end]}
    if found:
        problems.append(_cvars_comment_message(rel, line_of(src, start), found))


def _cvars_boundary(src, index):
    return index >= len(src) or src[index] in " \t\r\n/>"


def _inline_comment_end(src, index):
    """Index after a one-line `{# #}`, or None. It does not cross a newline."""
    end = src.find("#}", index + 2)
    newline = src.find("\n", index + 2)
    if end < 0 or (newline >= 0 and newline < end):
        return None
    return end + 2


def _block_comment_end(src, start):
    """Index after the endcomment that closes a block, or the end of src.

    `{# #}` and `<!-- -->` are not that tag, even when they contain the
    letters `{% endcomment %}`.
    """
    index = start
    limit = len(src)
    while index < limit:
        django = src.find("{#", index)
        html = src.find("<!--", index)
        tag = src.find("{%", index)
        points = [point for point in (django, html, tag) if point >= 0]
        if not points:
            return limit
        index = min(points)
        if src.startswith("{#", index):
            inline = _inline_comment_end(src, index)
            index = inline if inline is not None else index + 2
            continue
        if src.startswith("<!--", index):
            end = src.find("-->", index + 4)
            index = limit if end < 0 else end + 3
            continue
        closer = _BLOCK_COMMENT_CLOSE.match(src, index)
        if closer and closer.start() == index:
            return closer.end()
        index += 2
    return limit


def _scan_cvars_comment(src, index, rel, problems):
    """Read one comment at index. Return the index after it."""
    if src.startswith("{#", index):
        inline = _inline_comment_end(src, index)
        if inline is None:
            return index + 2
        stop = inline
    elif src.startswith("<!--", index):
        end = src.find("-->", index + 4)
        stop = len(src) if end < 0 else end + 3
    else:
        opener = _BLOCK_COMMENT_OPEN.match(src, index)
        if opener is None or opener.start() != index:
            return index + 1
        stop = _block_comment_end(src, opener.end())
    _flag_cvars_comment(src, index, stop, rel, problems)
    return stop


def _scan_cvars(src, start, rel, problems):
    """Scan one ``<c-vars>`` tag. Quotes hide comments; comments hide ``>``."""
    index = start + len(_CVARS_OPEN)
    limit = len(src)
    while index < limit:
        if src.startswith(("{#", "<!--"), index) or (
            src.startswith("{%", index) and _BLOCK_COMMENT_OPEN.match(src, index)
        ):
            index = _scan_cvars_comment(src, index, rel, problems)
            continue
        char = src[index]
        if char in "\"'":
            end = src.find(char, index + 1)
            index = limit if end < 0 else end + 1
            continue
        if char == ">":
            return index + 1
        index += 1
    return limit


def _cvars_comment_problems(src, rel):
    """Comments inside ``<c-vars>`` whose text contains ``'``, ``"``, ``<``, or ``>``."""
    problems = []
    index = 0
    limit = len(src)
    while index < limit:
        django = src.find("{#", index)
        html = src.find("<!--", index)
        block = src.find("{%", index)
        tag = src.find(_CVARS_OPEN, index)
        points = [point for point in (django, html, block, tag) if point >= 0]
        if not points:
            break
        index = min(points)
        if src.startswith("{#", index):
            inline = _inline_comment_end(src, index)
            index = index + 2 if inline is None else inline
            continue
        if src.startswith("<!--", index):
            end = src.find("-->", index + 4)
            index = limit if end < 0 else end + 3
            continue
        opener = _BLOCK_COMMENT_OPEN.match(src, index)
        if opener and opener.start() == index:
            index = _block_comment_end(src, opener.end())
            continue
        if src.startswith(_CVARS_OPEN, index) and _cvars_boundary(
            src, index + len(_CVARS_OPEN)
        ):
            index = _scan_cvars(src, index, rel, problems)
            continue
        index += 1
    return problems


def _passes_through(declared, prop):
    """Does this prop land in {{ attrs }}? Unknown components count as yes."""
    return declared is None or (
        prop not in declared and prop.replace("-", "_") not in declared
    )


def _boolean_false_message(rel, line, name, prop, prefixed, passthrough):
    written = f':{prop}="False"' if prefixed else f'{prop}="False"'
    # A component that declares the prop consumes it itself, so its :attrs
    # land somewhere else (c-n26.toggle puts them on the wrapping label).
    fix = (
        f"omit the attribute, or pass :attrs with {{'{prop}': True}} or {{}}."
        if passthrough
        else "omit the attribute."
    )
    return (
        f"{rel}:{line}: <c-{name} {written}> still leaves the control {prop}.\n"
        "    HTML boolean attributes are live when present, and the string "
        "False is truthy in Django templates.\n"
        f"    Fix: {fix}"
    )


def _boolean_interpolated_message(rel, line, name, prop):
    return (
        f'{rel}:{line}: <c-{name} {prop}="{{{{ ... }}}}"> renders {prop} '
        "whatever the value is.\n"
        "    HTML boolean attributes are live when present, and the string "
        "False is truthy in Django templates.\n"
        f"    Fix: pass :attrs with {{'{prop}': True}} or {{}}, or pass a "
        f'declared prop as a bare dotted path (:{prop}="flag").'
    )


def _undeclared_boolean_message(rel, line, name, prop):
    return (
        f"{rel}:{line}: <c-{name} :{prop}=...> is not declared in that "
        f"component's <c-vars>, so it renders through {{{{ attrs }}}}.\n"
        "    HTML boolean attributes are live when present — "
        f':{prop}="False" still leaves the control {prop}.\n'
        f"    Fix: pass :attrs with a dict that includes "
        f"{{'{prop}': True}} only when true, or {{}}."
    )


def _default_dirs(root):
    return [
        root / "gyrinx" / "templates" / "cotton",
        root / "n26" / "core" / "templates" / "cotton",
    ]


def _suppressions(root, pre_existing):
    """Return ({(path, call): violation}, problems).

    ``pre_existing`` replaces the allow file. Tests pass a scratch table.
    """
    if pre_existing is not None:
        return pre_existing, []
    from rule_checks_allow import load_allow

    try:
        entries = load_allow(root, ID)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {}, [f"scripts/rule_checks/allow/{ID}.json: {exc}"]
    table = {}
    problems = []
    for entry in entries:
        if not str(entry.snippet).strip() or not str(entry.violation).strip():
            problems.append(
                f"scripts/rule_checks/allow/{ID}.json: {entry.path} needs a "
                "snippet and a violation"
            )
            continue
        key = (entry.path, " ".join(entry.snippet.split()))
        if key in table:
            problems.append(
                f"scripts/rule_checks/allow/{ID}.json: {entry.path} lists the "
                "same normalised call more than once"
            )
            continue
        table[key] = entry.violation
    return table, problems


def _as_finding(problem):
    from rule_checks_finding import Finding

    first, _, rest = problem.partition("\n")
    pieces = first.split(": ", 1)
    if len(pieces) != 2:
        return Finding(ID, "", None, problem, "error")
    loc, message = pieces
    if rest:
        message = f"{message}\n{rest}"
    path, sep, line = loc.rpartition(":")
    if sep and line.isdigit():
        return Finding(ID, path, int(line), message, "error")
    return Finding(ID, loc, None, message, "error")


def collect(root, *, template_roots=None, cotton_dirs=None, pre_existing=None):
    """Return one problem string per Cotton call-site violation under root."""
    root = pathlib.Path(root)
    if template_roots is None:
        template_roots = [root / "gyrinx", root / "n23", root / "n26"]
    if cotton_dirs is None:
        cotton_dirs = _default_dirs(root)
    suppressions, problems = _suppressions(root, pre_existing)
    used = set()
    cache = {}
    for path in sorted(p for base in template_roots for p in base.rglob("*.html")):
        # Test hosts deliberately contain invalid calls and may disappear
        # while parallel tests run.
        if "_cotton_test_host" in path.parts or path.name.startswith("_cotton_test"):
            continue
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            # A concurrently-created-and-deleted probe template (the component
            # test fixture writes one per test). Nothing to check.
            continue
        src = blank_comments(raw)
        rel = path.relative_to(root).as_posix()
        # Raw text: blank_comments removes {% comment %} before the call-site
        # scan, and that is the comment this check has to see.
        problems.extend(_cvars_comment_problems(raw, rel))
        firstof_marks = firstof_scopes(src)

        for match in TAG.finditer(src):
            name, attrs = match.group(1), match.group(2)
            line = line_of(src, match.start())
            unquoted = re.sub(r"\"[^\"]*\"|'[^']*'", "", attrs)
            # What this one call fails on; kept apart from the page's problems
            # until the call has been checked against its suppression.
            found = []

            # Template expressions in attribute position are emitted as raw source.
            # {% block %} is a separate finding: the quoted form is the same trap.
            unquoted_tags = _without_block_tags(unquoted)
            if "{%" in unquoted_tags or "{{" in unquoted_tags:
                found.append(
                    f"{rel}:{line}: template tag in attribute position inside "
                    f"<c-{name}> -- cotton emits the raw source and the attribute "
                    f"is lost.\n"
                    # Plain strings, not f-strings: the example contains {% %}.
                    "    Fix: move it inside a quoted value "
                    '(attr="{% if cond %}...{% endif %}" / attr="{{ value }}"), or '
                    'pass a declared prop as a BARE dotted path (:field="form.x") '
                    "-- an expression in a :prop resolves to nothing. Otherwise "
                    "leave the element raw HTML."
                )
            if BLOCK_TAG.search(_blank_verbatim(attrs)):
                found.append(_block_attribute_message(rel, line, name))

            # 2. HTML boolean False at a call site. `<c-vars :disabled="False">`
            # is a Python default; skip those. Bare `disabled` (no value) is
            # the documented always-off pattern for kit buttons.
            if name not in cache:
                cache[name] = declared_props(name, cotton_dirs)
            declared = cache[name]

            flagged_bool = set()
            if name != "vars":
                for bool_match in BOOLEAN_FALSE_COLON.finditer(attrs):
                    prop = bool_match.group(1)
                    flagged_bool.add(prop)
                    found.append(
                        _boolean_false_message(
                            rel, line, name, prop, True, _passes_through(declared, prop)
                        )
                    )
                for bool_match in BOOLEAN_FALSE_PLAIN.finditer(attrs):
                    prop = bool_match.group(1)
                    if prop in flagged_bool:
                        continue
                    flagged_bool.add(prop)
                    found.append(
                        _boolean_false_message(
                            rel,
                            line,
                            name,
                            prop,
                            False,
                            _passes_through(declared, prop),
                        )
                    )
                for bool_match in BOOLEAN_INTERPOLATED.finditer(attrs):
                    prop = bool_match.group(1)
                    if prop in flagged_bool:
                        continue
                    # A component that declares the prop decides what the
                    # value means (c-ui.switch reads "true"/"false"), and a
                    # kit component outside our roots cannot be checked.
                    if declared is None or not _passes_through(declared, prop):
                        continue
                    flagged_bool.add(prop)
                    found.append(_boolean_interpolated_message(rel, line, name, prop))

            # 3. dynamic attr that the component does not declare
            if declared is not None:
                for prop in DYN_ATTR.findall(attrs):
                    if prop in PROXY_ATTRS:
                        continue
                    if prop.replace("-", "_") not in declared and prop not in declared:
                        canon = prop.replace("-", "_")
                        if (
                            canon in BOOLEAN_HTML_ATTRS or prop in BOOLEAN_HTML_ATTRS
                        ) and prop not in flagged_bool:
                            found.append(
                                _undeclared_boolean_message(rel, line, name, prop)
                            )
                        elif prop not in flagged_bool:
                            found.append(
                                f"{rel}:{line}: <c-{name} :{prop}=...> is not declared in that "
                                f"component's <c-vars>, so it renders through {{{{ attrs }}}}, which "
                                f"is NOT html-escaped.\n"
                                f'    Fix: use {prop}="{{{{ value }}}}" (autoescaped), or declare '
                                f"the prop in <c-vars>."
                            )

            # 4. an object prop (BoundField / Form) passed without the colon,
            #    or not passed at all.
            prop = OBJECT_PROPS.get(name)
            if prop is not None:
                if re.search(rf"(?:^|\s){prop}=", attrs):
                    found.append(
                        f'{rel}:{line}: <c-{name} {prop}="…"> needs the COLON: '
                        f':{prop}="…". Without it the value stringifies to rendered '
                        f"HTML, every attribute lookup resolves to nothing, and the "
                        f"label, help text and ERRORS are silently dropped (#2001)."
                    )
                elif not re.search(rf"(?:^|\s):{prop}=", attrs):
                    found.append(
                        f'{rel}:{line}: <c-{name}> is missing :{prop}="…". The '
                        f"<c-vars> default shadows any ambient `{prop}` from an "
                        f"enclosing loop, so this renders an EMPTY wrapper and the "
                        f"form ships with the control missing."
                    )

            # 5. a :prop whose value is a {% firstof … as name %} result.
            # The name looks like a bare path. It is rendered text.
            bound = firstof_bound_at(firstof_marks, match.start())
            if bound:
                for prop, value in COLON_PROP.findall(attrs):
                    if DOTTED_PATH.fullmatch(value) and value.split(".", 1)[0] in bound:
                        found.append(_firstof_message(rel, line, name, prop, value))

            # 6. a :prop that Cotton cannot look up. <c-vars> holds a Python
            # default, including `not` and dict literals.
            if name != "vars":
                for prop, value in _colon_prop_values(attrs):
                    # A {% block %} in the value is its own finding. Judge
                    # the text outside that tag. Other values keep their
                    # surrounding whitespace: Cotton looks up the raw string,
                    # so " fighter.name " arrives empty.
                    checked = value
                    visible = _blank_verbatim(value)
                    if BLOCK_TAG.search(visible):
                        checked = _without_block_tags(visible).strip()
                    if _is_prop_expression(checked):
                        found.append(
                            _prop_expression_message(rel, line, name, prop, value)
                        )

            # 7. a search control with no accessible name
            if name in NEEDS_LABEL and not re.search(r"(?:^|\s):?label=", attrs):
                found.append(
                    f'{rel}:{line}: <c-{name}> needs label="…" — the specific '
                    f'accessible name ("Search campaigns"), not the generic '
                    f"placeholder. It falls back to the placeholder so a bar is "
                    f"never nameless, but the fallback is not how a call site ships."
                )

            if found:
                key = (rel, " ".join(match.group(0).split()))
                expected = suppressions.get(key)
                if expected is not None and any(expected in f for f in found):
                    used.add(key)
                # The entry covers the one violation it names; anything else
                # the same call fails on is as new as it would be anywhere.
                problems.extend(
                    f for f in found if expected is None or expected not in f
                )

    # Require suppressions to match a current failing call exactly.
    for rel, call in sorted(set(suppressions) - used):
        problems.append(
            f"{rel}: suppression entry no longer matches a failing call "
            f"({call[:60]}...). Delete the entry, or re-pin it to the call's "
            f"current source if the call is still knowingly wrong."
        )
    return problems


def run(root: pathlib.Path) -> list:
    """Return one Finding per Cotton call-site violation."""
    return [_as_finding(problem) for problem in collect(root)]
