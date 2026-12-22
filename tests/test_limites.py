"""Les limites d'abonnement, d'après de vraies réponses des CLI : uv run python -m unittest tests.test_limites"""

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from services import limits

PARIS = ZoneInfo("Europe/Paris")


class Limites(unittest.TestCase):
    def test_codex(self):
        group = {"limitName": None, "primary": {"usedPercent": 71, "windowDurationMins": 300, "resetsAt": 1797953601},
                 "secondary": {"usedPercent": 59, "windowDurationMins": 10080, "resetsAt": 1798375922}}
        expected = [{"name": "5 h", "used": 71, "reset": 1797953601}, {"name": "Semaine", "used": 59, "reset": 1798375922}]
        self.assertEqual(limits.parse_codex({"rateLimits": group, "rateLimitsByLimitId": {"codex": group}}), expected)
        self.assertEqual(limits.parse_codex({"rateLimits": group, "rateLimitsByLimitId": None}), expected)
        self.assertEqual(limits.parse_codex({}), [])

    def test_claude(self):
        text = """You are currently using your subscription to power your Claude Code usage

Current session: 34% used · 3h 11m of 5h · resets Dec 30, 3:10pm (Europe/Paris)
Current week (all models): 3% used · resets Jan 2, 12pm (Europe/Paris)
Current week (Fable): 0% used
"""
        now = datetime(2026, 12, 30, 12, tzinfo=PARIS).timestamp()
        self.assertEqual(limits.parse_claude(text, now), [
            {"name": "5 h", "used": 34, "reset": datetime(2026, 12, 30, 15, 10, tzinfo=PARIS).timestamp()},
            {"name": "Semaine", "used": 3, "reset": datetime(2027, 1, 2, 12, tzinfo=PARIS).timestamp()},  # l'année suivante
            {"name": "Semaine · Fable", "used": 0, "reset": None},
        ])
        self.assertEqual(limits.parse_claude("Not logged in", now), [])

    def test_agy(self):
        weekly = {"window": "weekly", "remaining_fraction": 0.852, "reset_time": "2026-12-27T19:07:38Z"}
        groups = [{"name": "Gemini Models", "buckets": [weekly, {"window": "5h", "remaining_fraction": 1}]}, {"name": "Claude and GPT models", "buckets": [weekly]}]
        self.assertEqual(limits.parse_agy({"command": {"data": {"groups": groups}}}), [
            {"name": "5 h", "used": 0, "reset": None},
            {"name": "Semaine", "used": 15, "reset": datetime(2026, 12, 27, 19, 7, 38, tzinfo=ZoneInfo("UTC")).timestamp()},
        ])
