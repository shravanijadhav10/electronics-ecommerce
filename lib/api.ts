const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

interface FetchOptions extends RequestInit {
  token?: string;
}

async function fetchAPI<T>(endpoint: string, options: FetchOptions = {}): Promise<T> {
  const { token, ...fetchOptions } = options;

  const headers: HeadersInit = {
    'Content-Type': 'application/json',
    ...options.headers,
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_URL}${endpoint}`, {
    ...fetchOptions,
    headers,
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'An error occurred' }));
    throw new Error(error.detail || 'An error occurred');
  }

  if (response.status === 204) {
    return {} as T;
  }

  return response.json();
}

// Auth API
export const authAPI = {
  register: (data: { email: string; password: string; full_name: string; phone?: string }) =>
    fetchAPI('/auth/register', { method: 'POST', body: JSON.stringify(data) }),

  login: (data: { email: string; password: string }) =>
    fetchAPI<{ access_token: string; refresh_token: string; token_type: string }>(
      '/auth/login',
      { method: 'POST', body: JSON.stringify(data) }
    ),

  refresh: (refresh_token: string) =>
    fetchAPI<{ access_token: string; refresh_token: string; token_type: string }>(
      '/auth/refresh',
      { method: 'POST', body: JSON.stringify({ refresh_token }) }
    ),

  getMe: (token: string) =>
    fetchAPI('/auth/me', { token }),
};

// Products API
export interface Product {
  id: number;
  name: string;
  slug: string;
  description?: string;
  short_description?: string;
  price: number;
  compare_price?: number;
  sku?: string;
  stock_quantity: number;
  image_url?: string;
  images?: string;
  category_id?: number;
  category?: Category;
  is_active: boolean;
  is_featured: boolean;
  created_at: string;
  updated_at?: string;
}

export interface Category {
  id: number;
  name: string;
  slug: string;
  description?: string;
  image_url?: string;
  created_at: string;
}

export interface ProductList {
  products: Product[];
  total: number;
  page: number;
  per_page: number;
  total_pages: number;
}

export const productsAPI = {
  list: (params?: {
    page?: number;
    per_page?: number;
    category?: string;
    search?: string;
    featured?: boolean;
    min_price?: number;
    max_price?: number;
  }) => {
    const searchParams = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) searchParams.append(key, String(value));
      });
    }
    return fetchAPI<ProductList>(`/products?${searchParams}`);
  },

  getFeatured: (limit = 8) =>
    fetchAPI<Product[]>(`/products/featured?limit=${limit}`),

  getBySlug: (slug: string) =>
    fetchAPI<Product>(`/products/${slug}`),
};

// Categories API
export const categoriesAPI = {
  list: () => fetchAPI<Category[]>('/categories'),
  getBySlug: (slug: string) => fetchAPI<Category>(`/categories/${slug}`),
};

// Cart API
export interface CartItem {
  id: number;
  product_id: number;
  quantity: number;
  product: Product;
}

export interface Cart {
  items: CartItem[];
  subtotal: number;
  item_count: number;
}

export const cartAPI = {
  get: (token: string) =>
    fetchAPI<Cart>('/cart', { token }),

  add: (token: string, product_id: number, quantity: number) =>
    fetchAPI<CartItem>('/cart', {
      method: 'POST',
      token,
      body: JSON.stringify({ product_id, quantity }),
    }),

  update: (token: string, item_id: number, quantity: number) =>
    fetchAPI<CartItem>(`/cart/${item_id}`, {
      method: 'PUT',
      token,
      body: JSON.stringify({ quantity }),
    }),

  remove: (token: string, item_id: number) =>
    fetchAPI(`/cart/${item_id}`, { method: 'DELETE', token }),

  clear: (token: string) =>
    fetchAPI('/cart', { method: 'DELETE', token }),
};

// Orders API
export type OrderStatus = 'pending' | 'confirmed' | 'processing' | 'shipped' | 'delivered' | 'cancelled' | 'refunded';
export type PaymentStatus = 'pending' | 'paid' | 'failed' | 'refunded';

export interface OrderItem {
  id: number;
  product_id: number;
  product_name: string;
  product_image?: string;
  quantity: number;
  unit_price: number;
  total_price: number;
}

export interface Order {
  id: number;
  order_number: string;
  user_id: number;
  subtotal: number;
  discount: number;
  tax: number;
  shipping_cost: number;
  total: number;
  status: OrderStatus;
  payment_status: PaymentStatus;
  payment_method?: string;
  razorpay_order_id?: string;
  shipping_name: string;
  shipping_phone: string;
  shipping_address_line1: string;
  shipping_address_line2?: string;
  shipping_city: string;
  shipping_state: string;
  shipping_pincode: string;
  shipping_country: string;
  customer_notes?: string;
  items: OrderItem[];
  created_at: string;
  updated_at?: string;
}

export interface OrderList {
  orders: Order[];
  total: number;
  page: number;
  per_page: number;
}

export interface CreateOrderData {
  shipping_name: string;
  shipping_phone: string;
  shipping_address_line1: string;
  shipping_address_line2?: string;
  shipping_city: string;
  shipping_state: string;
  shipping_pincode: string;
  shipping_country?: string;
  payment_method: string;
  customer_notes?: string;
  items: { product_id: number; quantity: number }[];
}

export const ordersAPI = {
  list: (token: string, page = 1, per_page = 10) =>
    fetchAPI<OrderList>(`/orders?page=${page}&per_page=${per_page}`, { token }),

  get: (token: string, order_id: number) =>
    fetchAPI<Order>(`/orders/${order_id}`, { token }),

  create: (token: string, data: CreateOrderData) =>
    fetchAPI<Order>('/orders', {
      method: 'POST',
      token,
      body: JSON.stringify(data),
    }),

  verifyPayment: (
    token: string,
    order_id: number,
    data: { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }
  ) =>
    fetchAPI(`/orders/${order_id}/verify-payment`, {
      method: 'POST',
      token,
      body: JSON.stringify(data),
    }),
};

// Admin API
export interface DashboardStats {
  total_users: number;
  total_products: number;
  total_orders: number;
  total_revenue: number;
  recent_orders: {
    id: number;
    order_number: string;
    total: number;
    status: OrderStatus;
    created_at: string;
    customer_name: string;
  }[];
  low_stock_products: {
    id: number;
    name: string;
    stock_quantity: number;
    low_stock_threshold: number;
  }[];
}

export const adminAPI = {
  getStats: (token: string) =>
    fetchAPI<DashboardStats>('/admin/stats', { token }),

  listUsers: (token: string, skip = 0, limit = 50) =>
    fetchAPI(`/admin/users?skip=${skip}&limit=${limit}`, { token }),

  toggleUserActive: (token: string, user_id: number) =>
    fetchAPI(`/admin/users/${user_id}/toggle-active`, { method: 'PUT', token }),

  listProducts: (token: string, page = 1, per_page = 20, search?: string) => {
    const params = new URLSearchParams({ page: String(page), per_page: String(per_page) });
    if (search) params.append('search', search);
    return fetchAPI<ProductList>(`/admin/products?${params}`, { token });
  },

  createProduct: (token: string, data: Partial<Product>) =>
    fetchAPI<Product>('/admin/products', {
      method: 'POST',
      token,
      body: JSON.stringify(data),
    }),

  updateProduct: (token: string, product_id: number, data: Partial<Product>) =>
    fetchAPI<Product>(`/admin/products/${product_id}`, {
      method: 'PUT',
      token,
      body: JSON.stringify(data),
    }),

  deleteProduct: (token: string, product_id: number) =>
    fetchAPI(`/admin/products/${product_id}`, { method: 'DELETE', token }),

  createCategory: (token: string, data: Partial<Category>) =>
    fetchAPI<Category>('/admin/categories', {
      method: 'POST',
      token,
      body: JSON.stringify(data),
    }),

  updateCategory: (token: string, category_id: number, data: Partial<Category>) =>
    fetchAPI<Category>(`/admin/categories/${category_id}`, {
      method: 'PUT',
      token,
      body: JSON.stringify(data),
    }),

  deleteCategory: (token: string, category_id: number) =>
    fetchAPI(`/admin/categories/${category_id}`, { method: 'DELETE', token }),

  listOrders: (token: string, page = 1, per_page = 20, status?: OrderStatus) => {
    const params = new URLSearchParams({ page: String(page), per_page: String(per_page) });
    if (status) params.append('status', status);
    return fetchAPI<OrderList>(`/admin/orders?${params}`, { token });
  },

  updateOrderStatus: (token: string, order_id: number, status: OrderStatus, admin_notes?: string) =>
    fetchAPI<Order>(`/admin/orders/${order_id}/status`, {
      method: 'PUT',
      token,
      body: JSON.stringify({ status, admin_notes }),
    }),
};
