"""Versioned, curated design references used to ground creative review.

These references explain general principles; they are not proof of a particular
creative's intent, performance, or compliance.
"""
from __future__ import annotations
from collections import Counter
from functools import lru_cache
import json
import logging
import math
import os
from pathlib import Path
import re

LIBRARY_VERSION = "2.1.0"
AREAS = ("typography", "hierarchy", "contrast", "composition", "creative_concept")

PRINCIPLES = [
    {"id": "type_hierarchy", "area": "typography", "name": "Typographic hierarchy",
     "definition": "Variation in type size, weight and position can distinguish a headline from supporting copy.",
     "observable": "Compare text regions, relative size, weight, order, case and placement.",
     "question": "Can the headline, supporting text and action be distinguished at the intended size?",
     "caution": "OCR box height is not font size; do not guess the exact font or claim legibility without review.",
     "source_title": "Adobe: Understanding typography concepts", "source_url": "https://www.basearts.com/curriculum/typography/typography_concepts.pdf"},
    {"id": "type_readability", "area": "typography", "name": "Text readability and spacing",
     "definition": "Spacing, line length, letterforms, size and contrast influence how comfortably text can be read.",
     "observable": "Inspect copy density, line spacing, apparent weight and the display-size preview.",
     "question": "Is text crowded or vulnerable at the expected viewing size?",
     "caution": "Do not claim a font category always reads better; cropped or low-resolution text may be uncertain.",
     "source_title": "Adobe: Understanding typography concepts", "source_url": "https://www.basearts.com/curriculum/typography/typography_concepts.pdf"},
    {"id": "scale_hierarchy", "area": "hierarchy", "name": "Scale and visual hierarchy",
     "definition": "Relative size and visual emphasis can signal the relative importance of elements.",
     "observable": "Compare apparent sizes and placement of subject, headline, logo and action.",
     "question": "Which elements appear prominent and are key messages competing?",
     "caution": "Prominence is a hypothesis, not a measured gaze order or proof of effectiveness.",
     "source_title": "Nielsen Norman Group: Visual hierarchy", "source_url": "https://www.nngroup.com/articles/visual-hierarchy-ux-definition/"},
    {"id": "grouping", "area": "hierarchy", "name": "Proximity and grouping",
     "definition": "Elements close together or in a common region can appear related.",
     "observable": "Inspect the spatial relationship of headlines, captions, products and calls to action.",
     "question": "Are related elements grouped without obscuring one another?",
     "caution": "Proximity alone does not establish actual reading order or designer intent.",
     "source_title": "Nielsen Norman Group: Visual hierarchy", "source_url": "https://www.nngroup.com/articles/visual-hierarchy-ux-definition/"},
    {"id": "visual_contrast", "area": "contrast", "name": "Visual contrast",
     "definition": "Differences in lightness, color, size and form can distinguish an element from its surroundings.",
     "observable": "Compare foreground and background, neighboring elements and their visual emphasis.",
     "question": "Which elements are visually distinct and where might boundaries be unclear?",
     "caution": "General contrast is not an accessibility compliance result or a viewer-attention measurement.",
     "source_title": "Nielsen Norman Group: Visual design principles", "source_url": "https://www.nngroup.com/articles/principles-visual-design/"},
    {"id": "text_contrast", "area": "contrast", "name": "Text and background contrast",
     "definition": "The contrast between text and its actual background affects readability.",
     "observable": "Use the local raster estimate only when the measurement reports an estimate; inspect the crop.",
     "question": "Is the separation between text and its local background clear?",
     "caution": "Do not invent a ratio or claim WCAG compliance from raster estimates, gradients or photos.",
     "source_title": "W3C: Understanding contrast minimum", "source_url": "https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html"},
    {"id": "balance_space", "area": "composition", "name": "Balance and negative space",
     "definition": "The distribution of visual elements and empty space can create balance, isolation or tension.",
     "observable": "Inspect the spacing and distribution of image, copy and marks across the canvas.",
     "question": "Does space isolate a focal element or make the layout feel crowded?",
     "caution": "Asymmetry and empty space are design choices, not automatic defects.",
     "source_title": "Nielsen Norman Group: Visual design principles", "source_url": "https://www.nngroup.com/articles/principles-visual-design/"},
    {"id": "figure_ground", "area": "composition", "name": "Figure-ground and framing",
     "definition": "Foreground-background separation, overlap and framing shape how visual elements relate.",
     "observable": "Examine edges, layers, overlap and whether essential elements are obscured.",
     "question": "Do layering and framing help or hinder recognition of the content?",
     "caution": "Overlap may be intentional; verify proposed changes against the actual image.",
     "source_title": "Nielsen Norman Group: Visual design principles", "source_url": "https://www.nngroup.com/articles/principles-visual-design/"},
    {"id": "visual_metaphor", "area": "creative_concept", "name": "Visual metaphor",
     "definition": "A visual metaphor can communicate a quality or benefit by depicting something with a related quality.",
     "observable": "Look for a visible substitution, unusual juxtaposition or visual analogy.",
     "question": "Is there an observable visual analogy and what might it communicate?",
     "caution": "Do not force a metaphor into an image or present interpretation as confirmed creator intent.",
     "source_title": "D&AD: Visual metaphors in advertising", "source_url": "https://www.dandad.org/insights/learning/ways-create-great-ad-visual-metaphors-training-content"},
    {"id": "visual_story", "area": "creative_concept", "name": "Visual storytelling and juxtaposition",
     "definition": "Relationships between image, subject and copy can suggest a narrative or idea.",
     "observable": "Describe visible subjects, actions and how they interact with the message.",
     "question": "What story or association could the visible elements suggest?",
     "caution": "Intended message and emotional effect remain interpretations without a creative brief or audience study.",
     "source_title": "D&AD: How art directors can command attention", "source_url": "https://www.dandad.org/insights/learning/how-art-directors-can-command-attention-training-content"},
]

PRINCIPLES.extend(json.loads(Path(__file__).with_name("design_knowledge.json").read_text(encoding="utf-8")))
for reference_file in sorted(Path(__file__).with_name("design_references").glob("*.json")):
    PRINCIPLES.extend(json.loads(reference_file.read_text(encoding="utf-8")))

# Keep existing IDs stable for older reports and provide channel-neutral guidance.
_GUIDANCE = {
    "type_hierarchy": ("Use distinct headline and supporting type roles within the approved family.", "Compare the text roles at the intended size."),
    "type_readability": ("Review small copy, line spacing and local contrast; adjust only the affected text.", "Ask readers to transcribe the copy at the intended size."),
    "scale_hierarchy": ("Reserve dominant scale for the primary subject or message.", "Ask viewers to identify the main element after a short exposure."),
    "grouping": ("Group related copy or visuals using consistent gaps and alignment.", "Check whether the intended groups are understood."),
    "visual_contrast": ("Adjust emphasis through approved color, scale or spacing.", "Compare the original and revision at the same size."),
    "text_contrast": ("Inspect the actual background and choose an approved foreground/background pairing.", "Recheck local contrast and inspect the crop."),
    "balance_space": ("Redistribute space around the message without disturbing required elements.", "Inspect visual weight and approved clear space."),
    "figure_ground": ("Keep the main subject distinguishable from its background.", "Compare subject recognition in the intended placement."),
    "visual_metaphor": ("Preserve the visible analogy and remove competing cues.", "Ask viewers to describe the association independently."),
    "visual_story": ("Align subjects, context and copy with the verified message.", "Check whether readers identify the intended message."),
}
for principle in PRINCIPLES:
    if principle["id"] in _GUIDANCE:
        principle["guidance"], principle["validation"] = _GUIDANCE[principle["id"]]
        principle["keywords"] = principle["name"]


def _tokens(text):
    return re.findall(r"[a-z0-9]{2,}", text.casefold())


def _document(principle):
    return " ".join(principle.get(key, "") for key in (
        "name", "definition", "observable", "guidance", "keywords", "example"
    ))


@lru_cache(maxsize=1)
def _lexical_index():
    documents = {p["id"]: Counter(_tokens(_document(p))) for p in PRINCIPLES}
    frequency = Counter(term for terms in documents.values() for term in terms)
    idf = {term: math.log(1 + len(documents) / count) for term, count in frequency.items()}
    return documents, idf


def _lexical_score(principle, query):
    documents, idf = _lexical_index()
    terms = documents[principle["id"]]
    query_terms = Counter(_tokens(query))
    overlap = sum(min(count, 3) * idf.get(term, 0) * min(terms[term], 2)
                  for term, count in query_terms.items())
    return overlap / math.sqrt(max(1, sum(terms.values())))


@lru_cache(maxsize=1)
def _semantic_index():
    """Build a local Chroma index once when the configured embedding model is installed."""
    if os.getenv("BRANDQA_DESIGN_RETRIEVAL", "auto").lower() == "lexical":
        return None
    try:
        import chromadb
        from chromadb.config import Settings
        from sentence_transformers import SentenceTransformer
        local_model = Path(__file__).resolve().parent.parent / "data" / "design-embedding-model"
        default_model = str(local_model) if (local_model / "config.json").is_file() else "sentence-transformers/all-MiniLM-L6-v2"
        model = SentenceTransformer(
            os.getenv("BRANDQA_DESIGN_EMBEDDING_MODEL", default_model),
            device="cpu", local_files_only=True,
        )
        client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
        collection = client.get_or_create_collection("brandqa-design-v2", embedding_function=None)
        documents = [_document(p) for p in PRINCIPLES]
        vectors = model.encode(documents, normalize_embeddings=True, show_progress_bar=False).tolist()
        collection.upsert(ids=[p["id"] for p in PRINCIPLES], documents=documents,
                          embeddings=vectors, metadatas=[{"area": p["area"]} for p in PRINCIPLES])
        return model, collection
    except Exception as exc:
        logging.getLogger(__name__).info("Local design embeddings unavailable: %s", type(exc).__name__)
        return None


def retrieve_principles(query, area, limit=3, semantic=None):
    """Retrieve a bounded, category-matched set from the curated source catalog."""
    eligible = [p for p in PRINCIPLES if p["area"] == area]
    lexical = sorted(eligible, key=lambda p: (-_lexical_score(p, query), p["id"]))
    method = "local lexical"
    semantic = _semantic_index() if semantic is None else semantic
    if semantic:
        try:
            model, collection = semantic
            vector = model.encode([query], normalize_embeddings=True, show_progress_bar=False).tolist()
            result = collection.query(query_embeddings=vector, where={"area": area}, n_results=len(eligible))
            ranked = {key: index for index, key in enumerate(result["ids"][0])}
            lexical_rank = {p["id"]: index for index, p in enumerate(lexical)}
            lexical.sort(key=lambda p: (ranked.get(p["id"], len(eligible)) + lexical_rank[p["id"]], p["id"]))
            method = "local semantic + lexical"
        except Exception:
            logging.getLogger(__name__).warning("Design vector retrieval failed; using lexical retrieval.")
    return lexical[:limit], method


def prompt_library(context="", measurements=None):
    """Retrieve design guidance using image metrics and campaign context."""
    measurements = measurements or {}
    layout = measurements.get("layout") or {}
    cues = {
        "typography": "font typography headline body text readability role spacing",
        "hierarchy": "scale focal point priority grouping headline emphasis",
        "contrast": "foreground background contrast palette colors text overlay",
        "composition": "alignment layout balance negative space grouping margin",
        "creative_concept": "storytelling visual metaphor product message intended action",
    }
    if layout.get("small_preview_regions"):
        cues["typography"] += " small dense supporting copy tiny mobile preview legibility" * 2
    if measurements.get("source_typography"):
        cues["typography"] += " source PDF font family typography roles"
    if any((r.get("contrast") or {}).get("status") == "unavailable" for r in measurements.get("regions", [])):
        cues["contrast"] += " photographic textured background text overlay"
    if layout.get("left_aligned_pairs"):
        cues["composition"] += " grid alignment shared left edge"
    # Do not fill retrieval with entire campaign/brand history dumps.
    context = str(context)[:1200]
    selected, methods = [], set()
    semantic = _semantic_index()
    for area, cue in cues.items():
        entries, method = retrieve_principles(f"{cue} {context}", area,
                                             limit=4 if area == "creative_concept" else 3,
                                             semantic=semantic or False)
        # Keep a general principle in each area even when the campaign query is sparse.
        anchor = next(p for p in PRINCIPLES if p["area"] == area)
        if anchor not in entries:
            entries[-1:] = [anchor]
        if area == "creative_concept" and not any(p["id"] == "visual_story" for p in entries):
            entries[-2:-1] = [next(p for p in PRINCIPLES if p["id"] == "visual_story")]
        selected.extend(entries)
        methods.add(method)
    return {"version": LIBRARY_VERSION, "method": " + ".join(sorted(methods)),
            "catalog_size": len(PRINCIPLES), "principles": selected}


def enrich_breakdown(items, evidence, allowed_ids=None):
    """Resolve principle and image references, preserving gaps and uncertainty."""
    catalog = {p["id"]: p for p in PRINCIPLES if allowed_ids is None or p["id"] in allowed_ids}
    grouped = {area: [] for area in AREAS}
    for item in items:
        result = item.model_dump()
        refs = result["evidence_ids"]
        ids = result["principle_ids"]
        valid = [catalog[key] for key in ids if key in catalog and catalog[key]["area"] == result["area"]]
        unknown = [key for key in ids if key not in catalog or catalog[key]["area"] != result["area"]]
        result["reference_status"] = "valid_references" if refs and all(r in evidence for r in refs) else "unsupported_reference"
        result["unknown_principle_ids"] = unknown
        result["principles"] = valid
        result["principle_status"] = ("valid_principles" if valid and not unknown else
                                      "not_evident" if not ids and result["status"] == "not_evident" else
                                      "unsupported_principle")
        grouped[result["area"]].append(result)
    return {"library_version": LIBRARY_VERSION, "areas": [{"area": area, "items": grouped[area],
            "status": "reported" if grouped[area] else "not_reported"} for area in AREAS],
            "notice": "Design references explain principles; image observations and interpretations require human review. Creator intent and gaze are not established."}
