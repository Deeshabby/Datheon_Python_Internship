# Support Chatbot

A rule-based customer support assistant that answers questions from an FAQ dataset (`sample_faq.json`) using regular expressions and keyword matching.

## Features

- Loads greetings and FAQs from JSON, with clear errors for a missing or broken file
- Normalizes input: lowercase, trimmed whitespace, punctuation removed
- Regex patterns and keyword scoring per intent (hours, project submission, certificates)
- Multi-intent: "hi, how do I submit my project and when will I get my certificate?" answers both
- Confidence levels: answers when sure, asks "Did you mean...?" when unsure, falls back otherwise
- Conversation states: greeting → chatting → confirming → exit
- After two misses in a row, lists everything it can help with
- Small talk: thanks, help, "how are you"
- Exits cleanly on `bye`, `exit`, `quit`, or Ctrl+C
- New FAQs added to the JSON work automatically, matched on their question's keywords

## Usage

```bash
python chatbot.py
python chatbot.py --data other_faq.json
```

## Example

```
You: hi, how do I submit my project and when will I get my certificate?
Datheon Assistant: Hi again!
You can submit your public GitHub repository link through your Student Workspace.
Certificates are reviewed and issued within 3-5 business days after your code review.

You: receive
Datheon Assistant: Did you mean when you'll receive your certificate? (yes/no)

You: what's the price of pizza
Datheon Assistant: Sorry, I don't have an answer for that. Could you rephrase it?

You: bye
Datheon Assistant: Goodbye! Good luck with your internship.
```

Requires Python 3 (standard library only).
