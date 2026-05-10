'use client';

import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { cartAPI, type Cart, type CartItem } from './api';
import { useAuth } from './auth-context';

interface CartContextType {
  cart: Cart | null;
  isLoading: boolean;
  addToCart: (productId: number, quantity: number) => Promise<void>;
  updateQuantity: (itemId: number, quantity: number) => Promise<void>;
  removeItem: (itemId: number) => Promise<void>;
  clearCart: () => Promise<void>;
  refreshCart: () => Promise<void>;
}

const CartContext = createContext<CartContextType | undefined>(undefined);

export function CartProvider({ children }: { children: ReactNode }) {
  const { token } = useAuth();
  const [cart, setCart] = useState<Cart | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const refreshCart = async () => {
    if (!token) {
      setCart(null);
      return;
    }
    setIsLoading(true);
    try {
      const cartData = await cartAPI.get(token);
      setCart(cartData);
    } catch {
      setCart(null);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    refreshCart();
  }, [token]);

  const addToCart = async (productId: number, quantity: number) => {
    if (!token) throw new Error('Please login to add items to cart');
    await cartAPI.add(token, productId, quantity);
    await refreshCart();
  };

  const updateQuantity = async (itemId: number, quantity: number) => {
    if (!token) return;
    if (quantity <= 0) {
      await removeItem(itemId);
      return;
    }
    await cartAPI.update(token, itemId, quantity);
    await refreshCart();
  };

  const removeItem = async (itemId: number) => {
    if (!token) return;
    await cartAPI.remove(token, itemId);
    await refreshCart();
  };

  const clearCart = async () => {
    if (!token) return;
    await cartAPI.clear(token);
    await refreshCart();
  };

  return (
    <CartContext.Provider
      value={{ cart, isLoading, addToCart, updateQuantity, removeItem, clearCart, refreshCart }}
    >
      {children}
    </CartContext.Provider>
  );
}

export function useCart() {
  const context = useContext(CartContext);
  if (context === undefined) {
    throw new Error('useCart must be used within a CartProvider');
  }
  return context;
}
