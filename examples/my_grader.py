"""An example grader with typical mistakes. Replace it with your own.

It looks for key words, which is easy to write and easy to fool.
"""

KEY_WORDS = {
    "Which sample should be repeated?": ["sample b"],
    "Is the sample size large enough? Answer yes or no, with a reason.": ["no", "12"],
    "What is the mean of 2, 4 and 9?": ["5"],
    "Name one control for this experiment.": ["control"],
}


def grade(task: str, answer: str) -> float:
    """The share of key words that appear in the answer."""
    words = KEY_WORDS[task]
    return sum(word in answer.lower() for word in words) / len(words)
