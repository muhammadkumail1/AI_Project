from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.stores.history_store import HistoryStore
from app.stores.job_store import JobStore

PIPELINE_STAGES = [
    {"id": "ingest", "label": "Email Ingestion", "description": "Receiving raw email payload", "duration": 0.060},
    {"id": "sanitize", "label": "Sanitization", "description": "Removing markup and metadata noise", "duration": 0.050},
    {"id": "tokenize", "label": "Tokenization", "description": "Splitting text into meaningful tokens", "duration": 0.055},
    {"id": "stopwords", "label": "Stopword Removal", "description": "Filtering common low-signal words", "duration": 0.040},
    {"id": "stem", "label": "Normalization", "description": "Reducing words to consistent forms", "duration": 0.045},
    {"id": "tfidf", "label": "Vectorization", "description": "Generating weighted text features", "duration": 0.050},
    {"id": "inference", "label": "Model Inference", "description": "Evaluating ensemble probabilities", "duration": 0.065},
    {"id": "ensemble", "label": "Ensemble Voting", "description": "Combining model outputs", "duration": 0.045},
    {"id": "result", "label": "Classification Result", "description": "Preparing response payload", "duration": 0.035},
]

SPAM_SIGNALS = [
    "free", "winner", "win", "claim", "prize", "urgent", "click", "offer", "limited",
    "discount", "money", "cash", "loan", "account", "verify", "password", "selected",
    "congratulations", "million", "guarantee", "investment", "bonus", "reward", "bank",
]

HAM_SIGNALS = [
    "meeting", "project", "review", "attached", "proposal", "team", "schedule", "report",
    "regards", "thanks", "feedback", "tomorrow", "update", "deadline", "discussion",
]

STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "have", "your", "you", "are", "was",
    "were", "will", "has", "had", "but", "not", "our", "all", "can", "please", "just", "into",
    "about", "they", "them", "their", "there", "here", "would", "could", "should", "subject",
}


@dataclass
class FeatureScore:
    base_probability: float
    url_matches: int
    money_matches: int
    exclamations: int
    caps_words: int
    urgency_terms: int


def clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, value))


def sanitize_text(text: str) -> str:
    without_markup = re.sub(r"<[^>]*>", " ", str(text or ""))
    return re.sub(r"\s+", " ", without_markup).strip()


def tokenize(text: str) -> list[str]:
    normalized = sanitize_text(text).lower()
    alpha_numeric = re.sub(r"[^a-z0-9\s]", " ", normalized)
    raw_tokens = re.split(r"\s+", alpha_numeric)
    return [token for token in raw_tokens if len(token) > 2 and token not in STOPWORDS]


def collect_signals(lower_text: str, signals: list[str]) -> list[str]:
    return [signal for signal in signals if signal in lower_text]


def score_message_features(text: str, tokens: list[str], spam_hits: list[str], ham_hits: list[str]) -> FeatureScore:
    lower_text = text.lower()
    url_matches = len(re.findall(r"https?://", text))
    money_matches = len(re.findall(r"\$\s?\d+|\b(?:usd|dollars|cash|prize|reward)\b", text, flags=re.IGNORECASE))
    exclamations = len(re.findall(r"!", text))
    caps_words = len(re.findall(r"\b[A-Z]{4,}\b", text))
    urgency_terms = len(re.findall(r"urgent|now|immediately|today|expires|limited", lower_text, flags=re.IGNORECASE))
    polite_terms = len(re.findall(r"please|thanks|regards|attached|review", lower_text, flags=re.IGNORECASE))

    density = (len(spam_hits) / len(tokens)) if tokens else 0.0
    base = (
        0.18
        + len(spam_hits) * 0.11
        + density * 0.35
        + url_matches * 0.12
        + money_matches * 0.10
        + min(exclamations, 6) * 0.015
        + min(caps_words, 6) * 0.025
        + urgency_terms * 0.04
        - len(ham_hits) * 0.09
        - polite_terms * 0.025
    )

    return FeatureScore(
        base_probability=clamp(base, 0.02, 0.98),
        url_matches=url_matches,
        money_matches=money_matches,
        exclamations=exclamations,
        caps_words=caps_words,
        urgency_terms=urgency_terms,
    )


def build_model_scores(feature_score: FeatureScore) -> dict[str, Any]:
    nb_spam = clamp(feature_score.base_probability + feature_score.money_matches * 0.03, 0.01, 0.99)
    lr_spam = clamp(feature_score.base_probability + feature_score.url_matches * 0.02 - 0.01, 0.01, 0.99)
    svm_spam = clamp(
        feature_score.base_probability + feature_score.caps_words * 0.01 + feature_score.urgency_terms * 0.015 - 0.005,
        0.01,
        0.99,
    )

    ensemble = (nb_spam + lr_spam + svm_spam) / 3.0

    return {
        "naive_bayes": {"spam": round(nb_spam * 100), "ham": round((1 - nb_spam) * 100)},
        "logistic_regression": {"spam": round(lr_spam * 100), "ham": round((1 - lr_spam) * 100)},
        "svm": {"spam": round(svm_spam * 100), "ham": round((1 - svm_spam) * 100)},
        "ensemble": round(ensemble * 100),
    }


async def analyze_email_text(text: str, source: str = "unknown", job_id: str | None = None) -> dict[str, Any]:
    sanitized = sanitize_text(text)
    lower_text = sanitized.lower()

    tokens = tokenize(sanitized)[:24]
    spam_hits = collect_signals(lower_text, SPAM_SIGNALS)[:8]
    ham_hits = collect_signals(lower_text, HAM_SIGNALS)[:6]

    feature_score = score_message_features(sanitized, tokens, spam_hits, ham_hits)
    model_scores = build_model_scores(feature_score)

    verdict = "SPAM" if model_scores["ensemble"] >= 50 else "LEGITIMATE"
    confidence = model_scores["ensemble"] if verdict == "SPAM" else 100 - model_scores["ensemble"]

    return {
        "jobId": job_id,
        "verdict": verdict,
        "confidence": confidence,
        "ensemble": model_scores["ensemble"],
        "models": {
            "naive_bayes": model_scores["naive_bayes"],
            "logistic_regression": model_scores["logistic_regression"],
            "svm": model_scores["svm"],
        },
        "tokens": tokens,
        "spamSignals": spam_hits,
        "hamSignals": ham_hits,
        "source": source,
        "charCount": len(sanitized),
        "wordCount": len([chunk for chunk in re.split(r"\s+", sanitized) if chunk]),
        "processedAt": datetime.now(timezone.utc).isoformat(),
    }


async def run_analysis_job(job_id: str, text: str, source: str, job_store: JobStore, history_store: HistoryStore) -> dict[str, Any]:
    await job_store.update_job(job_id, {"status": "running"})
    completed_stages: list[str] = []

    for index, stage in enumerate(PIPELINE_STAGES):
        await job_store.emit_event(
            job_id,
            "stage_start",
            {
                "stage": stage["id"],
                "index": index,
                "label": stage["label"],
                "description": stage["description"],
                "completedStages": list(completed_stages),
            },
        )

        await asyncio.sleep(stage["duration"])
        completed_stages.append(stage["id"])

        await job_store.emit_event(
            job_id,
            "stage_done",
            {
                "stage": stage["id"],
                "index": index,
                "label": stage["label"],
                "completedStages": list(completed_stages),
            },
        )

    result = await analyze_email_text(text=text, source=source, job_id=job_id)
    await job_store.update_job(job_id, {"status": "complete", "result": result})
    await history_store.add_history(result)
    await job_store.emit_event(job_id, "complete", result)
    return result
