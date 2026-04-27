import os
import re
import math
import tempfile
from typing import Dict, Any, List, Optional

import fitz  # PyMuPDF
import joblib
import numpy as np
import pandas as pd
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

MODEL_DIR = "models"


# ============================================================
# Utility helpers
# ============================================================

def safe_float(x, default=0.0):
    try:
        return float(x)
    except Exception:
        return default


def clamp_score_0_100(x):
    x = safe_float(x, 0.0)
    return max(0, min(100, int(round(x))))


def normalize_0_1(x):
    x = safe_float(x, 0.0)
    return max(0.0, min(1.0, x))


def sentence_split(text: str) -> List[str]:
    if not text:
        return []
    parts = re.split(r'(?<=[.!?])\s+', text.strip())
    return [p.strip() for p in parts if p.strip()]


def safe_divide(a, b):
    return a / b if b else 0.0


def avg_sentence_length(text):
    sents = sentence_split(text)
    words = re.findall(r"\b\w+\b", text.lower())
    return safe_divide(len(words), len(sents))


def long_word_ratio(text, min_len=7):
    words = re.findall(r"\b\w+\b", text.lower())
    if not words:
        return 0.0
    long_words = [w for w in words if len(w) >= min_len]
    return len(long_words) / len(words)


def lexical_diversity(text):
    words = re.findall(r"\b\w+\b", text.lower())
    if not words:
        return 0.0
    return len(set(words)) / len(words)


def punctuation_density(text):
    punct_count = len(re.findall(r"[,\.;:!?()\-\[\]]", text))
    word_count = len(re.findall(r"\b\w+\b", text))
    return safe_divide(punct_count, word_count)


def text_length_words(text):
    return len(re.findall(r"\b\w+\b", text))


def score_to_level_01(score):
    score = normalize_0_1(score)
    if score < 0.33:
        return "Low"
    if score < 0.66:
        return "Medium"
    return "High"


def scale_01_to_100(score):
    return clamp_score_0_100(normalize_0_1(score) * 100)


# ============================================================
# PDF extraction
# ============================================================

def extract_text_from_pdf(path: str) -> str:
    doc = fitz.open(path)
    pages = []
    for page in doc:
        pages.append(page.get_text("text"))
    doc.close()
    return "\n".join(pages)


def extract_title_abstract_results_from_text(raw_text: str, fallback_title: str = ""):
    """
    Very simple heuristic extractor.
    Good enough for a class demo.
    """

    text = raw_text.strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    title = fallback_title.strip()
    if not title and lines:
        title = lines[0][:200]

    # Abstract
    abstract = ""
    abs_match = re.search(
        r"\babstract\b[:\s]*([\s\S]{50,3000}?)(?=\n\s*(1\.?\s+introduction|introduction|keywords|methods|materials|background)\b)",
        text,
        flags=re.IGNORECASE,
    )
    if abs_match:
        abstract = abs_match.group(1).strip()

    # Results / conclusion
    results = ""
    results_match = re.search(
        r"\b(results?|discussion|conclusion|results and discussion)\b[:\s]*([\s\S]{100,5000})",
        text,
        flags=re.IGNORECASE,
    )
    if results_match:
        results = results_match.group(2).strip()[:5000]

    # Fallbacks
    if not abstract:
        paragraphs = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 80]
        if paragraphs:
            abstract = paragraphs[0][:2500]

    if not results:
        paragraphs = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 80]
        if len(paragraphs) >= 2:
            results = paragraphs[-1][:3000]

    return {
        "title": title,
        "abstract": abstract,
        "results": results,
        "raw_text": text,
    }


# ============================================================
# Model loading
# ============================================================

def try_load_model(filename: str):
    path = os.path.join(MODEL_DIR, filename)
    if not os.path.exists(path):
        print(f"Model file not found: {filename}")
        return None

    try:
        model = joblib.load(path)
        print(f"Loaded model: {filename}")
        return model
    except Exception as e:
        print(f"Could not load {filename}: {e}")
        return None


MODELS = {
    "citation_needed": try_load_model("citation_needed.joblib"),
    "argument_quality": try_load_model("argument_quality.joblib"),
    "headline_accuracy": try_load_model("headline_accuracy.joblib"),
    "readability_score": try_load_model("readability_score.joblib"),
    "jargon_density": try_load_model("jargon_density.joblib"),
    "structural_complexity": try_load_model("structural_complexity.joblib"),
    "peer_review": try_load_model("peer_review.joblib"),
}


# ============================================================
# Feature builders
# ============================================================

def build_base_features(title: str, abstract: str, results: str):
    title_issues_flag = 0
    abstract_issues_flag = 0

    title_length = text_length_words(title)
    abstract_length = text_length_words(abstract)
    results_length = text_length_words(results)

    cognitive_input_text = (abstract or "") + " [SEP] " + (results or "")

    feats = {
        "title": title or "",
        "abstract": abstract or "",
        "results": results or "",
        "cognitive_input_text": cognitive_input_text,
        "title_length": title_length,
        "abstract_length": abstract_length,
        "results_length": results_length,
        "title_issues_flag": title_issues_flag,
        "abstract_issues_flag": abstract_issues_flag,
        "abstract_avg_sentence_len": avg_sentence_length(abstract or ""),
        "results_avg_sentence_len": avg_sentence_length(results or ""),
        "abstract_long_word_ratio": long_word_ratio(abstract or ""),
        "results_long_word_ratio": long_word_ratio(results or ""),
        "abstract_lexical_diversity": lexical_diversity(abstract or ""),
        "results_lexical_diversity": lexical_diversity(results or ""),
        "abstract_punctuation_density": punctuation_density(abstract or ""),
        "results_punctuation_density": punctuation_density(results or ""),
        "results_to_abstract_ratio": safe_divide(results_length, abstract_length),
    }

    return pd.DataFrame([feats]), feats


# ============================================================
# Highlight heuristics
# ============================================================

def detect_claim_like_sentences(text: str) -> List[str]:
    patterns = [
        r"\bstate[- ]of[- ]the[- ]art\b",
        r"\boutperform(s|ed)?\b",
        r"\bsignificant(ly)?\b",
        r"\bprove(s|d)?\b",
        r"\bdemonstrate(s|d)?\b",
        r"\bnovel\b",
        r"\bfirst\b",
        r"\bsuperior\b",
        r"\bguarantee(s|d)?\b",
    ]
    sents = sentence_split(text)
    flagged = []
    for s in sents:
        if any(re.search(p, s, flags=re.IGNORECASE) for p in patterns):
            flagged.append(s)
    return flagged[:5]


def detect_overclaim_signals(title: str, abstract: str, results: str) -> List[str]:
    highlights = []
    if re.search(r"\b(all|always|completely|universally|guaranteed)\b", title + " " + abstract, re.I):
        highlights.append("Title or abstract uses broad wording that may overstate the scope.")
    if len(results) < 100:
        highlights.append("Results section appears short, making strong headline claims harder to verify.")
    if re.search(r"\bpromising|breakthrough|revolutionary|transformative\b", abstract, re.I):
        highlights.append("Abstract uses promotional wording stronger than typical scientific reporting.")
    return highlights[:4]


def build_peer_review_concerns(title: str, abstract: str, results: str, citation_score: int, headline_score: int):
    strengths = []
    concerns = []

    if len(abstract) > 300:
        strengths.append("Abstract provides a reasonable amount of detail.")
    if len(results) > 300:
        strengths.append("Paper includes a non-trivial results or conclusion section.")
    if citation_score >= 70:
        strengths.append("Claims appear relatively well supported overall.")
    if headline_score >= 70:
        strengths.append("Headline and abstract are fairly aligned with the results.")

    if citation_score < 70:
        concerns.append("Some claims may require stronger citation support.")
    if headline_score < 70:
        concerns.append("Title or abstract may overstate the findings.")
    if len(results) < 150:
        concerns.append("Results evidence appears limited or under-explained.")
    if not concerns:
        concerns.append("No major concern detected, but a full peer review may still question methodology details.")

    return strengths[:3], concerns[:3]


# ============================================================
# Module runners
# ============================================================

def run_citation_module(title: str, abstract: str, results: str, X_df: pd.DataFrame):
    model = MODELS["citation_needed"]
    combined = f"{abstract} {results}".strip()

    claim_sents = detect_claim_like_sentences(combined)
    flagged_count = len(claim_sents)

    if model is not None:
        try:
            pred = model.predict_proba(X_df)[0][1] if hasattr(model, "predict_proba") else float(model.predict(X_df)[0])
            need_score = normalize_0_1(pred)
        except Exception:
            need_score = min(1.0, 0.2 + 0.15 * flagged_count)
    else:
        need_score = min(1.0, 0.2 + 0.15 * flagged_count)

    support_score = 100 - scale_01_to_100(need_score)

    if support_score >= 80:
        verdict = "Good"
    elif support_score >= 60:
        verdict = "Needs Attention"
    else:
        verdict = "High Risk"

    highlights = claim_sents or ["No strongly claim-like unsupported sentence was flagged by the heuristic."]

    return {
        "score": support_score,
        "verdict": verdict,
        "summary": f"{flagged_count} potentially unsupported claim-like sentence(s) detected.",
        "highlights": highlights[:3],
    }


def run_argument_quality_module(title: str, abstract: str, results: str, X_df: pd.DataFrame):
    model = MODELS["argument_quality"]

    abstract_words = text_length_words(abstract)
    results_words = text_length_words(results)
    ratio = safe_divide(results_words, max(abstract_words, 1))

    if model is not None:
        try:
            raw = model.predict(X_df)[0]
            score01 = normalize_0_1(raw)
        except Exception:
            score01 = min(1.0, 0.45 + 0.2 * min(ratio, 1.0))
    else:
        score01 = min(1.0, 0.45 + 0.2 * min(ratio, 1.0))

    score = scale_01_to_100(score01)

    if score >= 80:
        verdict = "Strong"
    elif score >= 60:
        verdict = "Moderate"
    else:
        verdict = "Weak"

    highlights = []
    if results_words >= abstract_words:
        highlights.append("Results section provides at least as much detail as the abstract summary.")
    else:
        highlights.append("Results section is shorter than the abstract, which may weaken support for conclusions.")
    highlights.append("Argument strength estimate is based on available abstract/results evidence.")

    return {
        "score": score,
        "verdict": verdict,
        "summary": "Estimated logical support between paper claims and reported results.",
        "highlights": highlights[:3],
    }


def run_headline_accuracy_module(title: str, abstract: str, results: str, X_df: pd.DataFrame):
    model = MODELS["headline_accuracy"]
    heuristic_flags = detect_overclaim_signals(title, abstract, results)

    if model is not None:
        try:
            raw = model.predict(X_df)[0]
            score01 = normalize_0_1(raw)
        except Exception:
            score01 = max(0.0, 0.8 - 0.15 * len(heuristic_flags))
    else:
        score01 = max(0.0, 0.8 - 0.15 * len(heuristic_flags))

    score = scale_01_to_100(score01)

    if score >= 80:
        verdict = "Accurate"
    elif score >= 60:
        verdict = "Slight Overclaim"
    else:
        verdict = "High Overclaim Risk"

    if not heuristic_flags:
        heuristic_flags = ["No major title/abstract exaggeration signal was found by the heuristic."]

    return {
        "score": score,
        "verdict": verdict,
        "summary": "Checks whether the title and abstract appear consistent with the reported results.",
        "highlights": heuristic_flags[:3],
    }


def run_cognitive_load_module(title: str, abstract: str, results: str, X_df: pd.DataFrame):
    r_model = MODELS["readability_score"]
    j_model = MODELS["jargon_density"]
    s_model = MODELS["structural_complexity"]

    def predict_or_heuristic(model, fallback):
        if model is not None:
            try:
                return normalize_0_1(model.predict(X_df)[0])
            except Exception:
                return fallback
        return fallback

    readability_fallback = normalize_0_1(0.6 - 0.2 * long_word_ratio(abstract) + 0.1 * lexical_diversity(abstract))
    jargon_fallback = normalize_0_1(0.35 + 0.8 * long_word_ratio(abstract + " " + results))
    complexity_fallback = normalize_0_1(0.3 + 0.02 * avg_sentence_length(results) + 0.2 * punctuation_density(results))

    readability = predict_or_heuristic(r_model, readability_fallback)
    jargon = predict_or_heuristic(j_model, jargon_fallback)
    complexity = predict_or_heuristic(s_model, complexity_fallback)

    # Higher overall score means "better readability / lower burden"
    overall01 = normalize_0_1((readability + (1 - jargon) + (1 - complexity)) / 3.0)
    overall_score = scale_01_to_100(overall01)

    return {
        "score": overall_score,
        "verdict": score_to_level_01(1 - normalize_0_1((jargon + complexity) / 2.0)),
        "summary": "Estimates readability, jargon density, and structural complexity.",
        "details": {
            "readability_score": round(readability, 3),
            "jargon_density": round(jargon, 3),
            "structural_complexity": round(complexity, 3),
        },
        "highlights": [
            f"Readability estimated as {score_to_level_01(readability)}.",
            f"Jargon density estimated as {score_to_level_01(jargon)}.",
            f"Structural complexity estimated as {score_to_level_01(complexity)}.",
        ],
    }


def run_peer_review_module(title: str, abstract: str, results: str, citation_output: Dict[str, Any], headline_output: Dict[str, Any], X_df: pd.DataFrame):
    model = MODELS["peer_review"]

    citation_score = citation_output["score"]
    headline_score = headline_output["score"]

    strengths, concerns = build_peer_review_concerns(
        title, abstract, results, citation_score, headline_score
    )

    if model is not None:
        try:
            raw = model.predict(X_df)[0]
            score01 = normalize_0_1(raw)
            score = scale_01_to_100(score01)
        except Exception:
            score = clamp_score_0_100((citation_score + headline_score + 70) / 3.0)
    else:
        score = clamp_score_0_100((citation_score + headline_score + 70) / 3.0)

    if score >= 80:
        verdict = "Positive"
    elif score >= 60:
        verdict = "Mixed"
    else:
        verdict = "Concern"

    return {
        "score": score,
        "verdict": verdict,
        "summary": "Lightweight estimate of likely reviewer reaction based on evidence quality and claim framing.",
        "strengths": strengths,
        "concerns": concerns,
    }


# ============================================================
# Overall aggregation
# ============================================================

def build_overall_summary(modules: Dict[str, Dict[str, Any]]):
    scores = [m["score"] for m in modules.values()]
    overall_score = clamp_score_0_100(sum(scores) / len(scores))

    weak_modules = [name for name, m in modules.items() if m["score"] < 60]
    strong_modules = [name for name, m in modules.items() if m["score"] >= 75]

    if overall_score >= 80:
        summary = "The paper appears reasonably strong overall, with only limited concerns from the vetting modules."
    elif overall_score >= 60:
        summary = "The paper appears moderately strong, but several areas may need revision before submission."
    else:
        summary = "The paper shows multiple warning signs and may need substantial revision before submission."

    if strong_modules:
        summary += " Strongest areas: " + ", ".join([s.replace("_", " ") for s in strong_modules[:2]]) + "."
    if weak_modules:
        summary += " Main concerns: " + ", ".join([w.replace("_", " ") for w in weak_modules[:2]]) + "."

    return overall_score, summary


# ============================================================
# Main route
# ============================================================

@app.route("/api/analyze-paper", methods=["POST"])
def analyze_paper():
    file = request.files.get("file")
    title = (request.form.get("title") or "").strip()
    abstract = (request.form.get("abstract") or "").strip()
    results = (request.form.get("results") or "").strip()

    extracted_text = ""
    fallback_title = title

    if file and file.filename:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            file.save(tmp.name)
            temp_path = tmp.name

        try:
            extracted_text = extract_text_from_pdf(temp_path)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

        extracted = extract_title_abstract_results_from_text(extracted_text, fallback_title=fallback_title)

        if not title:
            title = extracted["title"]
        if not abstract:
            abstract = extracted["abstract"]
        if not results:
            results = extracted["results"]

    if not title:
        title = "Uploaded Research Paper"

    if not abstract and not results:
        return jsonify({"error": "Please upload a PDF or provide abstract/results text."}), 400

    X_df, raw_feats = build_base_features(title, abstract, results)

    citation_output = run_citation_module(title, abstract, results, X_df)
    argument_output = run_argument_quality_module(title, abstract, results, X_df)
    headline_output = run_headline_accuracy_module(title, abstract, results, X_df)
    cognitive_output = run_cognitive_load_module(title, abstract, results, X_df)
    peer_output = run_peer_review_module(title, abstract, results, citation_output, headline_output, X_df)

    modules = {
        "citation_worthiness": citation_output,
        "argument_quality": argument_output,
        "headline_accuracy": headline_output,
        "cognitive_load": cognitive_output,
        "peer_review_predictor": peer_output,
    }

    overall_score, overall_summary = build_overall_summary(modules)

    return jsonify({
        "paper_title": title,
        "overall_score": overall_score,
        "overall_summary": overall_summary,
        "modules": modules,
        "debug_extracted": {
            "abstract_found": bool(abstract),
            "results_found": bool(results),
            "abstract_preview": abstract[:300],
            "results_preview": results[:300],
        }
    })


@app.route("/api/health", methods=["GET"])
def health():
    loaded = {k: (v is not None) for k, v in MODELS.items()}
    return jsonify({
        "status": "ok",
        "models_loaded": loaded
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)