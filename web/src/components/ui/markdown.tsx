import * as React from "react";

/** Tiny, safe Markdown renderer for generated contracts: headings, quotes, tables, bold, paragraphs. No HTML passthrough. */
function inline(text: string, key: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={`${key}-${i}`} className="font-semibold text-fg">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <React.Fragment key={`${key}-${i}`}>{part}</React.Fragment>
    ),
  );
}

export function Markdown({ source }: { source: string }) {
  const lines = source.split("\n");
  const out: React.ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].startsWith("|")) {
        const cells = lines[i].split("|").slice(1, -1).map((c) => c.trim());
        if (!cells.every((c) => /^-+$/.test(c))) rows.push(cells);
        i++;
      }
      out.push(
        <table key={`t${i}`} className="my-3 w-full text-ui">
          <tbody>
            {rows.map((r, ri) => (
              <tr key={ri} className="border-b border-hairline">
                {r.map((c, ci) => (ri === 0 ? <th key={ci} className="py-1.5 pr-4 text-left text-caption font-medium text-faint">{c}</th> : <td key={ci} className="py-1.5 pr-4 text-fg">{inline(c, `${ri}${ci}`)}</td>))}
              </tr>
            ))}
          </tbody>
        </table>,
      );
      continue;
    }
    if (l.startsWith("# ")) out.push(<h3 key={i} className="mt-2 font-display text-h3 text-fg">{l.slice(2)}</h3>);
    else if (l.startsWith("## ")) out.push(<h4 key={i} className="mt-5 text-ui font-semibold text-fg">{l.slice(3)}</h4>);
    else if (l.startsWith("> ")) out.push(<p key={i} className="my-1 border-l-2 border-warning pl-3 text-caption text-warning">{inline(l.slice(2), String(i))}</p>);
    else if (l.trim()) out.push(<p key={i} className="my-1 text-ui text-muted">{inline(l, String(i))}</p>);
    i++;
  }
  return <div>{out}</div>;
}
