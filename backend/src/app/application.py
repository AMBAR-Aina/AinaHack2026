from collections.abc import Callable

from .domain import FactCheck, FactCheckError


def check_facts(text: str, fact_checker: Callable[[str], FactCheck]) -> FactCheck:
    result = fact_checker(text)
    if any(claim.text not in text for claim in result.claims):
        raise FactCheckError("The fact checker returned a claim not quoted from the input.")
    return result
