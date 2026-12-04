import '@testing-library/jest-dom/vitest';
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AppRoutes } from '../App';

describe('AI Detective Stitch UI Routing', () => {
  it('renders the Dashboard screen at / preserving Stitch workbench branding', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(screen.getByText('AI Detective')).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Primary navigation' })).toBeInTheDocument();
  });

  it('navigates directly to /contradictions and renders Contradiction Center', () => {
    render(
      <MemoryRouter initialEntries={['/contradictions']}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: 'Contradiction Center' })).toBeInTheDocument();
  });

  it('navigates directly to /evidence/upload and renders Evidence Upload & Extraction', () => {
    render(
      <MemoryRouter initialEntries={['/evidence/upload']}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(
      screen.getByRole('heading', { name: /Evidence Upload & Extraction/i })
    ).toBeInTheDocument();
  });
});
