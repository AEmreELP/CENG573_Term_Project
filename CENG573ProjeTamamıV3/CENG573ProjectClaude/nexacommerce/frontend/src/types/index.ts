export interface User {
  id: number; email: string; first_name: string; last_name: string; phone: string | null;
  email_verified: boolean; totp_enabled: boolean; roles: string[]; permissions: string[];
  bio?: string | null; avatar_file_id?: number | null;
}
export interface Category { id: number; name: string; slug: string; description: string; is_active?: boolean }
export interface Variant { id: number; sku: string; name: string; price: string; price_delta: string; stock: number; is_active: boolean }
export interface Product {
  id: number; sku: string; name: string; slug: string; short_description: string; brand: string;
  regular_price: string; price: string; discount_price: string | null; currency: string; status: string;
  rating_avg: number; review_count: number; stock: number; has_variants: boolean; image_url: string | null;
  categories: Category[]; is_featured: boolean;
  description?: string; images?: { id: number; url: string; alt: string }[]; variants?: Variant[];
  attributes?: Record<string, string>; related?: Product[];
}
export interface Paged<T> { items: T[]; total: number; page: number; page_size: number; pages: number }
export interface CartItem {
  id: number; product_id: number; slug: string; name: string; variant_name: string | null; quantity: number;
  unit_price: string; line_subtotal: string; available: number; image_url: string | null;
}
export interface Cart {
  items: CartItem[]; warnings: string[]; currency: string; subtotal: string; discount: string; tax: string;
  shipping: string; total: string; coupon_code: string | null; coupon_error: string | null;
  shipping_methods: Record<string, { label: string; price: string }>;
}
export interface Address {
  id: number; kind: "shipping" | "billing"; full_name: string; line1: string; line2: string | null; city: string;
  state: string | null; postal_code: string; country: string; phone: string | null; is_default: boolean;
}
export interface Payment { id: number; order_id: number; provider: string; status: string; amount: string; refunded_amount: string; currency: string; checkout_url: string | null }
export interface OrderItem { id: number; product_id: number; name: string; sku: string; unit_price: string; quantity: number; line_total: string; returned_quantity: number }
export interface Order {
  id: number; reference: string; status: string; total: string; currency: string; created_at: string; item_count: number;
  customer_id: number; subtotal: string; discount_amount: string; tax_amount: string; shipping_amount: string;
  shipping_address: Record<string, string>; billing_address: Record<string, string>; items: OrderItem[];
  history: { from: string | null; to: string; note: string; at: string }[];
  shipments: { tracking_number: string; carrier: string; status: string }[]; payments: Payment[];
}
export interface Ticket {
  id: number; subject: string; category: string; priority: string; status: string; customer_id: number; created_at: string;
  messages?: { id: number; body: string; author: string; is_staff: boolean; created_at: string; file: { id: number; name: string } | null }[];
}
export interface Store { name: string; support_email: string; currency: string; payment_mode: string; features: Record<string, boolean>; maintenance: { enabled: boolean; message: string } }
