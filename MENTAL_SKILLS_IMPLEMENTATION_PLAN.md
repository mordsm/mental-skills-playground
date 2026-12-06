# Mental Skills Playground — Implementation Plan (`MENTAL_SKILLS_IMPLEMENTATION_PLAN.md`)

## Guiding Principles

1. **Preserve Existing Functionality:** All existing endpoints (`/api/msp/*`), 6 core exercises, and Subsystem 1–4 biofeedback features remain 100% backward-compatible.
2. **Scientific & Sensor Honesty:** Never present simulated or proxy values as real hardware measurements. Explicitly report `data_source` and `missing_metrics`.
3. **Non-Intrusive Real-Life Support:** Visual-only silent suggestions during active events (zero unsolicited spoken interruptions), with one-click dismissal and instant disable toggle.
4. **Dual-Dimension Evaluation:** Keep **physiological regulation** (arousal intensity & recovery time) separate from **behavioral success** (how the user chose to act).

---

## Task Breakdown

### Task 1 (Phase 1 — Feasibility MVP): Real-Life Event Lifecycle & Silent Intervention
- **Database (`app/database.py`):**
  - Add `msp_real_life_events` table supporting lifecycle states `IDLE → ACTIVE → COMPLETED → ANALYZED`, start trigger (`button` or `voice_command`), timestamps, situation description, telemetry snapshots (with explicit `data_source` and `missing_metrics`), silent suggestion state (`shown`, `dismissed`, `disabled`), and post-event assessment JSON.
- **Schemas (`app/schemas/mental_skills.py`):**
  - Add request/response schemas for starting an event (`StartRealLifeEventRequest`), logging in-event telemetry/description or dismissing/disabling silent suggestions (`UpdateRealLifeEventRequest`), and completing/analyzing an event (`AnalyzeRealLifeEventRequest`).
- **Silent Intervention Engine (`app/services/biometric_engine.py`):**
  - Provide at most one brief, non-speculative, visual-only suggestion during an `ACTIVE` event; respect user dismissal (`suggestion_dismissed = True`) and global/event disable (`suggestions_disabled = True`).

### Task 2 (Phase 2 — Physiological Intelligence): Honest Wearable Abstraction & Affective State Estimator
- **Wearable Abstraction & Provenance:**
  - Tag every measurement with `data_source` (`fitbit_ble_live`, `user_reported`, or `simulated_test`).
  - When connected to Fitbit Charge 6 over BLE (`0x180D`), record real Heart Rate (`hr_bpm`) and explicitly mark `hrv_rmssd_ms` and `eda_microsiemens` in `missing_metrics` unless manually measured/supplied, rather than fabricating continuous HRV/EDA.
- **Transparent Affective State Estimator & Post-Event Assessment:**
  - Combine HR delta vs. personal circadian baseline, optional HRV, optional voice features, response/recovery duration, and user event description using transparent evidence tiers (no arbitrary black-box weighted average, no psychiatric or emotional diagnosis claims).
  - Produce a structured Post-Event Assessment with separate **Physiological Regulation** and **Behavioral Success** dimensions, plus one practical improvement suggestion (or explicit `INSUFFICIENT_EVIDENCE` when measurements are absent).

### Task 3 (Phase 3 — Advanced Interaction & Privacy): Voice-Triggered Event Start, UI Panel & Data Deletion
- **UI (`app/static/index.html`):**
  - Add a dedicated **Real-Life Event Mode (מצב אירוע אמת — זמן אמת)** section at the top of the playground with `IDLE → ACTIVE → COMPLETED → ANALYZED` status indicator.
  - Support starting an event both via the visible **"🚨 התחל אירוע אמת"** button and via a **configurable voice command** (Web Speech API listener with explicit mic permission, e.g., `"התחל אירוע"` / `"start event"`), both calling `POST /api/msp/events/start`.
  - Display the silent visual suggestion card with **"הסתר הצעה"** (Dismiss) and **"כבה הצעות"** (Disable immediately) buttons.
  - Provide a post-event debrief form (optional summary, perceived behavioral success 1–5) and display the structured dual-dimension assessment report.
- **Privacy & Deletion (`DELETE /api/msp/events/{event_id}`):**
  - Allow the user to delete any stored real-life event record from SQLite and the UI.

### Task 4 (Phase 4 — Longitudinal Learning): Adaptive Training Recommendations
- **Adaptive Training (`app/services/mental_skills.py`):**
  - Enhance `recommendation(user_id)` and `progress(user_id)` to analyze completed real-life events:
    - Prioritize skills where real-life events showed behavioral difficulty or slow physiological recovery.
    - Avoid repeating already-mastered exercises when another exercise for the target skill is available.
    - Include a `simulated_vs_real_comparison` summary in `/api/msp/progress` and `/api/msp/patterns`.
- **Verification (`tests/test_real_life_event_mode.py`):**
  - Run unit and integration tests covering all existing MVP/Architecture flows plus the new end-to-end Real-Life Event lifecycle.
