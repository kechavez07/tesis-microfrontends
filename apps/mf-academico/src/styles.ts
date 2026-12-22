// Adopted by the shadowRoot (ADR-0015): the single published JS carries its own styles.
export default `
  :host {
    display: block;
  }

  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.25rem 1rem;
  }

  dd {
    margin: 0;
  }

  nav {
    display: flex;
    gap: 1rem;
    margin-block: 1rem;
  }

  table {
    border-collapse: collapse;
    margin-block: 1rem;
  }

  caption {
    font-weight: bold;
    text-align: start;
  }

  th,
  td {
    padding: 0.25rem 0.75rem;
    text-align: start;
  }

  form {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
  }

  [role='alert'] {
    color: #b00020;
  }
`;
