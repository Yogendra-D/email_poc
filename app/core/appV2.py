"""
Main processing pipeline — same as existing system but with Milvus replacing DeepLake.
"""
import os
import io
import json
import time
import traceback
import concurrent.futures
from datetime import datetime
from decimal import Decimal

from dotenv import load_dotenv
from openai import AzureOpenAI
from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer
from loguru import logger

from app.core.limit import EmailRateLimiter
from app.core.prompt import analyze_email_content, generate_dynamic_response
from app.core.lang_trans import add_lang_support

# Load category definitions once at startup
_CATEGORIES_PATH = os.path.join(os.path.dirname(__file__), "categories.json")
with open(_CATEGORIES_PATH, "r", encoding="utf-8") as _f:
    _CATEGORIES = json.load(_f)


def _detect_category(text: str) -> str:
    """Detect query category using keyword matching. Returns category name."""
    if not text:
        return "General"
    lowered = text.lower()
    scores = {}
    for category, cfg in _CATEGORIES.items():
        if category == "General":
            continue
        score = sum(1 for kw in cfg["keywords"] if kw in lowered)
        if score > 0:
            scores[category] = score
    if not scores:
        return "General"
    return max(scores, key=lambda k: scores[k])


def _enrich_query(query: str, category: str) -> str:
    """Append category-specific boost terms to improve Milvus retrieval."""
    boost = _CATEGORIES.get(category, {}).get("search_boost", "")
    if boost:
        return f"{query} {boost}"
    return query

load_dotenv()

azure_api_key  = os.getenv("API_Key")
azure_endpoint = os.getenv("End_point")
azure_api_version = os.getenv("API_version")

client = AzureOpenAI(
    azure_endpoint=azure_endpoint,
    api_key=azure_api_key,
    api_version=azure_api_version
)

# Milvus + local embedding (replaces DeepLake + Azure embedding)
milvus = MilvusClient(uri="http://localhost:19530")
embed_model = SentenceTransformer("all-MiniLM-L6-v2")
COLLECTION = "mirae_chunks"

rate_limiter = EmailRateLimiter()


def get_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _plain_context_text(text) -> str:
    if text is None:
        return ""
    return " ".join(str(text).replace("\r", " ").replace("\n", " ").split())


def search_milvus(query: str, top_k: int = 5) -> list:
    embedding = embed_model.encode([query]).tolist()
    results = milvus.search(
        collection_name=COLLECTION,
        data=embedding,
        limit=top_k,
        output_fields=["url", "title", "text"]
    )
    seen = set()
    chunks = []
    for hit in results[0]:
        text = hit["entity"]["text"]
        if text not in seen:
            seen.add(text)
            chunks.append(hit["entity"])
    return chunks

def search_human_verified_answers(query: str, top_k: int = 3) -> list:
    embedding = embed_model.encode([query]).tolist()
    results = milvus.search(
        collection_name=COLLECTION,
        data=embedding,
        limit=top_k,
        filter='url like "internal://rlhf/%"',
        output_fields=["url", "title", "text"]
    )

    verified = []
    seen = set()

    for hit in results[0]:
        entity = hit["entity"]
        url = entity.get("url", "")
        text = entity.get("text", "")

        if not url.startswith("internal://rlhf/"):
            continue

        if text not in seen:
            seen.add(text)
            verified.append(entity)

    return verified


def try_import_voice():
    try:
        from app.core.voice import create_transcription_pipeline
        return create_transcription_pipeline
    except Exception:
        return None


def try_import_image():
    try:
        from app.core.image_supportmain import extract_image_text
        return extract_image_text
    except Exception:
        return None


def try_import_pdf():
    try:
        from app.core.pdf_reader import extract_text_from_images
        return extract_text_from_images
    except Exception:
        return None


def process_emails_from_excel(
    email_content=None,
    faq_file=None,
    subject=None,
    category=None,
    remark=None,
    user_id="default_user",
    image_paths=None,
    voice_paths=None,
    pdf_paths=None,
    user_preferences=None,
    global_insights=None,
    conversation_history=None,
    negative_feedback_patterns=None,
):
    print(f"\nProcessing request for user: {user_id} at {datetime.now().strftime('%H:%M:%S')}")

    image_result = ""
    voice_result = ""
    extracted_text = ""
    image_total_cost, image_total_tokens = 0, 0
    voice_total_cost, voice_total_tokens_in, voice_total_tokens_out = 0, 0, 0
    pdf_total_cost, pdf_total_tokens = 0, 0

    extract_image_text = try_import_image()
    create_transcription_pipeline = try_import_voice()
    extract_text_from_images = try_import_pdf()

    def process_image(image):
        if extract_image_text:
            total_cost, total_image_token, image_context = extract_image_text(image)
            return total_cost, total_image_token, image_context
        return 0, 0, ""

    def process_voice(voice):
        if create_transcription_pipeline:
            pipeline = create_transcription_pipeline(voice)
            output = pipeline.run()
            audio_text = output[0]['task_output'].text
            return 0, 0, 0, audio_text
        return 0, 0, 0, ""

    def process_pdf(pdf_path):
        if extract_text_from_images and pdf_path.endswith('.pdf'):
            image_cost, total_pdf_tokens, image_context_full = extract_text_from_images(pdf_path)
            return image_cost, total_pdf_tokens, image_context_full
        # Fallback: pdfplumber
        try:
            import pdfplumber
            text = ""
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text += page.extract_text() or ""
            return 0, 0, text
        except Exception as e:
            print(f"PDF read error: {e}")
            return 0, 0, ""

    with concurrent.futures.ThreadPoolExecutor() as executor:
        image_futures = {executor.submit(process_image, img): img for img in (image_paths or [])}
        voice_futures = {executor.submit(process_voice, v): v for v in (voice_paths or [])}
        pdf_futures   = {executor.submit(process_pdf, pdf): pdf for pdf in (pdf_paths or [])}

        for future in concurrent.futures.as_completed(image_futures):
            try:
                cost, tokens, ctx = future.result()
                image_total_cost += cost
                image_total_tokens += tokens
                image_result += ctx
            except Exception as e:
                print(f"Image error: {e}")

        for future in concurrent.futures.as_completed(voice_futures):
            try:
                cost, tok_in, tok_out, ctx = future.result()
                voice_total_cost += cost
                voice_total_tokens_in += tok_in
                voice_total_tokens_out += tok_out
                voice_result += ctx
            except Exception as e:
                print(f"Voice error: {e}")

        for future in concurrent.futures.as_completed(pdf_futures):
            try:
                cost, tokens, ctx = future.result()
                pdf_total_cost += Decimal(str(cost))
                pdf_total_tokens += tokens
                extracted_text += ctx
            except Exception as e:
                print(f"PDF error: {e}")

    # Rate limit check
    limit_check = rate_limiter.check_limit(user_id)
    if not limit_check['allowed']:
        return {
            "status": "error",
            "error": "Rate limit exceeded",
            "message": limit_check['message'],
            "wait_time": limit_check['wait_time'],
            "user_id": user_id,
            "timestamp": get_timestamp(),
        }

    try:
        multi_intent_start = get_timestamp()
        multi_intent, multi_lingual, sentiment_analysis, prompt_sentiment, deep_link = analyze_email_content(
            email_content=email_content,
            image_text=image_result,
            voice_text=voice_result,
            pdf_text=extracted_text,
            subject=subject,
        )
        multi_intent_end = get_timestamp()

        # Translate non-English content to English for better Milvus search
        detected_language = None
        translated_email = email_content

        combined_text = " ".join(filter(None, [email_content, image_result, voice_result, extracted_text]))

        # Detect non-ASCII (Devanagari, Arabic, Chinese, etc.) → always translate these
        has_non_ascii = any(ord(c) > 127 for c in (combined_text or ""))
        should_translate = (multi_lingual == "Yes") or has_non_ascii

        if should_translate and combined_text.strip():
            try:
                detected_language, translated_combined = add_lang_support(combined_text)
                if detected_language and detected_language.lower() not in ("english",):
                    translated_email = translated_combined
                    logger.info(f"Translated from {detected_language} → English for search.")
                    # If single non-English language, force multilingual flag so LLM responds bilingually
                    if multi_lingual != "Yes":
                        multi_lingual = "Yes"
                else:
                    detected_language = "English"
            except Exception as e:
                logger.warning(f"Translation failed, using original text: {e}")

        # Detect query category and enrich Milvus search query
        raw_query = " ".join(filter(None, [translated_email, image_result, voice_result, extracted_text]))
        detected_category = _detect_category(raw_query)
        query = _enrich_query(raw_query, detected_category)
        logger.info(f"Query category: {detected_category}")

        email_gen_start = get_timestamp()

        # Search Milvus with enriched query
        verified_answers = search_human_verified_answers(query, top_k=3)
        chunks = search_milvus(query, top_k=5)

        verified_context = " ".join([
            _plain_context_text(c["text"]) for c in verified_answers
        ])

        scraped_context = " ".join([
            _plain_context_text(c["text"]) for c in chunks
            if not str(c.get("url", "")).startswith("internal://rlhf/")
        ])

        context = f"""
HUMAN VERIFIED ANSWERS:
{verified_context}

SCRAPED MSTOCK CONTEXT:
{scraped_context}
"""

        formatted_results = (
            [{"text": _plain_context_text(c["text"]), "source": "human_verified"} for c in verified_answers]
            + [{"text": _plain_context_text(c["text"]), "source": "scraped"} for c in chunks]
        )

        # Generate response (pass original content so tone/language is preserved in reply)
        response, prompt, system_content = generate_dynamic_response(
            email_content=email_content,
            multi_intent=multi_intent,
            sentiment_analysis=sentiment_analysis,
            multi_lingual=multi_lingual,
            detected_language=detected_language,
            context=context,
            subject=subject,
            image_text=image_result,
            voice_text=voice_result,
            user_preferences=user_preferences,
            global_insights=global_insights,
            conversation_history=conversation_history,
            negative_feedback_patterns=negative_feedback_patterns,
            pdf_text=extracted_text,
            remark=remark or "No remark provided"
        )
        email_gen_end = get_timestamp()

        cost_analysis = [
            {"image_extraction_cost": {"total_token": str(image_total_tokens), "total_cost": str(image_total_cost)}},
            {"audio_extraction_cost": {"input_tokens": str(voice_total_tokens_in), "output_tokens": str(voice_total_tokens_out), "total_cost": str(voice_total_cost)}},
            {"pdf_extraction_cost": {"total_token": str(pdf_total_tokens), "total_cost": str(pdf_total_cost)}},
            {"Email_generation_cost": {"total_cost": "0", "total_tokens": "0"}},
        ]

        return {
            "status": "success",
            "email_content": email_content,
            "image_result": image_result,
            "voice_result": voice_result,
            "extracted_text": extracted_text,
            "multi_intent": multi_intent,
            "multi_lingual": multi_lingual,
            "detected_language": detected_language,
            "detected_category": detected_category,
            "deep_link": deep_link,
            "sentiment_analysis": sentiment_analysis,
            "context": formatted_results,
            "output": response,
            "Cost_analysis": cost_analysis,
            "rate_limit_info": {
                "message": limit_check['message'],
                "remaining_emails": limit_check['remaining'],
            },
            "timestamps": {
                "multi_intent_analysis_start": multi_intent_start,
                "multi_intent_analysis_end": multi_intent_end,
                "email_generation_start": email_gen_start,
                "email_generation_end": email_gen_end,
            },
            "user_id": user_id,
            "timestamp": get_timestamp(),
            "wait_time": limit_check["wait_time"]
        }

    except Exception as e:
        traceback.print_exc()
        return {
            "status": "error",
            "error": str(e),
            "user_id": user_id,
            "timestamp": get_timestamp()
        }
