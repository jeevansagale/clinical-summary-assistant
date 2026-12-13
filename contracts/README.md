cat > contracts/README.md <<'EOF'
# Shared Contracts

All modules must follow the shared data contracts.

## Chunk
- chunk_id
- doc_id
- page
- start
- end
- text
- source_type

## Claim
- claim_id
- summary_version
- text
- chunk_ids[]
- status: supported | partial | not_found

## Medication
- drug
- dose
- frequency
- start
- stop
- status
- prescribed_by
- reason_stopped
- chunk_id

## Problem
- name
- status: active | resolved
- first_seen
- chunk_id

## Flag
- claim_id
- doctor_id
- flag_type
- reason
- timestamp
- summary_version

## Source Types
- doctor_authored
- lab_report
- patient_uploaded_unverified

Contract changes require a reviewed PR and an updated example patient.
EOF