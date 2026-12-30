# Owner-Authorized Live Acceptance Runbook (Amazon Nova Sonic)

> **Current Status:** `USE_MOCK_VOICE=true` and `LIVE_TEST_APPROVED=false`. Do **not** execute live AWS calls until you have completed steps 1–3 below and explicitly approved live spending.

## 1. Configure a Dedicated Restricted AWS Profile
1. In the AWS IAM Console, create a dedicated IAM user or role for AI Tutor Voice AI (do **not** reuse or modify the Real Estate IAM user).
2. Attach the least-privilege policy from `docs/PROPOSED_AI_TUTOR_IAM_POLICY.json` (`bedrock:InvokeModelWithBidirectionalStream` only on the Nova Sonic model ARNs in `ap-northeast-1`).
3. Configure the new profile locally (never paste keys in chat or commit them):
   ```powershell
   aws configure --profile ai-tutor-nova
   ```
4. Set `AWS_PROFILE=ai-tutor-nova` and `AWS_REGION=ap-northeast-1` in `backend\.env`.
5. Create a **\$3.00 USD AWS Budgets alert** in the AWS Billing Console (estimated 5×3-min spend: **~\$0.60 – \$1.00 USD**).

## 2. Initialize the Authorized Acceptance Run (PostgreSQL)
```powershell
cd backend
.\.venv_nova_sdk\Scripts\python.exe -c "
from datetime import datetime, timedelta, timezone
from app.db.session import SessionLocal
from app.services.voice.persistent_safeguards import get_or_create_run
db = SessionLocal()
r = get_or_create_run(db, 'default-live-acceptance')
r.is_authorized = True
r.max_sessions = 5
r.max_session_seconds = 180
r.max_total_seconds = 900
r.max_concurrent_sessions = 1
r.max_auto_retries = 0
r.max_budget_usd = 3.00
r.emergency_stop = False
r.mock_mode_restored = False
r.expires_at = datetime.now(timezone.utc) + timedelta(hours=2)
db.commit()
print('AUTHORIZED RUN READY:', r.run_id)
db.close()
"
```

## 3. Five Bounded Live Voice Scenarios (Max 3 Min Each)
1. **Scenario 1 (English):** Guided greeting → select product → dynamic topics → maintenance interval clarification.
2. **Scenario 2 (English):** Torque query with known specification conflict → verify spoken discrepancy & source citations.
3. **Scenario 3 (English):** Adaptive teaching flow (*"Explain step by step"* → *"Next point"* → *"Tell me briefly"*).
4. **Scenario 4 (Hindi / Hinglish):** Switch to Hindi → warranty & precautions query → verify sticky Hindi continuity & exact units.
5. **Scenario 5 (Barge-In & Assessment):** Interrupt mid-speech → ask for assessment question → request hint → answer → verify progress saved.

## 4. Automatic Restoration of Mock Mode
- After the 5th session finishes (or if any cap/error triggers), `live_acceptance_runs.is_authorized` automatically becomes `False` and `mock_mode_restored` becomes `True`.
- Immediately restore `backend\.env` back to:
  ```env
  USE_MOCK_VOICE=true
  LIVE_TEST_APPROVED=false
  ```
- Restart `:8005` using `scripts\START_JAI_AI_TUTOR.ps1 -MockOnly`.
