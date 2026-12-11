import type { FactCheck } from "./api";

type Verdict = FactCheck["claims"][number]["verdict"];

const verdictLabel: Record<Verdict, string> = {
  green: "Confirmat",
  amber: "No concloent",
  red: "Contradit",
};

export function VerdictTag({ verdict }: { verdict: Verdict }) {
  return (
    <span className="verdict-tag" data-verdict={verdict}>
      <span aria-hidden="true" />
      {verdictLabel[verdict]}
    </span>
  );
}
