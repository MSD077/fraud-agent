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

messages = [
    {
        "role": "user",
        "content": "Does card 1234 look risky? Look up its transactions, then search past fraud reports for any matching pattern, and cite the report.",
    }
]

response = client.messages.create(
    model=MODEL, max_tokens=1000, tools=tools, messages=messages
)

evidence = []

while response.stop_reason == "tool_use":
    messages.append({"role": "assistant", "content": response.content})
    results = []
    for block in response.content:
        if block.type == "tool_use":
            if block.name == "get_transactions":
                rows = get_transactions(block.input["card"])
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(rows),
                    }
                )
            else:
                rows = search_fraud_reports(block.input["word"])
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(rows),
                    }
            )
    calls = [b for b in response.content if b.type == "tool_use"]
    evidence.extend(f"{b.name} {b.input} -> {r['content']}" for b, r in zip(calls, results))
    messages.append({"role": "user", "content": results})
    response = client.messages.create(
        model=MODEL, max_tokens=1000, tools=tools, messages=messages
    )

draft = "".join(b.text for b in response.content if b.type == "text")
print("DRAFT:\n", draft)
print("\nEVIDENCE:\n", "\n".join(evidence))

review = client.messages.create(
    model=MODEL,
    max_tokens=2000,
    system=(
        "Domain rule: for online purchases, the city may be the merchant's, "
        "General fraud knowledge is fine if worded as a risk signal, not as proof. "
        "so it does not show where the cardholder was. "
        "You are a reviewer. Check every factual claim and conclusion in the DRAFT "
        "against the EVIDENCE only. List each one the evidence does not support, "
        "with a one-line reason. If all are supported, reply with only: PASS"
    ),
    messages=[{"role": "user",
               "content": f"DRAFT:\n{draft}\n\nEVIDENCE:\n" + "\n".join(evidence)}],
)

verdict = "".join(b.text for b in review.content if b.type == "text")
print("\nREVIEWER:\n", verdict)

if verdict.strip() != "PASS":
    messages.append({"role": "assistant", "content": draft})
    messages.append({"role": "user", "content":
        f"A reviewer found these unsupported claims:\n{verdict}\n\n"
        "Rewrite your answer using only what the evidence supports."})
    fixed = client.messages.create(
        model=MODEL, max_tokens=2000, tools=tools,
        tool_choice={"type": "none"}, messages=messages)
    print("\nFIXED:\n", "".join(b.text for b in fixed.content if b.type == "text"))