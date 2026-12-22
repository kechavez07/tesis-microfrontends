/** Loading and error states shared by every query. */
export default function QueryState({ failed, retry }: { failed: boolean; retry: () => unknown }) {
  if (!failed) return <p role="status">Cargando…</p>;
  return (
    <div role="alert">
      <p>No se pudieron cargar los datos.</p>
      <button type="button" onClick={() => void retry()}>
        Reintentar
      </button>
    </div>
  );
}
