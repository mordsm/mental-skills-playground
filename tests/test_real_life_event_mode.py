from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from tests.test_mental_training_architecture import _DirectAsgiClient


class RealLifeEventModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        os.environ["MSP_DATABASE_PATH"] = str(Path(self.tmpdir.name) / "msp_rle_test.db")
        os.environ["MSP_ACTIONS_API_KEY"] = ""

        from app.config import get_settings
        from app.database import init_db
        from app.main import create_app

        get_settings.cache_clear()
        init_db()
        self.client = _DirectAsgiClient(create_app())

    def test_end_to_end_real_life_event_lifecycle_and_silent_intervention(self) -> None:
        # 1. Start event via button with Fitbit Charge 6 BLE live HR (HRV & EDA must NOT be fabricated)
        start_resp = self.client.post(
            "/api/msp/events/start",
            json={
                "user_id": "test_rle_user",
                "start_trigger": "button",
                "event_type": "interpersonal_conflict",
                "situation_description": "Tense disagreement during project review",
                "data_source": "fitbit_ble_live",
                "hr_bpm": 96.0,
                "hrv_rmssd_ms": 35.0,  # Should be stripped for fitbit_ble_live since BLE 0x180D only carries HR
            },
        )
        self.assertEqual(start_resp.status_code, 200)
        ev = start_resp.json()
        event_id = ev["event_id"]
        self.assertEqual(ev["status"], "ACTIVE")
        self.assertEqual(ev["data_source"], "fitbit_ble_live")
        self.assertIn("hrv_rmssd_ms", ev["missing_metrics"])
        self.assertIn("eda_microsiemens", ev["missing_metrics"])
        self.assertTrue(ev["silent_suggestion"]["visible"])
        self.assertFalse(ev["silent_suggestion"]["spoken_audio_interruption"])

        # 2. Dismiss silent suggestion during active event
        upd_resp = self.client.post(
            f"/api/msp/events/{event_id}/update",
            json={
                "dismiss_suggestion": True,
                "data_source": "fitbit_ble_live",
                "hr_bpm": 102.0,
            },
        )
        self.assertEqual(upd_resp.status_code, 200)
        upd = upd_resp.json()
        self.assertTrue(upd["suggestion_dismissed"])
        self.assertFalse(upd["silent_suggestion"]["visible"])
        self.assertEqual(upd["silent_suggestion"]["state"], "DISMISSED_BY_USER")

        # 3. Complete and analyze event -> Dual-dimension assessment (high arousal + high behavioral success)
        comp_resp = self.client.post(
            f"/api/msp/events/{event_id}/complete",
            json={
                "user_summary": "Took a breath before answering",
                "user_behavior_report": "Waited 3 seconds and spoke calmly",
                "perceived_behavioral_success": 5,
                "recovery_hr_bpm": 74.0,
                "recovery_elapsed_seconds": 150.0,
                "duration_override_seconds": 95.0,
            },
        )
        self.assertEqual(comp_resp.status_code, 200)
        analyzed = comp_resp.json()
        self.assertEqual(analyzed["status"], "ANALYZED")
        assessment = analyzed["assessment"]

        # Verify physiological regulation and behavioral success are separate dimensions
        phys = assessment["physiological_regulation_dimension"]
        beh = assessment["behavioral_success_dimension"]
        self.assertEqual(phys["estimated_response_intensity"], "HIGH_AUTONOMIC_AROUSAL")
        self.assertEqual(phys["recovery_trend"], "RECOVERING_TOWARD_BASELINE")
        self.assertEqual(beh["status"], "HIGH_BEHAVIORAL_REGULATION")
        self.assertEqual(beh["perceived_behavioral_success_1_to_5"], 5)
        self.assertTrue(assessment["practical_improvement_suggestion_he"])

    def test_missing_sensor_data_reports_insufficient_evidence_without_inventing_scores(self) -> None:
        # Start event via voice_command with zero wearable measurements
        start_resp = self.client.post(
            "/api/msp/events/start",
            json={
                "user_id": "test_no_sensor_user",
                "start_trigger": "voice_command",
                "voice_phrase_detected": "התחל אירוע",
                "event_type": "frustration_delay",
                "situation_description": "Unexpected system crash before deadline",
                "data_source": "none",
                "suggestions_disabled": True,
            },
        )
        self.assertEqual(start_resp.status_code, 200)
        ev = start_resp.json()
        self.assertEqual(ev["start_trigger"], "voice_command")
        self.assertFalse(ev["silent_suggestion"]["visible"])
        self.assertEqual(ev["silent_suggestion"]["state"], "DISABLED_BY_USER")

        comp_resp = self.client.post(
            f"/api/msp/events/{ev['event_id']}/complete",
            json={
                "user_summary": "Felt frustrated and rushed",
                "perceived_behavioral_success": 1,
            },
        )
        self.assertEqual(comp_resp.status_code, 200)
        analyzed = comp_resp.json()
        aff = analyzed["assessment"]["affective_state_estimate"]
        self.assertEqual(aff["estimated_physiological_arousal"], "INSUFFICIENT_PHYSIOLOGICAL_DATA")
        self.assertEqual(aff["confidence_level"], "INSUFFICIENT_DATA")
        self.assertIn("hr_bpm", aff["missing_data_indicators"])

        # Verify Adaptive Training now prioritizes FRUSTRATION_TOLERANCE for this user
        rec_resp = self.client.get("/api/msp/training/recommendation", params={"user_id": "test_no_sensor_user"})
        self.assertEqual(rec_resp.status_code, 200)
        rec = rec_resp.json()
        self.assertEqual(rec["recommended_skill_id"], "FRUSTRATION_TOLERANCE")
        self.assertIn("Adaptive priority from real-life event", rec["reason"])

        # Verify Privacy deletion removes the event
        del_resp = self.client.delete(
            f"/api/msp/events/{ev['event_id']}",
            params={"user_id": "test_no_sensor_user"},
        )
        self.assertEqual(del_resp.status_code, 200)
        self.assertTrue(del_resp.json()["deleted"])
        list_resp = self.client.get("/api/msp/events", params={"user_id": "test_no_sensor_user"})
        self.assertEqual(len(list_resp.json()["events"]), 0)


if __name__ == "__main__":
    unittest.main()
