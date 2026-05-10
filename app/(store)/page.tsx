import { HeroSection } from '@/components/store/hero';
import { FeaturedProducts } from '@/components/store/featured-products';
import { CategoryGrid } from '@/components/store/category-grid';

export default function HomePage() {
  return (
    <>
      <HeroSection />
      <CategoryGrid />
      <FeaturedProducts />
    </>
  );
}
