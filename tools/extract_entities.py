#!/usr/bin/env python3
"""
Extract entities from parsed messages: wallet addresses, URLs, financial claims,
promises, deadlines, token references, and other investigative leads.
"""

import re
import sys
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "investigation.db"

# Wallet address patterns
WALLET_PATTERNS = {
    'ETH/BSC': r'\b(0x[a-fA-F0-9]{40})\b',
    'Bitcoin': r'\b([13][a-km-zA-HJ-NP-Z1-9]{25,34})\b',
    'Bitcoin_Bech32': r'\b(bc1[a-zA-HJ-NP-Z0-9]{25,62})\b',
    'Solana': r'\b([1-9A-HJ-NP-Za-km-z]{32,44})\b',  # Will be filtered
    'Tron': r'\b(T[a-zA-Z0-9]{33})\b',
}

# Financial claim patterns
FINANCIAL_PATTERNS = [
    r'\$[\d,]+(?:\.\d+)?(?:\s*(?:million|billion|mil|M|B|k|K))?',
    r'[\d,]+(?:\.\d+)?\s*(?:million|billion)\s*(?:dollars|usd)',
    r'market\s*cap\s*(?:of|:|\s)\s*\$?[\d,]+',
    r'raise[d]?\s*\$?[\d,]+',
    r'fund(?:ed|ing|raise)\s*(?:of|:|\s)\s*\$?[\d,]+',
    r'treasury\s*(?:of|has|:|\s)\s*\$?[\d,]+',
    r'revenue\s*(?:of|:|\s)\s*\$?[\d,]+',
    r'(?:token|coin)\s*(?:price|value)\s*(?:of|:|\s)\s*\$?[\d.]+',
    r'(?:invested|investment)\s*(?:of|:|\s)\s*\$?[\d,]+',
    r'listing\s*(?:on|at)\s+\w+',
    r'(?:LP|liquidity)\s*(?:of|:|\s)\s*\$?[\d,]+',
]

# Promise/commitment patterns
PROMISE_PATTERNS = [
    r'(?:we will|we\'re going to|we are going to|gonna|we plan to)\s+.{10,80}',
    r'(?:launching|releasing|deploying|shipping)\s+(?:in|on|by|next|this)\s+.{5,60}',
    r'(?:coming soon|stay tuned|almost ready|nearly done|about to)\s+.{0,60}',
    r'(?:next week|next month|this quarter|Q[1-4])\s*.{0,60}',
    r'(?:roadmap|milestone)\s*.{5,80}',
    r'(?:partnership|partnered|collab)\s+(?:with|announcement)\s+.{5,60}',
    r'(?:mainnet|testnet|beta|alpha)\s+(?:launch|release|deploy).{0,60}',
    r'(?:exchange|listing|listed)\s+.{5,60}',
    r'ETA\s*.{5,40}',
    r'(?:target|targeting|aiming)\s+(?:for|to)\s+.{5,60}',
]

# Deception/deletion patterns
DECEPTION_PATTERNS = [
    r'(?:deleted?|removed?|censored?|banned?|kicked?|muted?)',
    r'(?:rug\s*pull|scam|fraud|stolen|embezzle|ponzi|pyramid)',
    r'(?:fake|fabricat|lie[sd]?|lying|deceiv|mislead)',
    r'(?:where.{1,20}money|where.{1,20}funds|where.{1,20}treasury)',
    r'(?:no delivery|never delivered|still waiting|broken promise)',
]

# URL pattern
URL_PATTERN = r'https?://[^\s<>\'")\]]+|(?:www\.)[^\s<>\'")\]]+'

# Contract address / token patterns
TOKEN_PATTERNS = [
    r'(?:contract|token)\s*(?:address|addr|:)\s*(0x[a-fA-F0-9]{40})',
    r'(?:XMW|morphware)\s*(?:token|contract)',
    r'(?:uniswap|pancakeswap|sushiswap|dex|cex)\s*.{0,40}',
]


def extract_wallet_addresses(text):
    """Extract cryptocurrency wallet addresses from text."""
    wallets = []
    for chain, pattern in WALLET_PATTERNS.items():
        if chain == 'Solana':
            continue  # Too many false positives, skip for now
        for match in re.finditer(pattern, text):
            addr = match.group(1)
            # Filter obvious false positives
            if chain == 'Bitcoin' and (len(set(addr)) < 5 or addr.startswith('1111')):
                continue
            wallets.append((chain, addr))
    return wallets


def extract_urls(text):
    """Extract URLs from text."""
    urls = []
    for match in re.finditer(URL_PATTERN, text):
        url = match.group(0).rstrip('.,;:')
        # Skip telegram internal links and common noise
        if 'go_to_message' in url or url.startswith('#'):
            continue
        urls.append(url)
    return urls


def extract_financial_claims(text):
    """Extract financial claims and dollar amounts."""
    claims = []
    text_lower = text.lower()
    for pattern in FINANCIAL_PATTERNS:
        for match in re.finditer(pattern, text_lower):
            claims.append(match.group(0).strip())
    return claims


def extract_promises(text):
    """Extract promises and commitments."""
    promises = []
    text_lower = text.lower()
    for pattern in PROMISE_PATTERNS:
        for match in re.finditer(pattern, text_lower):
            promises.append(match.group(0).strip())
    return promises


def extract_deception_flags(text):
    """Flag messages containing deception-related keywords."""
    flags = []
    text_lower = text.lower()
    for pattern in DECEPTION_PATTERNS:
        for match in re.finditer(pattern, text_lower):
            flags.append(match.group(0).strip())
    return flags


def main():
    print("=" * 60)
    print("ENTITY EXTRACTION")
    print("=" * 60)

    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()

    # Clear old entities
    c.execute("DELETE FROM entities")
    conn.commit()

    # Process all messages with text
    c.execute("SELECT id, text, sender, chat, is_team_member FROM messages WHERE text IS NOT NULL AND text != ''")
    rows = c.fetchall()
    print(f"Processing {len(rows):,} messages...")

    entity_count = {
        'wallet_address': 0,
        'url': 0,
        'financial_claim': 0,
        'promise': 0,
        'deception_flag': 0,
    }

    batch = []
    for i, (msg_id, text, sender, chat, is_team) in enumerate(rows):
        if i % 50000 == 0 and i > 0:
            print(f"  Processed {i:,} messages...")

        # Wallet addresses
        for chain, addr in extract_wallet_addresses(text):
            batch.append((msg_id, 'wallet_address', addr, f"Chain: {chain} | Sender: {sender}"))
            entity_count['wallet_address'] += 1

        # URLs (only from team members or when they contain key domains)
        urls = extract_urls(text)
        for url in urls:
            batch.append((msg_id, 'url', url, f"Sender: {sender}"))
            entity_count['url'] += 1

        # Financial claims (prioritize team member claims)
        for claim in extract_financial_claims(text):
            batch.append((msg_id, 'financial_claim', claim, f"Sender: {sender} | Team: {bool(is_team)}"))
            entity_count['financial_claim'] += 1

        # Promises (prioritize team member promises)
        if is_team:
            for promise in extract_promises(text):
                batch.append((msg_id, 'promise', promise, f"Sender: {sender}"))
                entity_count['promise'] += 1

        # Deception flags
        for flag in extract_deception_flags(text):
            batch.append((msg_id, 'deception_flag', flag, f"Sender: {sender} | Chat: {chat}"))
            entity_count['deception_flag'] += 1

        # Batch insert every 10000
        if len(batch) >= 10000:
            c.executemany("INSERT INTO entities (message_id, entity_type, value, context) VALUES (?, ?, ?, ?)", batch)
            conn.commit()
            batch = []

    # Insert remaining
    if batch:
        c.executemany("INSERT INTO entities (message_id, entity_type, value, context) VALUES (?, ?, ?, ?)", batch)
        conn.commit()

    print(f"\n{'=' * 60}")
    print("EXTRACTION COMPLETE")
    print(f"{'=' * 60}")
    for etype, count in entity_count.items():
        print(f"  {etype}: {count:,}")

    # Show wallet addresses found
    print(f"\n=== WALLET ADDRESSES FOUND ===")
    c.execute("""
        SELECT DISTINCT e.value, e.context, m.timestamp, m.text
        FROM entities e JOIN messages m ON e.message_id = m.id
        WHERE e.entity_type = 'wallet_address'
        ORDER BY m.timestamp
    """)
    wallets = c.fetchall()
    seen = set()
    for addr, ctx, ts, text in wallets:
        if addr not in seen:
            seen.add(addr)
            preview = text[:100].replace('\n', ' ') if text else ''
            print(f"  {addr}")
            print(f"    {ctx} | {ts}")
            print(f"    Context: {preview}")
            print()

    print(f"\nTotal unique wallet addresses: {len(seen)}")
    conn.close()


if __name__ == "__main__":
    main()
