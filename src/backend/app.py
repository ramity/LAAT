import os
import re
from pathlib import Path
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pypdf import PdfReader

app = FastAPI()

PDF_DIR = Path(os.getenv("PDF_DIR", "/app/data")).resolve()


class LookupRequest(BaseModel):
    ticket_number: str


def extract_fields_from_pdf(pdf_path: Path) -> dict:
    """Extracts text from all pages of the PDF and parses key fields via regex."""
    reader = PdfReader(str(pdf_path))
    full_text = "\n".join(page.extract_text(extraction_mode="layout") or "" for page in reader.pages)

    # Adjust regex patterns to match your PDF layout
    patterns = {
        "ticket_id": r"Invoice Number:\s*([A-Z0-9-]+)",
        "customer_id": r"\(Priority: \d+\)\n([^\r\n]+?)(?:\s{2,}|\r?\n|$)",
        "type": r"\(Priority: \d+\)\n[^\r\n]+?\s{2,}([^\r\n]+?)\s*\n"
    }

    extracted = {}
    for field, pattern in patterns.items():
        match = re.search(pattern, full_text, re.IGNORECASE)
        extracted[field] = match.group(1).strip() if match else None

    extracted["raw_text_preview"] = full_text.strip()
    return extracted


async def perform_secondary_lookup(customer_id: str | None) -> dict:
    """
    Uses an extracted field (e.g., customer_id) to fetch related records.
    Replace the mock logic below with an HTTP call (httpx) or DB query.
    """
    if not customer_id:
        return {"status": "skipped", "reason": "No customer_id extracted from PDF"}

    # Example external HTTP lookup:
    # async with httpx.AsyncClient() as client:
    #     resp = await client.get(f"http://crm-service/customers/{customer_id}")
    #     return resp.json()

    # Simulated secondary document/record response
    return {
        "customer_id": customer_id,
        "account_tier": "Enterprise",
        "related_documents": [
            f"SLA-Agreement-{customer_id}.pdf",
            f"Asset-Inventory-{customer_id}.pdf",
        ],
    }


@app.post("/api/lookup")
async def lookup_ticket(payload: LookupRequest):
    # Sanitize input to prevent path traversal
    safe_name = os.path.basename(payload.ticket_number.strip())
    if not safe_name:
        raise HTTPException(status_code=400, detail="Invalid ticket number")

    filename = safe_name if safe_name.lower().endswith(".pdf") else f"{safe_name}.pdf"
    target_path = (PDF_DIR / filename).resolve()

    if not target_path.is_relative_to(PDF_DIR) or not target_path.is_file():
        raise HTTPException(status_code=404, detail=f"No PDF found for ticket '{safe_name}'")

    extracted_fields = extract_fields_from_pdf(target_path)
    secondary_data = await perform_secondary_lookup(extracted_fields.get("customer_id"))

    return {
        "ticket_number": safe_name,
        "source_file": filename,
        "extracted_fields": extracted_fields,
        "secondary_lookup": secondary_data,
    }
