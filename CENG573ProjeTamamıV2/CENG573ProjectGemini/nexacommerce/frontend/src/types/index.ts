export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  meta: PaginationMeta;
}

export interface UserSummary {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone?: string | null;
  is_active: boolean;
  is_verified: boolean;
  totp_enabled: boolean;
  last_login_at?: string | null;
  avatar_file_id?: number | null;
  roles: string[];
  permissions: string[];
  created_at: string;
  profile?: {
    date_of_birth?: string | null;
    company_name?: string | null;
    tax_id?: string | null;
    preferred_currency: string;
    preferred_language: string;
    loyalty_points: number;
    notes?: string | null;
  } | null;
}

export interface AuthTokensResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_at: string;
  refresh_expires_at: string;
  session_id: string;
  user: UserSummary;
  verification_token_preview?: string | null;
}

export interface Category {
  id: number;
  parent_id?: number | null;
  name: string;
  slug: string;
  description?: string | null;
  image_url?: string | null;
  is_active: boolean;
  sort_order: number;
  product_count: number;
}

export interface ProductVariant {
  id: number;
  sku: string;
  name: string;
  option_name: string;
  option_value: string;
  price_adjustment: string;
  regular_price_override?: string | null;
  effective_price: string;
  available_stock: number;
  is_active: boolean;
}

export interface ProductCard {
  id: number;
  sku: string;
  name: string;
  slug: string;
  short_description: string;
  brand: string;
  category_id?: number | null;
  category_name?: string | null;
  category_slug?: string | null;
  regular_price: string;
  discount_price?: string | null;
  effective_price: string;
  currency: string;
  tax_rate: string;
  status: string;
  is_featured: boolean;
  available_stock: number;
  in_stock: boolean;
  average_rating: string;
  review_count: number;
  sold_count: number;
  primary_image?: string | null;
  created_at: string;
}

export interface ProductDetail extends ProductCard {
  detailed_description: string;
  images: Array<{
    id: number;
    file_id?: number | null;
    url: string;
    alt_text?: string | null;
    is_primary: boolean;
    sort_order: number;
  }>;
  variants: ProductVariant[];
  attributes: Array<{
    id: number;
    attribute_name: string;
    attribute_value: string;
    sort_order: number;
  }>;
  categories: Category[];
  related_products: ProductCard[];
  updated_at: string;
}

export interface Review {
  id: number;
  product_id: number;
  product_name?: string | null;
  user_id: number;
  author_name: string;
  rating: number;
  title: string;
  content: string;
  moderation_status: string;
  moderation_notes?: string | null;
  is_verified_purchase: boolean;
  created_at: string;
  updated_at: string;
}

export interface CartItem {
  id: number;
  product_id: number;
  product_name: string;
  product_slug: string;
  sku: string;
  image_url?: string | null;
  variant_id?: number | null;
  variant_name?: string | null;
  quantity: number;
  unit_price: string;
  line_subtotal: string;
  tax_rate: string;
  available_stock: number;
  is_available: boolean;
}

export interface Cart {
  id: number;
  guest_token?: string | null;
  currency: string;
  shipping_method: 'standard' | 'express';
  coupon_code?: string | null;
  coupon_description?: string | null;
  items: CartItem[];
  item_count: number;
  subtotal: string;
  discount_amount: string;
  tax_amount: string;
  shipping_amount: string;
  total_amount: string;
  has_stock_issues: boolean;
}

export interface Address {
  id: number;
  user_id: number;
  address_type: 'shipping' | 'billing' | 'both';
  label?: string | null;
  recipient_name: string;
  phone?: string | null;
  line1: string;
  line2?: string | null;
  city: string;
  state: string;
  postal_code: string;
  country_code: string;
  is_default_shipping: boolean;
  is_default_billing: boolean;
}

export interface OrderItem {
  id: number;
  product_id: number;
  variant_id?: number | null;
  sku_snapshot: string;
  product_name_snapshot: string;
  variant_name_snapshot?: string | null;
  quantity: number;
  returned_quantity: number;
  unit_price: string;
  tax_rate: string;
  tax_amount: string;
  discount_amount: string;
  line_total: string;
}

export interface Order {
  id: number;
  order_reference: string;
  user_id: number;
  customer_email?: string | null;
  customer_name?: string | null;
  status: string;
  currency: string;
  subtotal: string;
  discount_amount: string;
  tax_amount: string;
  shipping_amount: string;
  total_amount: string;
  coupon_code_snapshot?: string | null;
  shipping_method: string;
  shipping_address_snapshot: Record<string, string>;
  billing_address_snapshot: Record<string, string>;
  payment_reference?: string | null;
  notes?: string | null;
  cancellation_reason?: string | null;
  placed_at: string;
  paid_at?: string | null;
  canceled_at?: string | null;
  created_at: string;
  items: OrderItem[];
  status_history: Array<{
    id: number;
    from_status?: string | null;
    to_status: string;
    note?: string | null;
    created_at: string;
  }>;
  shipments: Array<{
    id: number;
    carrier: string;
    service_level: string;
    tracking_number?: string | null;
    tracking_url?: string | null;
    status: string;
    shipping_cost: string;
    estimated_delivery_at?: string | null;
    shipped_at?: string | null;
    delivered_at?: string | null;
    tracking_events: Array<{
      timestamp: string;
      status: string;
      location: string;
      description: string;
    }>;
  }>;
  invoice?: {
    id: number;
    invoice_number: string;
    status: string;
    total_amount: string;
    currency: string;
    issued_at: string;
  } | null;
}

export interface PaymentRecord {
  id: number;
  payment_reference: string;
  order_id: number;
  order_reference?: string | null;
  user_id: number;
  provider: string;
  provider_session_id?: string | null;
  provider_payment_intent_id?: string | null;
  status: string;
  amount: string;
  refunded_amount: string;
  currency: string;
  checkout_url?: string | null;
  failure_code?: string | null;
  failure_message?: string | null;
  paid_at?: string | null;
  created_at: string;
}

export interface ReturnRequestRecord {
  id: number;
  return_reference: string;
  order_id: number;
  order_reference?: string | null;
  user_id: number;
  status: string;
  reason: string;
  customer_notes?: string | null;
  admin_notes?: string | null;
  inspection_result?: string | null;
  requested_refund_amount: string;
  approved_refund_amount?: string | null;
  restock_items: boolean;
  created_at: string;
  items: Array<{
    id: number;
    order_item_id: number;
    quantity: number;
    reason?: string | null;
    refund_amount: string;
  }>;
}

export interface SupportTicket {
  id: number;
  ticket_number: string;
  user_id: number;
  customer_email?: string | null;
  customer_name?: string | null;
  order_id?: number | null;
  assigned_to?: number | null;
  assignee_name?: string | null;
  category: string;
  priority: string;
  status: string;
  subject: string;
  created_at: string;
  updated_at: string;
  messages: Array<{
    id: number;
    sender_id: number;
    sender_name: string;
    is_staff_reply: boolean;
    message: string;
    attachment_file_id?: number | null;
    created_at: string;
  }>;
}
