'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import { Card, CardContent } from '@/components/ui/card';
import { categoriesAPI, type Category } from '@/lib/api';

export function CategoryGrid() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    categoriesAPI
      .list()
      .then(setCategories)
      .catch(console.error)
      .finally(() => setIsLoading(false));
  }, []);

  if (isLoading) {
    return (
      <section className="mx-auto max-w-7xl px-4 py-16">
        <div className="mb-8">
          <h2 className="text-2xl font-bold md:text-3xl">Shop by Category</h2>
          <p className="mt-1 text-muted-foreground">Find what you need</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="animate-pulse">
              <div className="h-32 rounded-lg bg-muted"></div>
            </div>
          ))}
        </div>
      </section>
    );
  }

  if (categories.length === 0) {
    return null;
  }

  return (
    <section className="mx-auto max-w-7xl px-4 py-16">
      <div className="mb-8">
        <h2 className="text-2xl font-bold md:text-3xl">Shop by Category</h2>
        <p className="mt-1 text-muted-foreground">Find what you need</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5">
        {categories.map((category) => (
          <Link key={category.id} href={`/products?category=${category.slug}`}>
            <Card className="group h-full transition-all hover:shadow-lg hover:border-primary/50">
              <CardContent className="flex h-32 flex-col items-center justify-center p-4 text-center">
                <h3 className="font-semibold group-hover:text-primary transition-colors">
                  {category.name}
                </h3>
                {category.description && (
                  <p className="mt-1 text-xs text-muted-foreground line-clamp-2">
                    {category.description}
                  </p>
                )}
                <ArrowRight className="mt-2 h-4 w-4 text-muted-foreground transition-transform group-hover:translate-x-1 group-hover:text-primary" />
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>
    </section>
  );
}
