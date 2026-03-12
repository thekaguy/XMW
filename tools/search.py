#!/usr/bin/env python3
"""
Search and query the Morphware investigation database.
Supports: full-text search, sender filter, date range, entity search,
and pre-built investigation queries.
"""

import sys
import sqlite3
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "investigation.db"


def get_conn():
    return sqlite3.connect(str(DB_PATH))


def search_text(query, sender=None, chat=None, team_only=False, limit=100):
    """Full-text search across all messages."""
    conn = get_conn()
    c = conn.cursor()

    sql = """
        SELECT m.id, m.chat, m.sender, m.timestamp, m.text, m.is_team_member, m.team_role, m.source_file
        FROM messages_fts fts
        JOIN messages m ON fts.rowid = m.id
        WHERE messages_fts MATCH ?
    """
    params = [query]

    if sender:
        sql += " AND m.sender_normalized LIKE ?"
        params.append(f"%{sender.lower()}%")
    if chat:
        sql += " AND m.chat = ?"
        params.append(chat)
    if team_only:
        sql += " AND m.is_team_member = 1"

    sql += " ORDER BY m.timestamp_unix LIMIT ?"
    params.append(limit)

    c.execute(sql, params)
    results = c.fetchall()
    conn.close()
    return results


def search_sender(sender_name, chat=None, limit=500):
    """Get all messages from a specific sender."""
    conn = get_conn()
    c = conn.cursor()

    sql = """
        SELECT id, chat, sender, timestamp, text, is_team_member, team_role, source_file
        FROM messages
        WHERE sender_normalized LIKE ?
    """
    params = [f"%{sender_name.lower()}%"]

    if chat:
        sql += " AND chat = ?"
        params.append(chat)

    sql += " ORDER BY timestamp_unix LIMIT ?"
    params.append(limit)

    c.execute(sql, params)
    results = c.fetchall()
    conn.close()
    return results


def search_entities(entity_type=None, value_pattern=None, limit=100):
    """Search extracted entities."""
    conn = get_conn()
    c = conn.cursor()

    sql = """
        SELECT e.entity_type, e.value, e.context, m.sender, m.timestamp, m.text, m.chat
        FROM entities e
        JOIN messages m ON e.message_id = m.id
        WHERE 1=1
    """
    params = []

    if entity_type:
        sql += " AND e.entity_type = ?"
        params.append(entity_type)
    if value_pattern:
        sql += " AND e.value LIKE ?"
        params.append(f"%{value_pattern}%")

    sql += " ORDER BY m.timestamp_unix LIMIT ?"
    params.append(limit)

    c.execute(sql, params)
    results = c.fetchall()
    conn.close()
    return results


def get_wallets():
    """Get all unique wallet addresses with context."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT DISTINCT e.value, e.context, m.timestamp, m.sender, m.text, m.chat
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'wallet_address'
        ORDER BY m.timestamp_unix
    """)
    results = c.fetchall()
    conn.close()
    return results


def get_promises(sender=None):
    """Get all promises made by team members."""
    conn = get_conn()
    c = conn.cursor()
    sql = """
        SELECT e.value, m.sender, m.timestamp, m.text, m.chat
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'promise'
    """
    params = []
    if sender:
        sql += " AND m.sender_normalized LIKE ?"
        params.append(f"%{sender.lower()}%")
    sql += " ORDER BY m.timestamp_unix"

    c.execute(sql, params)
    results = c.fetchall()
    conn.close()
    return results


def get_financial_claims(team_only=True):
    """Get all financial claims."""
    conn = get_conn()
    c = conn.cursor()
    sql = """
        SELECT e.value, m.sender, m.timestamp, m.text, m.chat, m.is_team_member
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'financial_claim'
    """
    if team_only:
        sql += " AND m.is_team_member = 1"
    sql += " ORDER BY m.timestamp_unix"

    c.execute(sql)
    results = c.fetchall()
    conn.close()
    return results


def get_deception_flags(chat=None):
    """Get all deception-flagged messages."""
    conn = get_conn()
    c = conn.cursor()
    sql = """
        SELECT e.value, m.sender, m.timestamp, m.text, m.chat
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'deception_flag'
    """
    params = []
    if chat:
        sql += " AND m.chat = ?"
        params.append(chat)
    sql += " ORDER BY m.timestamp_unix"

    c.execute(sql, params)
    results = c.fetchall()
    conn.close()
    return results


def format_result(row, show_full=False):
    """Format a single search result for display."""
    if len(row) >= 8:
        _id, chat, sender, ts, text, is_team, role, src = row[:8]
    else:
        _id, chat, sender, ts, text = row[:5]
        is_team, role, src = 0, None, None

    team_tag = f" [{role}]" if role else ""
    text_display = text if show_full else (text[:200] + "..." if text and len(text) > 200 else text)
    return f"[{ts}] [{chat}] {sender}{team_tag}:\n  {text_display}\n"


def interactive_mode():
    """Interactive search REPL."""
    print("=" * 60)
    print("MORPHWARE INVESTIGATION - Search Tool")
    print("=" * 60)
    print()
    print("Commands:")
    print("  search <query>           - Full-text search")
    print("  sender <name>            - Messages by sender")
    print("  team <query>             - Search team messages only")
    print("  kenso <query>            - Search Kenso's messages")
    print("  wallets                  - List all wallet addresses")
    print("  promises [sender]        - List promises")
    print("  money [team_only]        - Financial claims")
    print("  deception [chat]         - Deception flags")
    print("  entities <type> [value]  - Search entities")
    print("  stats                    - Database statistics")
    print("  quit                     - Exit")
    print()

    while True:
        try:
            cmd = input("investigate> ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not cmd:
            continue

        parts = cmd.split(maxsplit=1)
        command = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        try:
            if command == 'quit' or command == 'exit':
                break
            elif command == 'search':
                results = search_text(arg)
                for r in results:
                    print(format_result(r))
            elif command == 'sender':
                results = search_sender(arg)
                for r in results:
                    print(format_result(r))
                print(f"--- {len(results)} messages ---")
            elif command == 'team':
                results = search_text(arg, team_only=True)
                for r in results:
                    print(format_result(r))
            elif command == 'kenso':
                results = search_text(arg, sender='kenso')
                for r in results:
                    print(format_result(r, show_full=True))
            elif command == 'wallets':
                results = get_wallets()
                seen = set()
                for addr, ctx, ts, sender, text, chat in results:
                    if addr not in seen:
                        seen.add(addr)
                        print(f"  {addr}")
                        print(f"    {ctx} | {ts} | {chat}")
                        if text:
                            print(f"    {text[:150]}")
                        print()
                print(f"--- {len(seen)} unique addresses ---")
            elif command == 'promises':
                results = get_promises(arg if arg else None)
                for promise, sender, ts, text, chat in results:
                    print(f"[{ts}] {sender}: {text[:200] if text else promise}")
                    print()
                print(f"--- {len(results)} promises ---")
            elif command == 'money':
                team_only = arg.lower() != 'all' if arg else True
                results = get_financial_claims(team_only)
                for claim, sender, ts, text, chat, is_team in results:
                    team_tag = " [TEAM]" if is_team else ""
                    print(f"[{ts}] {sender}{team_tag}: {text[:200] if text else claim}")
                    print()
                print(f"--- {len(results)} claims ---")
            elif command == 'deception':
                results = get_deception_flags(arg if arg else None)
                for flag, sender, ts, text, chat in results:
                    print(f"[{ts}] [{chat}] {sender}: {text[:200] if text else flag}")
                    print()
                print(f"--- {len(results)} flags ---")
            elif command == 'entities':
                eparts = arg.split(maxsplit=1)
                etype = eparts[0] if eparts else None
                evalue = eparts[1] if len(eparts) > 1 else None
                results = search_entities(etype, evalue)
                for etype_r, value, ctx, sender, ts, text, chat in results:
                    print(f"[{ts}] [{etype_r}] {value}")
                    print(f"  {sender} in {chat}: {text[:150] if text else ''}")
                    print()
                print(f"--- {len(results)} entities ---")
            elif command == 'stats':
                conn = get_conn()
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM messages")
                print(f"Total messages: {c.fetchone()[0]:,}")
                c.execute("SELECT COUNT(*) FROM messages WHERE is_team_member = 1")
                print(f"Team messages: {c.fetchone()[0]:,}")
                c.execute("SELECT COUNT(DISTINCT sender_normalized) FROM messages")
                print(f"Unique senders: {c.fetchone()[0]:,}")
                c.execute("SELECT COUNT(*) FROM entities")
                print(f"Total entities: {c.fetchone()[0]:,}")
                for etype in ['wallet_address', 'url', 'financial_claim', 'promise', 'deception_flag']:
                    c.execute("SELECT COUNT(*) FROM entities WHERE entity_type = ?", (etype,))
                    print(f"  {etype}: {c.fetchone()[0]:,}")
                conn.close()
            else:
                print(f"Unknown command: {command}. Type 'search <query>' or see help above.")
        except Exception as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        # Command-line mode
        parser = argparse.ArgumentParser(description="Morphware Investigation Search")
        parser.add_argument('command', choices=['search', 'sender', 'wallets', 'promises', 'money', 'deception', 'stats'])
        parser.add_argument('query', nargs='?', default='')
        parser.add_argument('--limit', type=int, default=100)
        parser.add_argument('--team', action='store_true')
        parser.add_argument('--chat', type=str)
        parser.add_argument('--full', action='store_true')
        args = parser.parse_args()

        if args.command == 'search':
            results = search_text(args.query, team_only=args.team, chat=args.chat, limit=args.limit)
            for r in results:
                print(format_result(r, show_full=args.full))
        elif args.command == 'sender':
            results = search_sender(args.query, chat=args.chat, limit=args.limit)
            for r in results:
                print(format_result(r, show_full=args.full))
        elif args.command == 'wallets':
            results = get_wallets()
            seen = set()
            for addr, ctx, ts, sender, text, chat in results:
                if addr not in seen:
                    seen.add(addr)
                    print(f"{addr} | {ctx} | {ts}")
        elif args.command == 'promises':
            results = get_promises(args.query if args.query else None)
            for promise, sender, ts, text, chat in results:
                print(f"[{ts}] {sender}: {text[:300] if text else promise}")
        elif args.command == 'stats':
            conn = get_conn()
            c = conn.cursor()
            for table in ['messages', 'entities', 'senders', 'service_events']:
                c.execute(f"SELECT COUNT(*) FROM {table}")
                print(f"{table}: {c.fetchone()[0]:,}")
            conn.close()
    else:
        interactive_mode()
