#!/usr/bin/env python3
"""
Parse Telegram HTML exports into SQLite database.
Handles: regular messages, joined (continuation) messages, forwarded messages,
replies, media attachments, service messages.
"""

import os
import re
import sys
import glob
import sqlite3
import hashlib
from datetime import datetime
from pathlib import Path
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "investigation.db"

CHAT_DIRS = {
    "XMW": BASE_DIR / "XMW Chat History - 3-9-26",
    "TrashTalk": BASE_DIR / "Trash Talk Chat History - 3-9-26",
    "TrashTalk2": BASE_DIR / "TrashTalk Chat Export - 3-11-26",
}

# Team members to flag (lowercase for matching)
TEAM_MEMBERS = {
    "kenso trabing": "Founder & CEO",
    "khurram bin kamal": "COO",
    "khurram": "COO",
    "chris mallalieu": "CTO",
    "dominique mateus": "Local CEO",
    "jorge nogués claro": "General Counsel",
    "jorge nogues claro": "General Counsel",
    "camila vaz": "Marketing",
    "darshan raju": "Tech Lead",
    "anthony albertorio": "Community Lead",
    "asim jan": "AI Lead",
    "immanu'el segol": "Hardware Lead",
    "immanuel segol": "Hardware Lead",
    "khai win": "Docs Team",
    "adrian blust": "Head of Marketing",
}


def create_database():
    """Create the SQLite database with FTS5 full-text search."""
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()

    c.executescript("""
        DROP TABLE IF EXISTS messages;
        DROP TABLE IF EXISTS messages_fts;
        DROP TABLE IF EXISTS entities;
        DROP TABLE IF EXISTS senders;
        DROP TABLE IF EXISTS files;
        DROP TABLE IF EXISTS service_events;

        CREATE TABLE messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat TEXT NOT NULL,
            message_id TEXT,
            sender TEXT,
            sender_normalized TEXT,
            is_team_member INTEGER DEFAULT 0,
            team_role TEXT,
            timestamp TEXT,
            timestamp_unix INTEGER,
            date_str TEXT,
            text TEXT,
            reply_to_message TEXT,
            forward_from TEXT,
            forward_date TEXT,
            media_type TEXT,
            media_path TEXT,
            media_title TEXT,
            is_joined INTEGER DEFAULT 0,
            raw_html TEXT,
            source_file TEXT
        );

        CREATE TABLE entities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER,
            entity_type TEXT,
            value TEXT,
            context TEXT,
            FOREIGN KEY (message_id) REFERENCES messages(id)
        );

        CREATE TABLE senders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            name_normalized TEXT,
            message_count INTEGER DEFAULT 0,
            first_seen TEXT,
            last_seen TEXT,
            is_team_member INTEGER DEFAULT 0,
            team_role TEXT,
            chats TEXT
        );

        CREATE TABLE files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT,
            filename TEXT,
            file_type TEXT,
            size_bytes INTEGER,
            extracted_text TEXT,
            linked_message_id INTEGER,
            chat TEXT,
            FOREIGN KEY (linked_message_id) REFERENCES messages(id)
        );

        CREATE TABLE service_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat TEXT,
            message_id TEXT,
            timestamp TEXT,
            event_text TEXT,
            source_file TEXT
        );

        CREATE INDEX idx_messages_sender ON messages(sender_normalized);
        CREATE INDEX idx_messages_chat ON messages(chat);
        CREATE INDEX idx_messages_timestamp ON messages(timestamp_unix);
        CREATE INDEX idx_messages_team ON messages(is_team_member);
        CREATE INDEX idx_entities_type ON entities(entity_type);
        CREATE INDEX idx_entities_message ON entities(message_id);
    """)

    conn.commit()
    return conn


def normalize_sender(name):
    """Normalize sender name for matching."""
    if not name:
        return None
    # Remove common Telegram suffixes
    name = re.sub(r'\s*\[.*?\]\s*', ' ', name)
    name = re.sub(r'\s*via @\w+\s*', '', name)
    name = name.strip()
    return name.lower()


def check_team_member(sender_normalized):
    """Check if a sender is a known team member."""
    if not sender_normalized:
        return False, None
    for pattern, role in TEAM_MEMBERS.items():
        if pattern in sender_normalized:
            return True, role
    return False, None


def parse_timestamp(title_attr):
    """Parse timestamp from Telegram's date title attribute."""
    if not title_attr:
        return None, None, None
    # Format: "09.10.2021 14:22:07 UTC-06:00"
    match = re.match(r'(\d{2})\.(\d{2})\.(\d{4})\s+(\d{2}):(\d{2}):(\d{2})', title_attr)
    if match:
        day, month, year, hour, minute, second = match.groups()
        ts = f"{year}-{month}-{day} {hour}:{minute}:{second}"
        date_str = f"{year}-{month}-{day}"
        try:
            dt = datetime(int(year), int(month), int(day), int(hour), int(minute), int(second))
            unix_ts = int(dt.timestamp())
        except:
            unix_ts = 0
        return ts, unix_ts, date_str
    return title_attr, 0, None


def extract_text_content(element):
    """Extract text from a message element, preserving links."""
    if not element:
        return ""
    text = element.get_text(separator=' ', strip=True)
    # Also capture href URLs
    links = []
    for a in element.find_all('a', href=True):
        href = a['href']
        if not href.startswith('#'):
            links.append(href)
    if links:
        text += '\n[Links: ' + ', '.join(links) + ']'
    return text.strip()


def parse_html_file(filepath, chat_name):
    """Parse a single Telegram HTML export file."""
    print(f"  Parsing: {filepath.name}...")
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    soup = BeautifulSoup(content, 'lxml')
    messages = []
    service_events = []

    all_divs = soup.find_all('div', class_='message')
    last_sender = None
    last_sender_norm = None
    last_is_team = False
    last_role = None

    for div in all_divs:
        classes = div.get('class', [])
        msg_id = div.get('id', '')

        # Service messages (joins, leaves, group events)
        if 'service' in classes:
            body = div.find('div', class_='body')
            if body:
                event_text = body.get_text(strip=True)
                date_div = div.find('div', class_='date')
                ts = None
                if date_div and date_div.get('title'):
                    ts, _, _ = parse_timestamp(date_div['title'])
                service_events.append({
                    'chat': chat_name,
                    'message_id': msg_id,
                    'timestamp': ts,
                    'event_text': event_text,
                    'source_file': filepath.name,
                })
            continue

        if 'default' not in classes:
            continue

        is_joined = 'joined' in classes

        # Get sender
        sender = None
        if not is_joined:
            from_name = div.find('div', class_='from_name')
            if from_name:
                sender = from_name.get_text(strip=True)
                last_sender = sender
                last_sender_norm = normalize_sender(sender)
                last_is_team, last_role = check_team_member(last_sender_norm)
        else:
            sender = last_sender

        sender_norm = normalize_sender(sender) if sender else last_sender_norm

        # Get timestamp
        date_div = div.find('div', class_='date')
        ts, unix_ts, date_str = None, 0, None
        if date_div:
            title = date_div.get('title', '')
            ts, unix_ts, date_str = parse_timestamp(title)

        # Get text content
        text_div = div.find('div', class_='text')
        text = extract_text_content(text_div) if text_div else ""

        # Get reply info
        reply_to = None
        reply_div = div.find('div', class_='reply_to')
        if reply_div:
            reply_link = reply_div.find('a')
            if reply_link:
                onclick = reply_link.get('onclick', '')
                match = re.search(r'GoToMessage\((\d+)\)', onclick)
                if match:
                    reply_to = f"message{match.group(1)}"

        # Get forwarded info
        forward_from = None
        forward_date = None
        fwd_div = div.find('div', class_='forwarded')
        if fwd_div:
            fwd_name = fwd_div.find('div', class_='from_name')
            if fwd_name:
                # Forward name may include date span
                fwd_date_span = fwd_name.find('span', class_='date')
                if fwd_date_span:
                    forward_date = fwd_date_span.get('title', fwd_date_span.get_text(strip=True))
                    fwd_date_span.decompose()
                forward_from = fwd_name.get_text(strip=True)

            # Get forwarded text if no direct text
            fwd_text_div = fwd_div.find('div', class_='text')
            if fwd_text_div and not text:
                text = "[FWD] " + extract_text_content(fwd_text_div)
            elif fwd_text_div:
                text += "\n[FWD] " + extract_text_content(fwd_text_div)

        # Get media info
        media_type = None
        media_path = None
        media_title = None
        media_div = div.find('div', class_=re.compile(r'media_'))
        if media_div:
            media_classes = media_div.get('class', [])
            for mc in media_classes:
                if mc.startswith('media_') and mc != 'media_wrap':
                    media_type = mc.replace('media_', '').replace('clearfix', '').strip()
                    break
            # Check for actual file link
            media_link = media_div.find('a', href=True)
            if media_link:
                media_path = media_link['href']
            title_div = media_div.find('div', class_='title')
            if title_div:
                media_title = title_div.get_text(strip=True)

        # Check team membership
        is_team = last_is_team if is_joined else (check_team_member(sender_norm)[0] if sender_norm else False)
        role = last_role if is_joined else (check_team_member(sender_norm)[1] if sender_norm else None)

        messages.append({
            'chat': chat_name,
            'message_id': msg_id,
            'sender': sender,
            'sender_normalized': sender_norm,
            'is_team_member': 1 if is_team else 0,
            'team_role': role,
            'timestamp': ts,
            'timestamp_unix': unix_ts,
            'date_str': date_str,
            'text': text,
            'reply_to_message': reply_to,
            'forward_from': forward_from,
            'forward_date': forward_date,
            'media_type': media_type,
            'media_path': media_path,
            'media_title': media_title,
            'is_joined': 1 if is_joined else 0,
            'source_file': filepath.name,
        })

    return messages, service_events


def get_sorted_html_files(chat_dir):
    """Get HTML files sorted by number (messages.html, messages2.html, ...)."""
    html_files = list(chat_dir.glob('messages*.html'))

    def sort_key(f):
        match = re.search(r'messages(\d*)', f.stem)
        if match and match.group(1):
            return int(match.group(1))
        return 0  # messages.html (no number) comes first

    return sorted(html_files, key=sort_key)


def insert_messages(conn, messages, service_events):
    """Bulk insert messages into database."""
    c = conn.cursor()
    for msg in messages:
        c.execute("""
            INSERT INTO messages (chat, message_id, sender, sender_normalized,
                is_team_member, team_role, timestamp, timestamp_unix, date_str,
                text, reply_to_message, forward_from, forward_date,
                media_type, media_path, media_title, is_joined, source_file)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            msg['chat'], msg['message_id'], msg['sender'], msg['sender_normalized'],
            msg['is_team_member'], msg['team_role'], msg['timestamp'],
            msg['timestamp_unix'], msg['date_str'], msg['text'],
            msg['reply_to_message'], msg['forward_from'], msg['forward_date'],
            msg['media_type'], msg['media_path'], msg['media_title'],
            msg['is_joined'], msg['source_file'],
        ))

    for evt in service_events:
        c.execute("""
            INSERT INTO service_events (chat, message_id, timestamp, event_text, source_file)
            VALUES (?, ?, ?, ?, ?)
        """, (evt['chat'], evt['message_id'], evt['timestamp'],
              evt['event_text'], evt['source_file']))

    conn.commit()


def build_sender_index(conn):
    """Build the senders summary table."""
    c = conn.cursor()
    c.execute("""
        INSERT INTO senders (name, name_normalized, message_count, first_seen, last_seen, is_team_member, team_role, chats)
        SELECT
            sender,
            sender_normalized,
            COUNT(*) as cnt,
            MIN(timestamp) as first_seen,
            MAX(timestamp) as last_seen,
            MAX(is_team_member),
            MAX(team_role),
            GROUP_CONCAT(DISTINCT chat)
        FROM messages
        WHERE sender IS NOT NULL
        GROUP BY sender_normalized
        ORDER BY cnt DESC
    """)
    conn.commit()


def create_fts_index(conn):
    """Create FTS5 full-text search index."""
    c = conn.cursor()
    c.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
            text, sender, chat,
            content=messages,
            content_rowid=id
        )
    """)
    c.execute("""
        INSERT INTO messages_fts(rowid, text, sender, chat)
        SELECT id, text, sender, chat FROM messages WHERE text IS NOT NULL AND text != ''
    """)
    conn.commit()


def main():
    print("=" * 60)
    print("MORPHWARE INVESTIGATION - Telegram Chat Parser")
    print("=" * 60)

    print(f"\nCreating database at: {DB_PATH}")
    conn = create_database()

    total_messages = 0
    total_events = 0

    for chat_name, chat_dir in CHAT_DIRS.items():
        if not chat_dir.exists():
            print(f"\nWARNING: {chat_dir} not found, skipping.")
            continue

        print(f"\n--- Parsing {chat_name} ---")
        html_files = get_sorted_html_files(chat_dir)
        print(f"Found {len(html_files)} HTML files")

        chat_messages = 0
        chat_events = 0

        for filepath in html_files:
            messages, service_events = parse_html_file(filepath, chat_name)
            insert_messages(conn, messages, service_events)
            chat_messages += len(messages)
            chat_events += len(service_events)

        print(f"  {chat_name}: {chat_messages:,} messages, {chat_events:,} service events")
        total_messages += chat_messages
        total_events += chat_events

    print(f"\n--- Building indexes ---")
    build_sender_index(conn)
    create_fts_index(conn)

    # Print summary
    c = conn.cursor()
    print(f"\n{'=' * 60}")
    print(f"PARSING COMPLETE")
    print(f"{'=' * 60}")
    print(f"Total messages: {total_messages:,}")
    print(f"Total service events: {total_events:,}")

    c.execute("SELECT COUNT(DISTINCT sender_normalized) FROM messages WHERE sender IS NOT NULL")
    print(f"Unique senders: {c.fetchone()[0]:,}")

    c.execute("SELECT COUNT(*) FROM messages WHERE is_team_member = 1")
    print(f"Team member messages: {c.fetchone()[0]:,}")

    print(f"\nTop 20 senders:")
    c.execute("""
        SELECT sender, COUNT(*) as cnt, MIN(timestamp), MAX(timestamp), MAX(is_team_member), MAX(team_role)
        FROM messages WHERE sender IS NOT NULL
        GROUP BY sender_normalized ORDER BY cnt DESC LIMIT 20
    """)
    for row in c.fetchall():
        team_flag = f" [TEAM: {row[5]}]" if row[4] else ""
        print(f"  {row[1]:>6,}  {row[0]}{team_flag}")
        print(f"          {row[2]} -> {row[3]}")

    conn.close()
    print(f"\nDatabase saved to: {DB_PATH}")


if __name__ == "__main__":
    main()
