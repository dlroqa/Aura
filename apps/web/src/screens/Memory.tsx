import { NotYet } from './NotYet';

export function Memory() {
  return (
    <section className="page">
      <h1 id="screen-title">Memory</h1>
      <div className="empty">
        <p>Aura has not saved anything about you.</p>
        <NotYet milestone="M4">
          Saved facts and preferences, with correction and deletion, arrive with Lite Memory.
        </NotYet>
      </div>
    </section>
  );
}
