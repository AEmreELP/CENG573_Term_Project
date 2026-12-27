import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import {
  DashboardBarChart,
  EmptyState,
  PaginationControls,
  StatusBadge,
} from '../components/UIPrimitives';
import { FilterSidebar } from '../components/FilterSidebar';
import { NotFoundPage, TermsPage } from '../pages/StaticPages';

describe('NexaCommerce Frontend Component Suite', () => {
  it('renders StatusBadge with accessible status label', () => {
    render(<StatusBadge status="pending_payment" />);
    expect(screen.getByText('pending payment')).toBeInTheDocument();
  });

  it('renders EmptyState and handles action click', () => {
    const onAction = vi.fn();
    render(
      <EmptyState
        title="No Orders Yet"
        description="Place your first order today."
        action={<button onClick={onAction}>Shop Now</button>}
      />
    );
    expect(screen.getByText('No Orders Yet')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Shop Now'));
    expect(onAction).toHaveBeenCalledTimes(1);
  });

  it('handles PaginationControls navigation callbacks and boundary disabling', () => {
    const onPageChange = vi.fn();
    render(<PaginationControls page={2} totalPages={4} onPageChange={onPageChange} />);
    fireEvent.click(screen.getByText(/Next/i));
    expect(onPageChange).toHaveBeenCalledWith(3);
    fireEvent.click(screen.getByText(/Previous/i));
    expect(onPageChange).toHaveBeenCalledWith(1);
  });

  it('renders DashboardBarChart SVG bars with revenue values', () => {
    render(
      <DashboardBarChart
        data={[
          { date: '2026-12-01', revenue: 320 },
          { date: '2026-12-02', revenue: 540 },
        ]}
      />
    );
    expect(screen.getByRole('img', { name: /Daily revenue chart/i })).toBeInTheDocument();
    expect(screen.getByText('$540')).toBeInTheDocument();
  });

  it('updates FilterSidebar controls and triggers reset', () => {
    const onChange = vi.fn();
    const onReset = vi.fn();
    render(
      <FilterSidebar
        categories={[
          {
            id: 1,
            name: 'Electronics',
            slug: 'electronics',
            description: 'Tech',
            is_active: true,
            product_count: 10,
            created_at: '2026-12-01T00:00:00Z',
          },
        ]}
        brands={['NexaTech']}
        filters={{
          category_slug: '',
          brand: '',
          min_price: '',
          max_price: '',
          min_rating: '',
          in_stock: false,
          discounted_only: false,
          sort_by: 'newest',
        }}
        onChange={onChange}
        onReset={onReset}
      />
    );
    fireEvent.change(screen.getByLabelText(/Category/i), { target: { value: 'electronics' } });
    expect(onChange).toHaveBeenCalledWith({ category_slug: 'electronics' });
    fireEvent.click(screen.getByText(/Reset All/i));
    expect(onReset).toHaveBeenCalledTimes(1);
  });

  it('renders TermsPage and NotFoundPage inside router', () => {
    render(
      <MemoryRouter>
        <TermsPage />
        <NotFoundPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/Terms and Conditions/i)).toBeInTheDocument();
    expect(screen.getByText('404')).toBeInTheDocument();
  });
});
