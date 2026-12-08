#!/usr/bin/env python3
"""
chatbot.py - Rule-based customer support assistant.

Answers questions from an FAQ dataset (sample_faq.json) using regular
expressions and keyword scoring. Features:
  * input normalization (lowercase, whitespace, punctuation)
  * multi-intent matching ("hi, what are your hours and when do I get my certificate?")
  * confidence levels: answer / "did you mean...?" / fallback
  * conversation states: GREETING -> CHATTING -> CONFIRMING -> EXIT
  * clean exits with 'bye', 'exit', 'quit' (or Ctrl+C)

Usage:
    python chatbot.py                      # uses sample_faq.json next to this file
    python chatbot.py --data other_faq.json
"""

import argparse
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA = os.path.join(HERE, "sample_faq.json")
BOT_NAME = "Datheon Assistant"

# Confidence thresholds (scores run from 0.0 to 1.0)
ANSWER_THRESHOLD = 0.6    # at or above: answer directly
CLARIFY_THRESHOLD = 0.3   # between the two: ask "did you mean...?"

STOPWORDS = {
    "a", "an", "the", "is", "are", "am", "do", "does", "did", "i", "you", "your",
    "my", "me", "we", "our", "to", "of", "in", "on", "for", "and", "or", "what",
    "when", "where", "how", "can", "will", "be", "it", "this", "that", "with",
    "please", "pls", "about", "tell", "there", "any", "get", "have", "has",
}

EXIT_PATTERN = re.compile(r"^(bye|goodbye|exit|quit|q|see ya|see you|later)\b")
YES_PATTERN = re.compile(r"^(y|yes|yeah|yep|yup|sure|correct|right|ok|okay)\b")
NO_PATTERN = re.compile(r"^(n|no|nope|nah|not really)\b")

# Hand-written rules for the known FAQ topics. `faq_contains` links a rule to
# the FAQ whose question contains that text, so answers always come from the JSON.
INTENT_RULES = [
    {
        "name": "hours",
        "topic": "our hours of operation",
        "faq_contains": "hours",
        "patterns": [
            r"\b(open|opening|close|closing)\b",
            r"\b(business|working|office|operating|operation)\s+hours?\b",
            r"\bwhat time\b",
            r"\bhours?\b",
            r"\b(available|availability)\b.*\b(when|time|days?)\b",
            r"\b(weekends?|saturday|sunday|monday|friday)\b",
        ],
        "keywords": {"hours", "open", "close", "time", "schedule", "timing",
                     "available", "operation", "days", "weekend"},
    },
    {
        "name": "submission",
        "topic": "submitting your internship project",
        "faq_contains": "submit",
        "patterns": [
            r"\b(submit|submission|submitting|upload|hand in|turn in)\b",
            r"\b(github|repo|repository)\b.*\b(link|send|share|where)\b",
            r"\bstudent workspace\b",
        ],
        "keywords": {"submit", "submission", "project", "github", "repo",
                     "repository", "upload", "workspace", "link", "deliver"},
    },
    {
        "name": "certificate",
        "topic": "when you'll receive your certificate",
        "faq_contains": "certificate",
        "patterns": [
            r"\bcertificat(e|es|ion)\b",
            r"\bcert\b",
            r"\breview\b.*\b(long|when|time)\b",
            r"\b(how long|when)\b.*\breview\b",
        ],
        "keywords": {"certificate", "cert", "certification", "receive",
                     "issued", "issue", "review", "completion"},
    },
]

SMALL_TALK = {
    "thanks": (re.compile(r"\b(thanks|thank you|thx|ty|appreciate)\b"),
               ["You're welcome!", "Happy to help!", "Anytime!"]),
    "help": (re.compile(r"^(help|menu|options|topics|what can you do)\b|\bwhat can you (do|help)\b"),
             None),  # answered with the topic list
    "how_are_you": (re.compile(r"\bhow are you\b|\bhow('s| is) it going\b"),
                    ["I'm doing great, thanks for asking! How can I help you today?"]),
}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def load_dataset(path):
    """Load and validate the FAQ JSON. Raises ValueError with a clear message."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValueError(f"FAQ file not found: {path}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"FAQ file is not valid JSON ({exc.msg}, line {exc.lineno})")

    faqs = [f for f in data.get("faqs", [])
            if isinstance(f, dict) and f.get("question") and f.get("answer")]
    if not faqs:
        raise ValueError("FAQ file has no usable entries under 'faqs'")
    greetings = [g.lower() for g in data.get("greetings", []) if isinstance(g, str)]
    return greetings or ["hello", "hi", "hey"], faqs


# ---------------------------------------------------------------------------
# Text processing
# ---------------------------------------------------------------------------
def normalize(text):
    """Lowercase, drop punctuation (keep apostrophes), collapse whitespace."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def keywords_of(text):
    """Meaningful words in a piece of text, with a light plural/suffix trim."""
    words = set()
    for word in re.findall(r"[a-z0-9']+", text.lower()):
        if word in STOPWORDS or len(word) < 3:
            continue
        words.add(word)
        if word.endswith("s") and len(word) > 4:
            words.add(word[:-1])  # "certificates" -> "certificate"
    return words


# ---------------------------------------------------------------------------
# Intents
# ---------------------------------------------------------------------------
class Intent:
    def __init__(self, name, topic, answer, patterns=(), keywords=()):
        self.name = name
        self.topic = topic
        self.answer = answer
        self.patterns = [re.compile(p) for p in patterns]
        self.keywords = set(keywords)

    def score(self, text, words):
        """Confidence 0..1 that `text` is asking about this intent."""
        if any(p.search(text) for p in self.patterns):
            return 1.0
        if not self.keywords:
            return 0.0
        hits = len(words & self.keywords)
        # Two keyword hits is strong evidence; one is a hint
        return min(hits / 2, 1.0) * 0.9


def build_intents(faqs):
    """Turn FAQ entries into intents, attaching hand-written rules where they fit."""
    intents = []
    used = set()
    for rule in INTENT_RULES:
        for i, faq in enumerate(faqs):
            if i not in used and rule["faq_contains"] in faq["question"].lower():
                intents.append(Intent(rule["name"], rule["topic"], faq["answer"],
                                      rule["patterns"],
                                      rule["keywords"] | keywords_of(faq["question"])))
                used.add(i)
                break
    # Any extra FAQs added to the JSON later still work, via keywords from the question
    for i, faq in enumerate(faqs):
        if i not in used:
            topic = faq["question"].rstrip("?").strip()
            intents.append(Intent(f"faq_{i}", topic[0].lower() + topic[1:],
                                  faq["answer"], keywords=keywords_of(faq["question"])))
    return intents


# ---------------------------------------------------------------------------
# The bot
# ---------------------------------------------------------------------------
class SupportBot:
    GREETING, CHATTING, CONFIRMING, EXIT = "GREETING", "CHATTING", "CONFIRMING", "EXIT"

    def __init__(self, greetings, faqs):
        self.greeting_re = re.compile(
            r"^(" + "|".join(re.escape(g) for g in sorted(greetings, key=len, reverse=True))
            + r")\b")
        self.intents = build_intents(faqs)
        self.state = self.GREETING
        self.pending = None        # intent awaiting yes/no confirmation
        self.misses = 0            # consecutive fallbacks

    # -- helpers -------------------------------------------------------------
    def topic_list(self):
        return "\n".join(f"  - {intent.topic}" for intent in self.intents)

    def welcome(self):
        return (f"Hi! I'm {BOT_NAME}. I can help with:\n{self.topic_list()}\n"
                "Ask me a question, or type 'bye' to leave.")

    def rank(self, text):
        words = keywords_of(text)
        scored = [(intent.score(text, words), intent) for intent in self.intents]
        return sorted([s for s in scored if s[0] > 0], key=lambda s: -s[0])

    # -- main entry point ----------------------------------------------------
    def respond(self, raw):
        """Return the bot's reply to one line of user input."""
        text = normalize(raw)

        if not text:
            return "Sorry, I didn't catch that. What would you like to know?"

        if EXIT_PATTERN.match(text):
            self.state = self.EXIT
            return "Goodbye! Good luck with your internship."

        # Waiting on a "did you mean...?" answer
        if self.state == self.CONFIRMING:
            intent, self.pending = self.pending, None
            self.state = self.CHATTING
            if YES_PATTERN.match(text):
                self.misses = 0
                return intent.answer + "\nAnything else?"
            if NO_PATTERN.match(text):
                return f"No problem. Could you rephrase? I can help with:\n{self.topic_list()}"
            # Not a yes/no: treat it as a fresh question

        replies = []

        greeted = bool(self.greeting_re.match(text))
        if greeted:
            replies.append("Hello! " if self.state == self.GREETING else "Hi again! ")
        self.state = self.CHATTING

        for name, (pattern, answers) in SMALL_TALK.items():
            if pattern.search(text):
                if name == "help":
                    replies.append(f"I can help with:\n{self.topic_list()}")
                else:
                    replies.append(random.choice(answers))
                self.misses = 0

        ranked = self.rank(text)
        confident = [intent for score, intent in ranked if score >= ANSWER_THRESHOLD]

        if confident:  # one or more intents matched clearly
            self.misses = 0
            replies.extend(intent.answer for intent in confident)
            return "\n".join(r.strip() for r in replies)

        if replies:  # greeting / thanks / help only
            if greeted and len(replies) == 1:
                replies[0] += "How can I help you today?"
            return "\n".join(r.strip() for r in replies)

        if ranked and ranked[0][0] >= CLARIFY_THRESHOLD:
            self.pending = ranked[0][1]
            self.state = self.CONFIRMING
            return f"Did you mean {self.pending.topic}? (yes/no)"

        # Fallback
        self.misses += 1
        if self.misses >= 2:
            self.misses = 0
            return ("I'm still not sure how to help with that. Here's what I can answer:\n"
                    f"{self.topic_list()}\nFor anything else, please contact the support team.")
        return "Sorry, I don't have an answer for that. Could you rephrase it?"


# ---------------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(description="Rule-based support chatbot.")
    parser.add_argument("--data", default=DEFAULT_DATA, help="path to FAQ JSON file")
    args = parser.parse_args(argv)

    try:
        greetings, faqs = load_dataset(args.data)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    bot = SupportBot(greetings, faqs)
    print(f"{BOT_NAME}: {bot.welcome()}\n")

    while bot.state != bot.EXIT:
        try:
            user = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print(f"\n{BOT_NAME}: Goodbye!")
            break
        print(f"{BOT_NAME}: {bot.respond(user)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
