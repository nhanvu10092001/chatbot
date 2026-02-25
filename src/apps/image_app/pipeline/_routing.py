"""
Internal routing table — maps user-facing pipeline_type → (queue, webhook).
Client never sees queue names; they only use the pipeline_type key.
"""
from const import (
    HYBRID_OCR_CONSUMER_QUEUE,
    SECTION_KIE_CONSUMER_QUEUE,
    FASTAPI_HYBRID_OCR_WEBHOOK_URL,
    FASTAPI_SECTION_KIE_WEBHOOK_URL,
)

PIPELINE_ROUTES: dict = {
    "section_kie": {
        "queue":   SECTION_KIE_CONSUMER_QUEUE,
        "webhook": FASTAPI_SECTION_KIE_WEBHOOK_URL,
    },
    "hybrid_ocr": {
        "queue":   HYBRID_OCR_CONSUMER_QUEUE,
        "webhook": FASTAPI_HYBRID_OCR_WEBHOOK_URL,
    },
}
