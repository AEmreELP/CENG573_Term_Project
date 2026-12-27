import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { DataTable, EmptyState, PaginationControls, StatusBadge } from '../components/SharedUI';
import { SalesChart } from '../components/SalesChart';
import { Footer } from '../components/Footer';

describe('NexaCommerce Frontend Core Components', () => {
  it('renders StatusBadge with normalized text', () => {
    render(<StatusBadge status="pending_payment" />);
    expect(screen.getByText('pending payment')).toBeInTheDocument();
  });

  it('renders EmptyState and accessible action slot', () => {
    render(
      <EmptyState
        title="Cart Empty"
        description="Add items to proceed"
        action={<button type="button">Shop Now</button>}
      />
    );
    expect(screen.getByText('Cart Empty')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Shop Now' })).toBeInTheDocument();
  });

  it('renders accessible DataTable with region role and caption', () => {
    const rows = [{ id: 1, sku: 'NX-EL-101', price: '$1149.00' }];
    render(
      <DataTable
        caption="Catalog inventory table"
        rows={rows}
        rowKey={(r) => r.id}
        columns={[
          { key: 'sku', header: 'SKU', render: (r) => r.sku },
          { key: 'price', header: 'Price', render: (r) => r.price },
        ]}
      />
    );
    expect(screen.getByRole('region', { name: 'Catalog inventory table' })).toBeInTheDocument();
    expect(screen.getByText('NX-EL-101')).toBeInTheDocument();
  });

  it('renders PaginationControls and disables previous on page 1', () => {
    render(
      <PaginationControls
        meta={{
          page: 1,
          page_size: 12,
          total_items: 50,
          total_pages: 5,
          has_next: true,
          has_prev: false,
        }}
        onPageChange={() => undefined}
      />
    );
    expect(screen.getByRole('button', { name: /Previous/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Next/i })).not.toBeDisabled();
  });

  it('renders SalesChart SVG and order status breakdown', () => {
    render(
      <SalesChart
        data={[
          { date: '2026-12-11', revenue: 540.5, orders: 2 },
          { date: '2026-12-12', revenue: 1280.0, orders: 4 },
        ]}
        statusDistribution={{ delivered: 7, shipped: 3 }}
      />
    );
    expect(screen.getByRole('img', { name: /Sales revenue bar chart/i })).toBeInTheDocument();
    expect(screen.getByText('delivered')).toBeInTheDocument();
  });

  it('renders Footer navigation links inside MemoryRouter', () => {
    render(
      <MemoryRouter>
        <Footer />
      </MemoryRouter>
    );
    expect(screen.getByText(/Privacy Policy/i)).toBeInTheDocument();
    expect(screen.getByText(/Terms & Conditions/i)).toBeInTheDocument();
  });
});
