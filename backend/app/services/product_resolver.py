"""
Hybrid Product Resolver for Haggle.

Resolves natural-language product references to actual merchant catalog products
using a two-tier hybrid architecture:
1. Deterministic normalization (casing, whitespace, punctuation, common aliases, singular/plural).
2. Semantic similarity (dense/subword cosine similarity ranking with confidence threshold).

Strict merchant isolation is always enforced: only products belonging to the
current negotiation's merchant are considered as candidates.
"""

from dataclasses import dataclass, field
import math
import re
from collections import Counter
from typing import List, Optional, Tuple

# Confidence thresholds
SIMILARITY_THRESHOLD = 0.50
AMBIGUITY_MARGIN = 0.08

# Common abbreviations, synonyms, and product aliases
PRODUCT_ALIASES = {
    "t-shirt": "shirt",
    "t-shirts": "shirt",
    "tshirt": "shirt",
    "tshirts": "shirt",
    "t shirt": "shirt",
    "t shirts": "shirt",
    "tee": "shirt",
    "tees": "shirt",
    "tee shirt": "shirt",
    "tee shirts": "shirt",
    "polo": "shirt",
    "mice": "mouse",
    "headphone": "headphone",
    "headphones": "headphone",
    "head-phone": "headphone",
    "head-phones": "headphone",
    "earphone": "earphone",
    "earphones": "earphone",
    "ear-phone": "earphone",
    "ear-phones": "earphone",
    "earbud": "earbud",
    "earbuds": "earbud",
}


@dataclass
class ResolutionResult:
    status: str  # "RESOLVED", "AMBIGUOUS", "NOT_FOUND", "CROSS_MERCHANT"
    product: Optional[object] = None
    method: Optional[str] = None  # "EXACT", "NORMALIZED", "SEMANTIC"
    confidence: Optional[float] = None
    candidates: List[object] = field(default_factory=list)
    message: Optional[str] = None


def normalize_product_text(text: str) -> str:
    """
    Lightweight deterministic normalization:
    - lowercase
    - strip punctuation (except hyphens)
    - normalize hyphenated variations
    - resolve common synonyms and singular/plural forms
    """
    if not text:
        return ""

    norm = text.lower().strip()

    # Normalize hyphens and multiple spaces
    norm = norm.replace("-", " ")
    norm = re.sub(r"[^\w\s]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()

    # Check whole-string aliases first
    if norm in PRODUCT_ALIASES:
        return PRODUCT_ALIASES[norm]

    # Token-level alias resolution
    tokens = norm.split()
    normalized_tokens = []
    for token in tokens:
        if token in PRODUCT_ALIASES:
            normalized_tokens.append(PRODUCT_ALIASES[token])
        elif token.endswith("s") and len(token) > 3 and not token.endswith(("ss", "ous", "less")):
            # Simple singularization (e.g. shirts -> shirt, units -> unit)
            # Avoid breaking words like 'wireless' or 'mouse'
            singular = token[:-1]
            if singular in PRODUCT_ALIASES:
                normalized_tokens.append(PRODUCT_ALIASES[singular])
            else:
                normalized_tokens.append(singular)
        else:
            normalized_tokens.append(token)

    return " ".join(normalized_tokens)


def _tokenize_for_similarity(text: str) -> Counter:
    """Build word tokens and character 3-grams for semantic/subword similarity."""
    norm = normalize_product_text(text)
    words = norm.split()
    ngrams = []
    for w in words:
        if len(w) >= 3:
            for i in range(len(w) - 2):
                ngrams.append(w[i:i + 3])
    # Weight whole words higher than character n-grams
    return Counter({w: 2.0 for w in words} | {ng: 1.0 for ng in ngrams})


def _cosine_similarity(vec1: Counter, vec2: Counter) -> float:
    """Compute cosine similarity between two sparse Counter vectors."""
    dot = sum(vec1[k] * vec2[k] for k in vec1 if k in vec2)
    norm1 = math.sqrt(sum(v ** 2 for v in vec1.values()))
    norm2 = math.sqrt(sum(v ** 2 for v in vec2.values()))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot / (norm1 * norm2)


def find_normalized_candidates(query: str, products: list) -> list:
    """
    Search candidates using deterministic normalization.
    Prioritizes exact matches, then token containment matches.
    """
    if not query or not products:
        return []

    norm_query = normalize_product_text(query)
    query_tokens = set(norm_query.split())

    exact_matches = []
    token_matches = []

    for p in products:
        norm_name = normalize_product_text(p.name)
        norm_brand = normalize_product_text(getattr(p, "brand", "") or "")
        norm_cat = normalize_product_text(getattr(p, "category", "") or "")
        norm_desc = normalize_product_text(getattr(p, "description", "") or "")

        # 1. Exact match on product name
        if norm_query == norm_name:
            exact_matches.append(p)
            continue

        name_tokens = set(norm_name.split())
        brand_tokens = set(norm_brand.split())
        cat_tokens = set(norm_cat.split())
        desc_tokens = set(norm_desc.split())
        all_product_tokens = name_tokens | brand_tokens | cat_tokens | desc_tokens

        # 2. Token subset match on name (highest priority token match)
        if query_tokens and query_tokens.issubset(name_tokens):
            token_matches.append(p)
        elif query_tokens and query_tokens.issubset(name_tokens | brand_tokens | cat_tokens):
            token_matches.append(p)
        elif any(qt in all_product_tokens for qt in query_tokens if len(qt) > 2):
            token_matches.append(p)

    if exact_matches:
        return exact_matches

    return token_matches



def find_semantic_candidates(
    query: str,
    products: list,
    threshold: float = SIMILARITY_THRESHOLD
) -> List[Tuple[object, float]]:
    """
    Calculate semantic similarity between query and candidate products.
    Returns ranked (product, score) tuples above threshold.
    """
    if not query or not products:
        return []

    query_vec = _tokenize_for_similarity(query)
    ranked = []

    for p in products:
        # Product representation: name, description, category, brand
        rep = f"{p.name} {getattr(p, 'description', '') or ''} {getattr(p, 'category', '') or ''} {getattr(p, 'brand', '') or ''}"
        prod_vec = _tokenize_for_similarity(rep)

        score = _cosine_similarity(query_vec, prod_vec)
        if score >= threshold:
            ranked.append((p, round(score, 3)))

    # Sort descending by score
    ranked.sort(key=lambda x: x[1], reverse=True)
    return ranked


def resolve_product(
    query: str,
    candidate_products: list,
    all_catalog_products: Optional[list] = None
) -> ResolutionResult:
    """
    Hybrid product resolution:
    1. Check candidate products belonging to the SAME merchant.
    2. Try normalized deterministic matching first.
    3. If multiple or no normalized matches, run semantic matching.
    4. Apply confidence threshold and ambiguity detection.
    5. If not found in merchant candidates, check if it belongs to another merchant.
    """
    if not query or not query.strip():
        return ResolutionResult(
            status="NOT_FOUND",
            message="No product specified."
        )

    clean_query = query.strip()
    norm_query = normalize_product_text(clean_query)

    # -------------------------------------------------------------
    # STEP 1: Normalized Exact / Deterministic Match
    # -------------------------------------------------------------
    norm_candidates = find_normalized_candidates(clean_query, candidate_products)

    if len(norm_candidates) == 1:
        # Check if it was exact or normalized
        p = norm_candidates[0]
        method = "EXACT" if norm_query == normalize_product_text(p.name) else "NORMALIZED"
        confidence = 1.0 if method == "EXACT" else 0.95
        return ResolutionResult(
            status="RESOLVED",
            product=p,
            method=method,
            confidence=confidence,
            candidates=[p]
        )

    if len(norm_candidates) > 1:
        # Check if one candidate is an exact match
        exact_only = [p for p in norm_candidates if norm_query == normalize_product_text(p.name)]
        if len(exact_only) == 1:
            return ResolutionResult(
                status="RESOLVED",
                product=exact_only[0],
                method="EXACT",
                confidence=1.0,
                candidates=exact_only
            )

        # Ambiguous normalized matches
        names = ", ".join(f"'{p.name}'" for p in norm_candidates)
        return ResolutionResult(
            status="AMBIGUOUS",
            candidates=norm_candidates,
            message=f"I found multiple matching products: {names}. Which one would you like to add?"
        )

    # -------------------------------------------------------------
    # STEP 2: Semantic Matching on Same-Merchant Candidates
    # -------------------------------------------------------------
    semantic_ranked = find_semantic_candidates(clean_query, candidate_products)

    if semantic_ranked:
        top_product, top_score = semantic_ranked[0]

        # Check ambiguity if there is a second candidate
        if len(semantic_ranked) > 1:
            second_product, second_score = semantic_ranked[1]
            if (top_score - second_score) < AMBIGUITY_MARGIN:
                names = f"'{top_product.name}' or '{second_product.name}'"
                return ResolutionResult(
                    status="AMBIGUOUS",
                    candidates=[top_product, second_product],
                    message=f"I found multiple matching products ({names}). Which one would you like to add?"
                )

        # Top candidate clearly wins
        return ResolutionResult(
            status="RESOLVED",
            product=top_product,
            method="SEMANTIC",
            confidence=top_score,
            candidates=[top_product]
        )

    # -------------------------------------------------------------
    # STEP 3: Cross-Merchant Check (Merchant Isolation Guard)
    # -------------------------------------------------------------
    if all_catalog_products:
        # Check if the query matches a product belonging to ANOTHER merchant
        other_matches = find_normalized_candidates(clean_query, all_catalog_products)
        if not other_matches:
            other_semantic = find_semantic_candidates(clean_query, all_catalog_products)
            if other_semantic:
                other_matches = [other_semantic[0][0]]

        if other_matches:
            return ResolutionResult(
                status="CROSS_MERCHANT",
                candidates=other_matches,
                message="That product isn't available from this merchant, so I can't include it in this bundle."
            )

    # -------------------------------------------------------------
    # STEP 4: Not Found
    # -------------------------------------------------------------
    return ResolutionResult(
        status="NOT_FOUND",
        message=f"No matching product found for '{clean_query}'. Could you clarify the product name?"
    )
