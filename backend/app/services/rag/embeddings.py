"""Bilingual (English + Hindi) Vector Embedding Pipeline (Step 07).

Supports:
- local_hybrid (default, zero-cost, offline 384-d): L2-normalized semantic hashing with
  English/Hindi/Hinglish domain term canonicalization & character n-grams.
- bedrock_titan_v2 (opt-in when LIVE_TEST_APPROVED=True): Amazon Bedrock Titan Text Embeddings V2.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
from typing import Iterable, List, Optional
import numpy as np
from app.core.config import settings

# Cross-lingual Hindi / Hinglish -> canonical English technical concept bridge
HINDI_TECH_SYNONYMS: dict[str, str] = {
    "ट्रेलर": "trailer",
    "मैकेनिकल": "mechanical tms",
    "सस्पेंशन": "suspension",
    "एयर": "air tas",
    "एक्सल": "axle ta",
    "टॉर्क": "torque tightening nm",
    "टाइटनिंग": "tightening torque",
    "नट": "nut bolt fastener",
    "बोल्ट": "bolt fastener",
    "यू बोल्ट": "u bolt",
    "ग्रीस": "grease lubrication",
    "ग्रीसिंग": "greasing lubrication",
    "मेंटेनेंस": "maintenance preventive schedule",
    "प्रिवेंटिव": "preventive maintenance schedule",
    "शेड्यूल": "schedule interval",
    "वारंटी": "warranty period coverage",
    "पार्ट्स": "parts description exploded view",
    "पुर्जे": "parts description",
    "ब्रेक": "brake lining drum",
    "लाइनिंग": "lining brake",
    "रिवेट": "rivet brake lining",
    "रिवेट्स": "rivets brake lining",
    "हब": "hub bearing end float",
    "बेयरिंग": "bearing hub",
    "पहिया": "wheel nut stud",
    "व्हील": "wheel nut stud",
    "टायर": "tyre rotation alignment",
    "एलाइनमेंट": "alignment axle",
    "लीफ स्प्रिंग": "leaf spring",
    "एयर स्प्रिंग": "air spring bellow",
    "बेलो": "bellow ride height",
    "लिफ्ट एक्सल": "lift axle loaded laden",
    "सर्विस": "service centre authorised",
    "सेंटर": "centre service",
    "क्या करें": "dos safety installation maintenance servicing",
    "क्या न करें": "donts precautions avoid",
    "सावधानियां": "donts precautions safety",
    "दैनिक": "daily check",
    "पहला": "first run 500",
    "किमी": "km kms",
    "किलोमीटर": "km kms",
    "वजन": "weight overloading",
    "ओवरलोड": "overloading void warranty",
    "वेल्डिंग": "welding side faces axle beam",
    "जैक": "jack spring seat safety",
    "पुश रॉड": "push rod travel stroke 44 mm",
    "शॉक": "shock absorber damper",
    "बश": "bush bushes",
    "पिवोट": "pivot centre pin",
    "इक्वलाइज़र": "equalizer rocker",
    "वियर पैड": "wear pad",
    # Hinglish / transliterated aliases
    "kya kare": "dos",
    "kya na kare": "donts precautions",
    "batao": "explain",
    "samjhao": "explain",
    "nahi samjha": "didnt understand simple step by step",
    "chota": "brief",
    "detail": "detailed",
    "sawal": "question assessment",
    "kitna": "value specification",
    "kitne": "value specification",
    "kahan": "where location service centre",
}

_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0900-\u097F]+")


def canonicalize_bilingual(text: str) -> str:
    low = (text or "").lower()
    extras: list[str] = []
    for key, mapped in HINDI_TECH_SYNONYMS.items():
        if key in low:
            extras.append(mapped)
    if extras:
        return f"{low} " + " ".join(extras)
    return low


def _feature_hash(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
    return idx, sign


_ST_MODEL_CACHE: dict[str, object] = {}
_ST_INIT_LOCK = threading.Lock()


class EmbeddingService:
    def __init__(self, provider: Optional[str] = None, dim: Optional[int] = None):
        self.provider = provider or settings.EMBEDDING_PROVIDER
        self.dim = dim or settings.EMBEDDING_DIM
        self.is_warmed = False
        self.warmup_ms: Optional[float] = None

    def warm_up(self) -> float:
        """Thread-safely initializes and warms up the configured embedding model once per worker."""
        t0 = time.perf_counter()
        _ = self.embed_text("trailer suspension warmup")
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.is_warmed = True
        self.warmup_ms = elapsed_ms
        return elapsed_ms

    @property
    def model_label(self) -> str:
        if self.provider == "bedrock_titan_v2" and settings.LIVE_TEST_APPROVED:
            return settings.BEDROCK_EMBEDDING_MODEL_ID
        if self.provider == "sentence_transformer":
            return "paraphrase-multilingual-MiniLM-L12-v2"
        return f"local_hybrid_{self.dim}"

    def embed_text(self, text: str) -> List[float]:
        if self.provider == "bedrock_titan_v2" and settings.LIVE_TEST_APPROVED:
            return self._embed_bedrock(text)
        if self.provider == "sentence_transformer":
            return self._embed_sentence_transformer(text)
        return self._embed_local(text)

    def _embed_sentence_transformer(self, text: str) -> List[float]:
        model_name = "paraphrase-multilingual-MiniLM-L12-v2"
        if model_name not in _ST_MODEL_CACHE:
            with _ST_INIT_LOCK:
                if model_name not in _ST_MODEL_CACHE:
                    from sentence_transformers import SentenceTransformer
                    _ST_MODEL_CACHE[model_name] = SentenceTransformer(model_name, device="cpu")
        model = _ST_MODEL_CACHE[model_name]
        vec = model.encode(canonicalize_bilingual(text), normalize_embeddings=True)
        return [round(float(x), 6) for x in vec]

    def embed_batch(self, texts: Iterable[str]) -> List[List[float]]:
        return [self.embed_text(t) for t in texts]

    def _embed_local(self, text: str) -> List[float]:
        norm_text = canonicalize_bilingual(text)
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = _TOKEN_RE.findall(norm_text)
        if not tokens:
            return vec.tolist()

        for tok in tokens:
            idx, sign = _feature_hash(f"w:{tok}", self.dim)
            vec[idx] += sign * (1.8 if tok.isdigit() else 1.2)
            if len(tok) >= 3:
                for n in (3, 4):
                    for i in range(max(0, len(tok) - n + 1)):
                        idx_g, sign_g = _feature_hash(f"g{n}:{tok[i:i+n]}", self.dim)
                        vec[idx_g] += sign_g * 0.25

        for i in range(len(tokens) - 1):
            idx_b, sign_b = _feature_hash(f"b:{tokens[i]}_{tokens[i+1]}", self.dim)
            vec[idx_b] += sign_b * 0.9

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return [round(float(x), 6) for x in vec]

    def _embed_bedrock(self, text: str) -> List[float]:
        import boto3
        client = boto3.client("bedrock-runtime", region_name=settings.AWS_REGION)
        body = json.dumps({"inputText": text[:8000], "dimensions": self.dim, "normalize": True})
        resp = client.invoke_model(modelId=settings.BEDROCK_EMBEDDING_MODEL_ID, body=body)
        payload = json.loads(resp["body"].read())
        return [float(x) for x in payload["embedding"]]


def cosine_similarity(a: Optional[List[float]], b: Optional[List[float]]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na == 0.0 or nb == 0.0:
        return 0.0
    sim = float(np.dot(va, vb) / (na * nb))
    if math.isnan(sim):
        return 0.0
    return sim


embedding_service = EmbeddingService()
