import {
  ChangeDetectionStrategy,
  Component,
  input,
  linkedSignal,
  output,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  FormField,
  form,
  maxLength,
  required,
  schema,
} from '@angular/forms/signals';
import { Category, CategoryColor, CategoryCreate, CategoryUpdate } from '@api';
import { TranslatePipe } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import { InputTextModule } from 'primeng/inputtext';
import { FormFieldComponent } from '../../../../shared/ui/form-field/form-field.component';
import { CategoryColorPickerComponent } from '../category-color-picker/category-color-picker.component';

interface CategoryFormModel {
  name: string;
  color: CategoryColor;
}

const categorySchema = schema<CategoryFormModel>((p) => {
  required(p.name);
  maxLength(p.name, 50);
});

@Component({
  selector: 'app-category-form',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    FormField,
    InputTextModule,
    ButtonModule,
    TranslatePipe,
    CategoryColorPickerComponent,
    FormFieldComponent,
  ],
  templateUrl: './category-form.html',
  styleUrl: './category-form.scss',
})
export class CategoryFormComponent {
  category = input<Category | null>(null);

  saveCategory = output<CategoryCreate | CategoryUpdate>();
  formCancel = output<void>();

  readonly categoryModel = linkedSignal<Category | null, CategoryFormModel>({
    source: this.category,
    computation: (g) => ({
      name: g?.name ?? '',
      color: (g?.color as CategoryColor) ?? CategoryColor.Blue,
    }),
  });

  readonly categoryForm = form(this.categoryModel, categorySchema);

  readonly isSubmitting = signal(false);

  onSubmit(): void {
    if (this.categoryForm().invalid()) return;

    this.isSubmitting.set(true);

    const model = this.categoryModel();
    const data: CategoryCreate | CategoryUpdate = {
      name: model.name.trim(),
      color: model.color,
    };

    this.saveCategory.emit(data);
    this.isSubmitting.set(false);
  }

  onCancel(): void {
    this.formCancel.emit();
  }

  onColorChange(newColor: string): void {
    this.categoryModel.update((m) => ({
      ...m,
      color: newColor as CategoryColor,
    }));
  }
}
