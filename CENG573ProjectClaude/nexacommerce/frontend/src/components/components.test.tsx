import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Product } from "../types";
import { ProductCard } from "./shop";
import { Badge, DataTable, Form, Pagination } from "./ui";

afterEach(cleanup);

describe("Form", () => {
  it("submits values and sends empty optional fields as null", async () => {
    const submit = vi.fn();
    render(<Form fields={[{ name: "name", label: "Name", required: true }, { name: "note", label: "Note" }, { name: "on", label: "On", type: "checkbox" }]} onSubmit={submit} />);
    await userEvent.type(screen.getByLabelText("Name"), "Lamp");
    await userEvent.click(screen.getByLabelText("On"));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(submit).toHaveBeenCalledWith({ name: "Lamp", note: null, on: true });
  });
});

describe("Pagination", () => {
  it("disables previous on the first page and moves forward", async () => {
    const change = vi.fn();
    render(<Pagination page={1} pages={3} onChange={change} />);
    expect((screen.getByRole("button", { name: "Previous" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(change).toHaveBeenCalledWith(2);
  });
});

describe("display components", () => {
  it("shows empty tables and readable statuses", () => {
    render(<><DataTable rows={[]} columns={[]} empty="No rows" /><Badge value="pending_payment" /></>);
    expect(screen.getByText("No rows")).toBeTruthy();
    expect(screen.getByText("pending payment")).toBeTruthy();
  });

  it("renders a product card with sale price and stock state", () => {
    const product = { id: 1, slug: "lamp", name: "Lamp", brand: "Nexa", price: "8.00", regular_price: "10.00", currency: "USD", stock: 0, review_count: 0, rating_avg: 0, image_url: null } as Product;
    render(<MemoryRouter><ProductCard product={product} /></MemoryRouter>);
    expect(screen.getByRole("link").getAttribute("href")).toBe("/products/lamp");
    expect(screen.getByText("$10.00")).toBeTruthy();
    expect(screen.getByText("Out of stock")).toBeTruthy();
  });
});
