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
            self.assertFalse(m.report(rows,lambda *_: False)[0])
        self.assertEqual(len(m.report(rows,lambda *_: True)[0]),2)
        for row in rows:
            row["datacenters"][0]["availability"]="unavailable"
        self.assertFalse(m.report(rows,lambda *_: self.fail())[0])

    def test_new_post_every_run(self):
        import io
        import json
        with patch.object(m, "urlopen", side_effect=lambda *a, **kw: io.BytesIO(b'{"id":"123"}')) as request:
            for offers in ({}, {}, {"a":"KS-5"}, {"a":"KS-5"}):
                m.publish("https://discord.com/api/webhooks/123/mock",offers)
            self.assertEqual(request.call_count,4)
            for call in request.call_args_list:
                req = call.args[0]
                self.assertEqual(req.get_method(),"POST")
                self.assertNotIn("/messages/",req.full_url)
                self.assertIn("Prüfung",json.loads(req.data)["content"])

    def test_only_kimsufi(self):
        self.assertEqual(m.MODELS, {"24sk50-v1":"KS-5", "26sk50b-v1":"KS-5-B"})
        self.assertEqual(m.product("26sk50b-v1"),"https://eco.ovhcloud.com/de/kimsufi/ks-5-b/")
        pattern = m.disk_info("softraid-2x450nvme")[1]
        self.assertTrue(pattern.match("2x 450 GB SSD NVMe Soft RAID"))
        self.assertFalse(pattern.match("2x 450 GB HDD"))

    def test_only_personal_ping(self):
        import io
        import json
        uid = "123456789012345678"
        with patch.dict(m.os.environ, DISCORD_USER_ID=uid), patch.object(m,"urlopen",side_effect=lambda *a, **k: io.BytesIO(b'{"id":"123"}')) as request:
            for offers in ({},{"a":"KS-5"}):
                m.publish("https://discord.com/api/webhooks/123/mock",offers)
            m.post_status("https://discord.com/api/webhooks/123/mock","Prüfung unvollständig")
            self.assertEqual(request.call_count,3)
            for i,call in enumerate(request.call_args_list):
                data=json.loads(call.args[0].data)
                self.assertEqual(data["content"].startswith(f"<@{uid}> "), i==1)
                self.assertEqual(data.get("flags",0),0 if i==1 else 4096)
                self.assertEqual(data["allowed_mentions"],{"parse":[], "users":[uid] if i==1 else []})

    def test_priority(self):
        key="26sk50b-v1.ram-64g-ecc-2133.softraid-2x450nvme/fra"
        with patch.dict(m.os.environ, DISCORD_USER_ID="123456789012345678"), patch.object(m.time,"sleep"), patch.object(m,"discord") as send:
            for keys,count in [([],0),([key.replace("64g","32g")],1),([key.replace("26sk50b-v1","24sk50-v1")],1),([key],3),([key,key.replace("fra","gra"),"ks5"],3)]:
                send.reset_mock()
                m.publish("url",{k:"KS-5-B · Test" for k in keys})
                self.assertEqual(sum(call.kwargs["ping"] for call in send.call_args_list),count)
