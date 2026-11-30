import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import App from '../../src/App';

describe('App (scaffold del shell)', () => {
  it('renderiza el encabezado principal accesible', () => {
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: /shell/i })).toBeInTheDocument();
  });

  it('expone una región principal', () => {
    render(<App />);
    expect(screen.getByRole('main')).toBeInTheDocument();
  });
});
