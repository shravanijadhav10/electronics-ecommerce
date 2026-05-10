import Link from 'next/link';
import { ArrowRight, Truck, Shield, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';

export function HeroSection() {
  return (
    <section className="relative overflow-hidden bg-gradient-to-br from-primary/5 via-background to-accent/5">
      <div className="mx-auto max-w-7xl px-4 py-16 md:py-24">
        <div className="grid gap-8 md:grid-cols-2 md:items-center">
          <div className="space-y-6">
            <div className="inline-block rounded-full bg-primary/10 px-4 py-1.5 text-sm font-medium text-primary">
              New Arrivals
            </div>
            <h1 className="text-4xl font-bold tracking-tight text-balance md:text-5xl lg:text-6xl">
              Discover Quality Products at{' '}
              <span className="text-primary">Amazing Prices</span>
            </h1>
            <p className="max-w-md text-lg text-muted-foreground text-pretty">
              Shop from our curated collection of premium products. Fast delivery, secure payments, and hassle-free returns.
            </p>
            <div className="flex flex-col gap-3 sm:flex-row">
              <Button size="lg" asChild>
                <Link href="/products">
                  Shop Now <ArrowRight className="ml-2 h-4 w-4" />
                </Link>
              </Button>
              <Button variant="outline" size="lg" asChild>
                <Link href="/products?featured=true">View Featured</Link>
              </Button>
            </div>
          </div>
          <div className="relative hidden md:block">
            <div className="aspect-square rounded-2xl bg-gradient-to-br from-primary/20 to-accent/20 p-8">
              <div className="grid h-full grid-cols-2 gap-4">
                <div className="space-y-4">
                  <div className="h-32 rounded-lg bg-card shadow-lg"></div>
                  <div className="h-48 rounded-lg bg-card shadow-lg"></div>
                </div>
                <div className="space-y-4 pt-8">
                  <div className="h-48 rounded-lg bg-card shadow-lg"></div>
                  <div className="h-32 rounded-lg bg-card shadow-lg"></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Features Strip */}
      <div className="border-y bg-card">
        <div className="mx-auto grid max-w-7xl gap-4 px-4 py-6 sm:grid-cols-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary/10">
              <Truck className="h-5 w-5 text-primary" />
            </div>
            <div>
              <p className="font-medium">Free Shipping</p>
              <p className="text-sm text-muted-foreground">On orders above Rs 500</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary/10">
              <Shield className="h-5 w-5 text-primary" />
            </div>
            <div>
              <p className="font-medium">Secure Payments</p>
              <p className="text-sm text-muted-foreground">GPay, PhonePe, UPI</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary/10">
              <RotateCcw className="h-5 w-5 text-primary" />
            </div>
            <div>
              <p className="font-medium">Easy Returns</p>
              <p className="text-sm text-muted-foreground">7-day return policy</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
