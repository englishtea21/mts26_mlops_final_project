def decide(score: float, threshold: float) -> str:
    if not (0 <= score <= 1 and 0 <= threshold <= 1):
        raise ValueError("Expected probabilities between zero and one")
    return "BLOCK" if score >= threshold else "ALLOW"
