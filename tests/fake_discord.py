"""
An in-memory stand-in for the Discord REST API, with the same methods as DiscordAPI.
Lets the whole bot be tested without a server or a token.
"""

import itertools
from datetime import datetime, timezone

from discord_api import THREAD_ARCHIVED, DiscordError, snowflake_from_time

BOT_ID = 999


class FakeDiscord:
    def __init__(self, forum_id, submit_id, guild_id, tags=()):
        self.ids = itertools.count(snowflake_from_time(datetime.now(timezone.utc)))
        self.forum_id, self.submit_id, self.guild_id = forum_id, submit_id, guild_id
        self.channels = {submit_id: {"id": submit_id, "messages": {}}}
        self.forum = {"id": forum_id, "available_tags": [{"id": str(next(self.ids)), "name": t} for t in tags]}
        self.threads = {}            # thread id -> {"name", "archived", "locked", "applied_tags"}
        self.reactors = {}           # (channel, message, emoji) -> [user ids]
        self.members = {}            # user id -> [role ids]
        self.files = {}              # url -> bytes
        self.calls = []

    # ------------------------------------------------------------ helpers for tests
    def new_id(self):
        return next(self.ids)

    def user_posts(self, user_id, content="", image=None, filename="shot.png", reply_to=None):
        mid = self.new_id()
        msg = {"id": str(mid), "author": {"id": str(user_id)}, "content": content, "attachments": [],
               "mentions": [], "reactions": []}
        if image is not None:
            url = f"fake://{mid}/{filename}"
            self.files[url] = image
            msg["attachments"].append({"id": str(mid), "filename": filename, "size": len(image),
                                       "content_type": "image/png", "url": url})
        if reply_to:
            msg["message_reference"] = {"message_id": str(reply_to)}
        for token in content.split():
            if token.startswith("<@") and token.endswith(">"):
                msg["mentions"].append({"id": token.strip("<@!>")})
        self.channels[self.submit_id]["messages"][mid] = msg
        return msg

    def user_reacts(self, user_id, message_id, emoji, channel_id=None):
        channel_id = channel_id or self.submit_id
        self._react(channel_id, int(message_id), emoji, int(user_id))

    def messages(self, channel_id):
        return list(self.channels[channel_id]["messages"].values())

    def _react(self, channel_id, message_id, emoji, user_id):
        msg = self._msg(channel_id, message_id)
        users = self.reactors.setdefault((channel_id, message_id, emoji), [])
        if user_id in users:
            return
        users.append(user_id)
        entry = next((r for r in msg["reactions"] if r["emoji"]["name"] == emoji), None)
        if entry is None:
            entry = {"emoji": {"id": None, "name": emoji}, "count": 0, "me": False}
            msg["reactions"].append(entry)
        entry["count"] += 1
        entry["me"] = entry["me"] or user_id == BOT_ID

    def _msg(self, channel_id, message_id):
        try:
            return self.channels[int(channel_id)]["messages"][int(message_id)]
        except KeyError:
            raise DiscordError(404, {"code": 10008, "message": "Unknown Message"})

    # ------------------------------------------------------------ DiscordAPI interface
    def get_messages_after(self, channel_id, after):
        self.calls.append("get_messages_after")
        msgs = sorted((m for i, m in self.channels[channel_id]["messages"].items() if i > int(after)),
                      key=lambda m: int(m["id"]))
        return iter([dict(m) for m in msgs])

    def get_message(self, channel_id, message_id):
        self.calls.append("get_message")
        msg = self._msg(channel_id, message_id)
        return {**msg, "reactions": [dict(r) for r in msg["reactions"]]}

    def send_message(self, channel_id, content=None, embeds=None, reply_to=None, mention_users=(), files=None):
        self.calls.append("send_message")
        channel_id = int(channel_id)
        if channel_id in self.threads:
            t = self.threads[channel_id]
            if t["locked"]:
                raise DiscordError(403, {"code": 50001})
            t["archived"] = False  # posting in an archived (unlocked) thread reopens it
        mid = self.new_id()
        msg = {"id": str(mid), "author": {"id": str(BOT_ID), "bot": True}, "content": content or "",
               "embeds": embeds or [], "reactions": [], "attachments": [],
               "mention_users": [str(u) for u in mention_users]}
        if reply_to:
            msg["message_reference"] = {"message_id": str(reply_to)}
        for name, data in files or []:
            msg["attachments"].append({"filename": name, "size": len(data)})
        self.channels[channel_id]["messages"][mid] = msg
        return msg

    def edit_message(self, channel_id, message_id, content=..., embeds=...):
        self.calls.append("edit_message")
        if int(channel_id) in self.threads and self.threads[int(channel_id)]["archived"]:
            raise DiscordError(400, {"code": THREAD_ARCHIVED, "message": "Thread is archived"})
        msg = self._msg(channel_id, message_id)
        if content is not ...:
            msg["content"] = content or ""
        if embeds is not ...:
            msg["embeds"] = embeds or []
        return msg

    def delete_message(self, channel_id, message_id):
        self.calls.append("delete_message")
        self._msg(channel_id, message_id)
        del self.channels[int(channel_id)]["messages"][int(message_id)]

    def add_reaction(self, channel_id, message_id, emoji):
        self.calls.append("add_reaction")
        self._react(int(channel_id), int(message_id), emoji, BOT_ID)

    def get_reaction_users(self, channel_id, message_id, emoji):
        self.calls.append("get_reaction_users")
        return [{"id": str(u)} for u in self.reactors.get((int(channel_id), int(message_id), emoji), [])]

    def get_channel(self, channel_id):
        self.calls.append("get_channel")
        if int(channel_id) == self.forum_id:
            return self.forum
        return {"id": str(channel_id), **self.threads.get(int(channel_id), {})}

    def edit_channel(self, channel_id, **fields):
        self.calls.append("edit_channel")
        self.threads[int(channel_id)].update(fields)
        return self.get_channel(channel_id)

    def create_forum_post(self, forum_id, name, embeds, tag_ids=()):
        self.calls.append("create_forum_post")
        tid = self.new_id()
        self.threads[tid] = {"name": name, "archived": False, "locked": False, "applied_tags": list(tag_ids)}
        starter = {"id": str(tid), "author": {"id": str(BOT_ID), "bot": True}, "content": "",
                   "embeds": embeds, "reactions": [], "attachments": []}
        self.channels[tid] = {"id": tid, "messages": {tid: starter}}  # starter message shares the thread's ID
        return {"id": str(tid)}

    def get_member(self, guild_id, user_id):
        self.calls.append("get_member")
        return {"roles": [str(r) for r in self.members.get(int(user_id), [])]}

    def download(self, url):
        self.calls.append("download")
        return self.files[url]
