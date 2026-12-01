---
name: doc-to-markdown
description: >-
  Convert local documents (PDF, Office, HTML, EPUB, …) to clean Markdown before
  feeding them to an agent, to cut context cost. Use when a task involves a
  PDF/Office file, a docs-ingestion or RAG step, or "read this document". Runs
  fully local (no network, no LLM, no telemetry) so it is safe on
  private/company files. Fails loud on scanned PDFs instead of emitting an empty
  file.
---
# Doc → Markdown

Raw PDFs and Office files are expensive and noisy in an agent's context. Converting
to Markdown first is cheaper and cleaner. This skill wraps **Microsoft MarkItDown**
(MIT), chosen in [ADR 0003](../../decisions/0003-doc-to-markdown.md); delivery is
cross-tool per [ADR 0004](../../decisions/0004-tool-agnostic-delivery.md).

## When to use

- A task hands you a `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.html`, `.epub`, etc.
- You're building a docs-ingestion / RAG step and want LLM-ready text.
- *Not* for files that are already plain text or Markdown.

## How

One local file, via the wrapper:

```sh
good-vibes/tools/doc-to-markdown/doc-to-markdown.sh report.pdf             # -> report.md
good-vibes/tools/doc-to-markdown/doc-to-markdown.sh deck.pptx --output deck.md
```

Under Claude Code the `doc-read` hook does this for you: a Read of a PDF or Office file is
redirected to a cached Markdown copy (`~/.cache/good-vibes/docs/`). Read the same file again
within 10 minutes when the layout or the images matter, and the original goes through.

Install MarkItDown once, pinned:

```sh
uv tool install 'markitdown[pdf]==0.1.6'    # or: pipx install 'markitdown[pdf]==0.1.6'
```

In-agent (any MCP client): register the **official** server, not the third-party
`trsdn/markitdown-mcp`:

- **Claude Code:** `claude mcp add markitdown -- uvx markitdown-mcp`
- **Cursor** (`.cursor/mcp.json`) / **Codex** (`~/.codex/config.toml`): a stdio
  server running `uvx markitdown-mcp`.

## Safety: why it's company-safe

- **Local only.** Pass local file paths; the wrapper never enables URL fetching.
- **No LLM.** The image-description feature stays off (no `llm_client`), so nothing
  is sent to any model.
- **No telemetry.** Verified: the conversion completes under `--network none`.

MarkItDown's egress paths are all opt-in and avoided here: the `markitdown-ocr` /
Azure plugins (LLM-vision) and any `llm_client`. Never enable them on company docs.

## The one gotcha: scanned PDFs

MarkItDown reads *embedded* text (pdfminer). A **scanned / image-only PDF has none**,
so a naive run would silently emit an empty file. The wrapper **refuses** that:
exits non-zero and tells you to escalate:

- **OCR first:** `ocrmypdf in.pdf searchable.pdf` (local, no egress), then re-run.
- **Tables / complex layout:** use **Docling**: MarkItDown flattens tables.

## Related

- [`verify-not-assume`](../verify-not-assume/SKILL.md): convert and read; don't guess a document's contents.
- [`coding-principles`](../coding-principles/SKILL.md): the empty-output guard is its failing-loud rule applied.
