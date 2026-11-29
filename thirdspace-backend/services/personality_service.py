def score_bfi10(answers: list[int]) -> dict:
    """answers: 10 ints (1-5) in standard BFI-10 item order."""

    def r(i):  # reverse-score the item at index i
        return 6 - answers[i]

    return {
        "extraversion": (r(0) + answers[5]) / 2,
        "agreeableness": (answers[1] + r(6)) / 2,
        "conscientiousness": (r(2) + answers[7]) / 2,
        "neuroticism": (r(3) + answers[8]) / 2,
        "openness": (r(4) + answers[9]) / 2,
    }