export function NotYet({ milestone, children }: { milestone: string; children: React.ReactNode }) {
  return (
    <p className="notyet" role="note">
      <span className="badge">Not available yet · {milestone}</span>
      {children}
    </p>
  );
}
