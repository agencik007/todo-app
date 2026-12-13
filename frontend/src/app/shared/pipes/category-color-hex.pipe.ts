import { Pipe, PipeTransform } from '@angular/core';
import { getCategoryColorConfig } from '../../features/categories/config/category-colors.config';

@Pipe({
  name: 'categoryColorHex',
  standalone: true,
})
export class CategoryColorHexPipe implements PipeTransform {
  transform(color: string | undefined | null): string {
    if (!color) return '#3B82F6'; // Default blue
    return getCategoryColorConfig(color).hex;
  }
}
