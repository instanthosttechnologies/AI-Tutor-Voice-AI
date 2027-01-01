# JAI AI Tutor Voice AI — Master Risk Register

**Date:** 31 December 2026

| ID | Risk | Severity | Status / Mitigation |
|---|---|---|---|
| R-01 | Paid AWS spend runaway during live testing | High | Mitigated: `$3.00` app persistent safeguard, `180 s`/session, `1` concurrent, `0` retries, `$5.00` AWS budget alert (`$2.50` email) |
| R-02 | Exposed prior AWS credentials | High | Open: owner must confirm revocation/rotation before Step 08.3 |
| R-03 | Unverified IAM `bedrock:InvokeModel` attachment | Medium | Open: official AWS action resolved to `bedrock:InvokeModel`; policy JSON ready in Step 08.3 report |
| R-04 | Original 40-page PDF handbook unavailable | High | Open: synthetic/seeded knowledge verified; final accuracy sign-off blocked pending source PDF |
| R-05 | Conflicting TMS U-bolt torque specifications | High | Mitigated: `has_conflict_flag=True` prevents silent selection; verified by `test_s09_conflicting_torque_spec_flagged_never_silently_picked` |
| R-06 | Dev DB `conversation_messages` still plaintext (`0003`) | Medium | Open: `0004` verified reversible on `jai_ai_tutor_test` (`710/710` encrypted); dev migration awaits owner approval |
| R-07 | No local native Hindi SAPI TTS voice | Low | Mitigated: deferred to live Nova 2 Sonic `arjun` polyglot voice (Step 08.3) |
| R-08 | Diagnostic Test Harness exposure in prod | Low | Closed: `DEBUG_HARNESS_IN_PROD_HTML=False` verified on `next start` (`?debug=1`) |
