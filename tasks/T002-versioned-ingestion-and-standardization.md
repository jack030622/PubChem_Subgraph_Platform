# T002 Versioned ingestion and standardization

Status: in_progress
Owner: GPU3
Branch: agent/gpu/T002-ingestion
Dependencies: T001

## Goal and deliverables

Build a bounded reproducible PubChem assay pilot with raw provenance, molecule identity, assay metadata/readouts, and restart-safe shards.

## Acceptance criteria

- Verify current PubChem source formats/access guidance and register a concrete snapshot plus sampling policy.
- Choose and document salt, charge, tautomer, stereo, isotope and sanitization policies.
- Retain raw records, SID/CID mappings, AID metadata, readout type/unit/qualifier, and source mappings; deterministic identity survives reruns.
- Report parse failures and deduplication; do not silently discard records.
- Interrupted shard resume matches an uninterrupted fixture run; reject input/config mismatch.
- Record pilot throughput, peak RSS, storage, worker count, and source checksums.

## Evidence

- Bounded PCBA importer implemented and run on GPU3. Published dataset 5d6a9aa5c014d106703ad72bd277c771a003a1e1ec34dd33f624dd124d7c110c.
- Input is the registered PCBA CSV export and three hashed PubChem summary shards. Retained 10,000 selected raw rows, 9,997 standardized structures and original mappings, 3 exclusions, 42,342 observed labels and 5 assay summaries.
- One worker. 26.21 seconds wall time including raw hashing/scan; 151,816 KiB peak RSS and 44,933,414 bytes including manifests.
- The interruption/resume fixture reproduces identical manifests, records and raw references. Changed config is rejected.
- Native PubChem assay/table ingestion remains open. PCBA does not provide SID, qualifier, unit or original readout data. Keep T002 in progress until the native PubChem snapshot and source-mapping validation are available.
