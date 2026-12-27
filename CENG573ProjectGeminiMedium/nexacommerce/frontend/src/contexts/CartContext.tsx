import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient, STORAGE_KEYS } from '../api/client';
import { Cart } from '../types';
import { useAuth } from './AuthContext';

interface CartContextValue {
  cart: Cart | null;
  loadingCart: boolean;
  refreshCart: () => Promise<void>;
  addToCart: (productId: number, quantity?: number, variantId?: number | null) => Promise<void>;
  updateQuantity: (itemId: number, quantity: number) => Promise<void>;
  removeItem: (itemId: number) => Promise<void>;
  applyCoupon: (code: string) => Promise<void>;
  removeCoupon: () => Promise<void>;
  setShippingMethod: (method: 'standard' | 'express' | 'overnight') => Promise<void>;
}

const CartContext = createContext<CartContextValue | undefined>(undefined);

export const CartProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [cart, setCart] = useState<Cart | null>(null);
  const [loadingCart, setLoadingCart] = useState<boolean>(false);

  const refreshCart = useCallback(async () => {
    setLoadingCart(true);
    try {
      const res = await apiClient.get<Cart>('/cart');
      if (res.data.guest_token && !user) {
        localStorage.setItem(STORAGE_KEYS.GUEST_TOKEN, res.data.guest_token);
      }
      setCart(res.data);
    } catch {
      // Keep current cart state on transient failure
    } finally {
      setLoadingCart(false);
    }
  }, [user]);

  useEffect(() => {
    void refreshCart();
  }, [refreshCart]);

  const addToCart = async (productId: number, quantity = 1, variantId: number | null = null) => {
    const res = await apiClient.post<Cart>('/cart/items', {
      product_id: productId,
      quantity,
      variant_id: variantId,
    });
    setCart(res.data);
  };

  const updateQuantity = async (itemId: number, quantity: number) => {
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

  const setShippingMethod = async (method: 'standard' | 'express' | 'overnight') => {
    const res = await apiClient.patch<Cart>('/cart/shipping-method', { shipping_method: method });
    setCart(res.data);
  };

  return (
    <CartContext.Provider
      value={{
        cart,
        loadingCart,
        refreshCart,
        addToCart,
        updateQuantity,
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

export const useCart = (): CartContextValue => {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used inside CartProvider');
  return ctx;
};
