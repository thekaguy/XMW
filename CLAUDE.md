# Morphware (XMW) Investigation Project

## Purpose
This project documents the history of the Morphware/XMW scam. The goal is to build a
searchable, evidence-based repository that traces every lie, broken promise, embezzled
dollar, and deceptive act committed by the Morphware team — primarily **Kenso Trabing** (Founder & CEO).

This is an ongoing investigation. New data will be added over time.

## Data Sources

### Telegram Chat Exports (HTML format, exported from Telegram Desktop)
- **XMW Chat History - 3-9-26/**: The official Morphware Community Telegram group.
  263 HTML files, 6,761 photos, 306 attached files (PDFs, images, audio).
  Date range: October 9, 2021 - March 9, 2026.
- **Trash Talk Chat History - 3-9-26/**: A community channel where victims are coming forward.
  3 HTML files. Contains copied posts (e.g., Bob the Builder's), screenshots,
  wallet addresses, and firsthand accounts of fraud.
- **TrashTalk Chat Export - 3-11-26/**: Extended TrashTalk export with Venom's chat.
  6 HTML files. Date range extends to March 11, 2026.

### Key Files in /files/
- Multiple Morphware marketing/pitch decks (PDFs) — 31 PDFs indexed, 30 with extracted text
- Community decks
- Breast cancer detection code PDF (used as marketing prop?)
- Audio files (e.g., "Everything Morphware" mp3)
- MorphwareAI "The Cure" whitepaper

### People.md
Due-diligence snapshot of known team members. See that file for the full roster.

## Current Database Stats
- **267,651 total messages** (260,089 XMW + 2,072 TrashTalk + 5,490 TrashTalk2)
- **2,929 unique senders**
- **20,240 team member messages**
- **131,214 extracted entities** (17,182 wallet addresses, 84,128 URLs, 23,278 financial claims, 521 promises, 6,105 deception flags)
- **304 files indexed** (31 PDFs with extracted text)
- **4,061 service events** (joins, leaves, group changes)

## Targets of Investigation

### Primary Target
- **Kenso Trabing** — Founder & CEO. Telegram display name includes "Kenso Trabing [will never DM first]"
- **16,957 messages** in the database, spanning Oct 9, 2021 to Mar 9, 2026

### Team Members (track all activity by these people)
**Core Team (high confidence, from website):**
- Kenso Trabing — Founder & CEO (16,957 messages)
- Khurram Bin Kamal — COO (2,342 messages, last seen Jan 26, 2026)
- Chris Mallalieu — CTO
- Dominique Mateus — Local CEO
- Jorge Nogues Claro — General Counsel
- Camila Vaz — Marketing

**Extended Team (from docs/announcements):**
- Darshan Raju — Tech Lead
- Anthony Albertorio — Community Lead
- Asim Jan — AI Lead / Head of AI (794 messages, last seen Jul 16, 2025)
- Immanu'el Segol — Hardware Lead
- Khai Win, PhD — listed on docs
- Adrian Blust — Head of Marketing (126 messages, last seen Jan 19, 2025)

## Key Evidence Found

### Critical Wallet Addresses
- **XMW Token Contract**: `0x391cf4b21f557c935c7f670218ef42c21bd8d686` (posted by Kenso, Sep 18, 2024)
- **DEX Pair (Uniswap)**: `0x0Da7096F14303EdDD634C0241963c064e0244984` (posted by Khurram, Sep 18, 2024)
- **Early wallet from Khurram**: `0xc170D747e983C4e3Fe9501fc897B3Ab320d5236F` (Dec 19, 2021)
- **Multisig wallet referenced**: `0x2D1E7B6E6284409e16991dE76d2A82847a7d61C5` (Feb 11, 2023)

### What We're Looking For

#### Financial Fraud / Embezzlement
- Wallet addresses mentioned in chat (ETH, BSC, Solana, any chain)
- Token sale promises vs actual delivery
- Where did the money go? Trace every dollar.
- Treasury wallet movements
- Team wallet addresses
- DEX/CEX listings and liquidity claims

#### Broken Promises & Lies
- Roadmap commitments with dates that were never delivered
- Product launch claims that never materialized
- Partnership announcements that were fake or exaggerated
- Revenue/growth claims that were fabricated
- "Coming soon" items that never came

#### Deceptive Practices
- Deleting messages or censoring critics
- Banning community members who asked hard questions
- Fake team credentials or inflated resumes
- Astroturfing / fake community engagement
- Pump and dump patterns

#### Community Victim Accounts
- TrashTalk channels contain firsthand accounts
- Bob the Builder's post (copy/pasted in TrashTalk)
- Screenshots of evidence
- Individual loss amounts reported by victims

## Project Structure
```
Chat Histories/
├── CLAUDE.md                              # This file - project gospel
├── People.md                              # Team member roster
├── investigation.db                       # SQLite database (Git LFS, 114MB)
├── tools/
│   ├── parse_telegram.py                  # HTML -> SQLite parser
│   ├── search.py                          # Search/query tool (interactive + CLI)
│   ├── extract_entities.py                # Wallet/URL/promise extraction
│   ├── extract_pdfs.py                    # PDF text extraction
│   └── report.py                          # Report generation
├── reports/
│   ├── kenso_trabing_messages.txt         # All 16,957 messages by Kenso
│   ├── team_messages.txt                  # All 20,240 messages by team members
│   ├── wallet_addresses.txt               # All wallet addresses found
│   ├── key_addresses.txt                  # Critical addresses (contract, team, DEX)
│   ├── promises_timeline.txt              # 521 promises/claims with dates
│   ├── financial_claims.txt               # Financial/revenue claims
│   ├── trashtalk_evidence.txt             # 7,562 messages from TrashTalk channels
│   ├── deception_flags.txt                # 5,814 deception-flagged messages
│   ├── sender_index.txt                   # Complete sender index (2,929 senders)
│   └── team_urls.txt                      # 1,622 URLs shared by team members
├── XMW Chat History - 3-9-26/            # Raw Telegram export (263 HTML files)
├── Trash Talk Chat History - 3-9-26/     # Raw Telegram export (3 HTML files)
└── TrashTalk Chat Export - 3-11-26/      # Extended TrashTalk export (6 HTML files)
```

## Database Schema
- **messages**: id, chat, message_id, sender, sender_normalized, is_team_member, team_role, timestamp, timestamp_unix, date_str, text, reply_to_message, forward_from, forward_date, media_type, media_path, media_title, is_joined, source_file
- **messages_fts**: FTS5 full-text search index on text, sender, chat
- **entities**: id, message_id, entity_type (wallet_address/url/promise/financial_claim/deception_flag), value, context
- **senders**: name, name_normalized, message_count, first_seen, last_seen, is_team_member, team_role, chats
- **files**: path, filename, file_type, size_bytes, extracted_text, linked_message_id, chat
- **service_events**: chat, message_id, timestamp, event_text, source_file

## Search Patterns
When searching for evidence, use these patterns:
- Wallet addresses: 0x[a-fA-F0-9]{40} (ETH/BSC), T[a-zA-Z0-9]{33} (Tron)
- Financial claims: dollar amounts, token prices, market cap, revenue, funding
- Promises: "will", "going to", "soon", "next week/month", "roadmap", "launch", "release"
- Deception: "deleted", "removed", "banned", "censored", "scam", "rug"
- Key dates: token launches, supposed milestones, deadline references

## Working Notes
- XMW chat starts Oct 9, 2021. First message is from Kenso Trabing.
- Telegram "joined" messages inherit the sender from the previous non-joined message.
- Some media was "not included" in export — noted in HTML as "change data exporting settings"
- TrashTalk/TrashTalk2 are the accountability channels where victims are coming forward
- BobbyBuyBot tracked 3,848 buy transactions (buyer wallet addresses embedded in messages)
- Tron address regex produces false positives on long words — filtered out of reports

## How to Use This Project
1. Run `python tools/parse_telegram.py` to rebuild the database from raw HTML
2. Run `python tools/extract_entities.py` to extract entities
3. Run `python tools/extract_pdfs.py` to extract PDF text
4. Run `python tools/search.py` for interactive search
5. Run `python tools/report.py` to regenerate all reports
6. Add new data sources to CHAT_DIRS in parse_telegram.py and re-run
