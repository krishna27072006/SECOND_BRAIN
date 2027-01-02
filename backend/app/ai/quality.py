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
    if not re.search(
        r"paragraph|table|sentence|bullet|instead|brief|ignore|format|numbered|list", q
    ):
        for m in payload.get("personal_context", []):
            if m["category"] == "Preference" and re.search(
                r"exactly (two|2) bullet", m["value"], re.IGNORECASE
            ):
                needs.add("two bullets")
    return needs


def missing(needs, text):
    rules = {
        "example": r"example|illustrat|instance|such as|consider|suppose|उदाहरण|जैसे",
        "comparison": r"\b(both|while|whereas|unlike|instead|but|contrast|compared|however|versus)\b|\||जबकि|अंतर",
        "Hindi": r"[\u0900-\u097F]{2,}",
        "English": r"[a-z]+ [a-z]+",
        "mechanism": r"\S+(?:\s+\S+){34}",
        "two bullets": r"\A[-*•] [^\n]+\n+[-*•] [^\n]+\Z",
    }
    return sorted(
        n for n in needs if not re.search(rules[n], text.strip(), re.IGNORECASE)
    )


def bullets(data, needs):
    blocks = data.get("blocks", [])
    if (
        "two bullets" in needs
        and len(blocks) == 2
        and all(
            isinstance(b.get("answer"), str)
            and "\n" not in b["answer"]
            and not b["answer"].startswith(("- ", "* ", "• "))
            for b in blocks
        )
    ):
        data["blocks"] = [
            {**b, "label": "", "answer": "- " + b["answer"]} for b in blocks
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
