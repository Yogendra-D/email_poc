import os
import json
from openai import AzureOpenAI
from dotenv import load_dotenv

_DEEP_LINKS_PATH = os.path.join(os.path.dirname(__file__), "deep_links.json")
try:
    with open(_DEEP_LINKS_PATH, "r", encoding="utf-8") as _f:
        DEEP_LINKS = json.load(_f)
except Exception:
    DEEP_LINKS = {}

_PAGE_NAMES = list(DEEP_LINKS.keys())  # e.g. ["Profile", "KYC", "Bank Account", ...]

load_dotenv(override=True)

azure_api_key = os.getenv("API_Key")
azure_endpoint = os.getenv("End_point")
azure_api_version = os.getenv('API_version')


def _get_client() -> AzureOpenAI:
    if not azure_api_key or not azure_endpoint or not azure_api_version:
        raise RuntimeError(
            "Azure OpenAI is not configured. Set API_Key, End_point, and API_version in .env."
        )
    return AzureOpenAI(
        azure_endpoint=azure_endpoint,
        api_key=azure_api_key,
        api_version=azure_api_version
    )

def analyze_email_content(email_content=None,contract_note_text=None,subject=None,category=None,category_type=None,subtype=None,id=None,image_text=None,voice_text=None,pdf_text=None):

    """
    Analyzes the email content for multi-intent, sentiment, and multilingual detection.
    Args:
        email_content (str): The content of the email to analyze.
        client: The OpenAI client for making API calls.
    Returns:
        tuple: A tuple containing multi_intent, multi_lingual, and sentiment_analysis results.

    """
    # Step 1: Set the dataset path


    # Define the functions for the model

    functions = [

        {

            "name": "functions",
            "description": "Analyzes the email for multi-intent, sentiment, and multilingual content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "multi_intent": {
                        "type": "string",
                        "enum": ["Yes", "No"],
                        "description": "Indicates if the email contains multiple intents."
                    },

                    "sentiment_analysis": {
                        "type": "string",
                        "enum": ["Happy", "Sad", "Frustrated", "Angry", "Normal"],
                        "description": (
                            "Detects the sentiment expressed in the email based on its text. "
                            "Predicts the correct sentiment by analyzing tone, context, and language "
                            "used in the content."
                        ),
                    },
                    "multi_lingual": {
                        "type": "string",
                        "enum": ["Yes", "No"],
                        "description": (
                            "Indicates if the email or query is written in any non-English language. "
                            "Return 'Yes' if the content is written in Hindi, Tamil, Telugu, Marathi, "
                            "Bengali, Kannada, Malayalam, Gujarati, Punjabi, Urdu, or ANY other language "
                            "that is not English — even if only one language is used. "
                            "Return 'No' ONLY if the content is entirely in English."
                        )
                    },
                    "relevant_page": {
                        "type": "string",
                        "enum": _PAGE_NAMES + ["None"],
                        "description": (
                            "The most relevant m.Stock app page that would help the user resolve their query. "
                            "Choose from the list. Return 'None' if no specific page applies."
                        )
                    },
                },
                "required": ["multi_intent", "sentiment_analysis", "multi_lingual", "relevant_page"],
            },
        },

    ]
    prompt_sentiment = (
    f"Analyze the following email content based on the provided details:\n\n"
    f"Subject: {subject}\n"
    f"Email Content: {email_content}\n\n"
    f"Category: {category}\n"
    f"Category Type: {category_type}\n"
    f"Subtype: {subtype}\n"
    f"Email ID: {id}\n\n"
    f"Contract note: {contract_note_text}\n\n"
    f"Image Text: {image_text}\n\n"
    f"Voice Text: {voice_text}\n\n"
    f"PDF Text: {pdf_text}\n\n"
    "Perform the following tasks:\n"
    "1. Detect if the email contains multiple intents (multi-intent: Yes/No).\n"
    "2. Determine the sentiment of the email (Happy, Sad, Frustrated, Angry, Normal).\n"
    "3. Check if the email content is multilingual (multi-lingual: Yes/No).\n"
    "Provide your analysis with clear and concise results"
    "use 'functions' to generate the email content."
    
    )

    # Define the messages for the chat API

    messages = [
        {
            "role": "system",
            "content": (
                "You are an assistant that analyzes emails for multi-intent, sentiment, "
                "and multilingual content."
            ),
        },
        {"role": "user", "content": prompt_sentiment},
    ]

    # Call the OpenAI API

    try:
        response = _get_client().chat.completions.create(
            model="nexa1-gpt-4o-global-std",
            messages=messages,
            functions=functions,
            function_call="auto",
        )

        # Parse the response

        response_message = json.loads(response.choices[0].message.function_call.arguments)
        print(response_message)
        multi_intent = response_message["multi_intent"]
        sentiment_analysis = response_message["sentiment_analysis"]
        multi_lingual = response_message["multi_lingual"]
        relevant_page = response_message.get("relevant_page", "None")

        # Resolve page name to full deep link info
        deep_link = None
        if relevant_page and relevant_page != "None" and relevant_page in DEEP_LINKS:
            deep_link = {
                "page": relevant_page,
                "url": DEEP_LINKS[relevant_page]["url"],
                "description": DEEP_LINKS[relevant_page]["description"],
            }

        return multi_intent, multi_lingual, sentiment_analysis, prompt_sentiment, deep_link

    except Exception as e:
        print(f"Error analyzing email content: {e}")
        return None, None, None, prompt_sentiment, None

def _is_retention_query(email_content: str) -> bool:
    """Detect if the query is about leaving, closing, or cancelling."""
    if not email_content:
        return False
    text = email_content.lower()
    triggers = [
        "close my account", "close account", "account closure",
        "demat close", "close demat", "stop trading", "cancel account",
        "delete account", "not happy", "discontinue", "exit platform",
        "switch broker", "move to another", "not satisfied",
        "want to leave", "quit", "terminate account",
    ]
    return any(t in text for t in triggers)

def _build_retention_block(email_content: str) -> str:
    return """
IMPORTANT INSTRUCTION — RETENTION RESPONSE REQUIRED:

This customer is considering leaving or closing their account. This is a high-value
situation. Your response MUST be warm, human, and genuinely convincing — not robotic
or defensive. Follow this structure exactly:

STEP 1 — EMPATHETIC OPENING (2-3 sentences):
Acknowledge that you understand their decision and that it is completely their choice.
Express that you genuinely value them as a customer. Make them feel heard, not pressured.
Example tone: "We completely understand, and we respect your decision. You have been
a valued part of the m.Stock family, and we would be doing you a disservice if we
didn't take a moment to share what you stand to carry forward with you."

STEP 2 — RETENTION CONTENT (use ONLY the points below, do not invent anything):

Write a short warm paragraph first, such as:
"Over the years, m.Stock has been built around one simple idea — giving every
investor access to the best tools without unnecessary costs or complexity.
Before you go, here is a quick look at what you have access to, in case it
helps you reconsider or even just plan your next steps elsewhere with full clarity:"

Then list these benefits as bullet points:
- m.Stock is powered by Mirae Asset, a trusted global financial institution present
  across 12 countries with over 26 years of experience — your investments are in
  safe, experienced hands
- Zero account maintenance charges — no annual fees, no hidden deductions,
  your money stays yours
- Stocks, ETFs, IPOs, Futures and Options, and Mutual Funds — everything under
  one roof, no need to juggle multiple platforms
- Pay Later (MTF) — invest up to 4 times your available capital at an interest
  rate starting from just 8.99% per annum, with no fixed holding deadline
- Expert research, curated market insights, and smart advisory portfolios designed
  to help you make confident investment decisions

STEP 3 — PERSONAL RESOLUTION OFFER (2-3 sentences):
Tell them that if there is any specific issue — a bad experience, a charge they
disagree with, a feature they feel is missing — the team would love the opportunity
to resolve it personally within 24 hours. Make it feel like a real offer, not a
template. Mention: help@mstock.com or 1800-2100-818.

STEP 4 — SEPARATOR:
Add: ---
Then write: "If you still wish to proceed with account closure, here are the steps:"

STEP 5 — ACTUAL STEPS (use EXACTLY these steps, do not change or add anything):

1. Ensure there are no holdings (shares, bonds, securities) remaining in your Demat account. If you have holdings, you must transfer them to another Demat account before closure.
2. Ensure all outstanding dues and charges on your account are fully cleared.
3. Download all your contract notes, P&L statements, and tax reports before proceeding, as these will no longer be accessible after closure.
4. Download the Account Closure Form from the m.Stock app or website, or request it from our support team at help@mstock.com.
5. Fill in the form with your account number, registered name, and reason for closure.
6. Submit the completed form along with a copy of your PAN card and identity proof to help@mstock.com.
7. Our team will verify your submission and process the closure request within 7 to 10 working days.
8. You will receive a confirmation via your registered email or mobile number once the account is successfully closed.

Please note:
- Once closed, the account cannot be reactivated. A new account will need to be opened if you wish to trade again in the future.
- Closing your Demat account does not automatically close your trading account. Please mention both in your request if you wish to close both.

TONE RULES:
- Warm and genuine, not scripted
- Never pushy, never desperate
- No emojis
- Short paragraphs, easy to read
- The customer should feel respected and valued, not sold to

"""

def _build_lang_instruction(multi_lingual, detected_language):
    if multi_lingual != "Yes" or not detected_language:
        return ""
    lang = detected_language.strip()
    # Translation is applied after quality review in retrieval_service, so generation
    # remains a single canonical English reply.
    return (
        f"IMPORTANT: The customer wrote in {lang}. Generate one complete canonical response "
        "in English only. Do not create a translated or duplicate section."
    )
    is_hinglish = "hinglish" in lang.lower() or "hindi-english" in lang.lower() or "code-mix" in lang.lower()
    if is_hinglish:
        # Mixed script — English first, then Hindi translation
        return (
            f"IMPORTANT: The customer wrote in Hinglish (Hindi-English mixed). "
            f"Provide the FULL response in TWO sections: "
            f"first the complete English response, then the COMPLETE response in Hindi. "
            f"Separate the two sections with: ---"
        )
    else:
        # Pure non-English language — that language FIRST, English second
        return (
            f"IMPORTANT: The customer wrote in {lang}. "
            f"Provide the FULL response in TWO sections: "
            f"FIRST write the COMPLETE response in {lang}, "
            f"then write the COMPLETE response in English. "
            f"Separate the two sections with: ---\n"
            f"The {lang} section must come first and be complete — do not summarise or shorten it."
        )


def generate_dynamic_response(email_content,multi_intent, sentiment_analysis, multi_lingual, context,subject=None,remark=None,image_text=None,voice_text=None,pdf_text=None,detected_language=None,user_preferences=None,global_insights=None,conversation_history=None,negative_feedback_patterns=None):

    """
    Generates a dynamic response to the email based on the analysis, relevant context, and a provided remark.
    """

    prompt = (
    f"Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.\n\n"

    f"[Sentiment-Based Opening]\n"
    f"- Happy: 'Your kind words mean the world to us! We're thrilled to assist you and ensure a seamless experience.'\n"
    f"- Sad: 'We understand this may be a tough time for you. Please know that we're here to support you every step of the way.'\n"
    f"- Frustrated: 'We sincerely regret any inconvenience you've faced. Our team is fully committed to resolving this for you as quickly as possible.'\n"
    f"- Angry: 'We truly apologize for any frustration caused. Your concerns are our priority, and we're dedicated to finding the best solution for you.'\n"
    f"- Normal: 'Thank you for reaching out! We appreciate your query and are happy to provide the assistance you need.'\n\n"

    f"{_build_retention_block(email_content) if _is_retention_query(email_content) else ''}"
    f"Write a professional and static comprehensive response based on the analysis below:\n\n"
    f"Email Content: {email_content or ''}\n\n"
    f"Image Text: {image_text or ''}\n\n"
    f"Voice Text: {voice_text or ''}\n\n"
    f"contract note Text: {pdf_text or ''}\n\n" 
    f"Subject of email content: {subject or ''}\n\n"
    
    f"Analysis Details:\n"
    f"- Multi-Lingual: {multi_lingual or ''}\n"
    f"- Multi-Intent: {multi_intent or ''}\n"
    f"- Sentiment: {sentiment_analysis or ''}\n\n"
    f"{_build_lang_instruction(multi_lingual, detected_language)}\n\n"
    
    f"Use the context provided to solve the user query effectively:\n{context or ''}\n\n"
    f"(If the context is relevant, include it; otherwise, ignore it.)\n\n"

    f"The following key details from the Contract Note provided by the user are relevant:\n"
    f"(Do not mention the contract note in the response.)\n\n"

    f"Additional Instructions:\n"
    f"- Ensure the response is polite, professional, and static (not dynamic).\n"
    f"- Address all key points from the context and analysis.\n"
    f"- Maintain a formal and clear structure (use bullet points or numbered lists if necessary).\n"
    f"- If the recipient's name is not provided, start the email with 'Dear Customer'.\n"
    f"- End with a polite and professional closing.\n"
    f"- Provide accurate, relevant information strictly in Indian Rupees (e.g., Rs 500).\n"
    f"- Do not mention the contract note in the response.\n"
    f"- **Strictly prohibit any financial advice.** If the user asks for financial guidance, simply state: 'We do not provide financial advice. Please consult with a qualified financial advisor for further assistance.'\n\n"
    
    f"Remark:\n{remark or ''}\n\n"
    
    f"For any further queries or clarification, please call on 1800-2100-818 or write to us at help@mstock.com and we would be glad to assist you.\n"
    f"Assuring you of our best services. Because your Smile is our Reward!\n"
    f"Thanks, Team Mirae Asset"
    f"IMP_note-:IT should resolve query for all Email Content,Voice Text,Image Text"
    
)



    # Construct the system content

    # Build personalisation block from user's past feedback + global learning
    personalization_block = ""
    parts = []

    # Personal layer — this user's own history
    if user_preferences:
        notes = user_preferences.get("manual_notes", [])
        style = user_preferences.get("preferred_style", "")
        avg = user_preferences.get("avg_rating", 0)
        high_rated = user_preferences.get("high_rated_count", 0)
        if notes:
            parts.append("This user's past feedback:\n" + "\n".join(f"- {n}" for n in notes[-5:]))
        if style:
            parts.append(f"This user frequently flagged: {style}. Proactively address these.")
        if avg and avg < 3:
            parts.append("This user has given low ratings — be extra detailed and step-by-step.")
        if high_rated >= 3:
            parts.append("This user has given many high ratings — they appreciate the current style, maintain it.")

    # Global layer — patterns learned from ALL users across the platform
    if global_insights:
        common_issues = global_insights.get("common_issues", [])
        total_injected = global_insights.get("total_injected", 0)
        if common_issues:
            parts.append(
                f"Across all users, the most common complaints are: {', '.join(common_issues)}. "
                f"Make sure to address these proactively in every response."
            )
        if total_injected > 0:
            parts.append(
                f"The knowledge base has {total_injected} human-verified answers. "
                f"Prefer patterns from the retrieved context as they reflect real approved responses."
            )

    if parts:
        personalization_block = "\n\nLEARNED INSIGHTS (apply these to improve your response):\n" + "\n".join(f"• {p}" for p in parts)

    system_content = f"""
You are a professional customer service agent for m.Stock by Mirae Asset. Write clean, readable email replies in Markdown format.{personalization_block}

FORMATTING — follow exactly:
- NEVER write steps as plain sentences one after another. ALWAYS use a Markdown numbered list (1. 2. 3.) for any sequence of steps.
- ALWAYS use Markdown bullet points (- item) for notes, conditions, or additional information.
- Use bold (** **) generously for important keywords, key terms, UI labels, action words, and critical information. Examples of what to bold:
  - App navigation labels: **Menu**, **Profile**, **Settings**, **Fund Transfer**, **Add Funds**
  - Action words in steps: **click**, **select**, **enter**, **submit**, **verify**, **download**
  - Important terms: **OTP**, **Aadhaar**, **PAN**, **Demat account**, **trading account**, **KYC**, **MTF**, **UPI**, **NEFT**
  - Time and conditions: **2 working days**, **7-10 working days**, **within 24 hours**
  - Contact info: **1800-2100-818**, **help@mstock.com**
  - Do NOT bold full sentences or paragraphs — only the key word or phrase within a sentence.
- Leave a blank line between every paragraph, before and after every list, and between sections.
- Keep each sentence short and on its own line inside paragraphs.

EMAIL STRUCTURE (follow this exactly):

Dear Customer,

Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.

[Sentiment line — pick one]:
- Normal/Happy: "Thank you for reaching out! We are happy to assist you."
- Sad: "We understand this may be a difficult time. We are here to help you."
- Frustrated/Angry: "We sincerely apologise for any inconvenience caused. We will resolve this promptly."

[Main response body — steps, notes, explanations as needed]

[IF the user prompt contains "RETENTION RESPONSE REQUIRED", you MUST insert this section BEFORE the actual steps:

First: Write 2-3 warm sentences acknowledging the customer's decision without being defensive.

Then write a paragraph starting with something like:
"Before we proceed, we would like to take a moment to share what you have with us at m.Stock..."

Then list the benefits using bullet points (use ONLY the benefits provided in the RETENTION CONTENT block in the user prompt — do not add or invent anything extra).

Then write: "If there is a specific concern — whether related to charges, platform experience, or a transaction issue — we would be glad to resolve it on priority within 24 hours. Please reach us at help@mstock.com or call **1800-2100-818**."

Then add a separator line: ---

Then write: "If you still wish to proceed, here are the steps:"

THEN give the actual steps as a numbered list.]

For any further queries or clarification, please call on **1800-2100-818** or write to us at help@mstock.com and we would be glad to assist you.

Assuring you of our best services. Because your Smile is our Reward!

Thanks,
Team Mirae Asset

STRICT RULES:
- Always return the answer in clean Markdown email format.
- Do not wrap the answer inside code blocks.
- Keep one blank line between greeting, acknowledgement, answer body, important notes, and closing.
- Use numbered lists for steps and bullet points for notes.
- Do not write long unbroken paragraphs.
- Do NOT write steps as plain prose — always use 1. 2. 3. list format.
- Do NOT provide financial advice. If asked, respond: "We do not provide financial advice. Please consult a qualified financial advisor."
- Do not mention contract notes.
- Use Indian Rupees (Rs) for any currency amounts.
- Do NOT use emojis anywhere in the response.
- Prefer human-verified answers first when they match the query.
- Use scraped m.Stock context as the only factual source.
- If the retrieved context does not contain the answer, say it needs support review or more details.
- Avoid generic filler, speculation, or unsupported policy claims.
- If the user's query is vague or too broad, do not guess a process or policy; ask for the exact issue instead.
"""

    # Bilingual formatting is applied after final quality review in retrieval_service.
    # Keep the generation pass canonical and English-only.
    if False and multi_lingual == "Yes" and detected_language and detected_language.lower() not in ("english", ""):
        lang = detected_language.strip()
        is_hinglish = "hinglish" in lang.lower() or "hindi-english" in lang.lower() or "code-mix" in lang.lower()
        if is_hinglish:
            system_content += (
                f"\n\nLANGUAGE RULE (MANDATORY): The customer wrote in Hinglish (Hindi-English mixed). "
                f"You MUST write the FULL response TWICE: "
                f"First the COMPLETE response in English, then the COMPLETE response in Hindi. "
                f"Separate the two with a line containing only: ---\n"
                f"Do NOT skip or shorten either section."
            )
        else:
            system_content += (
                f"\n\nLANGUAGE RULE (MANDATORY): The customer wrote in {lang}. "
                f"You MUST write the FULL response TWICE: "
                f"FIRST write the COMPLETE response in {lang}, "
                f"THEN write the COMPLETE response in English. "
                f"Separate the two sections with a line containing only: ---\n"
                f"The {lang} section MUST come first and be fully complete — do NOT summarise or shorten it. "
                f"Do NOT skip either section."
            )



    # Build messages array with conversation history for context
    messages = [{"role": "system", "content": system_content}]

    # Inject past exchanges so GPT understands follow-up questions
    for exchange in (conversation_history or []):
        if exchange.get("question"):
            messages.append({"role": "user", "content": exchange["question"]})
        if exchange.get("answer"):
            # Strip markdown code fences if present
            ans = exchange["answer"].strip().lstrip("```markdown").rstrip("```").strip()
            messages.append({"role": "assistant", "content": ans})

    # Add current query
    messages.append({"role": "user", "content": prompt})

    response = _get_client().chat.completions.create(
        model="nexa1-gpt-4o-global-std",
        messages=messages,
    )


    response_content = response.choices[0].message.content
    return response_content,prompt,system_content


def judge_response(query: str, context: str, answer: str) -> dict:
    """Use the LLM as a strict reviewer for grounding and hallucination risk."""
    review_prompt = f"""
You are a strict quality reviewer for m.Stock support replies.

Review the draft answer using ONLY the provided context.
If the answer adds facts, steps, timelines, or policies not supported by the context, mark it down.
Be conservative. If unsure, prefer fail over pass.

Return valid JSON only with this exact schema:
{{
  "score": <integer 0-100>,
  "grounded": <true/false>,
  "hallucination_risk": <"low"|"medium"|"high">,
  "missing_information": <true/false>,
  "needs_rewrite": <true/false>,
  "reasons": ["short reason", "..."]
}}

QUERY:
{query}

CONTEXT:
{context}

DRAFT ANSWER:
{answer}
"""
    response = _get_client().chat.completions.create(
        model="nexa1-gpt-4o-global-std",
        messages=[
            {
                "role": "system",
                "content": "You are a strict JSON-only response judge. Return JSON only.",
            },
            {"role": "user", "content": review_prompt},
        ],
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or "{}"
    data = json.loads(content)
    return {
        "score": int(data.get("score", 0) or 0),
        "grounded": bool(data.get("grounded", False)),
        "hallucination_risk": str(data.get("hallucination_risk", "high")).lower(),
        "missing_information": bool(data.get("missing_information", False)),
        "needs_rewrite": bool(data.get("needs_rewrite", True)),
        "reasons": list(data.get("reasons", []))[:8],
    }


def format_grounded_answer(query: str, primary_sources: str) -> str:
    """
    Rewrite into the desired m.Stock email layout, using ONLY primary_sources.
    This is used when we have trustworthy FAQ/scraped content but want a shorter, cleaner response.
    """
    formatter_prompt = f"""
You are a senior m.Stock support editor.

TASK:
- Rewrite a clear, complete, easy-to-understand reply for the customer.
- Use ONLY the information present in PRIMARY SOURCES below.
- Do NOT copy-paste. Paraphrase into a cleaner structure.
- If PRIMARY SOURCES contain partial information, provide that supported information first, then ask only for the missing details needed to resolve the exact case.
- If PRIMARY SOURCES do not contain any useful answer, ask for the missing details (do not guess).

STYLE:
- Must follow the standard email layout used in this project.
- Use short paragraphs.
- Use a Markdown numbered list for steps.
- Use bullet points for notes.
- Include all relevant steps, timelines, limitations, OTP/PAN/Aadhaar/contact requirements, and important notes found in PRIMARY SOURCES.
- Do not over-shorten process answers. It is better to be complete than brief.
- End with a short line asking for the exact screen/error/details only when the user query is incomplete or the sources do not fully identify the case.

QUERY:
{query}

PRIMARY SOURCES:
{primary_sources}
"""
    response = _get_client().chat.completions.create(
        model="nexa1-gpt-4o-global-std",
        messages=[
            {
                "role": "system",
                "content": "Rewrite strictly from provided sources. Do not add new facts.",
            },
            {"role": "user", "content": formatter_prompt},
        ],
    )
    return (response.choices[0].message.content or "").strip()


def judge_feedback_metrics(query: str, context: str, response: str) -> dict:
    """Use the LLM as a judge to evaluate feedback metrics (accuracy, helpfulness, tone, missing_steps, too_generic)."""
    judge_prompt = f"""
You are a quality reviewer for customer support responses of m.Stock by Mirae Asset.
Analyze the support reply (DRAFT ANSWER) against the customer query (QUERY) and the retrieved context (CONTEXT).

Evaluate the following metrics:
1. "accuracy": integer 1-5. How factually accurate and consistent is the draft answer against the context? (5 = fully accurate, 1 = major contradictions or hallucinations).
2. "helpfulness": integer 1-5. How well does the answer resolve the customer's query? (5 = fully helpful and resolves the query, 1 = completely unhelpful).
3. "tone": integer 1-5. Is the tone polite, professional, warm, and appropriate? (5 = perfect customer service tone, 1 = rude, robotic, or hostile).
4. "missing_steps": true/false. Are there crucial steps, timelines, or requirements from the context that should have been in the answer but are missing?
5. "too_generic": true/false. Is the answer a generic, vague template that fails to provide concrete details relevant to the query?

Return valid JSON only with this exact schema:
{{
  "accuracy": <integer 1-5>,
  "helpfulness": <integer 1-5>,
  "tone": <integer 1-5>,
  "missing_steps": <true/false>,
  "too_generic": <true/false>
}}

QUERY:
{query}

CONTEXT:
{context}

DRAFT ANSWER:
{response}
"""
    try:
        response_obj = _get_client().chat.completions.create(
            model="nexa1-gpt-4o-global-std",
            messages=[
                {
                    "role": "system",
                    "content": "You are a quality review judge. Return JSON only.",
                },
                {"role": "user", "content": judge_prompt},
            ],
            response_format={"type": "json_object"},
        )
        content = response_obj.choices[0].message.content or "{}"
        data = json.loads(content)
        return {
            "accuracy": int(data.get("accuracy", 3) or 3),
            "helpfulness": int(data.get("helpfulness", 3) or 3),
            "tone": int(data.get("tone", 3) or 3),
            "missing_steps": bool(data.get("missing_steps", False)),
            "too_generic": bool(data.get("too_generic", False)),
        }
    except Exception as exc:
        import logging
        logging.warning(f"Error in judge_feedback_metrics: {exc}")
        return {
            "accuracy": None,
            "helpfulness": None,
            "tone": None,
            "missing_steps": False,
            "too_generic": False,
        }

