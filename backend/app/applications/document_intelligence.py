"""Validate uploaded cards & structured documents and OCR scanned PDFs with Azure AI Document Intelligence.

- Reaches a dedicated FormRecognizer/Document Intelligence endpoint via managed identity
- Sends raw image or PDF bytes in memory inside `private_transport_logs()` and keeps no logs or files
- Supports prebuilt models for IDs, SSN cards, health insurance cards, pay stubs, unified US tax forms
  (`prebuilt-tax.us`), bank statements (`prebuilt-bankStatement.us`), utility bills (`prebuilt-invoice`),
  lease contracts (`prebuilt-contract`), and scanned-PDF layout/checkbox OCR (`prebuilt-layout`)
- Fails open (`None`) when unconfigured or unreachable so document autofill never breaks
"""

import base64
import logging
import re
import time
from contextlib import ExitStack
from datetime import date
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from app.core.azure_identity import managed_identity
from app.core.config import get_settings
from app.core.private_logs import private_transport_logs
from app.intake.documents.upload import MAX_TEXT_CHARS, Upload

API_VERSION = "2024-11-30"
COGNITIVE_SCOPE = "https://cognitiveservices.azure.com/.default"
MIN_CONFIDENCE = 0.40
POLL_INTERVAL_S = 0.4
MAX_POLL_SECONDS = 20.0

log = logging.getLogger(__name__)

ExpectedCardType = Literal[
    "photo_id",
    "social_security_card",
    "health_insurance_card",
    "citizenship",
    "pay_stub",
    "tax_document",
    "bank_statement",
    "proof_of_address",
    "general_document",
]

_DOC_LABELS: dict[ExpectedCardType, str] = {
    "photo_id": "Photo ID",
    "social_security_card": "Social Security card",
    "health_insurance_card": "Medi-Cal or health insurance card",
    "citizenship": "citizenship or immigration document",
    "pay_stub": "pay stub",
    "tax_document": "US tax return or tax form (W-2, 1040, or 1099)",
    "bank_statement": "bank statement",
    "proof_of_address": "proof of address bill, lease, or statement",
    "general_document": "requested document",
}

_CARD_ONLY_TYPES = frozenset({"photo_id", "social_security_card", "health_insurance_card"})
_UNICODE_DASHES_RE = re.compile(r"[\u2010-\u2015\u2212]+")


def normalize_checklist_label(document_item: str) -> str:
    """Normalize Unicode dashes and whitespace in checklist item titles/doc_ids."""
    return " ".join(_UNICODE_DASHES_RE.sub("-", document_item.lower()).split())


class CardValidation(BaseModel):
    """Result of checking an uploaded document's layout/type via Azure AI Document Intelligence."""

    expected_card_type: ExpectedCardType
    valid_card: bool
    detected_doc_type: str = ""
    confidence: float | None = None
    expired: bool = False
    message: str = ""


class AzureCardAnalysis(BaseModel):
    """Internal result pairing layout validation with person names and structured hints."""

    validation: CardValidation
    extracted_names: list[str] = Field(default_factory=list)
    extracted_facts: dict[str, str] = Field(default_factory=dict)


def expected_card_type(document_item: str) -> ExpectedCardType | None:
    """Return the Azure Document Intelligence document category for a checklist item, or None."""
    text = normalize_checklist_label(document_item)
    if not text:
        return None
    spaced = text.replace("-", " ").replace("_", " ")
    spaced = " ".join(spaced.split())
    if any(k in text for k in ("medi-cal card", "benefits identification", "medi-cal id", "medicare card",
                               "insurance card", "other health insurance", "health plan")) or any(
        k in spaced for k in ("medi cal card", "medi cal id", "medi cal")
    ) and not any(k in spaced for k in ("application", "notice")):
        return "health_insurance_card"
    if any(k in spaced for k in ("social security card", "ssn card")):
        return "social_security_card"
    if "social security" in spaced and not any(k in spaced for k in ("benefit", "award", "letter", "income", "statement")):
        return "social_security_card"
    if any(k in spaced for k in ("photo id", "identification", "driver", "license", "passport", "proof of identity", "id card")):
        return "photo_id"
    if any(k in spaced for k in ("citizenship", "immigration", "green card")):
        return "citizenship"
    if any(k in spaced for k in ("pay stub", "paystub", "earnings", "wage", "proof of income", "income verification")):
        return "pay_stub"
    if any(k in text for k in ("tax return", "1040", "w-2", "w2", "1099", "1098", "1095", "w-4", "w4")) or any(
        k in spaced for k in ("w 2", "w 4")
    ):
        return "tax_document"
    if (
        any(k in spaced for k in ("bank statement", "bank statements", "bank account", "checking statement", "savings statement", "account statement"))
        or spaced == "bank"
        or text in ("bank_statements", "bank_statement")
    ):
        return "bank_statement"
    if any(k in spaced for k in ("proof of address", "utility bill", "proof of residence", "proof of residency", "lease agreement", "rental agreement")):
        return "proof_of_address"
    return None


def _models_for(doc_kind: ExpectedCardType, upload: Upload | None = None) -> list[str]:
    if doc_kind == "health_insurance_card":
        return ["prebuilt-healthInsuranceCard.us"]
    if doc_kind in ("photo_id", "social_security_card", "citizenship"):
        return ["prebuilt-idDocument"]
    if doc_kind == "pay_stub":
        return ["prebuilt-payStub.us"]
    if doc_kind == "bank_statement":
        return ["prebuilt-bankStatement.us"]
    if doc_kind == "tax_document":
        return ["prebuilt-tax.us"]
    if doc_kind == "proof_of_address":
        hint = upload.data[:20_000].lower() if upload and upload.kind == "pdf" else b""
        if any(k in hint for k in (b"lease", b"tenant", b"landlord", b"rental agreement")):
            return ["prebuilt-contract", "prebuilt-invoice", "prebuilt-bankStatement.us"]
        if any(k in hint for k in (b"bank statement", b"account summary", b"beginning balance", b"closing balance", b"ending balance")):
            return ["prebuilt-bankStatement.us", "prebuilt-invoice", "prebuilt-contract"]
        return ["prebuilt-invoice", "prebuilt-contract", "prebuilt-bankStatement.us"]
    return []


def _field_str(fields: dict[str, Any], key: str) -> str:
    entry = fields.get(key)
    if not isinstance(entry, dict):
        return ""
    val = entry.get("valueString") or entry.get("content") or ""
    return " ".join(str(val).split())


def _field_nested_str(fields: dict[str, Any], parent_key: str, *child_keys: str) -> str:
    entry = fields.get(parent_key)
    if not isinstance(entry, dict):
        return ""
    obj = entry.get("valueObject")
    if not isinstance(obj, dict):
        return ""
    for key in child_keys:
        val = _field_str(obj, key)
        if val:
            return val
    return ""


def _field_date(fields: dict[str, Any], *keys: str) -> str:
    for key in keys:
        entry = fields.get(key)
        if isinstance(entry, dict):
            val = entry.get("valueDate")
            if isinstance(val, str) and len(val) >= 10:
                return val[:10]
    return ""


def _field_address(fields: dict[str, Any], *keys: str) -> str:
    for key in keys:
        entry = fields.get(key)
        if isinstance(entry, dict):
            val = entry.get("content") or entry.get("valueString") or ""
            clean = " ".join(str(val).split())
            if clean:
                return clean
    return ""


def _append_unique(items: list[str], value: str) -> None:
    if value and value not in items:
        items.append(value)


def _array_nested_names(fields: dict[str, Any], array_key: str, *child_keys: str) -> list[str]:
    entry = fields.get(array_key)
    if not isinstance(entry, dict):
        return []
    items = entry.get("valueArray")
    if not isinstance(items, list):
        return []
    names: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        obj = item.get("valueObject")
        if isinstance(obj, dict):
            for key in child_keys:
                val = _field_str(obj, key)
                if val:
                    _append_unique(names, val)
                    break
        else:
            val = " ".join(str(item.get("valueString") or item.get("content") or "").split())
            _append_unique(names, val)
    return names


def _field_currency_amount(fields: dict[str, Any], *keys: str) -> str:
    for key in keys:
        entry = fields.get(key)
        if not isinstance(entry, dict):
            continue
        cur = entry.get("valueCurrency")
        if isinstance(cur, dict) and cur.get("amount") is not None:
            return str(cur["amount"])
        if entry.get("valueNumber") is not None:
            return str(entry["valueNumber"])
    return ""


def _extract_names(doc_kind: ExpectedCardType, fields: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    if doc_kind == "health_insurance_card":
        name = _field_nested_str(fields, "Member", "Name")
        _append_unique(candidates, name)
        return candidates
    if doc_kind == "pay_stub":
        for candidate in (
            _field_nested_str(fields, "Employee", "Name"),
            _field_str(fields, "EmployeeName"),
        ):
            _append_unique(candidates, candidate)
        return candidates
    if doc_kind == "tax_document":
        for candidate in (
            _field_nested_str(fields, "Employee", "Name"),
            _field_nested_str(fields, "Taxpayer", "Name"),
            _field_nested_str(fields, "PrimaryTaxpayer", "Name"),
            _field_nested_str(fields, "SecondaryTaxpayer", "Name"),
            _field_nested_str(fields, "Spouse", "Name"),
            _field_nested_str(fields, "Recipient", "Name"),
            _field_str(fields, "EmployeeName"),
            _field_str(fields, "RecipientName"),
        ):
            _append_unique(candidates, candidate)
        return candidates
    if doc_kind == "bank_statement":
        _append_unique(candidates, _field_str(fields, "AccountHolderName"))
        for candidate in _array_nested_names(fields, "AccountHolders", "Name", "AccountHolderName"):
            _append_unique(candidates, candidate)
        return candidates
    if doc_kind == "proof_of_address":
        for candidate in (
            _field_str(fields, "CustomerName"),
            _field_str(fields, "BillingAddressRecipient"),
            _field_str(fields, "ShippingAddressRecipient"),
            _field_str(fields, "AccountHolderName"),
            *_array_nested_names(fields, "AccountHolders", "Name", "AccountHolderName"),
            *_array_nested_names(fields, "Parties", "Name", "PartyName"),
        ):
            _append_unique(candidates, candidate)
        return candidates
    first = _field_str(fields, "FirstName")
    last = _field_str(fields, "LastName")
    _append_unique(candidates, f"{first} {last}".strip())
    return candidates


def _extract_facts(doc_kind: ExpectedCardType, fields: dict[str, Any]) -> dict[str, str]:
    facts: dict[str, str] = {}
    if doc_kind in ("photo_id", "citizenship"):
        for src, dst in (("DocumentNumber", "id_number"), ("DateOfBirth", "date_of_birth"),
                         ("DateOfExpiration", "expiration_date"), ("Address", "address")):
            val = _field_date(fields, src) if "date" in dst else _field_str(fields, src)
            if val:
                facts[dst] = val
    elif doc_kind == "social_security_card":
        ssn = _field_str(fields, "SocialSecurityNumber")
        if ssn:
            facts["ssn_detected"] = "yes"
    elif doc_kind == "health_insurance_card":
        insurer = _field_str(fields, "Insurer")
        id_num = _field_nested_str(fields, "IdNumber", "Number") or _field_str(fields, "IdNumber")
        if insurer:
            facts["insurer"] = insurer
        if id_num:
            facts["member_id"] = id_num
    elif doc_kind == "bank_statement":
        bank_name = _field_str(fields, "BankName")
        stmt_date = _field_date(fields, "StatementEndDate", "StatementDate")
        closing = _field_currency_amount(fields, "ClosingBalance")
        opening = _field_currency_amount(fields, "OpeningBalance")
        if bank_name:
            facts["bank_name"] = bank_name
        if stmt_date:
            facts["statement_date"] = stmt_date
        if closing:
            facts["closing_balance"] = closing
        if opening:
            facts["opening_balance"] = opening
    elif doc_kind == "proof_of_address":
        addr = _field_address(fields, "ServiceAddress", "BillingAddress", "AccountHolderAddress")
        inv_date = _field_date(fields, "InvoiceDate", "StatementEndDate", "StatementDate", "ExecutionDate", "EffectiveDate")
        if addr:
            facts["service_address"] = addr
        if inv_date:
            facts["statement_date"] = inv_date
    elif doc_kind == "pay_stub":
        amt = _field_currency_amount(fields, "CurrentPeriodGrossPay", "GrossPay")
        if amt:
            facts["gross_pay"] = amt
    elif doc_kind == "tax_document":
        tax_year = _field_str(fields, "TaxYear")
        if tax_year:
            facts["tax_year"] = tax_year
        income = _field_currency_amount(fields, "AdjustedGrossIncome", "WagesTipsOtherCompensation")
        if income:
            facts["reported_income"] = income
    return facts


def _doc_type_matches(doc_kind: ExpectedCardType, doc_type: str) -> bool:
    if not doc_type:
        return False
    if doc_kind == "photo_id":
        return doc_type.startswith("idDocument.") and doc_type != "idDocument.usSocialSecurityCard"
    if doc_kind == "social_security_card":
        return doc_type == "idDocument.usSocialSecurityCard"
    if doc_kind == "citizenship":
        return doc_type.startswith("idDocument.") and doc_type != "idDocument.usSocialSecurityCard"
    if doc_kind == "health_insurance_card":
        return doc_type.startswith("healthInsuranceCard.")
    if doc_kind == "pay_stub":
        return doc_type.startswith("payStub.")
    if doc_kind == "tax_document":
        return doc_type.startswith("tax.us.")
    if doc_kind == "bank_statement":
        return doc_type.startswith("bankStatement.")
    if doc_kind == "proof_of_address":
        return (
            doc_type.startswith("invoice")
            or doc_type == "contract"
            or doc_type.startswith("contract.")
            or doc_type.startswith("bankStatement.")
        )
    return False


def _evaluate_result(doc_kind: ExpectedCardType, payload: dict[str, Any]) -> AzureCardAnalysis:
    result = payload.get("analyzeResult") or {}
    docs = result.get("documents") or []
    label = _DOC_LABELS[doc_kind]
    noun = "card" if doc_kind in _CARD_ONLY_TYPES else "document"
    if not docs:
        return AzureCardAnalysis(
            validation=CardValidation(
                expected_card_type=doc_kind,
                valid_card=False,
                message=f"This upload does not look like a {label} (no expected {noun} layout or fields were recognized).",
            ),
        )

    best = max(docs, key=lambda d: float(d.get("confidence") or 0.0))
    doc_type = str(best.get("docType") or "")
    confidence = float(best.get("confidence") or 0.0)
    fields = best.get("fields") or {}
    names = _extract_names(doc_kind, fields)
    facts = _extract_facts(doc_kind, fields)

    if not _doc_type_matches(doc_kind, doc_type):
        return AzureCardAnalysis(
            validation=CardValidation(
                expected_card_type=doc_kind,
                valid_card=False,
                detected_doc_type=doc_type,
                confidence=round(confidence, 2),
                message=f"This upload does not look like a {label} (detected '{doc_type or 'unrecognized document'}').",
            ),
            extracted_names=names,
            extracted_facts=facts,
        )

    if confidence < MIN_CONFIDENCE:
        return AzureCardAnalysis(
            validation=CardValidation(
                expected_card_type=doc_kind,
                valid_card=False,
                detected_doc_type=doc_type,
                confidence=round(confidence, 2),
                message=f"Layout confidence is low ({confidence:.0%}); please check that this is a clear photo or scan of a {label}.",
            ),
            extracted_names=names,
            extracted_facts=facts,
        )

    if doc_kind == "proof_of_address" and not doc_type.startswith("contract") and "service_address" not in facts:
        return AzureCardAnalysis(
            validation=CardValidation(
                expected_card_type=doc_kind,
                valid_card=False,
                detected_doc_type=doc_type,
                confidence=round(confidence, 2),
                message="Could not find a service or billing street address on this statement.",
            ),
            extracted_names=names,
            extracted_facts=facts,
        )

    expired = False
    verified_kind = "layout" if doc_kind in _CARD_ONLY_TYPES else "format"
    message = f"Verified {label} {verified_kind}."
    if doc_kind in ("photo_id", "citizenship"):
        exp = _field_date(fields, "DateOfExpiration", "ExpirationDate")
        if exp and exp < date.today().isoformat():
            expired = True
            message = f"This {label} appears to be expired (expiration date {exp})."

    return AzureCardAnalysis(
        validation=CardValidation(
            expected_card_type=doc_kind,
            valid_card=True,
            detected_doc_type=doc_type,
            confidence=round(confidence, 2),
            expired=expired,
            message=message,
        ),
        extracted_names=names,
        extracted_facts=facts,
    )


def _same_origin(candidate_url: str, endpoint: str) -> bool:
    u1, u2 = urlparse(candidate_url), urlparse(endpoint)
    return u1.scheme == "https" and u1.scheme == u2.scheme and u1.netloc == u2.netloc


def _analyze_with_azure(endpoint: str, model_id: str, upload: Upload) -> dict[str, Any]:
    analyze_url = f"{endpoint.rstrip('/')}/documentintelligence/documentModels/{model_id}:analyze?api-version={API_VERSION}"
    if model_id == "prebuilt-layout":
        analyze_url += "&outputContentFormat=markdown"
    payload = {"base64Source": base64.b64encode(upload.data).decode("ascii")}

    with ExitStack() as stack:
        stack.enter_context(private_transport_logs())
        credential = stack.enter_context(managed_identity())
        token = credential.get_token(COGNITIVE_SCOPE).token
        headers = {"Authorization": f"Bearer {token}"}
        client = stack.enter_context(httpx.Client(timeout=15.0))
        start = client.post(analyze_url, json=payload, headers=headers)
        start.raise_for_status()
        op_url = start.headers.get("Operation-Location") or start.headers.get("operation-location") or ""
        if not _same_origin(op_url, endpoint):
            raise ValueError("Invalid Operation-Location header")

        deadline = time.monotonic() + MAX_POLL_SECONDS
        while time.monotonic() < deadline:
            res = client.get(op_url, headers=headers)
            res.raise_for_status()
            body = res.json()
            status = str(body.get("status") or "").lower()
            if status == "succeeded":
                return body
            if status == "failed":
                raise ValueError("Document Intelligence analysis failed")
            time.sleep(POLL_INTERVAL_S)
        raise TimeoutError("Document Intelligence analysis timed out")


def ocr_pdf_with_azure(upload: Upload) -> tuple[str, int] | None:
    """OCR a scanned PDF via Azure AI Document Intelligence `prebuilt-layout` (Markdown tables & checkboxes), or return None."""
    if upload.kind != "pdf":
        return None
    endpoint = get_settings().document_intelligence_endpoint
    if not endpoint:
        return None
    import httpcore  # noqa: F401  (register transport loggers before suppressing them)

    try:
        raw = _analyze_with_azure(endpoint, "prebuilt-layout", upload)
    except Exception as exc:
        log.warning("Azure Document Intelligence OCR skipped (%s)", type(exc).__name__)
        return None

    result = raw.get("analyzeResult") or {}
    pages = result.get("pages") or []
    content = str(result.get("content") or "").strip()
    rendered_pages: list[str] = []
    for idx, page in enumerate(pages, 1):
        lines = [str(line.get("content") or "") for line in (page.get("lines") or []) if line.get("content")]
        page_text = "\n".join(lines).strip()
        if page_text:
            rendered_pages.append(f"[Page {idx}]\n{page_text}")
    text = content or "\n\n".join(rendered_pages)
    if sum(c.isalnum() for c in text) < 20:
        return None
    return text[:MAX_TEXT_CHARS], max(len(pages), 1)


def validate_card_upload(upload: Upload, document_item: str) -> AzureCardAnalysis | None:
    """Validate an uploaded card or structured document against Azure AI Document Intelligence if configured.

    Returns None when `document_item` has no matching prebuilt model, when
    `DOCUMENT_INTELLIGENCE_ENDPOINT` is unset, or if the service call fails transiently.
    """
    doc_kind = expected_card_type(document_item)
    if doc_kind is None:
        return None
    endpoint = get_settings().document_intelligence_endpoint
    if not endpoint:
        return None
    import httpcore  # noqa: F401  (register transport loggers before suppressing them)

    best_analysis: AzureCardAnalysis | None = None
    for model_id in _models_for(doc_kind, upload):
        try:
            raw = _analyze_with_azure(endpoint, model_id, upload)
            analysis = _evaluate_result(doc_kind, raw)
            if analysis.validation.valid_card:
                return analysis
            if best_analysis is None:
                best_analysis = analysis
        except Exception as exc:
            log.warning("Azure Document Intelligence check skipped for %s (%s)", model_id, type(exc).__name__)
            return best_analysis
    return best_analysis
