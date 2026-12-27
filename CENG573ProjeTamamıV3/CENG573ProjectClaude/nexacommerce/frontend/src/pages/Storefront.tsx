import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { Gallery, ProductGrid } from "../components/shop";
import { date, Empty, Form, Loadable, money, Pagination } from "../components/ui";
import { useApp } from "../contexts/AppContext";
import { useApi } from "../hooks/useApi";
import type { Cart, Category, Paged, Product } from "../types";

function Shelf({ title, params, more }: { title: string; params: Record<string, unknown>; more: string }) {
  const state = useApi<Paged<Product>>("/products", { ...params, page_size: 4 });
  return (
    <section className="mb-8">
      <div className="flex items-baseline justify-between"><h2 className="h2">{title}</h2><Link className="link text-sm" to={more}>View all</Link></div>
      <Loadable state={state}><ProductGrid products={state.data?.items ?? []} /></Loadable>
    </section>
  );
}

export function Home() {
  const categories = useApi<Category[]>("/categories");
  return (
    <>
      <section className="mb-6 rounded-2xl bg-indigo-700 px-6 py-10 text-white">
        <h1 className="text-3xl font-bold">Everyday things, delivered.</h1>
        <p className="mt-2 text-indigo-100">Electronics, clothing, home, books and sports.</p>
        <Link to="/products" className="mt-4 inline-block rounded-lg bg-white px-4 py-2 font-medium text-indigo-700">Start shopping</Link>
      </section>
      <div className="mb-6 flex flex-wrap gap-2">
        {categories.data?.map((c) => <Link key={c.id} to={`/category/${c.slug}`} className="btn-light">{c.name}</Link>)}
      </div>
      <Shelf title="Featured" params={{ featured: true }} more="/products?featured=true" />
      <Shelf title="On sale" params={{ discounted: true }} more="/products?discounted=true" />
      <Shelf title="Recently added" params={{ sort: "newest" }} more="/products" />
    </>
  );
}

/** Catalog, category and search pages share this view; filters live in the URL. */
export function Catalog() {
  const { slug } = useParams();
  const [query, setQuery] = useSearchParams();
  const [showFilters, setShowFilters] = useState(false);
  const categories = useApi<Category[]>("/categories");
  const brands = useApi<string[]>("/brands");
  const params = Object.fromEntries(query);
  const state = useApi<Paged<Product>>("/products", { ...params, ...(slug ? { category: slug } : {}), page_size: 12 });

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(query);
    value ? next.set(key, value) : next.delete(key);
    if (key !== "page") next.delete("page");
    setQuery(next);
  };
  const select = (key: string, label: string, options: [string, string][]) => (
    <label className="block text-sm">{label}
      <select className="input" value={query.get(key) ?? ""} onChange={(e) => set(key, e.target.value)}>
        <option value="">Any</option>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  );
  const price = (key: string, label: string) => (
    <label className="block text-sm">{label}
      <input key={query.get(key)} className="input" type="number" min="0" defaultValue={query.get(key) ?? ""} onBlur={(e) => set(key, e.target.value)} onKeyDown={(e) => e.key === "Enter" && set(key, e.currentTarget.value)} />
    </label>
  );
  const title = slug ? categories.data?.find((c) => c.slug === slug)?.name ?? "Category" : query.get("q") ? `Results for “${query.get("q")}”` : "All products";

  return (
    <div className="gap-6 md:flex">
      <aside className="mb-4 md:w-52 md:shrink-0">
        <button className="btn-light w-full md:hidden" onClick={() => setShowFilters(!showFilters)}>Filters</button>
        <div className={`${showFilters ? "block" : "hidden"} card mt-2 space-y-3 md:mt-0 md:block`}>
          {!slug && select("category", "Category", categories.data?.map((c) => [c.slug, c.name]) ?? [])}
          {select("brand", "Brand", brands.data?.map((b) => [b, b]) ?? [])}
          {price("min_price", "Min price")}
          {price("max_price", "Max price")}
          {select("in_stock", "Availability", [["true", "In stock"], ["false", "Out of stock"]])}
          {select("min_rating", "Rating", [["4", "4★ and up"], ["3", "3★ and up"]])}
          {select("discounted", "Discount", [["true", "On sale only"]])}
          <button className="btn-light w-full" onClick={() => setQuery({})}>Clear filters</button>
        </div>
      </aside>
      <section className="flex-1">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h1 className="h1 mb-0">{title}</h1>
          <select aria-label="Sort by" className="input w-auto" value={query.get("sort") ?? "newest"} onChange={(e) => set("sort", e.target.value)}>
            <option value="newest">Newest</option><option value="popular">Most popular</option><option value="price_asc">Price: low to high</option>
            <option value="price_desc">Price: high to low</option><option value="rating">Top rated</option>
          </select>
        </div>
        <Loadable state={state}>
          {state.data?.items.length ? <ProductGrid products={state.data.items} /> : <Empty>No products match these filters.</Empty>}
          <Pagination page={state.data?.page ?? 1} pages={state.data?.pages ?? 1} onChange={(p) => set("page", String(p))} />
        </Loadable>
      </section>
    </div>
  );
}

interface Review { id: number; rating: number; title: string; content: string; author: string; verified_purchase: boolean; created_at: string }

function Reviews({ productId }: { productId: number }) {
  const { user, run } = useApp();
  const [page, setPage] = useState(1);
  const state = useApi<Paged<Review>>(`/products/${productId}/reviews`, { page, page_size: 5 });
  return (
    <section className="mt-8">
      <h2 className="h2">Reviews</h2>
      {state.data?.items.length === 0 && <Empty>No reviews yet.</Empty>}
      {state.data?.items.map((r) => (
        <article key={r.id} className="card mb-2">
          <div className="text-amber-600">{"★".repeat(r.rating)}{"☆".repeat(5 - r.rating)}</div>
          <h3 className="font-semibold">{r.title}</h3>
          <p>{r.content}</p>
          <p className="text-xs text-slate-500">{r.author} · {date(r.created_at)}{r.verified_purchase && " · ✔ Verified purchase"}</p>
        </article>
      ))}
      <Pagination page={page} pages={state.data?.pages ?? 1} onChange={setPage} />
      {user ? (
        <div className="card mt-3 max-w-lg">
          <h3 className="mb-2 font-semibold">Write a review</h3>
          <Form reset submitLabel="Submit for moderation" fields={[
            { name: "rating", label: "Rating", type: "select", required: true, options: [[5, "5"], [4, "4"], [3, "3"], [2, "2"], [1, "1"]] },
            { name: "title", label: "Title", required: true }, { name: "content", label: "Review", type: "textarea", required: true },
          ]} onSubmit={(v) => run(() => api.post(`/products/${productId}/reviews`, { ...v, rating: Number(v.rating) }), "Thanks! Your review awaits moderation.")} />
        </div>
      ) : <p className="mt-2 text-sm"><Link className="link" to="/login">Log in</Link> to write a review.</p>}
    </section>
  );
}

export function ProductDetail() {
  const { slug } = useParams();
  const { user, store, run, setCartCount } = useApp();
  const state = useApi<Product>(`/products/${encodeURIComponent(slug ?? "")}`);
  const [variantId, setVariantId] = useState<number | null>(null);
  const [quantity, setQuantity] = useState(1);
  useEffect(() => { setVariantId(null); setQuantity(1); }, [slug]);
  const p = state.data;
  const variant = p?.variants?.find((v) => v.id === variantId);
  const available = variant ? variant.stock : p?.stock ?? 0;

  const add = () => run(async () => {
    const { data } = await api.post<Cart>("/cart/items", { product_id: p!.id, variant_id: variantId, quantity });
    setCartCount(data.items.reduce((n, i) => n + i.quantity, 0));
  }, "Added to cart.");

  return (
    <Loadable state={state}>
      {p && (
        <>
          <div className="grid gap-6 md:grid-cols-2">
            <Gallery key={p.id} images={p.images ?? []} name={p.name} />
            <div>
              <p className="text-sm text-slate-500">{p.brand} · SKU {variant?.sku ?? p.sku}</p>
              <h1 className="h1">{p.name}</h1>
              <p className="mb-3 text-2xl font-bold">{money(variant?.price ?? p.price, p.currency)}
                {Number(p.price) < Number(p.regular_price) && !variant && <s className="ml-2 text-base font-normal text-slate-400">{money(p.regular_price, p.currency)}</s>}
              </p>
              <p className="mb-3">{p.short_description}</p>
              {p.has_variants && (
                <div className="mb-3 flex flex-wrap gap-2">
                  {p.variants!.map((v) => <button key={v.id} disabled={v.stock <= 0} onClick={() => setVariantId(v.id)} className={v.id === variantId ? "btn" : "btn-light"}>{v.name}</button>)}
                </div>
              )}
              <p className={`mb-3 text-sm ${available > 0 ? "text-emerald-700" : "text-red-600"}`}>{p.has_variants && !variant ? "Choose an option" : available > 0 ? `${available} in stock` : "Out of stock"}</p>
              <div className="flex flex-wrap gap-2">
                <input aria-label="Quantity" type="number" min={1} max={99} className="input w-20" value={quantity} onChange={(e) => setQuantity(Math.max(1, Number(e.target.value)))} />
                <button className="btn" disabled={available <= 0 || (p.has_variants && !variant)} onClick={add}>Add to cart</button>
                {user && store?.features.wishlist && <button className="btn-light" onClick={() => run(() => api.post(`/users/me/wishlist/${p.id}`), "Saved to wishlist.")}>♡ Wishlist</button>}
              </div>
              <p className="mt-4 whitespace-pre-line">{p.description}</p>
              <dl className="mt-3 text-sm">{Object.entries(p.attributes ?? {}).map(([k, v]) => <div key={k} className="flex gap-2"><dt className="font-medium">{k}:</dt><dd>{v}</dd></div>)}</dl>
            </div>
          </div>
          {store?.features.reviews && <Reviews productId={p.id} />}
          {!!p.related?.length && <section className="mt-8"><h2 className="h2">Related products</h2><ProductGrid products={p.related} /></section>}
        </>
      )}
    </Loadable>
  );
}
