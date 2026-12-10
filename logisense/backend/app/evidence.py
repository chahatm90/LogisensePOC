"""Evidence analysis (diagram step 5).

Each evidence type goes to its own AI capability:
  invoice -> field extraction   (cloud phase: Azure Content Understanding)
  email   -> Azure Language     (sentiment, key phrases, PII redaction)
  voice   -> Azure Speech       (speech to text)
  photo   -> gpt-5-mini vision  (damage description)

AI_MODE=mock gives deterministic local results so the whole app runs without Azure.
"""
import base64
import io
import json
import re
import tempfile
from pathlib import Path

from pypdf import PdfReader

from .config import settings
from .models import Shipment

KINDS = ("invoice", "email", "voice", "photo")

NEGATIVE_WORDS = ["delay", "delayed", "stuck", "held", "damage", "damaged", "failed", "failure", "complaint",
                  "unacceptable", "urgent", "problem", "issue", "broken", "lost", "power", "warm"]
POSITIVE_WORDS = ["thank", "resolved", "on time", "delivered", "good", "fine", "ok", "great"]
LOGISTICS_PHRASES = ["customs", "customs hold", "reefer", "power outage", "no power", "battery", "delay", "temperature",
                     "excursion", "damaged box", "dented", "data logger", "gate", "border", "driver", "warehouse"]
PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{7,}\d")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


# ---------------------------------------------------------------- helpers
def _pdf_text(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception:
        return ""


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


# ---------------------------------------------------------------- mock
def _mock_invoice(data: bytes, filename: str, shipment: Shipment) -> dict:
    text = _pdf_text(data) if filename.lower().endswith(".pdf") else _decode_text(data)
    fields = {
        "shipment_id": (re.search(r"SHP-\d+", text) or [None])[0] or shipment.id,
        "carrier": shipment.carrier,
        "origin": shipment.origin,
        "destination": shipment.destination,
        "temperature_range": f"{shipment.temp_min:g}-{shipment.temp_max:g} C",
        "total_cost": None,
    }
    carrier = re.search(r"Carrier:\s*(.+)", text)
    if carrier:
        fields["carrier"] = carrier.group(1).strip()
    rng = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)\s*°?\s*C", text)
    if rng:
        fields["temperature_range"] = f"{rng.group(1)}-{rng.group(2)} C"
    cost = re.search(r"(?:Total|Amount)[^\d]{0,20}([\d,]+\.?\d*)\s*(EUR|USD|INR)?", text, re.I)
    if cost:
        fields["total_cost"] = f"{cost.group(1)} {cost.group(2) or ''}".strip()
    return {"engine": "mock (regex on PDF text)", "fields": fields, "text_found": bool(text.strip())}


def _mock_email(text: str) -> dict:
    lower = text.lower()
    neg = sum(lower.count(w) for w in NEGATIVE_WORDS)
    pos = sum(lower.count(w) for w in POSITIVE_WORDS)
    sentiment = "negative" if neg > pos else "positive" if pos > neg else "neutral"
    redacted = PHONE_RE.sub("[PHONE]", EMAIL_RE.sub("[EMAIL]", text))
    pii = []
    if EMAIL_RE.search(text):
        pii.append("Email")
    if PHONE_RE.search(text):
        pii.append("PhoneNumber")
    phrases = [p for p in LOGISTICS_PHRASES if p in lower]
    return {"engine": "mock (keyword rules)", "sentiment": sentiment, "key_phrases": phrases,
            "pii_categories": pii, "redacted_text": redacted}


def _mock_voice(data: bytes, filename: str) -> dict:
    if filename.lower().endswith(".txt"):
        return {"engine": "mock (text file used as transcript)", "transcript": _decode_text(data).strip()}
    return {"engine": "mock", "transcript": "[Audio received. Set AI_MODE=azure to transcribe with Azure Speech, "
                                             "or upload a .txt transcript in mock mode.]"}


def _mock_photo(data: bytes, filename: str) -> dict:
    return {"engine": "mock", "description": f"[Photo '{filename}' received ({len(data) // 1024} KB). "
                                             "Set VISION_MODE=azure (needs an image-capable model) for a damage description.]",
            "damage_detected": None}


# ---------------------------------------------------------------- azure
def _chat(messages: list, json_mode: bool = False) -> str:
    from .azure_clients import openai_client

    client = openai_client()
    kwargs = dict(model=settings.chat_deployment, messages=messages, max_completion_tokens=4000)
    if json_mode:
        try:
            resp = client.chat.completions.create(response_format={"type": "json_object"}, **kwargs)
        except Exception:  # noqa: BLE001  some models (e.g. gpt-oss) do not support JSON mode
            resp = client.chat.completions.create(**kwargs)
    else:
        resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


def _json_from(text: str) -> dict:
    """Parse JSON even if the model wrapped it in prose or a code fence."""
    try:
        return json.loads(text)
    except ValueError:
        match = re.search(r"\{.*\}", text, re.S)
        return json.loads(match.group(0)) if match else {}


def _azure_invoice(data: bytes, filename: str, shipment: Shipment) -> dict:
    # Local phase: PDF text + gpt-5-mini. Cloud phase: swap for Content Understanding prebuilt-invoice.
    text = _pdf_text(data) if filename.lower().endswith(".pdf") else _decode_text(data)
    prompt = ("Extract these fields from the shipping invoice as JSON with keys shipment_id, carrier, origin, "
              "destination, temperature_range, total_cost. Use null when missing.\n\n" + text[:15000])
    fields = _json_from(_chat([{"role": "user", "content": prompt}], json_mode=True))
    return {"engine": f"azure ({settings.chat_deployment} on PDF text)", "fields": fields, "text_found": bool(text.strip())}


def _azure_email(text: str) -> dict:
    from .azure_clients import language_client

    client = language_client()
    sentiment = client.analyze_sentiment([text])[0]
    phrases = client.extract_key_phrases([text])[0]
    pii = client.recognize_pii_entities([text])[0]
    return {"engine": "azure (Azure Language)", "sentiment": sentiment.sentiment,
            "key_phrases": list(phrases.key_phrases)[:10],
            "pii_categories": sorted({e.category for e in pii.entities}),
            "redacted_text": pii.redacted_text}


def _azure_voice(data: bytes, filename: str) -> dict:
    import threading

    import azure.cognitiveservices.speech as speechsdk

    if not (settings.speech_key and settings.speech_region):
        raise RuntimeError("AI_MODE=azure needs SPEECH_KEY and SPEECH_REGION in .env")
    if not filename.lower().endswith(".wav"):
        return {"engine": "azure (Azure Speech)", "transcript": "[Please upload the voice note as a .wav file.]"}
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(data)
        path = tmp.name
    config = speechsdk.SpeechConfig(subscription=settings.speech_key, region=settings.speech_region)
    recognizer = speechsdk.SpeechRecognizer(speech_config=config, audio_config=speechsdk.audio.AudioConfig(filename=path))
    parts, done = [], threading.Event()
    recognizer.recognized.connect(
        lambda e: parts.append(e.result.text) if e.result.reason == speechsdk.ResultReason.RecognizedSpeech else None)
    recognizer.session_stopped.connect(lambda e: done.set())
    recognizer.canceled.connect(lambda e: done.set())
    recognizer.start_continuous_recognition()
    done.wait(timeout=180)
    recognizer.stop_continuous_recognition()
    Path(path).unlink(missing_ok=True)
    return {"engine": "azure (Azure Speech)", "transcript": " ".join(parts).strip()}


def _azure_photo(data: bytes, filename: str) -> dict:
    ext = filename.rsplit(".", 1)[-1].lower()
    mime = "image/png" if ext == "png" else "image/jpeg"
    url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    content = _chat([{
        "role": "user",
        "content": [
            {"type": "text", "text": "This is a photo of a pharmaceutical shipment package. Respond as JSON with keys "
                                     "description (2-3 sentences on visible damage, labels, temperature indicators) "
                                     "and damage_detected (true/false)."},
            {"type": "image_url", "image_url": {"url": url}},
        ],
    }], json_mode=True)
    parsed = _json_from(content)
    return {"engine": f"azure ({settings.chat_deployment} vision)", **parsed}


# ---------------------------------------------------------------- entry point
def analyze(kind: str, filename: str, data: bytes, shipment: Shipment) -> dict:
    azure = settings.ai_mode == "azure"      # Language + Speech
    llm = settings.llm_mode == "azure"       # chat model (invoice text)
    vision = settings.vision_mode == "azure"  # image-capable model (photo)
    if kind == "invoice":
        return _azure_invoice(data, filename, shipment) if llm else _mock_invoice(data, filename, shipment)
    if kind == "email":
        text = _pdf_text(data) if filename.lower().endswith(".pdf") else _decode_text(data)
        return _azure_email(text) if azure else _mock_email(text)
    if kind == "voice":
        # A .txt "voice note" is already a transcript, so it skips Azure Speech even in azure mode.
        use_speech = azure and filename.lower().endswith(".wav")
        return _azure_voice(data, filename) if use_speech else _mock_voice(data, filename)
    if kind == "photo":
        return _azure_photo(data, filename) if vision else _mock_photo(data, filename)
    raise ValueError(f"Unknown evidence kind: {kind}")
