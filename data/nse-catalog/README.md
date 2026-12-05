# NSE Factual Corporate-Actions, Fundamentals & Instrument Catalog

This directory contains publicly redistributable **factual metadata and short bibliographic verification spans** for Nairobi Securities Exchange (NSE) empirical research:

- `notices.json`, `membership.json`, `reference.json`, `locators.json`: Point-in-time dividend declarations, AGM approvals, and CDSC/NSE book-closure (`record_date`) and `payment_date` records (`48/48` verified approved/paid events), each backed by an official URL, document SHA-256, and short verbatim verification span.
- `financials.json`: Point-in-time financial statement metrics (`31` audited 12-month basic EPS disclosures across 14 liquid NSE issuers), each stamped with its actual Board approval / publication `notice_date` (zero backdated comparative columns).
- `splits.json`: Official point-in-time NSE bonus issues and stock splits (`KNRE` 1:1 bonus, `CIC` 1:10 bonus) with announcement, books-closure, and ex-bonus dates.
- `instruments.json`: Classification of all 74 synced NSE symbols into `common_equity` (`67` listings) vs. non-common instruments (`etf`, `reit`, `preference`, `rights`) and canonical NSE sectors.

**Copyright & Licensing Note:** Full-text issuer PDFs and raw third-party OHLCV vendor CSVs are never stored in this repository; only factual figures, cryptographic SHA-256 digests, source URLs, and brief fair-dealing verification quotes are included here.
