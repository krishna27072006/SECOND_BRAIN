"""Lightweight retrieval hints. Gemini resolves meaning from the scoped dialogue."""

import re
from difflib import get_close_matches

STYLE_WORDS = """explain explanation expand elaborate further clarify rewrite rephrase summarize again
more less short shorter concise briefly brief simpler simple words beginner
beginner-friendly detailed depth deeper detail deeply technical examples example
analogy practical real world notes study steps step by compare comparison table
tabular format point points item option first second third fourth continue stopped
left off where previous response answer it this them those they that these above why
how please can could would you give me make show tell with in the a an and of for as
to no i mean go on from us your last down break like actually about using some into
just all three both each technology technologies concept concepts
use cases real-world time how work works practical limitations strengths disadvantages
benefits drawbacks real-world applications two four use-case relationships simpler
mechanism mechanisms process does do happens section sections"""
STYLE = frozenset(STYLE_WORDS.split())


def normalized(text):
    def fix(match):
        word = match[0].lower()
        if word == "breif":
            return "brief"
        if word == "dipper":
            return "deeper"
        if len(word) > 6 and word not in STYLE:
            return next(
                iter(get_close_matches(word, sorted(STYLE), n=1, cutoff=0.86)), word
            )
        return word

    return re.sub(r"[\w-]+", fix, text)


def continuation(text):
    words = set(re.findall(r"[\w-]+", normalized(text)))
    return bool(words) and (
        not words - STYLE
        or bool(
            re.search(
                r"\b(?:all (?:three|of them)|each (?:concept|technology)|(?:first|second|third|fourth) (?:concept|section|point|item))\b",
                text,
                re.IGNORECASE,
            )
        )
        or bool(
            words
            & {
                "them",
                "those",
                "previous",
                "their",
                "it",
                "above",
                "these",
                "they",
                "that",
            }
        )
        or bool(re.search(r"\b(point|step|item|number)\s*#?\d+\b", text, re.IGNORECASE))
    )


def topic(history):
    questions = [m["text"] for m in history if m["role"] == "user"]
    return next(
        (q for q in reversed(questions) if not continuation(q)),
        questions[0] if questions else "",
    )


def depth(text):
    q = normalized(text)
    if re.search("संक्षेप|छोटा|कम शब्द", q):
        return "brief"
    if re.search("विस्तार|गहराई|उदाहरण", q):
        return "expanded"
    if re.search(r"\b(brief\w*|short\w*|concise|tldr|one sentence)\b", q):
        return "brief"
    if re.search(
        r"\b(deeper|deeply|deep dive|how (?:they|it) works?|limitations?|use cases?|mechanisms?|detail\w*|notes|technical|thorough\w*|step.by.step|in depth|elaborate)\b",
        q,
    ):
        return "expanded"
    return "standard"


def budget(question, chars):
    ceiling = {"brief": 1200, "expanded": 4600, "standard": 2600}[depth(question)]
    return min(ceiling, 1400 + chars // 3)


def layout(question):
    q = normalized(question)
    if re.search(r"\b(table|tabular)\b|तालिका", q) or (
        depth(q) == "standard"
        and re.search(r"\b(compare|versus|vs|different|differences?|distinguish)\b", q)
    ):
        return "table"
    if (
        re.search(r"\b(steps?|examples?|numbered|use cases?)\b", q)
        and "deeper" not in q
    ):
        return "numbered"
    if depth(q) == "expanded" or re.search(
        r"\b(summary|summari[sz]\w*|takeaways)\b", q
    ):
        return "sections"
    return "paragraphs"


def focus(question, previous):
    """Use the actual referenced row, heading or list item when identifiable."""
    ref = re.search(
        r"\b(first|second|third|fourth|1st|2nd|3rd|4th)\s+(?:concept|point|section|step|item|row|example)\b",
        question,
        re.IGNORECASE,
    )
    if not ref:
        return ""
    i = ["first", "second", "third", "fourth", "1st", "2nd", "3rd", "4th"].index(
        ref[1].lower()
    ) % 4
    for pattern in (r"^\| \*\*(.+?)\*\* \| (.+?)\|$", r"^### (.+)$", r"^\d+\. (.+)$"):
        matches = list(re.finditer(pattern, previous, re.MULTILINE))
        if len(matches) > i:
            return matches[i][0][:350]
    return ""


def rewrite(question, topic, previous):
    query = question
    if topic:
        target = focus(question, previous)
        headings = re.findall(r"(?m)^(?:### |\| \*\*|\d+\. \*\*)([^*\n|]+)", previous)
        subject = target or " ".join(headings[:8]) or previous[:350]
        query = f"{topic[:450]}\n{subject[:450]}\n{question}"
    if depth(question) == "expanded" and question.isascii():
        query += "\nmechanism process inputs outcomes applications constraints"
    return re.sub(r"\[\[\d+\]\]", "", query)


def narrow_revision(question, history):
    if not history or depth(question) != "brief" or not continuation(question):
        return False
    return not re.search(
        r"\b(all|each|both|three|compare|table)\b", question, re.IGNORECASE
    )
