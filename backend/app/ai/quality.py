"""Low-cost instruction checks and conservative citation guards."""

import re

GUIDE = """First answer the specific question. For technical depth explain a causal chain with a worked input, intermediate step and outcome, then a boundary case. Use the prior turn to find what is still unexplained. Skip the recap. If asked for examples, include a concrete worked example, using the actual inputs and outputs in evidence. Label invented applications Illustrative. Do not turn a possible outcome into a certainty or assume all variants have the same components. Distinguish an external lookup from weighting information already available to a model. Preserve dates, populations, amounts, eligibility and uncertainty exactly. Never turn a scoped rule into a universal claim. Place each claim beside evidence that supports that precise claim, including technical details and every number. Split points with different support. If a requested detail is missing say so rather than filling it in. Follow safe formatting and learning preferences in personal_context unless the question overrides them. When a bullet count is requested use that many separate Markdown bullet lines without framing prose."""


def requirements(payload):
    q = payload["question"].lower()
    needs = set()
    if re.search(r"\bexamples?\b|उदाहरण", q) and not re.search(
        r"\b(no|without|skip) (?:any )?examples?", q
    ):
        needs.add("example")
    if re.search(r"\b(compare|versus|vs|contrast|differences?)\b|अंतर", q):
        needs.add("comparison")
    if re.search(r"\bin hindi\b|हिंदी में", q):
        needs.add("Hindi")
    elif re.search(r"\bin english\b|अंग्रेज़ी में", q):
        needs.add("English")
    if payload["depth"] in {"expanded", "comprehensive"}:
        needs.add("mechanism")
    count = bullet_count(q)
    if not count and not re.search(
        r"paragraph|table|sentence|bullet|instead|brief|ignore|format|numbered|list", q
    ):
        for m in payload.get("personal_context", []):
            if m["category"] == "Preference" and (
                count := bullet_count(m["value"].lower())
            ):
                break
    if count:
        needs.add(f"{count} bullets")
    return needs


def bullet_count(text):
    match = re.search(r"\b(two|three|four|five|[2-5])[- ]bullet", text)
    if not match or re.search(r"\b(?:no|avoid|never|without|not|don't)\b", text):
        return 0
    return (
        int(match[1])
        if match[1].isdigit()
        else ("two", "three", "four", "five").index(match[1]) + 2
    )


def missing(needs, text):
    rules = {
        "example": r"example|illustrat|instance|such as|consider|suppose|उदाहरण|जैसे",
        "comparison": r"\b(both|while|whereas|unlike|instead|but|contrast|compared|however|versus)\b|\||जबकि|अंतर",
        "Hindi": r"[\u0900-\u097F]{2,}",
        "English": r"[a-z]+ [a-z]+",
        "mechanism": r"\S+(?:\s+\S+){34}",
        **{
            f"{n} bullets": rf"\A(?:[-*•] [^\n]+\n+){{{n - 1}}}[-*•] [^\n]+\Z"
            for n in range(2, 6)
        },
    }
    return sorted(
        n for n in needs if not re.search(rules[n], text.strip(), re.IGNORECASE)
    )


def bullets(data, needs):
    blocks = data.get("blocks", [])
    if f"{len(blocks)} bullets" in needs and all(
        isinstance(b.get("answer"), str)
        and "\n" not in b["answer"]
        and not b["answer"].startswith(("- ", "* ", "• "))
        for b in blocks
    ):
        data["blocks"] = [
            {
                **b,
                "label": "",
                "answer": "- " + re.sub(r"</?(?:ul|li)>", " ", b["answer"]).strip(),
            }
            for b in blocks
        ]
    return data


def supported(text, quotes):
    # Check literal amounts, dates and verbatim quotations, not numeric list markers.
    evidence = " ".join(quotes).casefold()
    clean = re.sub(r"(?m)^\s*\d+[.)]\s+", "", text.casefold())
    if re.search(r"\bpays? nothing\b", evidence):
        clean = re.sub(r"\bpays? 0 credits?\b", "pays nothing", clean)
    for value in re.findall(
        r"(?<![\w.])\d+(?:\.\d+)?(?:%|(?=\s+(?:credits?|seconds?|days?|hours?|kg|ms)\b))|(?<!\w)(?:19|20)\d\d\b",
        clean,
    ):
        if not re.search(r"(?<![\w.])" + re.escape(value) + r"(?!\d|\.\d)", evidence):
            return False
    for quote in re.findall(r'[“"]([^“”"\n]{30,})[”"]', clean):
        if " ".join(quote.split()) not in evidence:
            return False
    return True


def abstention(blocks):
    """A lone statement about absent evidence is not a sourced factual answer."""
    if len(blocks) != 1:
        return False
    answer = blocks[0].get("answer", "").strip()
    return bool(
        re.fullmatch(
            r"(?:the |these )?(?:provided |selected |available |supplied |retrieved )?(?:documents?|sources?|excerpts?|passages?|material|notes?|context|information|evidence|texts?) (?:do|does|did) not (?:provide|contain|specify|mention|include|state|give|indicate|cover|list|disclose|address) [^.!?;]+[.!]?",
            answer,
            re.IGNORECASE,
        )
    ) and not re.search(r"\b(?:but|however|although|whereas)\b", answer, re.IGNORECASE)


def scope_claims(text, quotes):
    """Narrow English architecture assertions without editing code or source quotations."""
    if any(marker in text for marker in ("|", "\n", "`", "$", "[[")):
        return text
    sentences = re.split(r"(?<=[.!?]) +", text)
    kept = []
    for sentence in sentences:
        match = re.search(
            r"\b(causal mask|cross-attention|self-attention)\b", sentence, re.IGNORECASE
        )
        if not match:
            kept.append(sentence)
            continue
        before = sentence[: match.start()]
        name = re.search(
            r"\b(?:like|such as|model) ([A-Z][\w-]+),? (?:uses|relies|depends|requires)",
            before,
        )
        exclusive = re.search(
            r"\b(?:relies solely|exclusively uses|only uses)\b", before
        )
        if name and not any(
            name[1] in q and match[1].lower() in q.lower() for q in quotes
        ):
            kept.append(
                f"The excerpts do not establish whether {name[1]} uses {'a ' if match[1].lower() == 'causal mask' else ''}{match[1].lower()}."
            )
        elif exclusive and not any(exclusive[0].lower() in q.lower() for q in quotes):
            kept.append(
                f"The excerpts do not establish exclusive reliance on {match[1].lower()}."
            )
        else:
            kept.append(sentence)
    return " ".join(kept)
