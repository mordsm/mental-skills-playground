# Mental Skills Playground — Gap Analysis (`MENTAL_SKILLS_GAP_ANALYSIS.md`)

## 1. Existing Architecture Inventory

| Layer | Existing Files | Current Capabilities |
| :--- | :--- | :--- |
| **FastAPI Entrypoint** | `app/main.py`, `app/config.py`, `app/auth.py` | Serves REST API under `/api/msp/*` with optional Bearer token auth (`MSP_ACTIONS_API_KEY`) and mounts the RTL Hebrew single-page UI at `/static/index.html`. |
| **Database (SQLite)** | `app/database.py` | 12 tables: `idempotency_keys`, `msp_users`, `msp_skills`, `msp_exercises`, `msp_user_skill_state`, `msp_training_sessions`, `msp_training_events`, `msp_observations`, `msp_reflections`, `msp_biometric_samples`, `msp_audio_inferences`, `msp_interventions`, `msp_biofeedback_simulations`. |
| **Core Training Engine** | `app/services/mental_skills.py` | Seeds 3 core skills (`PAUSE`, `FRUSTRATION_TOLERANCE`, `AROUSAL_REGULATION`) and 6 low-intensity exercises. Manages training session start, event logging, completion, reflections, observations, and basic session-count recommendations. |
| **Biometric & Biofeedback Engine** | `app/services/biometric_engine.py` | Rolling 7-day circadian baseline (`compute_rolling_7d_baseline`), exertion gate (`> 1.2 METs`), edge-gated audio feature classification with zero-byte retention (`process_edge_gated_audio`), L1–L3 intervention evaluation (`evaluate_intervention_hierarchy`), DDA roleplay (`step_biofeedback_roleplay`), and multi-protocol breathing calibration (`calibrate_guided_imagery_rsa`). |
| **Web UI** | `app/static/index.html` | Interactive RTL Hebrew interface with 3 skill cards, 4-step simulated drill flow, Fitbit Charge 6 Web Bluetooth HR connection (`0x180D`), 5-second Web Audio feature extractor, DDA roleplay, and breathing pacer (`4-7-8`, `0.1 Hz RSA`, `Box 4-4-4-4`, `Physiological Sigh`). |

---

## 2. Fitbit Charge 6 Technical & Physiological Reality Check

Before extending wearable integration, the actual hardware and protocol behavior of the **Fitbit Charge 6** must be documented:

1. **Real-Time Bluetooth (Web Bluetooth GATT `0x180D` / `0x2A37`):**
   - **Heart Rate (BPM):** Available in real time (~1 Hz) when `HR on Equipment` is active on the tracker (and stays active in background when an Exercise profile is running on the band).
   - **RR-Intervals / Real-Time HRV:** Fitbit Charge 6 **does not** populate the optional RR-interval bit in standard BLE `0x2A37` packets. Any real-time HRV value shown during live BLE streaming previously was an **estimated mathematical proxy** derived from HR changes, **not** true beat-to-beat RR intervals.
   - **EDA (Electrodermal Activity):** Measured on the Charge 6 only when the user manually opens the `EDA Scan` app and holds the metallic side rails. It is **not** streamed over BLE `0x180D`.
   - **Skin Temperature:** Tracked primarily as nightly baseline variation on the device/Fitbit cloud; not streamed in real time over standard BLE GATT.
   - **Motion / Exertion:** Accelerometer vectors are not exposed over standard BLE `0x180D`; physical activity context must either be reported by the user/activity state or provided via companion telemetry.

**Critical Improvement Needed:**
- Never present estimated/simulated HRV or EDA proxies as real sensor measurements.
- Explicitly label data provenance (`REAL_BLE_HR`, `USER_REPORTED`, `SIMULATED_TEST`) and include `missing_metrics` indicators whenever HRV, EDA, or voice data are unavailable.

---

## 3. Capability-by-Capability Gap Analysis & Service Value Evaluation

| Proposed Capability | Status in Current Repo | Value to Service | Action Decision |
| :--- | :--- | :--- | :--- |
| **Real-Life Event Mode (`IDLE → ACTIVE → COMPLETED → ANALYZED`)** | **Missing.** `MspMode` defines `"FIELD_MODE"`, but no lifecycle, state machine, endpoints, or UI panel exist for real-life events. | **High Value.** Bridges the gap between artificial drills and real-life emotional triggers as they happen. | **Implement.** Add `msp_real_life_events` table, service lifecycle, API endpoints, and UI panel with button + configurable voice trigger. |
| **Wearable Abstraction & Data Provenance Separation** | **Partial.** BLE HR exists in UI, but previously mixed real HR with synthetic HRV/EDA proxies and simulated presets. | **High Value.** Prevents false clinical/biometric claims and ensures missing sensor data is handled gracefully. | **Implement.** Add explicit `data_source` (`fitbit_ble_live`, `user_reported`, `simulated_test`) and `missing_metrics` tracking. |
| **Transparent Affective State Estimator** | **Partial.** Current engine uses fixed thresholds assuming all metrics exist, and lacks transparent rule-based evidence vs. missing-data reporting. | **High Value.** Separates observed physiological shifts from inferred arousal, tracks recovery trend, and avoids unvalidated weighted averages or diagnostic claims. | **Implement.** Build transparent estimator combining available HR delta, optional HRV/voice, duration, and self-report with explicit confidence & missing-data flags. |
| **Silent Intervention Engine (Active Event)** | **Partial.** L1–L3 hierarchy exists as a standalone test card, but lacks active-event rate limiting (max 1 silent visual suggestion by default), dismissal memory, and instant mute toggle. | **High Value.** Protects the user from cognitive overload and unwanted audio interruptions during real-life conflict. | **Implement.** Integrate Silent Intervention Engine into active events with visual-only default, dismissal tracking, and instant disable toggle. |
| **Dual-Dimension Post-Event Assessment** | **Missing.** Current session completion only stores a single text `summary` and boolean `user_noticed_change`. | **High Value.** Distinguishes **physiological regulation** (arousal/recovery) from **behavioral success** (acting constructively despite high arousal) and provides 1 concrete suggestion. | **Implement.** Generate structured post-event assessments with separate physiological & behavioral dimensions and explicit insufficient-evidence handling. |
| **Adaptive Training from Real-Life Events** | **Minimal.** `recommendation()` currently sorts only by `sessions_count asc` and caps difficulty at 2. | **High Value.** Connects real-life struggles and recurring triggers directly to next-exercise selection and avoids repeating already-mastered drills. | **Implement.** Enhance `recommendation()` and `progress()` to incorporate real-life event outcomes, recurring triggers, and simulated-vs-real comparison while keeping backward compatibility. |
| **Privacy & Data Deletion Controls** | **Partial.** Audio ring-buffer zero-retention exists, but user deletion of stored events/assessments is missing. | **High Value.** Gives users full control over sensitive real-life event logs. | **Implement.** Add endpoint and UI control to delete individual or all real-life event records. |
