#!/usr/bin/env python3
"""Korean clinic review normalizer, deduplicator, and trust scorer.

Prototype built for Gangnam Beauty Guide review syndication:
- Normalizes Korean / romanized / English clinic name variants to canonical IDs.
- Extracts procedure tags and KRW prices (converted to USD).
- Flags near-duplicate reviews across sources (token Jaccard similarity).
- Computes a 0-100 trust score weighted by verification signals.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from typing import Dict, List, Set, Tuple

KRW_PER_USD = 1380.0

CLINIC_ALIASES: Dict[str, Tuple[str, List[str]]] = {
    "id_hospital": (
        "ID Hospital Gangnam",
        ["아이디병원", "아이디 성형외과", "id hospital", "id plastic surgery", "id gangnam"],
    ),
    "view_plastic": (
        "View Plastic Surgery",
        ["뷰성형외과", "뷰 성형외과", "view plastic", "view ps", "view clinic"],
    ),
    "banobagi": (
        "Banobagi Plastic Surgery",
        ["바노바기", "바노바기성형외과", "banobagi", "banobagi ps"],
    ),
    "wonjin": (
        "WJ Wonjin Plastic Surgery",
        ["원진성형외과", "원진", "wj wonjin", "wonjin"],
    ),
}

PROCEDURE_PATTERNS: Dict[str, List[str]] = {
    "rhinoplasty": ["rhinoplasty", "nose job", "코성형", "코수술"],
    "blepharoplasty": ["double eyelid", "blepharoplasty", "눈매교정", "쌍꺼풀"],
    "contouring": ["jawline", "v-line", "facial contouring", "안면윤곽", "윤곽"],
    "laser_skincare": ["pico laser", "ultherapy", "thermage", "피코토닝", "울쎄라", "써마지"],
}

KRW_MAN_RE = re.compile(r"(\d{1,4}(?:,\d{3})?)\s*(?:만\s*원|만원)", re.I)
KRW_NUM_RE = re.compile(r"₩\s*(\d{1,3}(?:,\d{3})+)")
TOKEN_RE = re.compile(r"[a-z0-9가-힣]+")


@dataclass
class NormalizedReview:
    review_id: str
    source: str
    clinic_id: str
    clinic_name: str
    procedures: List[str]
    price_krw: int | None
    price_usd: int | None
    trust_score: int
    trust_tier: str
    duplicate_of: str | None
    duplicate_similarity: float
    flags: List[str]
    text_en: str


def normalize_clinic(raw_name: str) -> Tuple[str, str]:
    low = re.sub(r"\s+", " ", raw_name.strip().lower())
    for cid, (canonical, aliases) in CLINIC_ALIASES.items():
        if any(alias in low for alias in aliases):
            return cid, canonical
    slug = re.sub(r"[^a-z0-9가-힣]+", "_", low).strip("_") or "unknown"
    return f"unverified_{slug}", raw_name.strip()


def extract_procedures(text: str) -> List[str]:
    low = text.lower()
    return [proc for proc, kws in PROCEDURE_PATTERNS.items() if any(k in low for k in kws)]


def extract_price_krw(text: str) -> int | None:
    m = KRW_MAN_RE.search(text)
    if m:
        return int(m.group(1).replace(",", "")) * 10_000
    m = KRW_NUM_RE.search(text)
    if m:
        return int(m.group(1).replace(",", ""))
    return None


def token_set(text: str) -> Set[str]:
    return set(TOKEN_RE.findall(text.lower()))


def jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def score_trust(review: dict, is_unverified_clinic: bool, is_dup: bool) -> Tuple[int, List[str]]:
    score = 20
    flags: List[str] = []

    if review.get("verified_procedure"):
        score += 30
    else:
        flags.append("missing_procedure_verification")

    if review.get("verified_surgeon"):
        score += 25
    else:
        flags.append("missing_surgeon_verification")

    if review.get("has_before_after"):
        score += 15

    if review.get("price_disclosed"):
        score += 10

    if is_unverified_clinic:
        score -= 15
        flags.append("unmapped_clinic_alias")

    if is_dup:
        score -= 40
        flags.append("near_duplicate_cross_source")

    return max(0, min(100, score)), flags


def process_reviews(reviews: List[dict], dup_threshold: float = 0.65) -> List[NormalizedReview]:
    output: List[NormalizedReview] = []
    seen_tokens: List[Tuple[str, str, Set[str]]] = []

    for r in reviews:
        rid = str(r["id"])
        source = str(r["source"])
        raw_clinic = str(r["clinic"])
        text = str(r["text_en"])
        raw_text = str(r.get("text_raw", "")) + " " + text

        cid, cname = normalize_clinic(raw_clinic)
        is_unverified = cid.startswith("unverified_")
        procs = extract_procedures(raw_text)
        price_krw = extract_price_krw(raw_text)
        price_usd = round(price_krw / KRW_PER_USD) if price_krw else None

        toks = token_set(text)
        dup_of = None
        best_sim = 0.0
        for prev_id, prev_cid, prev_toks in seen_tokens:
            if prev_cid != cid:
                continue
            sim = jaccard(toks, prev_toks)
            if sim > best_sim:
                best_sim = sim
            if sim >= dup_threshold:
                dup_of = prev_id
                break

        enriched = dict(r)
        enriched["price_disclosed"] = price_krw is not None
        trust, flags = score_trust(enriched, is_unverified, dup_of is not None)
        tier = "high" if trust >= 75 else ("medium" if trust >= 45 else "low")

        output.append(
            NormalizedReview(
                review_id=rid,
                source=source,
                clinic_id=cid,
                clinic_name=cname,
                procedures=procs,
                price_krw=price_krw,
                price_usd=price_usd,
                trust_score=trust,
                trust_tier=tier,
                duplicate_of=dup_of,
                duplicate_similarity=round(best_sim, 2),
                flags=flags,
                text_en=text,
            )
        )
        if dup_of is None:
            seen_tokens.append((rid, cid, toks))

    return output


SAMPLE_REVIEWS = [
    {
        "id": "naver-001",
        "source": "cafe.naver",
        "clinic": "바노바기성형외과",
        "text_raw": "코성형 450만원",
        "text_en": "Did primary rhinoplasty at Banobagi with Dr. Park. Paid 450만원 including aftercare and swelling laser.",
        "verified_procedure": True,
        "verified_surgeon": True,
        "has_before_after": True,
    },
    {
        "id": "daum-014",
        "source": "daum",
        "clinic": "Banobagi PS",
        "text_raw": "코성형 450만원",
        "text_en": "Did primary rhinoplasty at Banobagi with Dr. Park. Paid 450만원 including aftercare and swelling laser!",
        "verified_procedure": False,
        "verified_surgeon": False,
        "has_before_after": True,
    },
    {
        "id": "rs-209",
        "source": "realself",
        "clinic": "아이디 성형외과",
        "text_raw": "안면윤곽 ₩8,500,000",
        "text_en": "Facial contouring consultation and jawline surgery went smoothly. Clear English coordinator.",
        "verified_procedure": True,
        "verified_surgeon": False,
        "has_before_after": True,
    },
    {
        "id": "blog-088",
        "source": "naver_blog",
        "clinic": "Gangnam Secret Skin",
        "text_raw": "피코토닝",
        "text_en": "Quick pico laser session for redness, no wait time.",
        "verified_procedure": False,
        "verified_surgeon": False,
        "has_before_after": False,
    },
]


if __name__ == "__main__":
    results = process_reviews(SAMPLE_REVIEWS)
    print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
