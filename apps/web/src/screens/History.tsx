import { NotYet } from './NotYet';

export function History() {
  return (
    <section className="page">
      <h1 id="screen-title">History</h1>
      <div className="empty">
        <p>No conversations yet.</p>
        <NotYet milestone="M1">
          Conversation history is stored once text conversation exists.
        </NotYet>
      </div>
    </section>
  );
}
