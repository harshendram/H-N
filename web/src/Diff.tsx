/** Shows an edit inside its text: what was removed and what was added. */
export function split(before: string, after: string): [string, string, string, string] {
  const a = before.split(/(\s+)/), b = after.split(/(\s+)/);
  let i = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) i++;
  let j = 0;
  while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
  return [a.slice(0, i).join(""), a.slice(i, a.length - j).join(""), b.slice(i, b.length - j).join(""), a.slice(a.length - j).join("")];
}

export function Diff({ before, after, near = 140 }: { before: string; after: string; near?: number }) {
  const [head, gone, added, tail] = split(before, after);
  return (
    <p className="diff">
      {head.length > near ? `…${head.slice(-near)}` : head}
      {gone && <del>{gone}</del>}{gone && added && " "}{added && <ins>{added}</ins>}
      {tail.length > near ? `${tail.slice(0, near)}…` : tail}
    </p>
  );
}
