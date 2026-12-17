import tempfile
import unittest
from unittest.mock import patch
import monitor as m


class Alerts(unittest.TestCase):
    def test_transitions(self):
        rows = [dict(planCode=c, fqn=c, storage="softraid-2x450nvme",
                     memory="ram-32g-ecc-2400", datacenters=[
                         dict(datacenter=dc, availability="1H-low") for dc in ("fra","gra","bhs")])
                for c in m.MODELS]
        with tempfile.TemporaryDirectory() as d, patch.object(m,"STATE",m.Path(d)/"state.json"), patch.object(m,"discord") as send:
            m.process(rows, "")
            m.process(rows, "")
            self.assertEqual(send.call_count, 4)
            for value in ("unknown","72H","unavailable","1H-high"):
                rows[0]["datacenters"][0]["availability"] = value
                m.process(rows,"")
            self.assertEqual(send.call_count, 5)
class HardwareTest(unittest.TestCase):
    def test_ssd_only(self):
        for ram in [16, 32, 64, 128]:
            for drive in ["hardraid-3x960ssd", "softraid-2x450nvme", "softraid-2x1200nvme",
                          "softraid-2x2000sa", "softraid-3x4000sa", "unknown", "softraid-2x450nvme-2x2000sa"]:
                row = dict(memory=f"ram-{ram}g-ecc-2400", storage=drive)
                self.assertEqual(m.matches_hardware(row), ram in (32,64) and drive.endswith(("nvme","ssd")))
                self.assertFalse(m.matches_hardware(dict(row, systemStorage="softraid-2x2000sa")))

