from .domain import Claim, FactCheck, Verdict


def check_facts(text: str) -> FactCheck:
    claim = Claim(
        text=text,
        verdict=Verdict.AMBER,
        reason="Placeholder: no evidence has been checked.",
        suggested_rewrite="",
        sources=(),
    )
    return FactCheck(claims=(claim,))
