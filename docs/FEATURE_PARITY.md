# Feature Parity — smart-query vs current QMD

This file tracks whether smart-query is at least on par with the original QMD project for the features that matter to the target stack.

## Core search commands
- [ ] `query` hybrid search
- [ ] `search` lexical/BM25 search
- [ ] `vsearch` vector-only search
- [ ] `get` single-document retrieval
- [ ] `multi-get` batch fetch

## Index and maintenance
- [ ] collection add/list/remove/rename/show
- [ ] `ls` indexed file inspection
- [ ] context add/list/rm
- [ ] `status`
- [ ] `update`
- [ ] `embed`
- [ ] `cleanup`

## AI and integration surface
- [ ] clean library interface for OpenMem
- [ ] `mcp` or equivalent agent-facing surface if required later
- [ ] `bench` or equivalent benchmark harness

## Result-quality expectations
- [ ] trustworthy path output
- [ ] trustworthy line ranges
- [ ] trustworthy snippets
- [ ] competitive ranking quality on representative memory queries
- [ ] no obvious regression versus QMD on target workflows

## Review notes
- The testing/review lane should convert vague parity concerns into explicit checked or unchecked items here.
