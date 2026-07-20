import json
import os
from openai import AzureOpenAI
from dotenv import load_dotenv

load_dotenv()

azure_api_key = os.getenv("API_Key")
azure_endpoint = os.getenv("End_point")
azure_api_version = os.getenv('API_version')

client = AzureOpenAI(
    azure_endpoint=azure_endpoint,
    api_key=azure_api_key,
    api_version=azure_api_version
)



def add_lang_support(text: str):
    lang_trans_functions = [
        {
            "name": "lang_trans_functions",
            "description": "Detects the language of the given text and translates it into English.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lang_detection": {
                        "type": "string",
                        "description": "The language detected from the input text (e.g., Spanish, French, Hindi)."
                    },
                    "translated_text": {
                        "type": "string",
                        "description": "The English translation of the input text."
                    }
                },
                "required": ["lang_detection", "translated_text"]
            }
        }
    ]

    prompt = f"""
You are a multilingual language expert capable of accurately identifying and translating text.
    
1. First, **detect the language** of the given text.
2. Then, **translate** it into English while preserving the original meaning and nuances.

Given text:
{text}

Provide the response in the following format:
- Detected Language: [Language Name]
- Translated Text: [English Translation]


IMP_Note-:use the 'lang_trans_functions' to generate the response.
"""

    # Updated system content
    system_content = """
You are an advanced AI linguist specializing in language detection and translation. Your task is to:
- Identify the language of the input text accurately.
- Translate it into fluent and natural English.
- Maintain cultural and contextual accuracy while translating.
- Ensure proper sentence structure and grammar in the translation.

If the input is already in English, return it as is.


IMP_Note-:use the 'lang_trans_functions' to generate the response.
"""

    # Call Azure OpenAI to generate a response
    response = client.chat.completions.create(
        model="gpt-5.1",  # Adjust the model version as needed
        messages=[
            {"role": "system", "content": system_content},
            {"role": "user", "content": prompt}
        ],
        function_call='auto',
        functions=lang_trans_functions
    )
    # print(response)
    # response = response.choices[0].message.content
    response_message = json.loads(response.choices[0].message.function_call.arguments)
    lang_detect=response_message['lang_detection']
    translated_text=response_message['translated_text']
    # print(response_message)
    return lang_detect,translated_text

    
# text="mera account bd krdo"
# add_lang_support(text)
