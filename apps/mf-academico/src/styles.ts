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
`;
