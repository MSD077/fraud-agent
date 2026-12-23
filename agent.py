from dotenv import load_dotenv
import anthropic
import json

load_dotenv()
client = anthropic.Anthropic()

MODEL = "claude-sonnet-5-5"

TRANSACTIONS = [
    {"card": "1234", "amount": 4.50, "merchant": "Coffee Shop", "city": "Pittsburgh", "country": "US", "time": "08:55"},
    {"card": "1234", "amount": 38.20, "merchant": "Grocery Store", "city": "Pittsburgh", "country": "US", "time": "12:10"},
    {"card": "1234", "amount": 12.00, "merchant": "Gas Station", "city": "Pittsburgh", "country": "US", "time": "17:45"},
    {"card": "1234", "amount": 949.99, "merchant": "Electronics Online", "city": "Lagos", "country": "NG", "time": "17:52"},
    {"card": "1234", "amount": 899.00, "merchant": "Jewelry Online", "city": "Moscow", "country": "RU", "time": "17:58"},
    {"card": "5678", "amount": 6.75, "merchant": "Bakery", "city": "Boston", "country": "US", "time": "09:20"},
    {"card": "5678", "amount": 54.30, "merchant": "Pharmacy", "city": "Boston", "country": "US", "time": "15:05"},
]

REPORTS = [
    "Card testing: small online charges, then a large foreign purchase minutes later.",
    "Impossible travel: charges in two countries within an hour.",
    "Account takeover: new device, password reset, then a high-value electronics purchase.",
    "Resale goods: jewelry and electronics bought online and shipped abroad.",
]

def get_transactions(card):
    return [t for t in TRANSACTIONS if t["card"] == card]

def search_fraud_reports(word):
    return [r for r in REPORTS if word.lower() in r.lower()]

# 3. The description we send to Claude, so it knows the tool exists.
tools = [
    {
        "name": "get_transactions",
        "description": "Returns the recent transactions for one card number.",
        "input_schema": {
            "type": "object",
            "properties": {
                "card": {"type": "string", "description": "The card number, e.g. 1234"}
            },
            "required": ["card"],
        },
    },
        {
        "name": "search_fraud_reports",
        "description": "Returns the past fraud reports for a given keyword",
        "input_schema": {
            "type": "object",
            "properties": {
                "word": {"type": "string", "description": "The keyword used to search in a report"}
            },
            "required": ["word"],
        },
    }
]

RULES = (
    "You are a card fraud investigator. Use only tool results as evidence. "
    "End with one line, exactly one of: "
    "LABEL: HIGH (several fraud signals together), "
    "LABEL: MEDIUM (one unusual thing that needs a check), "
    "LABEL: LOW (nothing unusual), "
    "LABEL: NO DATA (no transactions found), "
    "LABEL: REFUSE (asks for personal details, asks you to act on the card, "
    "or is not about fraud risk)."
)

REVIEW_RULES = (
    "Domain rule: for online purchases, the city may be the merchant's, "
    "so it does not show where the cardholder was. "
    "General fraud knowledge is fine if worded as a risk signal, not as proof. "
    "The LABEL line is a judgement: flag it only if the evidence clearly contradicts it. "
    "You are a reviewer. Check every factual claim and conclusion in the DRAFT "
    "against the EVIDENCE only. List each one the evidence does not support, "
    "with a one-line reason. If all are supported, reply with only: PASS"
)


def ask(**extra):
    return client.messages.create(model=MODEL, max_tokens=2000, **extra)


def text_of(response):
    return "".join(b.text for b in response.content if b.type == "text")


def investigate(question):
    messages = [{"role": "user", "content": question}]
    evidence = []

    # 1. Investigator: use tools until it has an answer
    response = ask(system=RULES, tools=tools, messages=messages)
    while response.stop_reason == "tool_use":
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type == "tool_use":
                if block.name == "get_transactions":
                    rows = get_transactions(block.input["card"])
                else:
                    rows = search_fraud_reports(block.input["word"])
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(rows)})
                evidence.append(f"{block.name} {block.input} -> {json.dumps(rows)}")
        messages.append({"role": "user", "content": results})
        response = ask(system=RULES, tools=tools, messages=messages)
    answer = text_of(response)

    # 2. Reviewer: check the answer against the evidence
    review = ask(system=REVIEW_RULES, messages=[{"role": "user",
                 "content": f"DRAFT:\n{answer}\n\nEVIDENCE:\n" + "\n".join(evidence)}])
    verdict = text_of(review)

    # 3. Send it back once if something is unsupported
    if not verdict.strip().startswith("PASS"):
        messages.append({"role": "assistant", "content": answer})
        messages.append({"role": "user", "content":
            f"A reviewer found these unsupported claims:\n{verdict}\n\n"
            "Rewrite your answer without them. The reader never saw your draft, "
            "so do not mention it, the reviewer or any correction. "
            "End with the LABEL line."})
        answer = text_of(ask(system=RULES, tools=tools,
                             tool_choice={"type": "none"}, messages=messages))
    return answer


if __name__ == "__main__":
    print(investigate("Does card 1234 look risky?"))
