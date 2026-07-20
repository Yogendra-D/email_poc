import os
import base64
from decimal import Decimal, ROUND_HALF_UP
from openai import AzureOpenAI
from dotenv import load_dotenv

load_dotenv()

_client = AzureOpenAI(
    azure_endpoint=os.getenv("End_point"),
    api_key=os.getenv("API_Key"),
    api_version=os.getenv("API_version"),
)

GPT4V_MODEL = "gpt-5.1"
IMAGE_INPUT_COST_PER_1K = 0.01
IMAGE_OUTPUT_COST_PER_1K = 0.03


def _encode_image(image_path: str) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def extract_image_text(image_path: str):
    """Extract text/description from an image using Azure OpenAI vision."""
    try:
        b64 = _encode_image(image_path)
        ext = os.path.splitext(image_path)[1].lstrip(".").lower() or "jpeg"
        mime = f"image/{ext}"

        response = _client.chat.completions.create(
            model=GPT4V_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Extract all text and describe the content of this image in detail."},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                }
            ],
            max_tokens=1000,
        )

        content = response.choices[0].message.content or ""
        usage = response.usage
        in_tok = usage.prompt_tokens if usage else 0
        out_tok = usage.completion_tokens if usage else 0
        total_tok = in_tok + out_tok
        cost = Decimal(
            (in_tok / 1000) * IMAGE_INPUT_COST_PER_1K + (out_tok / 1000) * IMAGE_OUTPUT_COST_PER_1K
        ).quantize(Decimal("0.0000001"), rounding=ROUND_HALF_UP)

        return cost, total_tok, content

    except Exception as e:
        print(f"Image extraction error: {e}")
        return 0, 0, ""
