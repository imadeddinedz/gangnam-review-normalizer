# Gangnam Review Normalizer & Trust Scorer

Small, zero-dependency prototype built for **Gangnam Beauty Guide** to tackle Korean review syndication:

1. **Clinic alias normalization**: maps Korean, romanized, and English clinic names (e.g., `바노바기성형외과` and `Banobagi PS`) to one canonical ID (`banobagi`).
2. **Procedure & price extraction**: tags procedures (`rhinoplasty`, `blepharoplasty`, `contouring`, `laser_skincare`) and parses KRW prices (`450만원`, `₩8,500,000`) into USD.
3. **Cross-source deduplication**: computes token Jaccard similarity within the same canonical clinic and flags near-duplicates (`>= 0.65`) before scoring.
4. **Trust scoring (0-100)**: weights verified procedure (+30), verified surgeon (+25), before/after proof (+15), disclosed price (+10), minus penalties for unmapped clinic aliases (-15) and duplicates (-40).

## Run locally

```bash
python3 normalize.py
python3 -m unittest test_normalize.py -v
```

Open `index.html` in any browser for the interactive demo (no build step or backend required).
