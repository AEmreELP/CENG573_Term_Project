export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface UserSummary {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone_number?: string | null;
  is_active: boolean;
  is_verified: boolean;
  is_locked: boolean;
  totp_enabled: boolean;
  avatar_file_id?: number | null;
  roles: string[];
  permissions: string[];
  last_login_at?: string | null;
  created_at: string;
}

export interface CustomerProfile {
  company_name?: string | null;
  bio: string;
  preferred_currency: string;
  preferred_language: string;
  loyalty_points: number;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  session_id: number;
  user: UserSummary;
  verification_token_demo?: string | null;
}

export interface Category {
  id: number;
  name: string;
  slug: string;
  description: string;
  parent_id?: number | null;
  is_active: boolean;
  product_count: number;
  created_at: string;
}

export interface ProductImage {
  id: number;
  url: string;
  alt_text: string;
  is_primary: boolean;
  sort_order: number;
  file_id?: number | null;
}

export interface ProductVariant {
  id: number;
  product_id: number;
  sku: string;
  name: string;
  option_name: string;
  option_value: string;
  price_override?: string | null;
  available_stock: number;
  is_active: boolean;
}

export interface ProductAttribute {
  id: number;
  attribute_name: string;
  attribute_value: string;
}

export interface Product {
  id: number;
  sku: string;
  name: string;
  slug: string;
  short_description: string;
  detailed_description: string;
  primary_category_id?: number | null;
  category_name?: string | null;
  categories: Category[];
  brand: string;
  regular_price: string;
  discount_price?: string | null;
  effective_price: string;
  tax_rate: string;
  currency: string;
  stock_quantity: number;
  in_stock: boolean;
  status: string;
  is_featured: boolean;
  average_rating: string;
  review_count: number;
  popularity_score: number;
  primary_image_url?: string | null;
  images: ProductImage[];
  variants: ProductVariant[];
  attributes: ProductAttribute[];
  created_at: string;
  updated_at: string;
}

export interface Review {
  id: number;
  product_id: number;
  product_name?: string | null;
  user_id: number;
  customer_name: string;
  rating: number;
  title: string;
  content: string;
  moderation_status: string;
  is_verified_purchase: boolean;
  created_at: string;
  updated_at: string;
}

export interface CartItem {
  id: number;
  product_id: number;
  variant_id?: number | null;
  sku: string;
  product_name: string;
  product_slug: string;
  variant_name?: string | null;
  image_url?: string | null;
  unit_price: string;
  tax_rate: string;
  quantity: number;
  available_stock: number;
  line_subtotal: string;
}

export interface Cart {
  id: number;
  user_id?: number | null;
  guest_token?: string | null;
  coupon_code?: string | null;
  shipping_method: string;
  currency: string;
  items: CartItem[];
  item_count: number;
  subtotal_amount: string;
  discount_amount: string;
  tax_amount: string;
  shipping_amount: string;
  total_amount: string;
}

export interface Address {
  id: number;
  user_id: number;
  address_type: 'shipping' | 'billing';
  label: string;
  recipient_name: string;
  phone_number?: string | null;
  line1: string;
  line2?: string | null;
  city: string;
  state: string;
  postal_code: string;
  country: string;
  is_default: boolean;
}

export interface OrderItem {
  id: number;
  product_id: number;
  variant_id?: number | null;
  sku_snapshot: string;
  product_name_snapshot: string;
  variant_name_snapshot?: string | null;
  unit_price: string;
  tax_rate: string;
  quantity: number;
  line_subtotal: string;
  returned_quantity: number;
}

export interface Shipment {
  id: number;
  carrier: string;
  service_level: string;
  tracking_number: string;
  status: string;
  estimated_delivery?: string | null;
  shipped_at?: string | null;
  delivered_at?: string | null;
  tracking_events: Array<{ timestamp: string; status: string; location: string; description: string }>;
}

export interface Order {
  id: number;
  order_reference: string;
  user_id: number;
  customer_email?: string | null;
  coupon_code?: string | null;
  shipping_address_snapshot: Record<string, string>;
  billing_address_snapshot: Record<string, string>;
  shipping_method: string;
  subtotal_amount: string;
  discount_amount: string;
  tax_amount: string;
  shipping_amount: string;
  total_amount: string;
  currency: string;
  payment_reference?: string | null;
  status: string;
  notes: string;
  items: OrderItem[];
  status_history: Array<{ id: number; from_status?: string | null; to_status: string; note: string; created_at: string }>;
  shipment?: Shipment | null;
  invoice?: { id: number; invoice_number: string; issued_at: string; total_amount: string; currency: string } | null;
  created_at: string;
  updated_at: string;
}

export interface Payment {
  id: number;
  order_id: number;
  order_reference?: string | null;
  user_id: number;
  provider: string;
  provider_session_id?: string | null;
  provider_payment_intent_id?: string | null;
  amount: string;
  refunded_amount: string;
  currency: string;
  status: string;
  checkout_url?: string | null;
  failure_reason?: string | null;
  created_at: string;
}

export interface SupportTicket {
  id: number;
  ticket_number: string;
  user_id: number;
  customer_email?: string | null;
  assigned_admin_id?: number | null;
  order_id?: number | null;
  category: string;
  priority: string;
  status: string;
  subject: string;
  messages: Array<{
    id: number;
    sender_id: number;
    sender_name: string;
    is_staff_reply: boolean;
    body: string;
    attachment_file_id?: number | null;
    created_at: string;
  }>;
  created_at: string;
  updated_at: string;
}
