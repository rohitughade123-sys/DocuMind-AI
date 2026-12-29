import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import 'katex/dist/katex.min.css';

/**
 * Normalize common LaTeX delimiter variants and malformed PDF/LLM shorthand
 * outside of fenced/inline code blocks without changing mathematical meaning.
 */
function normalizeMathMarkdown(input: string): string {
  if (!input) return '';

  // Split by fenced code blocks and inline code so code is never altered
  const segments = input.split(/(```[\s\S]*?```|`[^`\n]+`)/g);
  return segments
    .map((seg, idx) => {
      if (idx % 2 === 1) return seg; // preserve code verbatim

      let s = seg;
      // Convert standard LaTeX display \[ ... \] -> $$ ... $$
      s = s.replace(/\\\[([\s\S]*?)\\\]/g, (_m, expr) => `\n$$\n${expr.trim()}\n$$\n`);
      // Convert standard LaTeX inline \( ... \) -> $ ... $
      s = s.replace(/\\\(([\s\S]*?)\\\)/g, (_m, expr) => `$${expr.trim()}$`);

      // Repair common malformed subscript notation seen in extracted PDFs/notes
      // e.g. L̂{a,b} -> $\hat{L}_{a,b}$, Σ{i=1}^{m} -> $\sum_{i=1}^{m}$
      s = s.replace(/L\u0302\{([^}]+)\}/g, '\\hat{L}_{$1}');
      s = s.replace(/\\hat\{L\}\{([^}]+)\}/g, '\\hat{L}_{$1}');
      s = s.replace(/Σ\{([^}]+)\}\^\{([^}]+)\}/g, '\\sum_{$1}^{$2}');
      s = s.replace(/\\sum\{([^}]+)\}\^\{([^}]+)\}/g, '\\sum_{$1}^{$2}');

      return s;
    })
    .join('');
}

interface MathMarkdownProps {
  children: string;
  className?: string;
}

export const MathMarkdown: React.FC<MathMarkdownProps> = ({ children, className = '' }) => {
  const normalized = React.useMemo(() => normalizeMathMarkdown(children), [children]);

  return (
    <div className={`prose-chat ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: false }]]}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  );
};
