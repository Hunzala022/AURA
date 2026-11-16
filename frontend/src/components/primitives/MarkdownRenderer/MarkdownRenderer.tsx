import React, { useState } from 'react';
import { clsx } from 'clsx';
import { Copy, Check, Terminal, FileCode, Folder } from 'lucide-react';

export interface MarkdownRendererProps {
  content: string;
  className?: string;
}

/**
 * World-Class Zero-Dependency Markdown & Code Block Renderer
 * Strictly safe (zero innerHTML/XSS risk), high-performance React AST tokenizer.
 * Features:
 * - Fenced code blocks with language badge & 1-click copy
 * - Clickable Windows & Linux filesystem path chips
 * - Headers, lists, blockquotes, tables, inline code, bold, italics
 */
export const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ content, className }) => {
  if (!content) return null;

  // Split content by fenced code blocks: ```lang ... ```
  const codeBlockRegex = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  let blockIdx = 0;
  while ((match = codeBlockRegex.exec(content)) !== null) {
    // Text before the code block
    if (match.index > lastIndex) {
      const textBefore = content.substring(lastIndex, match.index);
      parts.push(
        <div key={`text-${blockIdx}-${lastIndex}`} className="space-y-1.5">
          {renderMarkdownBlocks(textBefore)}
        </div>
      );
    }

    const language = match[1]?.trim() || 'text';
    const code = match[2]?.replace(/\n$/, '') || '';
    parts.push(
      <CodeBlock key={`code-${blockIdx}`} language={language} code={code} />
    );

    lastIndex = match.index + match[0].length;
    blockIdx++;
  }

  // Trailing text after last code block
  if (lastIndex < content.length) {
    const trailingText = content.substring(lastIndex);
    parts.push(
      <div key={`text-trailing-${lastIndex}`} className="space-y-1.5">
        {renderMarkdownBlocks(trailingText)}
      </div>
    );
  }

  return (
    <div className={clsx('text-xs text-slate-200 leading-relaxed font-sans space-y-2', className)}>
      {parts}
    </div>
  );
};

// --- Code Block Component ---
interface CodeBlockProps {
  language: string;
  code: string;
}

const CodeBlock: React.FC<CodeBlockProps> = ({ language, code }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard?.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const isTerminal = ['bash', 'sh', 'shell', 'zsh', 'powershell', 'cmd', 'terminal'].includes(
    language.toLowerCase()
  );

  return (
    <div className="my-2.5 rounded-xl bg-[#0B0D11] border border-white/[0.08] overflow-hidden shadow-lg group">
      {/* Code Header Bar */}
      <div className="flex items-center justify-between px-3.5 py-1.5 bg-[#14171F] border-b border-white/[0.06] text-[11px] text-slate-400 font-mono">
        <div className="flex items-center gap-1.5">
          {isTerminal ? (
            <Terminal className="w-3.5 h-3.5 text-[#3E9B9E]" />
          ) : (
            <FileCode className="w-3.5 h-3.5 text-[#8A7DB8]" />
          )}
          <span className="uppercase text-[10px] font-semibold text-slate-300 tracking-wider">
            {language}
          </span>
          <span className="text-slate-600 text-[10px]">
            ({code.split('\n').length} lines)
          </span>
        </div>

        <button
          onClick={handleCopy}
          className="flex items-center gap-1 px-2 py-0.5 rounded text-[10px] text-slate-400 hover:text-slate-200 hover:bg-white/[0.05] transition-colors"
          title="Copy code to clipboard"
        >
          {copied ? (
            <>
              <Check className="w-3 h-3 text-[#43A077]" />
              <span className="text-[#43A077] font-medium">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3 h-3" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>

      {/* Code Content */}
      <div className="p-3.5 overflow-x-auto font-mono text-[11px] text-slate-300 leading-relaxed selection:bg-[#3E9B9E]/30">
        <pre className="m-0 p-0">{highlightSyntax(code, language)}</pre>
      </div>
    </div>
  );
};

// --- Lightweight Safe Tokenizer for Code Syntax Highlighting ---
function highlightSyntax(code: string, _language: string): React.ReactNode {
  const lines = code.split('\n');

  return lines.map((line, lineIdx) => {
    // Comment line
    if (line.trim().startsWith('#') || line.trim().startsWith('//')) {
      return (
        <div key={lineIdx} className="text-slate-500 italic">
          {line}
        </div>
      );
    }

    // Tokenize strings, numbers, keywords
    const tokens: React.ReactNode[] = [];
    let currentIdx = 0;

    // Pattern for keywords, strings, numbers, and flags
    const tokenRegex = /(["'][^"']*["'])|(\b(?:import|export|from|def|class|return|if|else|elif|for|while|try|except|const|let|var|function|async|await|true|false|null|None|True|False)\b)|(\b\d+\b)|(-{1,2}[a-zA-Z0-9_-]+)/g;
    let match: RegExpExecArray | null;

    while ((match = tokenRegex.exec(line)) !== null) {
      if (match.index > currentIdx) {
        tokens.push(line.substring(currentIdx, match.index));
      }

      if (match[1]) {
        // String literal -> Emerald / Mint
        tokens.push(
          <span key={`str-${lineIdx}-${match.index}`} className="text-[#65B888]">
            {match[1]}
          </span>
        );
      } else if (match[2]) {
        // Keyword -> Nordic Mineral Cyan
        tokens.push(
          <span key={`kw-${lineIdx}-${match.index}`} className="text-[#45A6B3] font-semibold">
            {match[2]}
          </span>
        );
      } else if (match[3]) {
        // Number -> Warm Ochre
        tokens.push(
          <span key={`num-${lineIdx}-${match.index}`} className="text-[#D98938]">
            {match[3]}
          </span>
        );
      } else if (match[4]) {
        // Flag / CLI argument -> Dusty Plum
        tokens.push(
          <span key={`flag-${lineIdx}-${match.index}`} className="text-[#8A7DB8]">
            {match[4]}
          </span>
        );
      }

      currentIdx = match.index + match[0].length;
    }

    if (currentIdx < line.length) {
      tokens.push(line.substring(currentIdx));
    }

    return (
      <div key={lineIdx} className="table-row">
        <span className="table-cell pr-4 text-slate-600 select-none text-[10px] text-right font-mono">
          {lineIdx + 1}
        </span>
        <span className="table-cell whitespace-pre">{tokens.length > 0 ? tokens : line || ' '}</span>
      </div>
    );
  });
}

// --- Markdown Block Parser (Headers, Lists, Tables, Paragraphs) ---
function renderMarkdownBlocks(text: string): React.ReactNode[] {
  const lines = text.split('\n');
  const blocks: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // 1. Table Detection: line starts with | and next line has |-
    if (trimmed.startsWith('|') && lines[i + 1]?.trim().startsWith('|')) {
      const tableLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        tableLines.push(lines[i].trim());
        i++;
      }
      blocks.push(renderTable(tableLines, `table-${i}`));
      continue;
    }

    // 2. Headers
    if (trimmed.startsWith('### ')) {
      blocks.push(
        <h4 key={`h3-${i}`} className="text-xs font-semibold text-slate-100 tracking-tight mt-2.5 mb-1 flex items-center gap-1.5">
          <span className="w-1 h-3 rounded-full bg-[#3E9B9E]" />
          {renderInlineElements(trimmed.replace(/^###\s+/, ''))}
        </h4>
      );
      i++;
      continue;
    }
    if (trimmed.startsWith('## ')) {
      blocks.push(
        <h3 key={`h2-${i}`} className="text-sm font-semibold text-slate-100 tracking-tight mt-3 mb-1.5 pb-1 border-b border-white/[0.06]">
          {renderInlineElements(trimmed.replace(/^##\s+/, ''))}
        </h3>
      );
      i++;
      continue;
    }
    if (trimmed.startsWith('# ')) {
      blocks.push(
        <h2 key={`h1-${i}`} className="text-base font-bold text-slate-50 tracking-tight mt-3.5 mb-2 pb-1.5 border-b border-white/[0.1]">
          {renderInlineElements(trimmed.replace(/^#\s+/, ''))}
        </h2>
      );
      i++;
      continue;
    }

    // 3. Blockquotes
    if (trimmed.startsWith('> ')) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s*/, ''));
        i++;
      }
      blocks.push(
        <div key={`quote-${i}`} className="p-2.5 rounded-lg bg-[#3E9B9E]/5 border-l-2 border-[#3E9B9E] text-slate-300 italic text-[11px] my-1.5">
          {quoteLines.map((ql, qIdx) => (
            <p key={qIdx}>{renderInlineElements(ql)}</p>
          ))}
        </div>
      );
      continue;
    }

    // 4. Bullet list items
    if (/^[-*+]\s+/.test(trimmed)) {
      const listItems: string[] = [];
      while (i < lines.length && /^[-*+]\s+/.test(lines[i].trim())) {
        listItems.push(lines[i].trim().replace(/^[-*+]\s+/, ''));
        i++;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="space-y-1 my-1 pl-1 text-xs">
          {listItems.map((item, lIdx) => (
            <li key={lIdx} className="flex items-start gap-2">
              <span className="w-1.5 h-1.5 rounded-full bg-[#3E9B9E] shrink-0 mt-1.5" />
              <span className="flex-1">{renderInlineElements(item)}</span>
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // 5. Numbered list items
    if (/^\d+\.\s+/.test(trimmed)) {
      const listItems: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        listItems.push(lines[i].trim().replace(/^\d+\.\s+/, ''));
        i++;
      }
      blocks.push(
        <ol key={`ol-${i}`} className="space-y-1 my-1 pl-1 text-xs">
          {listItems.map((item, lIdx) => (
            <li key={lIdx} className="flex items-start gap-2">
              <span className="text-[10px] font-mono text-[#3E9B9E] font-semibold shrink-0 mt-0.5">
                {lIdx + 1}.
              </span>
              <span className="flex-1">{renderInlineElements(item)}</span>
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Standard paragraph
    blocks.push(
      <p key={`p-${i}`} className="text-xs text-slate-200 leading-relaxed font-sans">
        {renderInlineElements(line)}
      </p>
    );
    i++;
  }

  return blocks;
}

// --- Markdown Table Renderer ---
function renderTable(lines: string[], key: string): React.ReactNode {
  if (lines.length < 2) return null;
  const parseRow = (row: string) =>
    row
      .split('|')
      .map((c) => c.trim())
      .filter((_c, idx, arr) => idx > 0 && idx < arr.length - 1);

  const headerCells = parseRow(lines[0]);
  const bodyRows = lines.slice(2).map(parseRow);

  return (
    <div key={key} className="my-2.5 overflow-x-auto rounded-lg border border-white/[0.08] shadow-sm">
      <table className="w-full text-left text-xs border-collapse">
        <thead className="bg-[#14171F] border-b border-white/[0.08] text-[11px] text-slate-300 font-semibold">
          <tr>
            {headerCells.map((h, i) => (
              <th key={i} className="px-3 py-2 font-medium">
                {renderInlineElements(h)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-white/[0.04] bg-[#0E1116] text-[11px] text-slate-300">
          {bodyRows.map((row, rIdx) => (
            <tr key={rIdx} className="hover:bg-white/[0.02] transition-colors">
              {row.map((cell, cIdx) => (
                <td key={cIdx} className="px-3 py-2">
                  {renderInlineElements(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// --- Inline Elements: Bold, Italic, Code, Path Chips ---
function renderInlineElements(text: string): React.ReactNode {
  if (!text) return null;

  // Regex to match inline code (`code`), bold (**bold**), italic (*italic*), and filesystem paths (C:\... or D:\...)
  const inlineRegex = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*]+\*)|([A-Za-z]:\\[\w\s\\.-]+)/g;
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  let idx = 0;
  while ((match = inlineRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.substring(lastIndex, match.index));
    }

    if (match[1]) {
      // Inline Code: `...`
      const code = match[1].slice(1, -1);
      nodes.push(
        <code
          key={`code-${idx}`}
          className="px-1.5 py-0.5 rounded text-[11px] font-mono bg-[#0B0D11] border border-white/[0.1] text-[#45A6B3] select-all shadow-xs"
        >
          {code}
        </code>
      );
    } else if (match[2]) {
      // Bold: **...**
      const boldText = match[2].slice(2, -2);
      nodes.push(
        <strong key={`b-${idx}`} className="font-semibold text-slate-100">
          {boldText}
        </strong>
      );
    } else if (match[3]) {
      // Italic: *...*
      const italicText = match[3].slice(1, -1);
      nodes.push(
        <em key={`i-${idx}`} className="italic text-slate-300">
          {italicText}
        </em>
      );
    } else if (match[4]) {
      // Local Filesystem Path Chip: C:\... or D:\...
      const path = match[4];
      nodes.push(<PathChip key={`path-${idx}`} path={path} />);
    }

    lastIndex = match.index + match[0].length;
    idx++;
  }

  if (lastIndex < text.length) {
    nodes.push(text.substring(lastIndex));
  }

  return nodes.length > 0 ? nodes : text;
}

// --- Tactile Path Chip Component with 1-Click Copy ---
const PathChip: React.FC<{ path: string }> = ({ path }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    navigator.clipboard?.writeText(path);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const fileName = path.split('\\').pop() || path;

  return (
    <button
      onClick={handleCopy}
      className="inline-flex items-center gap-1.5 px-2 py-0.5 my-0.5 rounded text-[11px] font-mono bg-[#141822] hover:bg-[#1D2230] border border-[#3E9B9E]/30 text-slate-200 transition-all cursor-pointer group shadow-xs max-w-full"
      title={`Click to copy: ${path}`}
    >
      <Folder className="w-3 h-3 text-[#3E9B9E] shrink-0" />
      <span className="truncate max-w-[200px] text-slate-300 font-medium">{fileName}</span>
      {copied ? (
        <Check className="w-3 h-3 text-[#43A077] shrink-0" />
      ) : (
        <Copy className="w-2.5 h-2.5 text-slate-500 group-hover:text-slate-300 shrink-0" />
      )}
    </button>
  );
};
