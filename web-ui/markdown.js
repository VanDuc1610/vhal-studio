(() => {
  "use strict";

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /**
   * Format inline Markdown (**bold**, `code`) on a single line.
   * All raw text is HTML-escaped BEFORE any safe tag is inserted.
   */
  function renderInline(text) {
    const parts = String(text).split(/`([^`]+)`/g);
    let out = "";
    for (let i = 0; i < parts.length; i++) {
      if (i % 2 === 1) {
        out += `<code>${escapeHtml(parts[i])}</code>`;
      } else {
        const escaped = escapeHtml(parts[i]);
        out += escaped.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      }
    }
    return out;
  }

  function isTableSeparator(line) {
    const trimmed = line.trim();
    if (!trimmed.includes("|") || !trimmed.includes("-")) return false;
    const cells = splitTableRow(trimmed);
    return cells.length > 0 && cells.every((c) => /^:?-{2,}:?$/.test(c));
  }

  function splitTableRow(line) {
    let s = line.trim();
    if (s.startsWith("|")) s = s.slice(1);
    if (s.endsWith("|")) s = s.slice(0, -1);
    return s.split("|").map((cell) => cell.trim());
  }

  /**
   * Render minimal Markdown subset (PROJECT_SPEC §10.5) into safe HTML string.
   * Supports: headings (#/##/###), paragraphs, unordered (-), ordered (1.),
   * bold (**), inline code (`), fenced code blocks (```), and tables (|).
   * @param {string} markdown
   * @returns {string}
   */
  function renderSafeMarkdown(markdown) {
    const lines = String(markdown || "").replace(/\r\n?/g, "\n").split("\n");
    const html = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();

      // Blank line
      if (trimmed === "") {
        i++;
        continue;
      }

      // Fenced code block ```
      if (trimmed.startsWith("```")) {
        const codeLines = [];
        i++;
        while (i < lines.length && !lines[i].trim().startsWith("```")) {
          codeLines.push(lines[i]);
          i++;
        }
        if (i < lines.length && lines[i].trim().startsWith("```")) {
          i++;
        }
        html.push(`<pre class="md-pre"><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
        continue;
      }

      // Headings (# / ## / ###)
      const headingMatch = trimmed.match(/^(#{1,3})\s+(.*)$/);
      if (headingMatch) {
        const level = headingMatch[1].length;
        html.push(`<h${level} class="md-h${level}">${renderInline(headingMatch[2])}</h${level}>`);
        i++;
        continue;
      }

      // Table (header row + separator row)
      if (trimmed.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
        const headers = splitTableRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim() !== "" && lines[i].includes("|")) {
          rows.push(splitTableRow(lines[i]));
          i++;
        }
        const thead = `<thead><tr>${headers.map((h) => `<th>${renderInline(h)}</th>`).join("")}</tr></thead>`;
        const tbody = `<tbody>${rows
          .map(
            (r) =>
              `<tr>${headers
                .map((_, idx) => `<td>${renderInline(r[idx] !== undefined ? r[idx] : "")}</td>`)
                .join("")}</tr>`
          )
          .join("")}</tbody>`;
        html.push(`<div class="md-table-wrap"><table class="md-table">${thead}${tbody}</table></div>`);
        continue;
      }

      // Unordered list (- or *)
      if (/^[-*]\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^[-*]\s+/, ""));
          i++;
        }
        html.push(
          `<ul class="md-list">${items.map((it) => `<li>${renderInline(it)}</li>`).join("")}</ul>`
        );
        continue;
      }

      // Ordered list (1. 2. ...)
      if (/^\d+\.\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
          i++;
        }
        html.push(
          `<ol class="md-list">${items.map((it) => `<li>${renderInline(it)}</li>`).join("")}</ol>`
        );
        continue;
      }

      // Paragraph (collect consecutive plain lines)
      const paraLines = [];
      while (i < lines.length) {
        const cur = lines[i].trim();
        if (
          cur === "" ||
          cur.startsWith("```") ||
          /^#{1,3}\s+/.test(cur) ||
          /^[-*]\s+/.test(cur) ||
          /^\d+\.\s+/.test(cur) ||
          (cur.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
        ) {
          break;
        }
        paraLines.push(cur);
        i++;
      }
      if (paraLines.length > 0) {
        html.push(`<p class="md-p">${renderInline(paraLines.join(" "))}</p>`);
      }
    }

    return html.join("\n");
  }

  window.renderSafeMarkdown = renderSafeMarkdown;
})();
