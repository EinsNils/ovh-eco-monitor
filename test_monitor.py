import tempfile
import unittest
from unittest.mock import patch
import monitor as m


class HardwareTest(unittest.TestCase):
    def test_ssd_only(self):
        for ram in [16, 32, 64, 128]:
            for drive in ["hardraid-3x960ssd", "softraid-2x450nvme", "softraid-2x1200nvme",
                          "softraid-2x2000sa", "softraid-3x4000sa", "unknown", "softraid-2x450nvme-2x2000sa"]:
                row = dict(memory=f"ram-{ram}g-ecc-2400", storage=drive)
                self.assertEqual(m.matches_hardware(row), ram in (32,64) and drive.endswith(("nvme","ssd")))
                self.assertFalse(m.matches_hardware(dict(row, systemStorage="softraid-2x2000sa")))


class Notifications(unittest.TestCase):
    def test_gate(self):
        rows = [dict(planCode=c, fqn=c, storage="softraid-2x450nvme",
                     memory="ram-32g-ecc-2400", datacenters=[
                         dict(datacenter="fra", availability="1H-low")]) for c in m.MODELS]
        for _ in range(2):
            self.assertIn("keine direkt",m.report(rows,lambda *_: False))
        self.assertIn("Bestellbutton aktiv",m.report(rows,lambda *_: True))
        for row in rows:
            row["datacenters"][0]["availability"]="unavailable"
        self.assertIn("keine direkt",m.report(rows,lambda *_: self.fail()))
