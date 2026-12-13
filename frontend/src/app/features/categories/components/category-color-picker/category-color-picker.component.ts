import {
  ChangeDetectionStrategy,
  Component,
  input,
  output,
} from '@angular/core';
import { TranslateModule } from '@ngx-translate/core';
import { TooltipModule } from 'primeng/tooltip';
import { getAllCategoryColors } from '../../config/category-colors.config';

@Component({
  selector: 'app-category-color-picker',
  changeDetection: ChangeDetectionStrategy.OnPush,
  standalone: true,
  imports: [TooltipModule, TranslateModule],
  templateUrl: './category-color-picker.html',
  styleUrl: './category-color-picker.scss',
})
export class CategoryColorPickerComponent {
  // Inputs
  selectedColor = input.required<string>();

  // Outputs
  colorChange = output<string>();

  // Available colors
  readonly availableColors = getAllCategoryColors();

  onColorSelect(color: string): void {
    this.colorChange.emit(color);
  }
}
