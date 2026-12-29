/** Shows an edit inside its text: what was removed and what was added. */
export function split(before: string, after: string): [string, string, string, string] {
  const a = before.split(/(\s+)/), b = after.split(/(\s+)/);
  let i = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) i++;
  let j = 0;
  while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
  return [a.slice(0, i).join(""), a.slice(i, a.length - j).join(""), b.slice(i, b.length - j).join(""), a.slice(a.length - j).join("")];
}

type Props = { before: string; after: string; near?: number };

export function Diff({ before, after, near = 140 }: Props) {
  const a = before.split("\n"), b = after.split("\n");
  // If whole lines still match up, show each changed line by itself. Otherwise show the text as one piece.
  if (a.length !== b.length) return <Line before={before} after={after} near={near} />;
  const changed = a.map((line, i) => [line, b[i]!] as const).filter(([x, y]) => x !== y);
  return <>{changed.map(([x, y], i) => <Line key={i} before={x} after={y} near={near} />)}</>;
}

// Cut long text between two words, never inside one.
const lastPart = (t: string, near: number) => (t.length > near ? `…${t.slice(-near).replace(/^\S*\s+/, "")}` : t);
const firstPart = (t: string, near: number) => (t.length > near ? `${t.slice(0, near).replace(/\s+\S*$/, "")}…` : t);

function Line({ before, after, near }: Required<Props>) {
  const [head, gone, added, tail] = split(before, after);
  return (
    <p className="diff">
      {lastPart(head, near)}
      {gone && <del>{gone}</del>}{gone && added && " "}{added && <ins>{added}</ins>}
      {firstPart(tail, near)}
    </p>
  );
}
