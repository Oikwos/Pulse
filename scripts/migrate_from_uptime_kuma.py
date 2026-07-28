#!/usr/bin/env python3
"""
Migrate monitors and notification channels from an Uptime Kuma SQLite
database into a running Pulse instance, over Pulse's REST API.

Usage:
    python3 scripts/migrate_from_uptime_kuma.py --kuma-db /path/to/kuma.db --pulse-url http://localhost:3939
    python3 scripts/migrate_from_uptime_kuma.py --kuma-db /path/to/kuma.db --dry-run

Only stdlib is used (sqlite3 + urllib), so no extra pip install is needed.

Scope: monitor configuration and notification channels are migrated.
Heartbeat/uptime history is NOT migrated (Pulse has no endpoint to backfill
history, and Kuma's table can be huge) -- monitors start fresh in Pulse.
Uptime Kuma monitor types with no Pulse equivalent (docker, push, group,
steam, gamedig, mysql/postgres/mongodb/redis, mqtt, real-browser, grpc-keyword,
sqlserver, radius, tailscale-ping, kafka-producer, ...) are skipped and
reported at the end. Notification providers other than webhook, Discord,
Slack, and Telegram are skipped the same way, since Pulse doesn't support them.
"""

import argparse
import json
import sqlite3
import sys
import urllib.error
import urllib.request

MONITOR_TYPE_MAP = {
    "http": "http",
    "keyword": "keyword",
    "json-query": "json",
    "port": "tcp",
    "ping": "ping",
    "dns": "dns",
}


def post(pulse_url, path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{pulse_url}{path}", data=data, method="POST", headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def convert_notification(cfg):
    kuma_type = cfg.get("type")
    if kuma_type == "webhook" and cfg.get("webhookURL"):
        return "webhook", {"url": cfg["webhookURL"]}
    if kuma_type == "discord" and cfg.get("discordWebhookUrl"):
        out = {"webhook_url": cfg["discordWebhookUrl"]}
        if cfg.get("discordUsername"):
            out["username"] = cfg["discordUsername"]
        if cfg.get("discordPrefixMessage"):
            out["content"] = cfg["discordPrefixMessage"]
        return "discord", out
    if kuma_type == "slack" and cfg.get("slackwebhookURL"):
        return "slack", {"webhook_url": cfg["slackwebhookURL"]}
    if kuma_type == "telegram" and cfg.get("telegramBotToken") and cfg.get("telegramChatID"):
        return "telegram", {"bot_token": cfg["telegramBotToken"], "chat_id": str(cfg["telegramChatID"])}
    return None, None


def convert_monitor(row, notification_ids):
    pulse_type = MONITOR_TYPE_MAP.get(row.get("type"))
    if pulse_type is None:
        return None

    body = {
        "name": row.get("name") or "unnamed",
        "type": pulse_type,
        "interval_sec": row.get("interval") or 60,
        "retries": row.get("maxretries") or 0,
        "retry_interval_sec": row.get("retryInterval") or 60,
        "active": bool(row.get("active", 1)),
        "upside_down": bool(row.get("upsideDown") or False),
    }
    if pulse_type in ("http", "keyword", "json"):
        body["url"] = row.get("url")
        if row.get("method"):
            body["method"] = row["method"]
        if row.get("headers"):
            body["headers"] = row["headers"]
        if row.get("body"):
            body["body"] = row["body"]
        if row.get("maxredirects") is not None:
            body["max_redirects"] = row["maxredirects"]
    if pulse_type == "keyword":
        body["keyword"] = row.get("keyword")
    if pulse_type in ("tcp", "ping", "dns"):
        body["hostname"] = row.get("hostname")
        if pulse_type == "tcp":
            body["port"] = row.get("port")

    if notification_ids:
        body["notification_ids"] = json.dumps(notification_ids)
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kuma-db", required=True, help="path to Uptime Kuma's kuma.db")
    parser.add_argument("--pulse-url", default="http://localhost:3939", help="base URL of the running Pulse instance")
    parser.add_argument("--dry-run", action="store_true", help="print what would be migrated, without calling Pulse")
    args = parser.parse_args()

    pulse_url = args.pulse_url.rstrip("/")
    conn = sqlite3.connect(f"file:{args.kuma_db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    # --- notifications ---
    notif_id_map = {}  # kuma notification id (str) -> pulse notification id
    skipped_notifications = []
    for row in conn.execute("SELECT id, name, config FROM notification"):
        cfg = json.loads(row["config"] or "{}")
        notif_type, config = convert_notification(cfg)
        if notif_type is None:
            skipped_notifications.append(f"{row['name']} (type: {cfg.get('type')})")
            continue
        payload = {"name": row["name"], "type": notif_type, "config": config, "active": True}
        if args.dry_run:
            print(f"[dry-run] would create notification: {json.dumps(payload)}")
            continue
        try:
            result = post(pulse_url, "/api/notifications", payload)
            notif_id_map[str(row["id"])] = result["id"]
            print(f"created notification '{row['name']}' -> {result['id']}")
        except urllib.error.HTTPError as e:
            print(f"failed to create notification '{row['name']}': {e.read().decode()}", file=sys.stderr)

    # --- monitor -> notification links ---
    monitor_notifications = {}
    for row in conn.execute("SELECT monitor_id, notification_id FROM monitor_notification"):
        pulse_id = notif_id_map.get(str(row["notification_id"]))
        if pulse_id:
            monitor_notifications.setdefault(str(row["monitor_id"]), []).append(pulse_id)

    # --- monitors ---
    migrated = 0
    skipped_monitors = []
    for raw_row in conn.execute("SELECT * FROM monitor"):
        row = dict(raw_row)
        body = convert_monitor(row, monitor_notifications.get(str(row["id"]), []))
        if body is None:
            skipped_monitors.append(f"{row.get('name')} (type: {row.get('type')})")
            continue
        if args.dry_run:
            print(f"[dry-run] would create monitor: {json.dumps(body)}")
            migrated += 1
            continue
        try:
            result = post(pulse_url, "/api/monitors", body)
            print(f"created monitor '{row.get('name')}' -> {result['id']}")
            migrated += 1
        except urllib.error.HTTPError as e:
            print(f"failed to create monitor '{row.get('name')}': {e.read().decode()}", file=sys.stderr)

    conn.close()

    print()
    print(f"Migrated {migrated} monitor(s) and {len(notif_id_map)} notification channel(s).")
    if skipped_monitors:
        print(f"Skipped {len(skipped_monitors)} monitor(s) with no Pulse equivalent:")
        for s in skipped_monitors:
            print(f"  - {s}")
    if skipped_notifications:
        print(f"Skipped {len(skipped_notifications)} notification channel(s) with no Pulse equivalent:")
        for s in skipped_notifications:
            print(f"  - {s}")
    print("Note: heartbeat/uptime history is not migrated -- monitors start with a clean history in Pulse.")


if __name__ == "__main__":
    main()
