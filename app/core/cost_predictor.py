# from token_counter import count_tokens
# from typing import Optional, Tuple
# from decimal import Decimal, ROUND_HALF_UP


# def calculate_cost(input_text: Optional[str] = None, output_text: Optional[str] = None,output_token_count: Optional[int] = None,
#                    audio_duration_sec: Optional[int] = None, model_name: str = 'gpt-4o') -> Tuple[Optional[str], Optional[int], Optional[int]]:
#     """
#     Calculates the cost and tokens for processing input and output text, or audio.
#     Returns (cost, input_tokens, output_tokens).
#     """
#     try:
#         # Define pricing based on model_name
#         pricing = {
#             'gpt-4o': {'input': 0.0025, 'output': 0.01},
#             'gpt-3.5-turbo': {'input': 0.0015, 'output': 0.002},
#             'whisper-1': {'audio': 0.006},  # Example cost per second of audio for Whisper
#             'text-embedding-3-small': {'embedding': 0.00002},  # Cost per 1,000 tokens
#             'text-embedding-3-large': {'embedding': 0.00013},  # Cost per 1,000 tokens
#             'ada-v2': {'embedding': 0.0001}                   # Cost per 1,000 tokens
#         }

#         if model_name not in pricing:
#             raise ValueError(f"Unsupported model '{model_name}'.")

#         # Audio processing for Whisper model
#         if model_name == 'whisper-1' and audio_duration_sec is not None:
#             total_cost = Decimal((audio_duration_sec / 60) * pricing[model_name]['audio']).quantize(Decimal('0.0000001'), rounding=ROUND_HALF_UP)
#             return total_cost, audio_duration_sec, None

#         # Embedding processing for embedding models
#         if model_name in ['text-embedding-3-small', 'text-embedding-3-large', 'ada-v2']:
#             tokens = count_tokens(input_text) if input_text else 0
#             cost_per_1000_tokens = pricing[model_name]['embedding']
#             total_cost = Decimal((tokens / 1000) * cost_per_1000_tokens).quantize(Decimal('0.0000001'), rounding=ROUND_HALF_UP)
#             return total_cost, tokens, None

#         # For other models, calculate token counts
#         input_tokens = count_tokens(input_text) if input_text else 0
#         if output_token_count:
#             output_tokens = output_token_count
#         else:
#             output_tokens = count_tokens(output_text) if output_text else 0
#         cost_per_input_token = pricing[model_name]['input']
#         cost_per_output_token = pricing[model_name]['output']
#         total_cost = Decimal(((input_tokens / 1000) * cost_per_input_token +
#                               (output_tokens / 1000) * cost_per_output_token)).quantize(Decimal('0.0000001'), rounding=ROUND_HALF_UP)

#         return total_cost, input_tokens, output_tokens

#     except Exception as e:
#         print(f"Error in calculate_cost: {e}")
#         return None, None, None

def count_tokens(text: str, model: str = "gpt-4o") -> int:
    try:
        import tiktoken
        enc = tiktoken.encoding_for_model(model)
        return len(enc.encode(text or ""))
    except Exception:
        return max(1, len((text or "").split()))
from typing import Optional, Tuple
from decimal import Decimal, ROUND_HALF_UP


def calculate_cost(input_text: Optional[str] = None, output_text: Optional[str] = None, output_token_count: Optional[int] = None,
                   audio_duration_sec: Optional[int] = None, image_token_count: Optional[int] = None, model_name: str = 'gpt-4o') -> Tuple[Optional[str], Optional[int], Optional[int]]:

    """
    Calculates the cost and tokens for processing input and output text, audio, or images.
    Returns (cost, input_tokens, output_tokens).
    """

    try:
        # Define pricing based on model_name
        pricing = {
            'gpt-4o': {'input': 0.0025, 'output': 0.01},
            'gpt-3.5-turbo': {'input': 0.0015, 'output': 0.002},
            'whisper-1': {'audio': 0.006},  # Example cost per second of audio for Whisper
            'text-embedding-3-small': {'embedding': 0.00002},  # Cost per 1,000 tokens
            'text-embedding-3-large': {'embedding': 0.00013},  # Cost per 1,000 tokens
            'ada-v2': {'embedding': 0.0001},  # Cost per 1,000 tokens
            'gpt-4-turbo-vision': {'image': 0.01}  # Cost per 1,000 image tokens
        }

        if model_name not in pricing:
            raise ValueError(f"Unsupported model '{model_name}'.")

        # Audio processing for Whisper model
        if model_name == 'whisper-1' and audio_duration_sec is not None:
            total_cost = Decimal((audio_duration_sec / 60) * pricing[model_name]['audio']).quantize(Decimal('0.0000001'), rounding=ROUND_HALF_UP)
            return total_cost, audio_duration_sec, None

        # Embedding processing for embedding models
        if model_name in ['text-embedding-3-small', 'text-embedding-3-large', 'ada-v2']:
            tokens = count_tokens(input_text) if input_text else 0
            cost_per_1000_tokens = pricing[model_name]['embedding']
            total_cost = Decimal((tokens / 1000) * cost_per_1000_tokens).quantize(Decimal('0.0000001'), rounding=ROUND_HALF_UP)
            return total_cost, tokens, None

        # Image processing for GPT-4 Turbo Vision
        if model_name == 'gpt-4-turbo-vision' and image_token_count is not None:
            cost_per_1000_tokens = pricing[model_name]['image']
            total_cost = Decimal((image_token_count / 1000) * cost_per_1000_tokens).quantize(Decimal('0.0000001'), rounding=ROUND_HALF_UP)
            return total_cost, image_token_count, None

        # For other models, calculate text token counts
        input_tokens = count_tokens(input_text) if input_text else 0
        output_tokens = output_token_count if output_token_count else (count_tokens(output_text) if output_text else 0)
        
        cost_per_input_token = pricing[model_name]['input']
        cost_per_output_token = pricing[model_name]['output']
        total_cost = Decimal(((input_tokens / 1000) * cost_per_input_token +
                              (output_tokens / 1000) * cost_per_output_token)).quantize(Decimal('0.0000001'), rounding=ROUND_HALF_UP)

        return total_cost, input_tokens, output_tokens

    except Exception as e:
        print(f"Error in calculate_cost: {e}")
        return None, None, None
