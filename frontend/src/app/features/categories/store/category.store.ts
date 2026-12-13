import { computed, inject, Injectable, signal } from '@angular/core';
import {
  CategoriesService,
  Category,
  CategoryCreate,
  CategoryUpdate,
} from '@api';
import { OfflineDataService } from '../../../core/services/offline-data.service';
import { AuthStore } from '../../../core/store/auth.store';
import { extractApiMessageCode } from '../../../core/utils/api-error.util';
import { isServerUnreachable } from '../../../core/utils/network-error.util';

/**
 * CategoryStore - Centralized state management for categories using Angular Signals.
 *
 * This store follows the Signal Store pattern with:
 * - Private writable signals for internal state
 * - Public readonly signals for consumers
 * - Computed signals for derived state
 * - Methods for state mutations
 * - Offline: categories come from OfflineDataService when the server can't be
 *   reached, and every list the server confirms is saved there
 */
@Injectable({
  providedIn: 'root',
})
export class CategoryStore {
  readonly #categoriesService = inject(CategoriesService);
  readonly #authStore = inject(AuthStore);
  readonly #offlineData = inject(OfflineDataService);

  // Private writable state signals
  readonly #categories = signal<Category[]>([]);
  readonly #loading = signal(false);
  readonly #error = signal<string | null>(null);
  readonly #selectedCategoryIds = signal<Set<number>>(new Set());

  // Public readonly signals (exposed to components)
  readonly categories = this.#categories.asReadonly();
  readonly loading = this.#loading.asReadonly();
  readonly error = this.#error.asReadonly();

  // Multi-select: array of selected category IDs
  readonly selectedCategoryIds = computed(() =>
    Array.from(this.#selectedCategoryIds()),
  );

  // Dialog state
  readonly #dialogVisible = signal(false);
  readonly #editingCategory = signal<Category | null>(null);

  readonly dialogVisible = this.#dialogVisible.asReadonly();
  readonly editingCategory = this.#editingCategory.asReadonly();

  // Check if any categories are selected
  readonly hasSelection = computed(() => this.#selectedCategoryIds().size > 0);

  // Computed signals for derived state
  readonly selectedCategories = computed(() =>
    this.#categories().filter((g) => this.#selectedCategoryIds().has(g.id)),
  );

  readonly categoriesCount = computed(() => this.#categories().length);

  readonly hasCategories = computed(() => this.#categories().length > 0);

  // For backwards compatibility - returns first selected category id or null
  readonly selectedCategoryId = computed(() => {
    const ids = this.selectedCategoryIds();
    return ids.length > 0 ? ids[0] : null;
  });

  // ==================== Actions ====================

  #setSyncedCategories(categories: Category[]): void {
    this.#categories.set(categories);
    this.#offlineData.saveCategories(categories);
  }

  loadCategories(): void {
    this.#error.set(null);

    if (this.#authStore.isOfflineSession()) {
      this.#categories.set(this.#offlineData.latestCategories());
      return;
    }

    this.#loading.set(true);
    this.#categoriesService.getCategoriesCategoriesGet().subscribe({
      next: (categories) => {
        this.#setSyncedCategories(categories);
        this.#loading.set(false);
      },
      error: (err: unknown) => {
        if (isServerUnreachable(err)) {
          // Offline: show the last synced categories instead of an error.
          this.#categories.set(this.#offlineData.latestCategories());
          this.#loading.set(false);
          return;
        }
        this.#error.set(
          extractApiMessageCode(err) ??
            (err instanceof Error ? err.message : null) ??
            'Failed to load categories',
        );
        this.#loading.set(false);
      },
    });
  }

  /** Resolves with the created category, or `null` when the request failed. */
  createCategory(categoryData: CategoryCreate): Promise<Category | null> {
    return new Promise((resolve) => {
      this.#categoriesService
        .createCategoryCategoriesPost(categoryData)
        .subscribe({
          next: (newCategory) => {
            this.#setSyncedCategories([...this.#categories(), newCategory]);
            this.closeDialog();
            resolve(newCategory);
          },
          error: (err: Error) => {
            this.#error.set(err.message);
            resolve(null);
          },
        });
    });
  }

  updateCategory(id: number, update: CategoryUpdate): void {
    this.#categoriesService
      .updateCategoryCategoriesCategoryIdPut(id, update)
      .subscribe({
        next: (updatedCategory) => {
          this.#setSyncedCategories(
            this.#categories().map((g) => (g.id === id ? updatedCategory : g)),
          );
          this.closeDialog();
        },
        error: (err: Error) => {
          this.#error.set(err.message);
        },
      });
  }

  deleteCategory(id: number): void {
    this.#categoriesService
      .deleteCategoryCategoriesCategoryIdDelete(id)
      .subscribe({
        next: () => {
          this.#setSyncedCategories(
            this.#categories().filter((g) => g.id !== id),
          );
          // Clear from selection if deleted
          this.#selectedCategoryIds.update((set) => {
            const newSet = new Set(set);
            newSet.delete(id);
            return newSet;
          });
        },
        error: (err: Error) => {
          this.#error.set(err.message);
        },
      });
  }

  // ==================== Dialog Actions ====================

  showCreateDialog(): void {
    this.#editingCategory.set(null);
    this.#dialogVisible.set(true);
  }

  showEditDialog(category: Category): void {
    this.#editingCategory.set(category);
    this.#dialogVisible.set(true);
  }

  closeDialog(): void {
    this.#dialogVisible.set(false);
    this.#editingCategory.set(null);
  }

  // ==================== Selection Actions ====================

  /**
   * Toggle selection of a single category (for checkbox behavior)
   */
  toggleCategorySelection(id: number): void {
    this.#selectedCategoryIds.update((set) => {
      const newSet = new Set(set);
      if (newSet.has(id)) {
        newSet.delete(id);
      } else {
        newSet.add(id);
      }
      return newSet;
    });
  }

  /**
   * Check if a category is selected
   */
  isCategorySelected(id: number): boolean {
    return this.#selectedCategoryIds().has(id);
  }

  /**
   * Select a single category (clears other selections) - for backwards compat
   */
  selectCategory(id: number | null): void {
    if (id === null) {
      this.clearSelection();
    } else {
      this.#selectedCategoryIds.set(new Set([id]));
    }
  }

  /**
   * Clear all selections
   */
  clearSelection(): void {
    this.#selectedCategoryIds.set(new Set());
  }

  setError(message: string): void {
    this.#error.set(message);
  }

  clearError(): void {
    this.#error.set(null);
  }
}
