// Tiny renderer for the report format (## headings, lists, paragraphs, **bold**, _italic_).
import { Fragment, ReactNode } from "react";

function inline(text: string): ReactNode[] {
  // _italic_ only when the underscores are not inside a word (so file_names stay intact)
  return text.split(/(\*\*[^*]+\*\*|(?<!\w)_[^_\n]+_(?!\w))/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) return <b key={i}>{part.slice(2, -2)}</b>;
    if (part.length > 2 && part.startsWith("_") && part.endsWith("_")) return <i key={i}>{part.slice(1, -1)}</i>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export default function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  const flush = () => {
    if (!list) return;
    const items = list.items.map((it, i) => <li key={i}>{inline(it)}</li>);
    blocks.push(list.ordered ? <ol key={blocks.length}>{items}</ol> : <ul key={blocks.length}>{items}</ul>);
    list = null;
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const ol = line.match(/^\d+\.\s+(.*)/);
    const ul = line.match(/^[-*]\s+(.*)/);
    if (ol || ul) {
      const ordered = Boolean(ol);
      if (!list || list.ordered !== ordered) { flush(); list = { ordered, items: [] }; }
      list.items.push((ol ?? ul)![1]);
      continue;
    }
    flush();
    if (!line) continue;
    if (line.startsWith("### ")) blocks.push(<h4 key={blocks.length}>{inline(line.slice(4))}</h4>);
    else if (line.startsWith("## ")) blocks.push(<h3 key={blocks.length} style={{ marginBottom: 4 }}>{inline(line.slice(3))}</h3>);
    else if (line.startsWith("# ")) blocks.push(<h2 key={blocks.length}>{inline(line.slice(2))}</h2>);
    else blocks.push(<p key={blocks.length} style={{ margin: "4px 0" }}>{inline(line)}</p>);
  }
  flush();
  return <div style={{ lineHeight: 1.5 }}>{blocks}</div>;
}
