import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { Product } from "../types";
import { money } from "./ui";

export function ProductCard({ product: p }: { product: Product }) {
  return (
    <Link to={`/products/${p.slug}`} className="card flex flex-col p-0 transition hover:shadow-md">
      <div className="aspect-square overflow-hidden rounded-t-xl bg-slate-100">
        {p.image_url && <img src={p.image_url} alt={p.name} loading="lazy" className="h-full w-full object-cover" />}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-3">
        <span className="text-xs text-slate-500">{p.brand}</span>
        <h3 className="font-medium">{p.name}</h3>
        <span className="text-xs text-amber-600">{p.review_count ? `★ ${p.rating_avg.toFixed(1)} (${p.review_count})` : "No reviews yet"}</span>
        <div className="mt-auto flex items-baseline gap-2">
          <span className="font-bold">{money(p.price, p.currency)}</span>
          {Number(p.price) < Number(p.regular_price) && <s className="text-xs text-slate-400">{money(p.regular_price, p.currency)}</s>}
        </div>
        {p.stock <= 0 && <span className="text-xs font-medium text-red-600">Out of stock</span>}
      </div>
    </Link>
  );
}

export const ProductGrid = ({ products }: { products: Product[] }) => (
  <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-4">
    {products.map((p) => <ProductCard key={p.id} product={p} />)}
  </div>
);

export function Gallery({ images, name }: { images: { url: string; alt: string }[]; name: string }) {
  const [index, setIndex] = useState(0);
  const current = images[index] ?? images[0];
  if (!current) return <div className="aspect-square rounded-xl bg-slate-200" />;
  return (
    <div>
      <img src={current.url} alt={current.alt || name} className="aspect-square w-full rounded-xl object-cover" />
      {images.length > 1 && (
        <div className="mt-2 flex gap-2">
          {images.map((image, i) => (
            <button key={image.url} onClick={() => setIndex(i)} aria-label={`Show image ${i + 1}`} className={`h-16 w-16 overflow-hidden rounded-lg border-2 ${i === index ? "border-indigo-600" : "border-transparent"}`}>
              <img src={image.url} alt="" className="h-full w-full object-cover" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function SearchBar() {
  const navigate = useNavigate();
  const [term, setTerm] = useState("");
  return (
    <form role="search" className="flex flex-1 gap-2" onSubmit={(e) => { e.preventDefault(); navigate(`/search?q=${encodeURIComponent(term)}`); }}>
      <input className="input" aria-label="Search products" placeholder="Search products" maxLength={100} value={term} onChange={(e) => setTerm(e.target.value)} />
      <button className="btn">Search</button>
    </form>
  );
}
