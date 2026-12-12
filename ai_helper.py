import json
import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "llama-3.3-70b-versatile"


def ai_is_enabled():
    return os.getenv("AI_MODE", "demo").lower() == "groq" and bool(os.getenv("GROQ_API_KEY"))


def ask_groq(prompt):
    """Return a JSON object from Groq, or raise a readable error."""
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is not configured.")
    response = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "You are BriefReady, a careful requirements analyst. Return valid JSON only. Never invent facts. Distinguish confirmed, unclear and missing information."},
                {"role": "user", "content": prompt}
            ]
        },
        timeout=45
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.I)
    return json.loads(content)


def analyze_requirements(category, request_text):
    if ai_is_enabled():
        try:
            result = ask_groq(f"""
Analyze this client request for a {category} project:
{request_text}
Return JSON with keys confirmed, unclear, missing. Each must be a list of objects
with keys requirement and source_text. Only classify something as confirmed if
the client clearly stated it. Do not invent requirements as confirmed.
""")
            return result, "Groq AI"
        except Exception:
            pass

    # Transparent rule-based demo mode. This is not represented as AI output.
    lower = request_text.lower()
    confirmed = []
    unclear = []
    missing = []

    phrases = {
        "Website": ["website", "web page", "web application"],
        "Mobile Application": ["mobile app", "android", "ios", "application"],
        "E-commerce": ["e-commerce", "ecommerce", "online store", "products", "purchase", "shopping"],
        "AI/ML Project": ["machine learning", "artificial intelligence", "ai model", "prediction"],
        "Software Development": ["software", "system", "platform", "application"]
    }
    detected = []
    for phrase in phrases.get(category, ["project", "system"]):
        if phrase in lower:
            detected.append(phrase)
    if detected:
        confirmed.append({"requirement": f"{category} solution", "source_text": ", ".join(detected)})
    else:
        unclear.append({"requirement": f"Exact {category.lower()} solution", "source_text": "The project category was selected, but the request does not clearly describe the solution."})

    common = [
        ("User registration / login", ["login", "sign up", "register", "authentication"]),
        ("Payment integration", ["payment", "pay online", "checkout"]),
        ("Admin dashboard", ["admin", "dashboard", "manage products"]),
        ("Delivery / deployment expectations", ["deploy", "hosting", "launch"]),
        ("Timeline", ["deadline", "within", "weeks", "months", "days"]),
        ("Budget", ["budget", "cost", "price", "₹", "$"])
    ]
    for label, words in common:
        found = [word for word in words if word in lower]
        if found:
            unclear.append({"requirement": label, "source_text": "Mentioned using: " + ", ".join(found)})
        else:
            missing.append({"requirement": label, "source_text": "Not specified in the original request."})

    # Capture a few explicit user-facing features as confirmed.
    for feature, words in [
        ("Product browsing", ["browse products", "view products", "product listing"]),
        ("Online purchasing", ["purchase", "buy products", "place an order"]),
        ("Shopping cart", ["shopping cart", "cart"]),
        ("Search functionality", ["search", "search products"]),
        ("Booking functionality", ["booking", "book an appointment"])
    ]:
        if any(word in lower for word in words):
            confirmed.append({"requirement": feature, "source_text": request_text[:350]})

    if not confirmed:
        confirmed.append({"requirement": "Client request received", "source_text": request_text[:350]})

    return {"confirmed": confirmed, "unclear": unclear, "missing": missing}, "Demo mode (rule-based sample analysis)"


QUESTION_BANK = {
    "E-commerce": [
        "Which payment methods should customers be able to use?",
        "Is customer registration and login required?",
        "Do you need an admin dashboard to manage products and orders?",
        "Are product filters, sorting and search required?",
        "Do you need product reviews and ratings?",
        "What is the expected delivery timeline and budget?"
    ],
    "Website": [
        "What pages should the website contain?",
        "Who is the target audience?",
        "Do you need a content management system?",
        "Should the website include a contact form?",
        "Do you already have a domain and hosting?",
        "What is the expected delivery timeline and budget?"
    ],
    "Mobile Application": [
        "Should the app support Android, iOS or both?",
        "Is user registration and login required?",
        "Do you need push notifications?",
        "Will the app require an internet connection?",
        "Do you need an admin panel?",
        "What is the expected delivery timeline and budget?"
    ],
    "AI/ML Project": [
        "What exact problem should the AI model solve?",
        "Do you have a dataset, or should one be sourced?",
        "What output should the model produce?",
        "How will model performance be evaluated?",
        "Where should the model be deployed?",
        "What is the expected delivery timeline and budget?"
    ],
    "Software Development": [
        "Who will use the software?",
        "What are the essential user roles?",
        "Does the software need to connect to other systems?",
        "What reports or exports are required?",
        "Where should the software be hosted?",
        "What is the expected delivery timeline and budget?"
    ],
    "Other": [
        "Who is the intended user of this solution?",
        "What are the most important features?",
        "Are there any design or technical preferences?",
        "What should the final deliverables include?",
        "What is the expected delivery timeline and budget?"
    ]
}


def suggest_questions(category, requirements):
    questions = list(QUESTION_BANK.get(category, QUESTION_BANK["Other"]))
    if ai_is_enabled():
        try:
            result = ask_groq(f"""
Suggest up to 5 short clarification questions for this {category} project.
Focus on unclear and missing requirements. Return JSON: {{"questions":["..."]}}.
Requirements: {json.dumps(requirements)}
""")
            for question in result.get("questions", []):
                if question and question not in questions:
                    questions.insert(0, question)
        except Exception:
            pass
    return questions[:8]


def generate_brief(project, requirements, responses):
    if ai_is_enabled():
        try:
            result = ask_groq(f"""
Create a structured project brief using only the supplied facts.
Return JSON with one key brief_text containing plain text with headings:
Project Overview, Project Objectives, Confirmed Requirements, Unclear Requirements,
Missing Requirements, Deliverables Checklist, Timeline and Budget, Pending Decisions,
Out-of-Scope Items. Do not invent timeline, budget or out-of-scope items.
Project: {dict(project)}
Requirements: {json.dumps(requirements)}
Client responses: {json.dumps(responses)}
""")
            return result.get("brief_text", "")
        except Exception:
            pass

    groups = {"Confirmed": [], "Unclear": [], "Missing": []}
    for item in requirements:
        groups[item["status"]].append(item["requirement"])
    response_lines = [f"- {r['question']}: {r['answer'] or 'Not answered'}" for r in responses]
    return f"""PROJECT OVERVIEW
{project['name']} ({project['category']})

PROJECT OBJECTIVES
Deliver the solution described in the original client request:
{project['client_request']}

CONFIRMED REQUIREMENTS
{_bullets(groups['Confirmed'])}

UNCLEAR REQUIREMENTS
{_bullets(groups['Unclear'])}

MISSING REQUIREMENTS
{_bullets(groups['Missing'])}

DELIVERABLES CHECKLIST
{_bullets(groups['Confirmed'])}

TIMELINE AND BUDGET
Only include timeline or budget if explicitly agreed. Current information: Not confirmed.

PENDING DECISIONS
{_bullets(groups['Unclear'] + groups['Missing'])}

CLIENT RESPONSES
{chr(10).join(response_lines) if response_lines else '- No client responses submitted yet.'}

OUT-OF-SCOPE ITEMS
No out-of-scope items have been agreed yet. Confirm separately before treating any item as excluded.
"""


def _bullets(items):
    return "\n".join("- " + item for item in items) if items else "- None recorded."


def compare_scope(approved_brief, new_request):
    if ai_is_enabled():
        try:
            result = ask_groq(f"""
Compare a new client request with the approved project scope.
Approved brief:
{approved_brief}
New request:
{new_request}
Return JSON keys: classification (one of ALREADY INCLUDED, POSSIBLE SCOPE CHANGE,
ADDITIONAL WORK, NEEDS CLARIFICATION), matching_requirement, reason,
potential_deliverables (list), clarification_questions (list), impact.
Do not estimate cost or time without sufficient information. Do not alter the approved scope.
""")
            return result, "Groq AI"
        except Exception:
            pass

    words = set(re.findall(r"[a-z0-9]+", new_request.lower()))
    scope_words = set(re.findall(r"[a-z0-9]+", approved_brief.lower()))
    overlap = words & scope_words
    if len(words) <= 3 or len(overlap) < 2:
        classification = "NEEDS CLARIFICATION"
        reason = "The request is too brief or does not clearly match an approved deliverable."
    elif len(overlap) / max(len(words), 1) > 0.55:
        classification = "ALREADY INCLUDED"
        reason = "Several key terms appear in the approved brief. Review the exact deliverable before confirming."
    else:
        classification = "POSSIBLE SCOPE CHANGE"
        reason = "The request appears to introduce work that is not clearly described in the approved brief."
    return {
        "classification": classification,
        "matching_requirement": ", ".join(sorted(overlap)[:8]) or "No clear match found",
        "reason": reason,
        "potential_deliverables": [new_request],
        "clarification_questions": [
            "Is this request intended to be part of the existing approved scope?",
            "Should this be treated as an additional deliverable?",
            "Are there any changes to the agreed timeline or budget?"
        ],
        "impact": "Not estimated. More detail about effort, complexity and dependencies is required."
    }, "Demo mode (rule-based comparison)"
