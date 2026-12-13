"""Unit tests for clinical_ai contracts, boundary DTOs, authZ context, config, and errors."""

from __future__ import annotations

import unittest

from pydantic import ValidationError

from clinical_ai import (
    NOT_FOUND_SENTINEL,
    SAFE_FALLBACK_TEXT,
    AIErrorCode,
    AIInvocationTrace,
    AISettings,
    AuthorizationContext,
    AuthorizationError,
    Chunk,
    Claim,
    ConflictEntry,
    ConflictRecord,
    DocumentMetadata,
    Flag,
    IndexRequest,
    IndexResult,
    InputValidationError,
    IsolationViolationError,
    Medication,
    ModelUnavailableError,
    PatientRecordBundle,
    Problem,
    QARequest,
    QAResponse,
    StorageError,
    SummaryRequest,
    SummaryResponse,
    SummarySections,
    to_error_response,
)
try:
    from conftest import build_synthetic_patient_payload, load_example_patient_raw
except ImportError:  # pragma: no cover - when imported as package `tests.*`
    from tests.conftest import build_synthetic_patient_payload, load_example_patient_raw


class TestContractSchemas(unittest.TestCase):
    def test_valid_chunks_all_source_types(self) -> None:
        source_types = ("doctor_authored", "lab_report", "patient_uploaded_unverified")
        for idx, source_type in enumerate(source_types):
            chunk = Chunk(
                chunk_id=f"chk-{idx}",
                doc_id=f"doc-{idx}",
                page=idx + 1,
                start=0,
                end=0 if idx == 0 else 42,
                text="Clinical note text" if idx else "",
                source_type=source_type,
                patient_id="SYNTH-001",
                document_date="2026-01-10",
                doc_title="Clinical Document",
            )
            self.assertEqual(chunk.source_type, source_type)

    def test_chunk_rejects_invalid_fields_and_spans(self) -> None:
        base = {
            "chunk_id": "chk-1",
            "doc_id": "doc-1",
            "page": 1,
            "start": 10,
            "end": 20,
            "text": "Sample text",
            "source_type": "doctor_authored",
        }

        invalid_cases = [
            {**base, "end": 9},  # end < start
            {**base, "page": 0},  # page < 1
            {**base, "start": -1},  # start < 0
            {**base, "source_type": "unknown_source"},  # invalid SourceType
            {**base, "chunk_id": "   "},  # blank chunk_id
            {**base, "doc_id": ""},  # empty doc_id
            {**base, "patient_id": "  "},  # blank optional patient_id
            {**base, "page": True},  # bool must not coerce to int
            {**base, "extra_field": "nope"},  # extra="forbid"
        ]

        for payload in invalid_cases:
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    Chunk(**payload)

    def test_valid_claims_all_statuses_and_provenance(self) -> None:
        for status in ("supported", "partial", "not_found"):
            claim = Claim(
                claim_id=f"clm-{status}",
                summary_version="v1",
                text="Patient takes metformin 500mg.",
                chunk_ids=["chk-1"] if status != "not_found" else [],
                status=status,
                provenance_tier="confirmed" if status == "supported" else "none",
            )
            self.assertEqual(claim.status, status)

    def test_claim_rejects_invalid_status_or_chunk_ids(self) -> None:
        base = {
            "claim_id": "clm-1",
            "summary_version": "v1",
            "text": "Claim text",
            "chunk_ids": ["chk-1"],
            "status": "supported",
        }
        for payload in (
            {**base, "status": "verified"},
            {**base, "provenance_tier": "rumor"},
            {**base, "claim_id": " "},
            {**base, "summary_version": ""},
            {**base, "text": "\t\n"},
            {**base, "chunk_ids": "chk-1"},  # scalar str must not coerce to char list
            {**base, "chunk_ids": ["  "]},
            {**base, "chunk_ids": [123]},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    Claim(**payload)

    def test_medication_problem_and_flag_validation(self) -> None:
        med = Medication(
            drug="metformin",
            dose="500mg",
            frequency="BID",
            start="2025-01-01",
            stop=None,
            status="active",
            prescribed_by="Dr. Lee",
            reason_stopped=None,
            chunk_id="chk-1",
        )
        self.assertEqual(med.drug, "metformin")

        med_minimal = Medication(drug="aspirin", chunk_id="chk-2")
        self.assertIsNone(med_minimal.dose)

        with self.assertRaises(ValidationError):
            Medication(drug="  ", chunk_id="chk-1")

        for status in ("active", "resolved"):
            prob = Problem(name="Hypertension", status=status, chunk_id="chk-1")
            self.assertEqual(prob.status, status)

        with self.assertRaises(ValidationError):
            Problem(name="Hypertension", status="chronic", chunk_id="chk-1")

        flag = Flag(
            claim_id="clm-1",
            doctor_id="doc-user-1",
            flag_type="incorrect_dose",
            reason="Dose is 1000mg, not 500mg",
            timestamp="2026-01-15T12:00:00Z",
            summary_version="v1",
        )
        self.assertEqual(flag.flag_type, "incorrect_dose")

    def test_patient_record_bundle_parses_example_patient_and_synthetic_bundle(self) -> None:
        example_bundle = PatientRecordBundle.model_validate(load_example_patient_raw())
        self.assertEqual(example_bundle.patient_id, "SYNTH-001")
        self.assertEqual(example_bundle.chunks, [])
        self.assertEqual(example_bundle.emergency_info, {})

        synth_bundle = PatientRecordBundle.model_validate(build_synthetic_patient_payload())
        self.assertEqual(synth_bundle.patient_id, "SYNTH-101")
        self.assertEqual(len(synth_bundle.chunks), 3)
        self.assertEqual(len(synth_bundle.claims), 1)
        self.assertEqual(len(synth_bundle.medications), 1)
        self.assertEqual(len(synth_bundle.problems), 1)
        self.assertEqual(len(synth_bundle.flags), 1)


class TestAuthorizationAndRequests(unittest.TestCase):
    def test_authorization_context_valid_and_deduplicates_preserving_order(self) -> None:
        for role in ("patient", "doctor", "system"):
            ctx = AuthorizationContext(
                patient_id=" SYNTH-001 ",
                actor_id="actor-1",
                actor_role=role,
                authorized_doc_ids=["doc-2", "doc-1", "doc-2", " doc-3 "],
            )
            self.assertEqual(ctx.patient_id, "SYNTH-001")
            self.assertEqual(ctx.actor_role, role)
            self.assertEqual(ctx.authorized_doc_ids, ("doc-2", "doc-1", "doc-3"))

        empty_docs_ctx = AuthorizationContext(
            patient_id="SYNTH-001",
            actor_id="actor-1",
            actor_role="patient",
            authorized_doc_ids=[],
        )
        self.assertEqual(empty_docs_ctx.authorized_doc_ids, ())

    def test_authorization_context_is_immutable(self) -> None:
        ctx = AuthorizationContext(
            patient_id="SYNTH-001",
            actor_id="doc-1",
            actor_role="doctor",
            authorized_doc_ids=["doc-a"],
        )
        with self.assertRaises(ValidationError):
            ctx.patient_id = "SYNTH-999"  # type: ignore[misc]
        with self.assertRaises(ValidationError):
            ctx.authorized_doc_ids = ("doc-b",)  # type: ignore[misc]
        with self.assertRaises(AttributeError):
            ctx.authorized_doc_ids.append("doc-b")  # type: ignore[attr-defined]
        self.assertIsInstance(hash(ctx), int)

    def test_authorization_context_rejects_invalid_patient_or_doc_ids(self) -> None:
        base = {
            "patient_id": "SYNTH-001",
            "actor_id": "doc-1",
            "actor_role": "doctor",
            "authorized_doc_ids": ["doc-1"],
        }

        invalid_payloads = [
            {**base, "patient_id": ""},
            {**base, "patient_id": "   \t "},
            {**base, "actor_id": "   "},
            {**base, "actor_role": "admin"},
            {**base, "authorized_doc_ids": "doc-1"},  # str must not coerce into char list
            {**base, "authorized_doc_ids": 123},
            {**base, "authorized_doc_ids": {"doc-1": True}},
            {**base, "authorized_doc_ids": {"doc-1"}},
            {**base, "authorized_doc_ids": None},
            {**base, "authorized_doc_ids": [123]},
            {**base, "authorized_doc_ids": ["doc-1", "   "]},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    AuthorizationContext(**payload)

        missing_patient = {k: v for k, v in base.items() if k != "patient_id"}
        with self.assertRaises(ValidationError):
            AuthorizationContext(**missing_patient)  # type: ignore[arg-type]

    def test_request_dtos_and_qa_blank_question_rejected(self) -> None:
        ctx = AuthorizationContext(
            patient_id="SYNTH-001",
            actor_id="doc-1",
            actor_role="doctor",
            authorized_doc_ids=["doc-1"],
        )
        doc_meta = DocumentMetadata(
            doc_id="doc-1",
            patient_id="SYNTH-001",
            source_type="doctor_authored",
            page_count=2,
        )
        idx_req = IndexRequest(auth_context=ctx, documents=[doc_meta])
        self.assertEqual(idx_req.documents[0].doc_id, "doc-1")

        sum_req = SummaryRequest(auth_context=ctx)
        self.assertEqual(sum_req.top_k, 8)

        qa_req = QARequest(auth_context=ctx, question="What is the patient's A1c?")
        self.assertEqual(qa_req.question, "What is the patient's A1c?")

        for blank_q in ("", "   ", "\n\t"):
            with self.assertRaises(ValidationError):
                QARequest(auth_context=ctx, question=blank_q)

        for bad_top_k in (0, -1, 51, True):
            with self.subTest(bad_top_k=bad_top_k):
                with self.assertRaises(ValidationError):
                    SummaryRequest(auth_context=ctx, top_k=bad_top_k)

        with self.assertRaises(ValidationError):
            AuthorizationContext(
                patient_id="SYNTH-001",
                actor_id="doc-1",
                actor_role="doctor",
                authorized_doc_ids=[True],  # type: ignore[list-item]
            )
        with self.assertRaises(ValidationError):
            PatientRecordBundle(patient_id="SYNTH-001", unexpected_field=123)  # type: ignore[call-arg]


class TestResponsesConfigAndErrors(unittest.TestCase):
    def test_summary_sections_and_response_models(self) -> None:
        sections = SummarySections()
        expected_fields = {
            "active_problems",
            "medications",
            "resolved_problems",
            "lab_and_diagnostic_findings",
            "patient_uploaded_unverified_notes",
            "conflicting_records",
            "missing_information",
        }
        self.assertEqual(set(SummarySections.model_fields.keys()), expected_fields)
        for name in expected_fields:
            self.assertEqual(sections.section_or_sentinel(name), NOT_FOUND_SENTINEL)

        with self.assertRaises(KeyError):
            sections.section_or_sentinel("nonexistent_section")

        conflict = ConflictRecord(
            topic="metformin_dose",
            description="Conflicting dose between clinical note and patient upload.",
            entries=[
                ConflictEntry(
                    value="500mg BID",
                    chunk_ids=["chk-1"],
                    source_types=["doctor_authored"],
                ),
                ConflictEntry(
                    value="1000mg daily",
                    chunk_ids=["chk-3"],
                    source_types=["patient_uploaded_unverified"],
                ),
            ],
            severity="high",
        )
        trace = AIInvocationTrace(
            trace_id="tr-1",
            operation="summarize",
            patient_id="SYNTH-001",
            use_mocks=True,
            llm_provider="google-genai",
            llm_model="gemini-2.5-flash",
            entailment_backend="llm_judge",
            retrieved_chunk_ids=["chk-1"],
            authorized_doc_count=1,
            latency_ms=12.5,
        )
        summary_resp = SummaryResponse(
            patient_id="SYNTH-001",
            summary_version="v1",
            sections=sections,
            conflicts=[conflict],
            trace=trace,
        )
        self.assertEqual(summary_resp.not_found_sentinel, "Not found in records")

        qa_resp = QAResponse(
            patient_id="SYNTH-001",
            question="Does the patient take warfarin?",
            answer="Not found in records",
            status="not_found",
            provenance_tier="none",
        )
        self.assertEqual(qa_resp.status, "not_found")

        idx_res = IndexResult(
            patient_id="SYNTH-001",
            indexed_chunks=3,
            indexed_doc_ids=["doc-1"],
            status="indexed",
        )
        self.assertEqual(idx_res.indexed_chunks, 3)

        # Reject blank strings, sets, bools, and non-finite floats in response/request DTOs
        ctx = AuthorizationContext(
            patient_id="SYNTH-001",
            actor_id="doc-1",
            actor_role="doctor",
            authorized_doc_ids=["doc-1"],
        )
        self.assertEqual(
            AuthorizationContext.model_validate_json(ctx.model_dump_json()),
            ctx,
        )
        for bad_seq in ("item-1", {"item-1"}, ["  "], [123]):
            with self.subTest(bad_seq=bad_seq):
                with self.assertRaises(ValidationError):
                    IndexResult(
                        patient_id="SYNTH-001",
                        indexed_chunks=1,
                        indexed_doc_ids=bad_seq,  # type: ignore[arg-type]
                    )
                with self.assertRaises(ValidationError):
                    IndexResult(
                        patient_id="SYNTH-001",
                        indexed_chunks=0,
                        skipped_doc_ids=bad_seq,  # type: ignore[arg-type]
                    )
                with self.assertRaises(ValidationError):
                    ConflictEntry(value="500mg", chunk_ids=bad_seq)  # type: ignore[arg-type]
                with self.assertRaises(ValidationError):
                    SummaryRequest(auth_context=ctx, focus_sections=bad_seq)  # type: ignore[arg-type]
                with self.assertRaises(ValidationError):
                    AIInvocationTrace(
                        trace_id="tr-bad",
                        operation="qa",
                        patient_id="SYNTH-001",
                        use_mocks=True,
                        llm_provider="google-genai",
                        llm_model="gemini-2.5-flash",
                        entailment_backend="llm_judge",
                        retrieved_chunk_ids=bad_seq,  # type: ignore[arg-type]
                    )

        for bad_latency in (True, float("inf"), "inf", float("nan")):
            with self.subTest(bad_latency=bad_latency):
                with self.assertRaises(ValidationError):
                    AIInvocationTrace(
                        trace_id="tr-bad-lat",
                        operation="qa",
                        patient_id="SYNTH-001",
                        use_mocks=True,
                        llm_provider="google-genai",
                        llm_model="gemini-2.5-flash",
                        entailment_backend="llm_judge",
                        latency_ms=bad_latency,  # type: ignore[arg-type]
                    )

    def test_ai_settings_from_env_defaults_and_secret_masking(self) -> None:
        settings = AISettings.from_env({})
        self.assertTrue(settings.use_mocks)
        self.assertEqual(settings.llm_provider, "google-genai")
        self.assertEqual(settings.llm_model, "gemini-2.5-flash")
        self.assertEqual(settings.embedding_model, "BAAI/bge-small-en-v1.5")
        self.assertEqual(settings.entailment_backend, "llm_judge")
        self.assertEqual(settings.top_k_default, 8)
        self.assertAlmostEqual(settings.entailment_threshold, 0.70)
        self.assertEqual(settings.max_context_chars, 24000)
        self.assertIsNone(settings.gemini_api_key)

        custom = AISettings.from_env(
            {
                "USE_MOCKS": "false",
                "LLM_MODEL": "gemini-2.5-pro",
                "TOP_K_DEFAULT": "12",
                "ENTAILMENT_THRESHOLD": "0.85",
                "MAX_CONTEXT_CHARS": "16000",
                "SQLITE_DB_PATH": ":memory:",
                "GEMINI_API_KEY": "super-secret-api-key-12345",
            }
        )
        self.assertFalse(custom.use_mocks)
        self.assertEqual(custom.llm_model, "gemini-2.5-pro")
        self.assertEqual(custom.top_k_default, 12)
        self.assertAlmostEqual(custom.entailment_threshold, 0.85)
        self.assertEqual(custom.max_context_chars, 16000)
        self.assertEqual(custom.sqlite_db_path, ":memory:")
        self.assertEqual(custom.gemini_api_key, "super-secret-api-key-12345")

        self.assertNotIn("super-secret-api-key-12345", repr(custom))
        self.assertNotIn("super-secret-api-key-12345", str(custom))
        safe = custom.safe_summary()
        self.assertTrue(safe["has_gemini_api_key"])
        self.assertNotIn("gemini_api_key", safe)

        blank_key_settings = AISettings(gemini_api_key="   ")
        self.assertIsNone(blank_key_settings.gemini_api_key)
        self.assertFalse(blank_key_settings.safe_summary()["has_gemini_api_key"])

        with self.assertRaises(InputValidationError):
            AISettings.from_env({"USE_MOCKS": "maybe"})
        with self.assertRaises(InputValidationError):
            AISettings.from_env({"TOP_K_DEFAULT": "abc"})
        for bad_threshold in ("1.5", "nan", "inf", "-inf"):
            with self.subTest(bad_threshold=bad_threshold):
                with self.assertRaises(ValidationError):
                    AISettings.from_env({"ENTAILMENT_THRESHOLD": bad_threshold})
        for bad_kwargs in (
            {"top_k_default": True},
            {"max_context_chars": False},
            {"entailment_threshold": True},
        ):
            with self.subTest(bad_kwargs=bad_kwargs):
                with self.assertRaises(ValidationError):
                    AISettings(**bad_kwargs)  # type: ignore[arg-type]

    def test_error_mapping_to_error_response(self) -> None:
        cases = [
            (AuthorizationError("Missing doc access"), AIErrorCode.UNAUTHORIZED_CONTEXT, False),
            (IsolationViolationError("Cross-patient access"), AIErrorCode.UNAUTHORIZED_CONTEXT, False),
            (InputValidationError("Blank question"), AIErrorCode.INVALID_INPUT, False),
            (ModelUnavailableError("Gemini timeout"), AIErrorCode.MODEL_UNAVAILABLE, True),
            (StorageError("SQLite busy"), AIErrorCode.STORAGE_FAILED, True),
        ]
        for exc, expected_code, expected_retryable in cases:
            with self.subTest(exc=exc):
                resp = to_error_response(exc)
                self.assertEqual(resp.error_code, expected_code)
                self.assertEqual(resp.retryable, expected_retryable)
                self.assertEqual(resp.safe_fallback_text, SAFE_FALLBACK_TEXT)
                self.assertEqual(resp.message, str(exc))

        try:
            QARequest(
                auth_context=AuthorizationContext(
                    patient_id="SYNTH-001",
                    actor_id="a1",
                    actor_role="patient",
                    authorized_doc_ids=[],
                ),
                question="   ",
            )
        except ValidationError as exc:
            resp = to_error_response(exc)
            self.assertEqual(resp.error_code, AIErrorCode.INVALID_INPUT)
            self.assertFalse(resp.retryable)

        internal_resp = to_error_response(RuntimeError("internal secret db url"))
        self.assertEqual(internal_resp.error_code, AIErrorCode.INTERNAL_ERROR)
        self.assertFalse(internal_resp.retryable)
        self.assertNotIn("internal secret db url", internal_resp.message)


if __name__ == "__main__":
    unittest.main()
