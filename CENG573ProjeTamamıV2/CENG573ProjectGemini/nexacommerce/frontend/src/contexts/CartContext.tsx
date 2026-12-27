import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient, getOrCreateGuestToken, STORAGE_KEYS } from '../api/client';
import { Cart } from '../types';
import { useAuth } from './AuthContext';

interface CartContextValue {
  cart: Cart | null;
  loading: boolean;
  refreshCart: () => Promise<void>;
  addToCart: (productId: number, quantity?: number, variantId?: number | null) => Promise<void>;
  updateItemQuantity: (itemId: number, quantity: number) => Promise<void>;
  removeItem: (itemId: number) => Promise<void>;
  applyCoupon: (code: string) => Promise<void>;
  removeCoupon: () => Promise<void>;
  setShippingMethod: (method: 'standard' | 'express') => Promise<void>;
}

const CartContext = createContext<CartContextValue | undefined>(undefined);

export const CartProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [cart, setCart] = useState<Cart | null>(null);
  const [loading, setLoading] = useState<boolean>(false);

  const syncGuestToken = (data: Cart) => {
    if (!user && data.guest_token) {
      localStorage.setItem(STORAGE_KEYS.GUEST_CART_TOKEN, data.guest_token);
    }
  };

  const refreshCart = useCallback(async () => {
    if (!user) {
      getOrCreateGuestToken();
    }
    setLoading(true);
    try {
      const res = await apiClient.get<Cart>('/cart');
      syncGuestToken(res.data);
      setCart(res.data);
    } catch {
      // Non-fatal on initial load
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void refreshCart();
  }, [refreshCart]);

  const addToCart = async (productId: number, quantity = 1, variantId?: number | null) => {
    if (!user) getOrCreateGuestToken();
    const res = await apiClient.post<Cart>('/cart/items', {
      product_id: productId,
      quantity,
      variant_id: variantId ?? null,
    });
    syncGuestToken(res.data);
    setCart(res.data);
  };

  const updateItemQuantity = async (itemId: number, quantity: number) => {
    const res = await apiClient.patch<Cart>(`/cart/items/${itemId}`, { quantity });
    setCart(res.data);
  };

  const removeItem = async (itemId: number) => {
    const res = await apiClient.delete<Cart>(`/cart/items/${itemId}`);
    setCart(res.data);
  };

  const applyCoupon = async (code: string) => {
    const res = await apiClient.post<Cart>('/cart/coupon', { code });
    setCart(res.data);
  };

  const removeCoupon = async () => {
    const res = await apiClient.delete<Cart>('/cart/coupon');
    setCart(res.data);
  };

  const setShippingMethod = async (method: 'standard' | 'express') => {
    const res = await apiClient.patch<Cart>('/cart/shipping', { shipping_method: method });
    setCart(res.data);
  };

  return (
    <CartContext.Provider
      value={{
        cart,
        loading,
        refreshCart,
        addToCart,
        updateItemQuantity,
        removeItem,
        applyCoupon,
        removeCoupon,
        setShippingMethod,
      }}
    >
      {children}
    </CartContext.Provider>
  );
};

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used within CartProvider');
  return ctx;
}
