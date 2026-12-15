"""
Minimal Discord REST client.

The bot runs on a schedule and exits, so it never opens a live (gateway) connection.
Everything goes through Discord's HTTP API: read new messages, post replies, add and
read reactions, create forum posts, edit leaderboards.
"""

import json
import time
from datetime import datetime
from typing import Iterator, Optional
from urllib.parse import quote

import requests

API = "https://discord.com/api/v10"
DISCORD_EPOCH_MS = 1420070400000

# Discord error code for "Thread is archived"
THREAD_ARCHIVED = 50083


def snowflake_from_time(dt: datetime) -> int:
    """The smallest Discord ID that could have been created at this time."""
    return (int(dt.timestamp() * 1000) - DISCORD_EPOCH_MS) << 22


def time_from_snowflake(snowflake: int) -> float:
    return ((int(snowflake) >> 22) + DISCORD_EPOCH_MS) / 1000


class DiscordError(Exception):
    def __init__(self, status: int, body):
        self.status = status
        self.body = body
        self.code = body.get("code") if isinstance(body, dict) else None
        super().__init__(f"Discord API error {status}: {body}")


class DiscordAPI:
    def __init__(self, token: str, session: Optional[requests.Session] = None):
        self.http = session or requests.Session()
        self.http.headers.update({
            "Authorization": f"Bot {token}",
            "User-Agent": "DiscordBot (https://github.com, 2.0) SSR-rally-leaderboard",
        })

    # ------------------------------------------------------------ transport
    def _request(self, method: str, path: str, *, body=None, params=None, files=None, max_tries: int = 6):
        url = API + path
        for attempt in range(max_tries):
            if files:
                multipart = {f"files[{i}]": (name, data) for i, (name, data) in enumerate(files)}
                r = self.http.request(method, url, params=params, timeout=60,
                                      data={"payload_json": json.dumps(body or {})}, files=multipart)
            else:
                r = self.http.request(method, url, params=params, json=body, timeout=30)
            if r.status_code == 429:  # rate limited: Discord says how long to wait
                try:
                    wait = float(r.json().get("retry_after", 1))
                except ValueError:
                    wait = 1.0
                time.sleep(min(wait, 60) + 0.1)
                continue
            if r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            if r.status_code >= 400:
                try:
                    err = r.json()
                except ValueError:
                    err = r.text
                raise DiscordError(r.status_code, err)
            return r.json() if r.content else None
        raise DiscordError(0, f"Gave up on {method} {path} after {max_tries} tries")

    # ------------------------------------------------------------ messages
    def get_messages_after(self, channel_id: int, after: int) -> Iterator[dict]:
        """Every message after the given ID, oldest first."""
        cursor = int(after)
        while True:
            batch = self._request("GET", f"/channels/{channel_id}/messages",
                                  params={"after": str(cursor), "limit": 100}) or []
            batch.sort(key=lambda m: int(m["id"]))
            yield from batch
            if len(batch) < 100:
                return
            cursor = int(batch[-1]["id"])

    def get_message(self, channel_id: int, message_id: int) -> dict:
        return self._request("GET", f"/channels/{channel_id}/messages/{message_id}")

    def send_message(self, channel_id: int, content: Optional[str] = None, embeds: Optional[list] = None,
                     reply_to: Optional[int] = None, mention_users=(), files=None) -> dict:
        body = {"allowed_mentions": {"parse": [], "users": [str(u) for u in mention_users], "replied_user": False}}
        if content:
            body["content"] = content
        if embeds is not None:
            body["embeds"] = embeds
        if reply_to:
            body["message_reference"] = {"message_id": str(reply_to), "fail_if_not_exists": False}
        if files:
            body["attachments"] = [{"id": i, "filename": name} for i, (name, _) in enumerate(files)]
        return self._request("POST", f"/channels/{channel_id}/messages", body=body, files=files)

    def edit_message(self, channel_id: int, message_id: int, content=..., embeds=...) -> dict:
        body = {"allowed_mentions": {"parse": []}}
        if content is not ...:
            body["content"] = content or ""
        if embeds is not ...:
            body["embeds"] = embeds or []
        return self._request("PATCH", f"/channels/{channel_id}/messages/{message_id}", body=body)

    def delete_message(self, channel_id: int, message_id: int):
        self._request("DELETE", f"/channels/{channel_id}/messages/{message_id}")

    # ------------------------------------------------------------ reactions
    def add_reaction(self, channel_id: int, message_id: int, emoji: str):
        self._request("PUT", f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(emoji)}/@me")

    def get_reaction_users(self, channel_id: int, message_id: int, emoji: str) -> list:
        return self._request("GET", f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(emoji)}",
                             params={"limit": 100}) or []

    # ------------------------------------------------------------ channels, threads, members
    def get_channel(self, channel_id: int) -> dict:
        return self._request("GET", f"/channels/{channel_id}")

    def edit_channel(self, channel_id: int, **fields) -> dict:
        return self._request("PATCH", f"/channels/{channel_id}", body=fields)

    def create_forum_post(self, forum_id: int, name: str, embeds: list, tag_ids=()) -> dict:
        body = {"name": name[:100], "message": {"embeds": embeds, "allowed_mentions": {"parse": []}}}
        if tag_ids:
            body["applied_tags"] = [str(t) for t in tag_ids][:5]
        return self._request("POST", f"/channels/{forum_id}/threads", body=body)

    def get_member(self, guild_id: int, user_id: int) -> dict:
        return self._request("GET", f"/guilds/{guild_id}/members/{user_id}")

    # ------------------------------------------------------------ files
    def download(self, url: str) -> bytes:
        r = requests.get(url, timeout=60)  # CDN links are signed, no bot token needed
        r.raise_for_status()
        return r.content
