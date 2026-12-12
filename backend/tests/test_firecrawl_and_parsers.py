"""Tests for expanded Azure Document Intelligence parsers, scanned-PDF OCR fallback,
and the Firecrawl Zero-PHI policy ingestion pipeline.
"""

import json
import os
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pymupdf
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _blank_scanned_pdf() -> bytes:
    """Create a valid PDF with no embedded text layer (triggers NO_TEXT_LAYER without OCR)."""
    doc = pymupdf.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


def test_expanded_document_intelligence_models_and_ocr(monkeypatch):
    import app.applications.document_intelligence as di
    import app.applications.documents as app_docs
    import app.intake.documents.extractor as intake_extractor
    from app.cases.models import CareRecipient, CaseProfile
    from app.intake.documents.models import DocumentError, ErrorCode
    from app.intake.documents.upload import Upload

    assert di.expected_card_type("Recent pay stubs") == "pay_stub"
    assert di.expected_card_type("Tax return or W-2") == "tax_document"
    assert di.expected_card_type("Proof of address") == "proof_of_address"
    assert di.expected_card_type("Proof of citizenship or immigration status") == "citizenship"

    paystub = di._evaluate_result("pay_stub", {
        "analyzeResult": {
            "documents": [{
                "docType": "payStub.us",
                "confidence": 0.94,
                "fields": {
                    "Employee": {"valueObject": {"Name": {"valueString": "Maya Poghosyan"}}},
                    "CurrentPeriodGrossPay": {"valueCurrency": {"amount": 2150.0}},
                },
            }],
        },
    })
    assert paystub.validation.valid_card is True
    assert paystub.extracted_names == ["Maya Poghosyan"]
    assert paystub.extracted_facts["gross_pay"] == "2150.0"

    w2 = di._evaluate_result("tax_document", {
        "analyzeResult": {
            "documents": [{
                "docType": "tax.us.w2",
                "confidence": 0.91,
                "fields": {
                    "TaxYear": {"valueString": "2025"},
                    "Employee": {"valueObject": {"Name": {"valueString": "Armen Poghosyan"}}},
                },
            }],
        },
    })
    assert w2.validation.valid_card is True
    assert w2.extracted_names == ["Armen Poghosyan"]
    assert w2.extracted_facts["tax_year"] == "2025"

    missing_addr_bill = di._evaluate_result("proof_of_address", {
        "analyzeResult": {
            "documents": [{
                "docType": "invoice",
                "confidence": 0.88,
                "fields": {"CustomerName": {"valueString": "Maya Poghosyan"}},
            }],
        },
    })
    assert missing_addr_bill.validation.valid_card is False
    assert "address" in missing_addr_bill.validation.message.lower()

    valid_bill = di._evaluate_result("proof_of_address", {
        "analyzeResult": {
            "documents": [{
                "docType": "invoice",
                "confidence": 0.90,
                "fields": {
                    "CustomerName": {"valueString": "Maya Poghosyan"},
                    "ServiceAddress": {"content": "1420 Oakdale Ave, Oakland, CA 94601"},
                    "InvoiceDate": {"valueDate": "2026-12-01"},
                },
            }],
        },
    })
    assert valid_bill.validation.valid_card is True
    assert valid_bill.extracted_facts["service_address"] == "1420 Oakdale Ave, Oakland, CA 94601"

    # Without DOCUMENT_INTELLIGENCE_ENDPOINT, scanned PDFs still fail with NO_TEXT_LAYER.
    scanned = Upload.parse(_blank_scanned_pdf())
    monkeypatch.setattr(di, "get_settings", lambda: SimpleNamespace(document_intelligence_endpoint=""))
    with pytest.raises(DocumentError) as exc:
        app_docs._resolve_model_input(scanned)
    assert exc.value.code == ErrorCode.NO_TEXT_LAYER

    # With Document Intelligence enabled, prebuilt-layout OCR rescues scanned PDFs in both pipelines.
    monkeypatch.setattr(di, "get_settings", lambda: SimpleNamespace(
        document_intelligence_endpoint="https://ilera-docintel-01a341d5.cognitiveservices.azure.com",
    ))

    def fake_analyze(endpoint, model_id, upload):
        if model_id == "prebuilt-layout":
            return {
                "analyzeResult": {
                    "content": "# CALIFORNIA PAY STUB\n\n| Item | Amount |\n| --- | --- |\n| Gross Pay | 2150.00 |\n\n☒ Verified MAYA POGHOSYAN",
                    "pages": [{"lines": [{"content": "CALIFORNIA PAY STUB GROSS PAY 2150.00 MAYA POGHOSYAN"}]}],
                },
            }
        return {
            "analyzeResult": {
                "documents": [{
                    "docType": "payStub.us",
                    "confidence": 0.92,
                    "fields": {
                        "Employee": {"valueObject": {"Name": {"valueString": "John Stranger"}}},
                        "CurrentPeriodGrossPay": {"valueCurrency": {"amount": 2150.0}},
                    },
                }],
            },
        }

    monkeypatch.setattr(di, "_analyze_with_azure", fake_analyze)
    monkeypatch.setattr(app_docs, "get_settings", lambda: SimpleNamespace(
        document_openai_endpoint="https://example.invalid",
        document_openai_deployment="doc-model",
    ))
    monkeypatch.setattr(app_docs, "open_client", lambda *args, **kwargs: None)
    monkeypatch.setattr(app_docs, "structured_completion", lambda *args, **kwargs: app_docs.RawReading(
        values=[],
        document_names=[],
        detected_document_type="Pay stub",
        matches_expected_document=True,
    ))
    monkeypatch.setattr(app_docs, "private_transport_logs", nullcontext)

    profile = CaseProfile(id="case-ocr", care_recipient=CareRecipient(first_name="Maya", last_name="Poghosyan", name="Maya Poghosyan"))
    app_res = app_docs.read_application_document(scanned, [], profile, document_item="Recent pay stubs")
    assert app_res.card_validation is not None
    assert app_res.card_validation.valid_card is True
    assert app_res.name_mismatch is not None
    assert app_res.name_mismatch.document_names == ["John Stranger"]

    monkeypatch.setattr(intake_extractor, "get_settings", lambda: SimpleNamespace(
        document_openai_endpoint="https://example.invalid",
        document_openai_deployment="doc-model",
    ))
    monkeypatch.setattr(intake_extractor, "open_client", lambda *args, **kwargs: None)
    monkeypatch.setattr(intake_extractor, "structured_completion", lambda *args, **kwargs: SimpleNamespace(
        document_kind="paystub",
        suggestions=[],
    ))
    monkeypatch.setattr(intake_extractor, "private_transport_logs", nullcontext)
    intake_res = intake_extractor.read_document(scanned)
    assert intake_res.suggestions == []


def test_relevant_prebuilt_models_bank_tax_contract_layout(monkeypatch):
    import app.applications.document_intelligence as di
    from app.intake.documents.upload import Upload

    assert di.expected_card_type("Bank statements") == "bank_statement"
    assert di.expected_card_type("bank_statements") == "bank_statement"
    assert di.expected_card_type("Form SSA-1099") == "tax_document"
    assert di.expected_card_type("Lease agreement") == "proof_of_address"

    assert di._models_for("bank_statement") == ["prebuilt-bankStatement.us"]
    assert di._models_for("tax_document") == ["prebuilt-tax.us"]

    lease_upload = Upload.parse(b"%PDF-1.4\nRESIDENTIAL LEASE AGREEMENT Landlord and Tenant\n")
    assert di._models_for("proof_of_address", lease_upload)[0] == "prebuilt-contract"

    bank_addr_upload = Upload.parse(b"%PDF-1.4\nMONTHLY BANK STATEMENT Ending Balance 1200.00\n")
    assert di._models_for("proof_of_address", bank_addr_upload)[0] == "prebuilt-bankStatement.us"

    bank = di._evaluate_result("bank_statement", {
        "analyzeResult": {
            "documents": [{
                "docType": "bankStatement.us",
                "confidence": 0.93,
                "fields": {
                    "BankName": {"valueString": "Pacific Credit Union"},
                    "AccountHolderName": {"valueString": "Maya Poghosyan"},
                    "StatementEndDate": {"valueDate": "2026-11-30"},
                    "ClosingBalance": {"valueCurrency": {"amount": 1840.25}},
                },
            }],
        },
    })
    assert bank.validation.valid_card is True
    assert bank.extracted_names == ["Maya Poghosyan"]
    assert bank.extracted_facts == {
        "bank_name": "Pacific Credit Union",
        "statement_date": "2026-11-30",
        "closing_balance": "1840.25",
    }

    ssa_1099 = di._evaluate_result("tax_document", {
        "analyzeResult": {
            "documents": [{
                "docType": "tax.us.1099SSA",
                "confidence": 0.89,
                "fields": {
                    "TaxYear": {"valueString": "2025"},
                    "Recipient": {"valueObject": {"Name": {"valueString": "Armen Poghosyan"}}},
                },
            }],
        },
    })
    assert ssa_1099.validation.valid_card is True
    assert ssa_1099.extracted_names == ["Armen Poghosyan"]
    assert ssa_1099.extracted_facts["tax_year"] == "2025"

    lease = di._evaluate_result("proof_of_address", {
        "analyzeResult": {
            "documents": [{
                "docType": "contract",
                "confidence": 0.86,
                "fields": {
                    "EffectiveDate": {"valueDate": "2026-01-01"},
                    "Parties": {"valueArray": [{"valueObject": {"Name": {"valueString": "Maya Poghosyan"}}}]},
                },
            }],
        },
    })
    assert lease.validation.valid_card is True
    assert lease.extracted_names == ["Maya Poghosyan"]
    assert lease.extracted_facts["statement_date"] == "2026-01-01"

    monkeypatch.setattr(di, "get_settings", lambda: SimpleNamespace(
        document_intelligence_endpoint="https://ilera-docintel-01a341d5.cognitiveservices.azure.com",
    ))
    seen_models: list[str] = []

    def fake_layout(_endpoint, model_id, _upload):
        seen_models.append(model_id)
        return {
            "analyzeResult": {
                "content": "# SOC 873\n\n<table><tr><td>Assistance needed</td><td>☒ Yes</td></tr></table>",
                "pages": [{}, {}],
            },
        }

    monkeypatch.setattr(di, "_analyze_with_azure", fake_layout)
    ocr_res = di.ocr_pdf_with_azure(Upload.parse(_blank_scanned_pdf()))
    assert seen_models == ["prebuilt-layout"]
    assert ocr_res is not None
    assert "☒ Yes" in ocr_res[0]
    assert ocr_res[1] == 2


def test_firecrawl_zero_phi_policy_pipeline(tmp_path):
    from app.rag.firecrawl_ingest import (
        FirecrawlPage,
        load_firecrawl_sources,
        sanitize_policy_text,
        sync_policy_sources,
        validate_policy_url,
    )
    from app.rag.scope import PolicyMetadata

    assert validate_policy_url("https://www.cdss.ca.gov/in-home-supportive-services")
    assert validate_policy_url("https://www.coveredca.com/enrollment/documents/identity")

    for bad_url in (
        "http://www.cdss.ca.gov/ihss",
        "https://user:pass@www.cdss.ca.gov/ihss",
        "https://localhost/secret",
        "https://127.0.0.1/secret",
        "https://random-blog.example.com/ihss",
    ):
        with pytest.raises(ValueError):
            validate_policy_url(bad_url)

    sanitized = sanitize_policy_text(
        "IHSS eligibility policy overview.\x00 Never enter SSN 123-45-6789 in public notes. "
        + ("Eligibility rules for California In-Home Supportive Services caregivers and recipients. " * 3)
    )
    assert "\x00" not in sanitized
    assert "123-45-6789" not in sanitized
    assert "[REDACTED]" in sanitized

    with pytest.raises(ValueError):
        sanitize_policy_text("403 Forbidden - Access Denied")

    # Dry-run validates every real curated source in backend/data/knowledge/firecrawl_sources.json
    real_sources = load_firecrawl_sources()
    assert len(real_sources) >= 5
    dry_summary = sync_policy_sources(dry_run=True)
    assert dry_summary.checked == len(real_sources)
    assert dry_summary.skipped == 0

    # End-to-end mocked sync into an isolated tmp knowledge directory
    kdir = tmp_path / "knowledge"
    kdir.mkdir()
    (kdir / "manifest.json").write_text(json.dumps({"docs": []}), encoding="utf-8")
    (kdir / "firecrawl_sources.json").write_text(json.dumps({
        "sources": [{
            "document_id": "CDSS-IHSS-TEST",
            "program": "ihss",
            "agency": "CDSS",
            "collection": "IHSS-Official-Web",
            "title": "IHSS Test Page",
            "source_url": "https://www.cdss.ca.gov/in-home-supportive-services",
            "priority": "P0",
            "authority_level": "state_agency_guidance",
            "distribution": "shareable",
            "tags": ["ihss"],
            "jurisdictions": ["CA"],
            "applicable_programs": ["ihss"],
        }],
    }), encoding="utf-8")

    class FakeFirecrawl:
        def __init__(self):
            self.calls = []

        def scrape(
            self,
            url: str,
            *,
            only_main_content: bool = True,
            pdf_mode: str = "auto",
            max_pages: int | None = None,
        ) -> FirecrawlPage:
            validate_policy_url(url)
            self.calls.append((url, pdf_mode, max_pages))
            return FirecrawlPage(
                url=url,
                markdown="# IHSS Overview\n\n" + ("California In-Home Supportive Services policy guidance for residents. " * 4),
                title="CDSS IHSS",
                num_pages=4 if url.endswith(".pdf") else None,
                total_pages=4 if url.endswith(".pdf") else None,
            )

    fake = FakeFirecrawl()
    res1 = sync_policy_sources(fake, knowledge_dir=str(kdir), pdf_mode="ocr", max_pages=25)
    assert res1.checked == 1
    assert res1.updated == 1
    assert res1.updated_ids == ("CDSS-IHSS-TEST",)
    assert fake.calls[0][1:] == ("ocr", 25)

    updated_manifest = json.loads((kdir / "manifest.json").read_text(encoding="utf-8"))
    doc_entry = updated_manifest["docs"][0]
    assert doc_entry["ingest_method"] == "firecrawl-v2"
    meta = PolicyMetadata.from_dict(doc_entry, doc_entry["program"])
    assert meta.jurisdictions == ("CA",)
    assert (kdir / doc_entry["text_path"]).exists()

    # Re-running with identical content is idempotent (unchanged=1, updated=0)
    res2 = sync_policy_sources(fake, knowledge_dir=str(kdir))
    assert res2.unchanged == 1
    assert res2.updated == 0

    # Verify FirecrawlClient builds the v2 /v2/scrape payload with `parsers: [{"type": "pdf", ...}]`
    from unittest.mock import MagicMock, patch
    from app.rag.firecrawl_ingest import FirecrawlClient
    captured = {}

    class DummyResponse:
        def raise_for_status(self): pass
        def json(self):
            return {
                "success": True,
                "data": {
                    "markdown": "# ACL Notice\n" + ("Policy content " * 20),
                    "metadata": {"title": "ACL 26-01", "numPages": 5, "totalPages": 12},
                },
            }

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    def fake_post(url, headers=None, json=None):
        captured["url"] = url
        captured["json"] = json
        return DummyResponse()
    mock_client.post.side_effect = fake_post

    with patch("httpx.Client", return_value=mock_client):
        fc = FirecrawlClient("fc-test-key")
        page = fc.scrape("https://www.cdss.ca.gov/letters/test.pdf", pdf_mode="auto", max_pages=5)
    assert captured["url"].endswith("/v2/scrape")
    assert captured["json"]["parsers"] == [{"type": "pdf", "mode": "auto", "maxPages": 5}]
    assert page.num_pages == 5
    assert page.total_pages == 12
