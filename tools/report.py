#!/usr/bin/env python3
"""
Generate investigation reports from the Morphware database.
Outputs text files to the reports/ directory.
"""

import sqlite3
from pathlib import Path
from collections import defaultdict

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "investigation.db"
REPORTS_DIR = BASE_DIR / "reports"
REPORTS_DIR.mkdir(exist_ok=True)


def get_conn():
    return sqlite3.connect(str(DB_PATH))


def write_report(filename, title, content):
    """Write a report file."""
    path = REPORTS_DIR / filename
    with open(path, 'w', encoding='utf-8') as f:
        f.write(f"{'=' * 70}\n")
        f.write(f"{title}\n")
        f.write(f"Generated from Morphware Investigation Database\n")
        f.write(f"{'=' * 70}\n\n")
        f.write(content)
    print(f"  Written: {path} ({len(content):,} chars)")


def report_kenso_messages():
    """All messages by Kenso Trabing, chronological."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT chat, timestamp, text, media_type, media_path, forward_from, reply_to_message, source_file
        FROM messages
        WHERE sender_normalized LIKE '%kenso%'
        ORDER BY timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    lines = [f"Total messages by Kenso Trabing: {len(rows):,}\n\n"]
    for chat, ts, text, media, media_path, fwd, reply, src in rows:
        lines.append(f"[{ts}] [{chat}] ({src})")
        if reply:
            lines.append(f"  Reply to: {reply}")
        if fwd:
            lines.append(f"  Forwarded from: {fwd}")
        if text:
            lines.append(f"  {text}")
        if media:
            lines.append(f"  [Media: {media}] {media_path or ''}")
        lines.append("")

    write_report("kenso_trabing_messages.txt", "ALL MESSAGES BY KENSO TRABING", "\n".join(lines))
    return len(rows)


def report_team_messages():
    """All messages by team members."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT sender, team_role, chat, timestamp, text, media_type, forward_from, source_file
        FROM messages
        WHERE is_team_member = 1
        ORDER BY timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    lines = [f"Total team member messages: {len(rows):,}\n\n"]
    for sender, role, chat, ts, text, media, fwd, src in rows:
        lines.append(f"[{ts}] [{chat}] {sender} ({role}):")
        if fwd:
            lines.append(f"  Forwarded from: {fwd}")
        if text:
            lines.append(f"  {text}")
        if media:
            lines.append(f"  [Media: {media}]")
        lines.append("")

    write_report("team_messages.txt", "ALL MESSAGES BY TEAM MEMBERS", "\n".join(lines))
    return len(rows)


def report_wallet_addresses():
    """All wallet addresses with context."""
    conn = get_conn()
    c = conn.cursor()

    # Get unique addresses with all mentions
    c.execute("""
        SELECT e.value, e.context, m.sender, m.timestamp, m.text, m.chat
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'wallet_address'
        AND e.value NOT LIKE 'T%'
        ORDER BY e.value, m.timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    # Group by address
    addr_map = defaultdict(list)
    for addr, ctx, sender, ts, text, chat in rows:
        addr_map[addr].append((ctx, sender, ts, text, chat))

    lines = [f"Total unique wallet addresses: {len(addr_map):,}\n"]
    lines.append(f"Total mentions: {len(rows):,}\n\n")

    # Sort by number of mentions (most mentioned first)
    for addr, mentions in sorted(addr_map.items(), key=lambda x: -len(x[1])):
        lines.append(f"ADDRESS: {addr}")
        lines.append(f"  Mentions: {len(mentions)}")
        lines.append(f"  First seen: {mentions[0][2]} by {mentions[0][1]}")
        lines.append(f"  Last seen: {mentions[-1][2]} by {mentions[-1][1]}")
        lines.append(f"  Chats: {', '.join(set(m[4] for m in mentions))}")
        lines.append(f"  ---")
        for ctx, sender, ts, text, chat in mentions[:10]:  # Show first 10 mentions
            preview = text[:200].replace('\n', ' ') if text else ''
            lines.append(f"  [{ts}] [{chat}] {sender}: {preview}")
        if len(mentions) > 10:
            lines.append(f"  ... and {len(mentions) - 10} more mentions")
        lines.append("")

    write_report("wallet_addresses.txt", "WALLET ADDRESSES FOUND IN CHAT", "\n".join(lines))
    return len(addr_map)


def report_promises_timeline():
    """Promises and commitments by team members, chronological."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT e.value, m.sender, m.timestamp, m.text, m.chat, m.team_role
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'promise'
        ORDER BY m.timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    lines = [f"Total promises/commitments by team members: {len(rows):,}\n\n"]
    current_month = ""
    for promise, sender, ts, text, chat, role in rows:
        month = ts[:7] if ts else "Unknown"
        if month != current_month:
            current_month = month
            lines.append(f"\n--- {month} ---\n")
        lines.append(f"[{ts}] {sender} ({role}):")
        lines.append(f"  {text[:500] if text else promise}")
        lines.append("")

    write_report("promises_timeline.txt", "PROMISES & COMMITMENTS TIMELINE", "\n".join(lines))
    return len(rows)


def report_financial_claims():
    """Financial claims and dollar amounts."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT e.value, m.sender, m.timestamp, m.text, m.chat, m.is_team_member, m.team_role
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'financial_claim'
        ORDER BY m.timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    team_claims = [(v, s, t, tx, ch, r) for v, s, t, tx, ch, is_t, r in rows if is_t]
    all_claims = rows

    lines = [f"Total financial claims: {len(all_claims):,}\n"]
    lines.append(f"Team member financial claims: {len(team_claims):,}\n\n")

    lines.append("=== TEAM MEMBER FINANCIAL CLAIMS ===\n")
    current_month = ""
    for value, sender, ts, text, chat, role in team_claims:
        month = ts[:7] if ts else "Unknown"
        if month != current_month:
            current_month = month
            lines.append(f"\n--- {month} ---\n")
        lines.append(f"[{ts}] {sender} ({role}):")
        lines.append(f"  Claim: {value}")
        lines.append(f"  Full message: {text[:500] if text else 'N/A'}")
        lines.append("")

    write_report("financial_claims.txt", "FINANCIAL CLAIMS", "\n".join(lines))
    return len(rows)


def report_trashtalk_evidence():
    """Key evidence from TrashTalk channel."""
    conn = get_conn()
    c = conn.cursor()

    # All TrashTalk messages
    c.execute("""
        SELECT sender, timestamp, text, forward_from, forward_date, media_type, media_path
        FROM messages
        WHERE chat LIKE 'TrashTalk%'
        ORDER BY timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    lines = [f"Total TrashTalk messages: {len(rows):,}\n\n"]

    for sender, ts, text, fwd, fwd_date, media, media_path in rows:
        lines.append(f"[{ts}] {sender}:")
        if fwd:
            lines.append(f"  [Forwarded from: {fwd} ({fwd_date})]")
        if text:
            lines.append(f"  {text}")
        if media:
            lines.append(f"  [Media: {media}] {media_path or ''}")
        lines.append("")

    write_report("trashtalk_evidence.txt", "TRASHTALK CHANNEL - EVIDENCE", "\n".join(lines))
    return len(rows)


def report_deception_flags():
    """Messages flagged for deception-related keywords."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT DISTINCT m.sender, m.timestamp, m.text, m.chat, e.value
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'deception_flag'
        ORDER BY m.timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    lines = [f"Total deception-flagged messages: {len(rows):,}\n\n"]
    for sender, ts, text, chat, flag in rows:
        lines.append(f"[{ts}] [{chat}] {sender} [Flag: {flag}]:")
        lines.append(f"  {text[:500] if text else 'N/A'}")
        lines.append("")

    write_report("deception_flags.txt", "DECEPTION FLAGS", "\n".join(lines))
    return len(rows)


def report_sender_index():
    """Complete sender index with stats."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT sender, COUNT(*) as cnt,
               MIN(timestamp), MAX(timestamp),
               MAX(is_team_member), MAX(team_role),
               GROUP_CONCAT(DISTINCT chat)
        FROM messages WHERE sender IS NOT NULL
        GROUP BY sender_normalized
        ORDER BY cnt DESC
    """)
    rows = c.fetchall()
    conn.close()

    lines = [f"Total unique senders: {len(rows):,}\n\n"]
    for sender, cnt, first, last, is_team, role, chats in rows:
        team_tag = f" [TEAM: {role}]" if is_team else ""
        lines.append(f"{cnt:>6,}  {sender}{team_tag}")
        lines.append(f"        First: {first}")
        lines.append(f"        Last:  {last}")
        lines.append(f"        Chats: {chats}")
        lines.append("")

    write_report("sender_index.txt", "COMPLETE SENDER INDEX", "\n".join(lines))
    return len(rows)


def report_key_addresses():
    """Highlight the most important wallet addresses: contract, team, high-value."""
    conn = get_conn()
    c = conn.cursor()

    lines = []

    # XMW Token Contract Address
    lines.append("=== XMW TOKEN CONTRACT ===\n")
    c.execute("""
        SELECT m.sender, m.timestamp, m.text, m.chat
        FROM messages m
        WHERE m.text LIKE '%0x391cf4b21f557c935c7f670218ef42c21bd8d686%'
        OR m.text LIKE '%0x391cF4b21F557c935C7f670218Ef42C21bd8d686%'
        ORDER BY m.timestamp_unix
    """)
    for sender, ts, text, chat in c.fetchall():
        lines.append(f"[{ts}] [{chat}] {sender}:")
        lines.append(f"  {text[:500] if text else 'N/A'}")
        lines.append("")

    # DEX Pair
    lines.append("\n=== DEX PAIR ADDRESS ===\n")
    c.execute("""
        SELECT m.sender, m.timestamp, m.text, m.chat
        FROM messages m
        WHERE m.text LIKE '%0x0Da7096F14303EdDD634C0241963c064e0244984%'
        OR m.text LIKE '%0x0da7096f14303eddd634c0241963c064e0244984%'
        ORDER BY m.timestamp_unix
    """)
    for sender, ts, text, chat in c.fetchall():
        lines.append(f"[{ts}] [{chat}] {sender}:")
        lines.append(f"  {text[:500] if text else 'N/A'}")
        lines.append("")

    # Addresses posted by team members
    lines.append("\n=== ADDRESSES POSTED BY TEAM MEMBERS ===\n")
    c.execute("""
        SELECT DISTINCT e.value, m.sender, m.timestamp, m.text, m.chat, m.team_role
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'wallet_address'
        AND m.is_team_member = 1
        AND e.value LIKE '0x%'
        ORDER BY m.timestamp_unix
    """)
    seen = set()
    for addr, sender, ts, text, chat, role in c.fetchall():
        if addr.lower() not in seen:
            seen.add(addr.lower())
            lines.append(f"ADDRESS: {addr}")
            lines.append(f"  Posted by: {sender} ({role})")
            lines.append(f"  Date: {ts}")
            lines.append(f"  Context: {text[:300] if text else 'N/A'}")
            lines.append("")

    conn.close()
    write_report("key_addresses.txt", "KEY WALLET ADDRESSES", "\n".join(lines))


def report_urls():
    """Key URLs shared by team members."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT DISTINCT e.value, m.sender, m.timestamp, m.chat, m.team_role
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'url'
        AND m.is_team_member = 1
        ORDER BY m.timestamp_unix
    """)
    rows = c.fetchall()
    conn.close()

    # Group by domain
    from urllib.parse import urlparse
    domain_map = defaultdict(list)
    for url, sender, ts, chat, role in rows:
        try:
            domain = urlparse(url).netloc
        except:
            domain = "unknown"
        domain_map[domain].append((url, sender, ts, chat, role))

    lines = [f"Total unique URLs shared by team: {len(rows):,}\n\n"]
    for domain, urls in sorted(domain_map.items(), key=lambda x: -len(x[1])):
        lines.append(f"--- {domain} ({len(urls)} links) ---")
        for url, sender, ts, chat, role in urls[:20]:
            lines.append(f"  [{ts}] {sender}: {url}")
        if len(urls) > 20:
            lines.append(f"  ... and {len(urls) - 20} more")
        lines.append("")

    write_report("team_urls.txt", "URLS SHARED BY TEAM MEMBERS", "\n".join(lines))
    return len(rows)


def main():
    print("=" * 60)
    print("GENERATING INVESTIGATION REPORTS")
    print("=" * 60)

    n = report_kenso_messages()
    print(f"  Kenso messages: {n:,}")

    n = report_team_messages()
    print(f"  Team messages: {n:,}")

    n = report_wallet_addresses()
    print(f"  Unique wallets: {n:,}")

    n = report_promises_timeline()
    print(f"  Promises: {n:,}")

    n = report_financial_claims()
    print(f"  Financial claims: {n:,}")

    n = report_trashtalk_evidence()
    print(f"  TrashTalk messages: {n:,}")

    n = report_deception_flags()
    print(f"  Deception flags: {n:,}")

    n = report_sender_index()
    print(f"  Senders indexed: {n:,}")

    report_key_addresses()
    print(f"  Key addresses report generated")

    n = report_urls()
    print(f"  Team URLs: {n:,}")

    print(f"\nAll reports written to: {REPORTS_DIR}")


if __name__ == "__main__":
    main()
