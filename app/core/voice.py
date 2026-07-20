import os
from openai import AzureOpenAI
from dotenv import load_dotenv

load_dotenv()

_client = AzureOpenAI(
    azure_endpoint=os.getenv("End_point"),
    api_key=os.getenv("API_Key"),
    api_version=os.getenv("API_version"),
)

WHISPER_DEPLOYMENT = os.getenv("WHISPER_DEPLOYMENT", "whisper")


def transcribe_audio(audio_path: str) -> str:
    """Transcribe an audio file using Azure OpenAI Whisper."""
    with open(audio_path, "rb") as f:
        result = _client.audio.transcriptions.create(
            model=WHISPER_DEPLOYMENT,
            file=f,
        )
    return result.text or ""


class _TranscriptionPipeline:
    """Minimal pipeline wrapper so appV2.py's existing call pattern still works."""
    def __init__(self, audio_path: str):
        self.audio_path = audio_path

    def run(self):
        text = transcribe_audio(self.audio_path)
        class _Out:
            pass
        out = _Out()
        out.text = text
        return [{"task_output": out}]


def create_transcription_pipeline(audio_path: str) -> _TranscriptionPipeline:
    return _TranscriptionPipeline(audio_path)
