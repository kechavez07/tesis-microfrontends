import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import Page from '../../app/page';

describe('Page (scaffold de mf-admin)', () => {
  it('renderiza el encabezado principal accesible', () => {
    render(<Page />);
    expect(screen.getByRole('heading', { level: 1, name: /administración/i })).toBeInTheDocument();
  });

  it('expone una región principal', () => {
    render(<Page />);
    expect(screen.getByRole('main')).toBeInTheDocument();
  });
});
