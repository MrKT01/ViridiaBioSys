import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from memory import ResearchMemory
from data import make_claim


def claim(v="Asteraceae", provider="gbif"):
    return make_claim("family", v, provider, "https://x", "m", "verified_scientific", "alta")


def up(m, key="helianthus annuus", claims=None, replace=("gbif",), query="Helianthus annuus"):
    return m.upsert(key, "Helianthus annuus", query, claims or [claim()], [], [], {"at": "t", "ok": [], "failed": {}}, set(replace))


class Mem(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "m.json")

    def test_persistence_after_restart(self):
        rec, created = up(ResearchMemory(self.p))
        self.assertTrue(created)
        again = ResearchMemory(self.p)
        self.assertEqual(again.get(rec["id"])["canonical_name"], "Helianthus annuus")
        self.assertEqual(again.count(), 1)

    def test_no_duplicates(self):
        m = ResearchMemory(self.p)
        a, _ = up(m)
        b, created = up(m, query="helianthus  annuus")
        self.assertFalse(created)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(m.count(), 1)
        self.assertEqual(len(b["claims"]), 1)
        self.assertEqual(len(b["consults"]), 2)

    def test_find(self):
        m = ResearchMemory(self.p)
        up(m)
        self.assertEqual(len(m.find("HELIANTHUS")), 1)
        self.assertEqual(len(m.find("quercus")), 0)
        self.assertEqual(len(m.find("")), 1)

    def test_find_by_accepted_name(self):
        m = ResearchMemory(self.p)
        c = make_claim("accepted_name", "Aloe vera", "gbif", "u", "m", "secondary_reference", "media")
        m.upsert("aloe barbadensis", "Aloe barbadensis", "Aloe barbadensis", [c], [], [], {"at": "t"}, {"gbif"})
        self.assertEqual(len(m.find("aloe vera")), 1)

    def test_change_tracking_and_keep_failed_provider_data(self):
        m = ResearchMemory(self.p)
        up(m, claims=[claim("Asteraceae"), claim("Texto viejo", "wikipedia")], replace=("gbif", "wikipedia"))
        rec, _ = up(m, claims=[claim("Compositae")], replace=("gbif",))  # wikipedia falló: se conserva
        self.assertEqual(rec["changes"][0]["old"], "Asteraceae")
        self.assertEqual({c["provider"] for c in rec["claims"]}, {"gbif", "wikipedia"})

    def test_corrupt_file_is_set_aside_not_deleted(self):
        with open(self.p, "w") as f:
            f.write("{no es json")
        m = ResearchMemory(self.p)
        self.assertTrue(m.recovered)
        self.assertEqual(m.count(), 0)
        self.assertTrue(any(".corrupto-" in n for n in os.listdir(self.d)))

    def test_stale(self):
        m = ResearchMemory(self.p)
        rec, _ = up(m)
        m.data["records"][rec["id"]]["updated_at"] = (datetime.now(timezone.utc) - timedelta(days=200)).isoformat()
        self.assertEqual(m.stale_records(90), [rec["id"]])
        self.assertEqual(m.stale_records(365), [])

    def test_file_is_valid_json_and_no_tmp_left(self):
        up(ResearchMemory(self.p))
        with open(self.p, encoding="utf-8") as f:
            json.load(f)
        self.assertFalse(os.path.exists(self.p + ".tmp"))
