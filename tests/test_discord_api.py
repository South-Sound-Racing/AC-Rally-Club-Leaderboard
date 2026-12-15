"""Checks the Discord REST client: retries, error codes, upload format. Run: python tests/test_discord_api.py"""
import sys; import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import discord_api, time

def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        raise SystemExit(1)
from discord_api import DiscordAPI, DiscordError
class R:
    def __init__(s, code, body): s.status_code, s._b, s.content, s.text = code, body, b"x", str(body)
    def json(s): return s._b
class Sess:
    def __init__(s, seq): s.seq, s.headers, s.sent = list(seq), {}, []
    def request(s, method, url, **kw): s.sent.append((method, url, kw)); return s.seq.pop(0)
time.sleep = lambda x: None
api = DiscordAPI("t", Sess([R(429, {"retry_after": 0.5}), R(502, {}), R(200, {"id": "5"})]))
check("retries 429 and 502 then succeeds", api.get_message(1, 2) == {"id": "5"})
api = DiscordAPI("t", Sess([R(400, {"code": 50083, "message": "Thread is archived"})]))
try: api.edit_message(1, 1, embeds=[]); check("archived thread raises an error", False)
except DiscordError as e: check("archived error code surfaced", e.code == 50083)
sess = Sess([R(200, {"id": "9"})]); api = DiscordAPI("t", sess)
api.send_message(3, content="hi", reply_to=7, mention_users=[11], files=[("a.png", b"PNG")])
m, url, kw = sess.sent[0]
import json; body = json.loads(kw["data"]["payload_json"])
check("multipart upload shape ok", "files[0]" in kw["files"] and body["attachments"][0]["filename"] == "a.png"
      and body["allowed_mentions"] == {"parse": [], "users": ["11"], "replied_user": False}
      and body["message_reference"]["message_id"] == "7")
sess = Sess([R(200, {})]); api = DiscordAPI("t", sess); api.add_reaction(3, 4, "⛄")
check("reaction URL encoded", sess.sent[0][1].endswith("/reactions/%E2%9B%84/@me"))
