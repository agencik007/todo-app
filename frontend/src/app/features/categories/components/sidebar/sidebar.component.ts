import { UpperCasePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Category, CategoryCreate, CategoryUpdate } from '@api';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ConfirmationService } from 'primeng/api';
import { ButtonModule } from 'primeng/button';
import { CheckboxModule } from 'primeng/checkbox';
import { ConfirmDialogModule } from 'primeng/confirmdialog';
import { DialogModule } from 'primeng/dialog';
import { TooltipModule } from 'primeng/tooltip';
import { ScreenSizeService } from '../../../../core/services/screen-size.service';
import { SidebarService } from '../../../../core/services/sidebar.service';
import { AuthStore } from '../../../../core/store/auth.store';
import { CategoryColorHexPipe } from '../../../../shared/pipes/category-color-hex.pipe';
import { AppLogoComponent } from '../../../../shared/ui/app-logo/app-logo';
import { IconButtonDirective } from '../../../../shared/ui/icon-button/icon-button.directive';
import { CategoryStore } from '../../store/category.store';
import { CategoryFormComponent } from '../category-form/category-form.component';

@Component({
  selector: 'app-sidebar',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    UpperCasePipe,
    FormsModule,
    CategoryFormComponent,
    CategoryColorHexPipe,
    ButtonModule,
    CheckboxModule,
    ConfirmDialogModule,
    DialogModule,
    TranslatePipe,
    TooltipModule,
    IconButtonDirective,
    AppLogoComponent,
  ],
  providers: [ConfirmationService],
  templateUrl: './sidebar.html',
  styleUrl: './sidebar.scss',
})
export class SidebarComponent {
  readonly #categoryStore = inject(CategoryStore);
  readonly #confirmationService = inject(ConfirmationService);
  readonly #translate = inject(TranslateService);
  protected readonly sidebarService = inject(SidebarService);
  protected readonly screenSize = inject(ScreenSizeService);

  readonly categories = this.#categoryStore.categories;
  readonly selectedCategoryIds = this.#categoryStore.selectedCategoryIds;
  readonly hasSelection = this.#categoryStore.hasSelection;
  readonly loading = this.#categoryStore.loading;
  /** False offline: changes need the server. */
  readonly canWrite = inject(AuthStore).canWrite;

  isDialogVisible = this.#categoryStore.dialogVisible;
  isCollapsed = signal(false);
  categoriesExpanded = signal(true);

  // For edit mode
  editingCategory = this.#categoryStore.editingCategory;

  readonly dialogTitle = computed(() =>
    this.editingCategory()
      ? 'CATEGORIES.FORM.TITLE_EDIT'
      : 'CATEGORIES.FORM.TITLE_CREATE',
  );

  // ==================== Dialog methods ====================

  showAddDialog(event: Event): void {
    event.stopPropagation();
    this.#categoryStore.showCreateDialog();
  }

  showEditDialog(event: Event, category: Category): void {
    event.stopPropagation();
    this.#categoryStore.showEditDialog(category);
  }

  hideDialog(): void {
    this.#categoryStore.closeDialog();
  }

  onSaveCategory(data: CategoryCreate | CategoryUpdate): void {
    const editing = this.editingCategory();
    if (editing) {
      this.#categoryStore.updateCategory(editing.id, data as CategoryUpdate);
    } else {
      this.#categoryStore.createCategory(data as CategoryCreate);
    }
  }

  // ==================== Delete methods ====================

  confirmDeleteCategory(event: Event, category: Category): void {
    event.stopPropagation();
    this.#confirmationService.confirm({
      message: this.#translate.instant(
        'CATEGORIES.MESSAGES.DELETE_CONFIRM_MESSAGE',
        { name: category.name },
      ),
      header: this.#translate.instant(
        'CATEGORIES.MESSAGES.DELETE_CONFIRM_TITLE',
      ),
      icon: 'pi pi-exclamation-triangle',
      acceptLabel: this.#translate.instant('CATEGORIES.FORM.SUBMIT_DELETE'),
      rejectLabel: this.#translate.instant('CATEGORIES.FORM.CANCEL'),
      accept: () => {
        this.#categoryStore.deleteCategory(category.id);
      },
    });
  }

  // ==================== Selection methods ====================

  toggleCategorySelection(
    event: { originalEvent?: Event },
    categoryId: number,
  ): void {
    event.originalEvent?.stopPropagation();
    this.#categoryStore.toggleCategorySelection(categoryId);
  }

  isCategorySelected(categoryId: number): boolean {
    return this.#categoryStore.isCategorySelected(categoryId);
  }

  clearSelection(event: Event): void {
    event.stopPropagation();
    this.#categoryStore.clearSelection();
  }

  // ==================== UI methods ====================

  toggleCollapse(): void {
    if (this.screenSize.isMobile()) {
      this.sidebarService.closeMobile();
    } else {
      this.isCollapsed.update((v) => !v);
    }
  }

  toggleCategories(event: Event): void {
    event.stopPropagation();
    this.categoriesExpanded.update((v) => !v);
  }
}
