import {
  BatteryCharging,
  Cable,
  CircuitBoard,
  Layers3,
  Recycle,
  type LucideIcon,
} from 'lucide-react';

export type MaterialCategory = {
  name: string;
  eyebrow: string;
  description: string;
  image: string;
  icon: LucideIcon;
  tone: string;
};

export const MATERIAL_CATEGORIES: MaterialCategory[] = [
  {
    name: 'PCBs',
    eyebrow: 'Circuit boards',
    description: 'Recovered printed circuit board material, listed from successful sorting records.',
    image: 'https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&w=900&q=82',
    icon: CircuitBoard,
    tone: 'sage',
  },
  {
    name: 'Wires',
    eyebrow: 'Wires and Cables',
    description: 'Recovered wire and cable material, available as individual recorded stock units.',
    image: 'https://images.unsplash.com/photo-1558618666-fcd25c85cd64?auto=format&fit=crop&w=900&q=82',
    icon: Cable,
    tone: 'sand',
  },
  {
    name: 'Cells and Batteries',
    eyebrow: 'Cells & batteries',
    description: 'Recovered cell and battery category stock. Ask for handling and specification details before purchase.',
    image: 'https://images.unsplash.com/photo-1609592424843-44e90d8c90a3?auto=format&fit=crop&w=900&q=82',
    icon: BatteryCharging,
    tone: 'clay',
  },
  {
    name: 'Plastic Scrap',
    eyebrow: 'Plastic scrap',
    description: 'Recovered plastic scrap recorded in the sorting inventory. Grade and polymer are not available in the listing data.',
    image: 'https://images.unsplash.com/photo-1532996122724-e3c354a0b15b?auto=format&fit=crop&w=900&q=82',
    icon: Recycle,
    tone: 'mint',
  },
  {
    name: 'Scrap Metals',
    eyebrow: 'Scrap metals',
    description: 'Recovered scrap metal category stock. Alloy, purity, and grade are not supplied by the current backend.',
    image: 'https://images.unsplash.com/photo-1504917595217-d4dc5ebe6122?auto=format&fit=crop&w=900&q=82',
    icon: Layers3,
    tone: 'stone',
  },
];

export function categoryInfo(name: string): MaterialCategory {
  return MATERIAL_CATEGORIES.find((category) => category.name === name) ?? {
    name,
    eyebrow: name,
    description: 'Recovered material recorded by the sorting system.',
    image: '',
    icon: Recycle,
    tone: 'sage',
  };
}

export function displayCategory(name: string): string {
  return name === 'Wires' ? 'Wires and Cables' : name;
}
