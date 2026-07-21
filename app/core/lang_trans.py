import json
import os
from openai import AzureOpenAI
from dotenv import load_dotenv

load_dotenv(override=True)

azure_api_key = os.getenv("API_Key")
azure_endpoint = os.getenv("End_point")
azure_api_version = os.getenv('API_version')
azure_model = os.getenv("Engine", "nexa1-gpt-4o-global-std")

client = AzureOpenAI(
    azure_endpoint=azure_endpoint,
    api_key=azure_api_key,
    api_version=azure_api_version
)

# All 22 official Indian languages (8th Schedule) + major Indian spoken languages
INDIAN_LANGUAGES = [
    "Hindi", "Bengali", "Tamil", "Telugu", "Marathi", "Gujarati", "Urdu",
    "Kannada", "Malayalam", "Odia", "Punjabi", "Assamese", "Maithili",
    "Sanskrit", "Konkani", "Sindhi", "Nepali", "Manipuri", "Bodo",
    "Dogri", "Kashmiri", "Santhali",
    # Major spoken but not in 8th Schedule
    "Bhojpuri", "Rajasthani", "Chhattisgarhi", "Haryanvi", "Tulu",
    "Hinglish",  # Hindi-English code-mix
]

# Major world languages
WORLD_LANGUAGES = [
    "English", "Spanish", "French", "Portuguese", "German", "Italian",
    "Russian", "Arabic", "Chinese (Simplified)", "Chinese (Traditional)",
    "Japanese", "Korean", "Turkish", "Dutch", "Polish", "Swedish",
    "Norwegian", "Danish", "Finnish", "Greek", "Czech", "Romanian",
    "Hungarian", "Thai", "Vietnamese", "Indonesian", "Malay",
    "Swahili", "Hausa", "Amharic", "Persian (Farsi)", "Hebrew",
    "Tagalog", "Ukranian", "Burmese", "Khmer", "Sinhala",
]

ALL_LANGUAGES = INDIAN_LANGUAGES + WORLD_LANGUAGES


def add_lang_support(text: str):
    tools = [
        {
            "type": "function",
            "function": {
                "name": "lang_trans_functions",
                "description": (
                    "Detects the language of the given text and translates it into English. "
                    "Supported languages include all 22 official Indian languages (Hindi, Bengali, Tamil, Telugu, "
                    "Marathi, Gujarati, Urdu, Kannada, Malayalam, Odia, Punjabi, Assamese, Maithili, Sanskrit, "
                    "Konkani, Sindhi, Nepali, Manipuri, Bodo, Dogri, Kashmiri, Santhali), regional Indian languages "
                    "(Bhojpuri, Rajasthani, Chhattisgarhi, Haryanvi, Tulu, Hinglish), and major world languages "
                    "(Spanish, French, Portuguese, German, Italian, Russian, Arabic, Chinese, Japanese, Korean, "
                    "Turkish, Dutch, Polish, Swedish, Thai, Vietnamese, Indonesian, Malay, Persian, Hebrew, Tagalog, "
                    "Swahili, and many more)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lang_detection": {
                            "type": "string",
                            "description": (
                                "The exact language name detected from the input text. "
                                "Must be one of the supported languages. "
                                "For mixed Hindi-English text, return 'Hinglish'. "
                                "For pure English, return 'English'."
                            )
                        },
                        "translated_text": {
                            "type": "string",
                            "description": "The English translation of the input text. If already English, return as-is."
                        }
                    },
                    "required": ["lang_detection", "translated_text"]
                }
            }
        }
    ]

    lang_list = ", ".join(ALL_LANGUAGES)

    system_content = f"""You are an expert multilingual AI linguist with deep knowledge of all major languages.

You can accurately detect and translate ANY of the following languages:
{lang_list}

DETECTION RULES:
- If text uses Devanagari script (हिंदी), detect as "Hindi".
- If text uses Tamil script (தமிழ்), detect as "Tamil".
- If text uses Telugu script (తెలుగు), detect as "Telugu".
- If text uses Bengali script (বাংলা), detect as "Bengali".
- If text uses Kannada script (ಕನ್ನಡ), detect as "Kannada".
- If text uses Malayalam script (മലയാളം), detect as "Malayalam".
- If text uses Gujarati script (ગુજરાતી), detect as "Gujarati".
- If text uses Punjabi/Gurmukhi script (ਪੰਜਾਬੀ), detect as "Punjabi".
- If text uses Odia script (ଓଡ଼ିଆ), detect as "Odia".
- If text uses Urdu script (اردو), detect as "Urdu".
- If text mixes Hindi and English words, detect as "Hinglish".
- If text is Arabic script, detect as "Arabic" or "Urdu" or "Persian" based on vocabulary.
- If text is already in English, return lang_detection = "English".
- Always translate the text accurately into English regardless of the source language.
- Always call the lang_trans_functions tool with your result.
"""

    prompt = f"""Detect the language of this text and translate it into English:

{text}
"""

    response = client.chat.completions.create(
        model=azure_model,
        messages=[
            {"role": "system", "content": system_content},
            {"role": "user", "content": prompt}
        ],
        tools=tools,
        tool_choice={"type": "function", "function": {"name": "lang_trans_functions"}},
    )

    tool_call = response.choices[0].message.tool_calls[0]
    response_message = json.loads(tool_call.function.arguments)
    lang_detect = response_message['lang_detection']
    translated_text = response_message['translated_text']
    return lang_detect, translated_text


def translate_support_response(english_response: str, target_language: str) -> str:
    """Translate a completed support reply without changing its facts or Markdown."""
    if not english_response or not target_language:
        return ""

    response = client.chat.completions.create(
        model=azure_model,
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a precise customer-support translator. Translate the supplied English reply "
                    "into the requested language. Preserve every factual detail, phone number, email address, "
                    "Markdown formatting, and numbered list. Do not add, remove, summarise, or explain anything. "
                    "Return only the translated reply."
                ),
            },
            {
                "role": "user",
                "content": f"TARGET LANGUAGE: {target_language}\n\nENGLISH REPLY:\n{english_response}",
            },
        ],
    )
    return (response.choices[0].message.content or "").strip()
