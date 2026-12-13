import { CategoryColor } from '@api';

export interface CategoryColorConfig {
  hex: string;
  cssClass: string;
  label: string;
}

export const CATEGORY_COLOR_MAP: Record<string, CategoryColorConfig> = {
  [CategoryColor.Blue]: {
    hex: '#3B82F6',
    cssClass: 'category-color-blue',
    label: 'COLORS.BLUE',
  },
  [CategoryColor.Green]: {
    hex: '#10B981',
    cssClass: 'category-color-green',
    label: 'COLORS.GREEN',
  },
  [CategoryColor.Red]: {
    hex: '#EF4444',
    cssClass: 'category-color-red',
    label: 'COLORS.RED',
  },
  [CategoryColor.Yellow]: {
    hex: '#F59E0B',
    cssClass: 'category-color-yellow',
    label: 'COLORS.YELLOW',
  },
  [CategoryColor.Purple]: {
    hex: '#8B5CF6',
    cssClass: 'category-color-purple',
    label: 'COLORS.PURPLE',
  },
  [CategoryColor.Pink]: {
    hex: '#EC4899',
    cssClass: 'category-color-pink',
    label: 'COLORS.PINK',
  },
  [CategoryColor.Orange]: {
    hex: '#F97316',
    cssClass: 'category-color-orange',
    label: 'COLORS.ORANGE',
  },
  [CategoryColor.Teal]: {
    hex: '#14B8A6',
    cssClass: 'category-color-teal',
    label: 'COLORS.TEAL',
  },
  [CategoryColor.Indigo]: {
    hex: '#6366F1',
    cssClass: 'category-color-indigo',
    label: 'COLORS.INDIGO',
  },
  [CategoryColor.Gray]: {
    hex: '#6B7280',
    cssClass: 'category-color-gray',
    label: 'COLORS.GRAY',
  },
};

/**
 * Returns color configuration for a given category color.
 * Falls back to Blue if color not found.
 */
export function getCategoryColorConfig(color: string): CategoryColorConfig {
  return CATEGORY_COLOR_MAP[color] || CATEGORY_COLOR_MAP[CategoryColor.Blue];
}

/**
 * Returns all available category colors for color picker.
 */
export function getAllCategoryColors(): {
  color: string;
  config: CategoryColorConfig;
}[] {
  return Object.entries(CATEGORY_COLOR_MAP).map(([color, config]) => ({
    color,
    config,
  }));
}
