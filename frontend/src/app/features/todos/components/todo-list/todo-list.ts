import { CdkDragDrop, DragDropModule } from '@angular/cdk/drag-drop';
import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  HostListener,
  inject,
  OnInit,
  PLATFORM_ID,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { Category, Todo, TodoCreate } from '@api';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ConfirmationService } from 'primeng/api';
import { ButtonModule } from 'primeng/button';
import { CardModule } from 'primeng/card';
import { CheckboxModule } from 'primeng/checkbox';
import { ConfirmDialogModule } from 'primeng/confirmdialog';
import { DialogModule } from 'primeng/dialog';
import { InputTextModule } from 'primeng/inputtext';
import { MessageModule } from 'primeng/message';
import { SkeletonModule } from 'primeng/skeleton';
import { TagModule } from 'primeng/tag';
import { TooltipModule } from 'primeng/tooltip';
import { LanguageService } from '../../../../core/services/language.service';
import { TaskReactions } from '../../../../core/services/mascot-scenes';
import { MascotService } from '../../../../core/services/mascot.service';
import { AuthStore } from '../../../../core/store/auth.store';
import { BadgeComponent } from '../../../../shared/ui/badge/badge.component';
import { EmptyStateComponent } from '../../../../shared/ui/empty-state/empty-state.component';
import { IconButtonDirective } from '../../../../shared/ui/icon-button/icon-button.directive';
import {
  formatDateTime,
  relativeTimeFrom,
} from '../../../../shared/utils/date.util';
import { SidebarComponent } from '../../../categories/components/sidebar/sidebar.component';
import { CategoryStore } from '../../../categories/store/category.store';
import { TodoStore } from '../../store/todo.store';
import {
  DueStatus,
  dueStatus,
  formatCompletedLabel,
  formatDueFull,
  formatDueLabel,
  reminderKey,
} from '../../utils/due-date.util';
import { MascotBubbleComponent } from '../mascot-bubble/mascot-bubble';
import { TodoFormComponent } from '../todo-form/todo-form';
import { TodoMascotComponent } from '../todo-mascot/todo-mascot';

type StatusFilter = 'all' | 'pending' | 'completed';

/** Everything a row shows, so the template only reads properties. */
interface TodoRow {
  todo: Todo;
  canEdit: boolean;
  pending: boolean;
  category: Category | undefined;
  due: {
    state: DueStatus | null;
    label: string;
    tooltip: string;
    reminder: string | null;
  } | null;
  createdRelative: string;
  createdFull: string;
  /** Null unless the task is completed and the completion time is known. */
  completed: { label: string; tooltip: string } | null;
  /**
   * Null for a task never changed since it was created, and when `completed`
   * is shown (the last change is then usually the completion).
   */
  updatedRelative: string | null;
  updatedFull: string | null;
}

@Component({
  selector: 'app-todo-list',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    TodoFormComponent,
    TodoMascotComponent,
    MascotBubbleComponent,
    CardModule,
    ButtonModule,
    CheckboxModule,
    TagModule,
    SkeletonModule,
    DialogModule,
    MessageModule,
    ConfirmDialogModule,
    InputTextModule,
    TranslatePipe,
    DragDropModule,
    TooltipModule,
    SidebarComponent,
    BadgeComponent,
    IconButtonDirective,
    EmptyStateComponent,
  ],
  providers: [ConfirmationService],
  templateUrl: './todo-list.html',
  styleUrl: './todo-list.scss',
})
export class TodoListComponent implements OnInit {
  readonly #store = inject(TodoStore);
  readonly #authStore = inject(AuthStore);
  readonly #categoryStore = inject(CategoryStore);
  readonly #confirmationService = inject(ConfirmationService);
  readonly #platformId = inject(PLATFORM_ID);
  readonly #translate = inject(TranslateService);
  readonly #route = inject(ActivatedRoute);
  readonly #router = inject(Router);
  readonly #document = inject(DOCUMENT);
  readonly #destroyRef = inject(DestroyRef);
  readonly #language = inject(LanguageService);
  readonly #mascot = inject(MascotService);

  readonly addButton = viewChild<ElementRef<HTMLButtonElement>>('addButton');
  readonly scrollContainer =
    viewChild<ElementRef<HTMLElement>>('scrollContainer');
  readonly searchInput = viewChild<ElementRef<HTMLInputElement>>('searchInput');
  readonly todoForm = viewChild(TodoFormComponent);
  readonly fabMascot = viewChild('fabMascot', { read: TodoMascotComponent });
  readonly formMascot = viewChild('formMascot', { read: TodoMascotComponent });
  /** Where the mascot sits on the open form. */
  readonly formPerch = viewChild<ElementRef<HTMLElement>>('formPerch');

  readonly isBrowser = signal(false);
  readonly statusFilter = signal<StatusFilter>('all');
  readonly searchQuery = signal('');
  readonly focusedIndex = signal(-1);
  /** Drives the due chips; refreshed every minute and when the tab shows again. */
  readonly now = signal(new Date());

  readonly todos = computed(() => {
    const status = this.statusFilter();
    const query = this.searchQuery().trim().toLowerCase();
    let list = this.#store.filteredTodos();

    if (status === 'pending') {
      list = list.filter((t) => !t.completed);
    } else if (status === 'completed') {
      list = list.filter((t) => t.completed);
    }

    if (query) {
      list = list.filter(
        (t) =>
          t.title.toLowerCase().includes(query) ||
          (t.description?.toLowerCase().includes(query) ?? false),
      );
    }

    return list;
  });

  /**
   * `todos()` with the texts and flags each row shows, in the same order
   * (focus and drag indices match). Recomputed when its data changes, and
   * with `now` so relative and due labels stay current.
   */
  readonly rows = computed<TodoRow[]>(() => {
    const now = this.now();
    const lang = this.#language.currentLang();
    const categories = this.#categoriesById();
    const pendingIds = this.#store.pendingTodoIds();
    // Not just `now`: a task created since the last tick would be "in the future".
    const nowMs = Math.max(now.getTime(), Date.now());
    const words = {
      today: this.#translate.instant('TODOS.LIST.DUE_TODAY'),
      tomorrow: this.#translate.instant('TODOS.LIST.DUE_TOMORROW'),
      yesterday: this.#translate.instant('TODOS.LIST.DUE_YESTERDAY'),
    };
    const completedWords = {
      today: this.#translate.instant('TODOS.LIST.COMPLETED_TODAY'),
      yesterday: this.#translate.instant('TODOS.LIST.COMPLETED_YESTERDAY'),
    };

    return this.todos().map((todo) => {
      let completed: TodoRow['completed'] = null;
      if (todo.completed && todo.completedAt) {
        // `nowMs`, not `now`: a task completed since the last tick would be
        // cut back to that tick.
        const when = formatCompletedLabel(
          todo.completedAt,
          new Date(nowMs),
          lang,
          completedWords,
        );
        completed = {
          label: this.#translate.instant('TODOS.LIST.COMPLETED_LABEL', {
            when,
          }),
          tooltip: `${this.#translate.instant('TODOS.LIST.COMPLETED_AT')}: ${formatDateTime(todo.completedAt)}`,
        };
      }
      const updated = !completed && todo.updatedAt !== todo.createdAt;
      let due: TodoRow['due'] = null;
      if (todo.dueDate) {
        const state = dueStatus(todo, now);
        const reminder = this.#reminderLabel(todo);
        due = {
          state,
          reminder,
          label: formatDueLabel(todo.dueDate, todo.dueTime, now, lang, words),
          tooltip: this.#dueTooltip(todo, state, reminder, lang),
        };
      }
      return {
        todo,
        due,
        canEdit: this.canEditTodo(todo),
        pending: pendingIds.has(todo.id),
        category: todo.categoryId ? categories.get(todo.categoryId) : undefined,
        createdRelative: relativeTimeFrom(todo.createdAt, lang, nowMs),
        createdFull: formatDateTime(todo.createdAt),
        completed,
        updatedRelative: updated
          ? relativeTimeFrom(todo.updatedAt, lang, nowMs)
          : null,
        updatedFull: updated ? formatDateTime(todo.updatedAt) : null,
      };
    });
  });

  readonly progressPercent = computed(() => {
    const total = this.totalTodos();
    if (total === 0) return 0;
    return Math.round((this.completedTodos().length / total) * 100);
  });

  readonly isFiltered = computed(
    () => this.statusFilter() !== 'all' || this.searchQuery().trim().length > 0,
  );

  // Reordering maps displayed-list indices onto the full list, so it is only
  // valid when the displayed list IS the full list (no status/search/category
  // filter). Otherwise a drop at "index 2" of a filtered view would splice
  // the wrong position in the unfiltered list.
  // Reorder sends the new index right away, so it needs the server and
  // nothing queued before it.
  readonly canReorder = computed(
    () =>
      !this.isFiltered() &&
      !this.hasCategorySelection() &&
      this.#canWrite() &&
      this.#store.pendingCount() === 0,
  );

  readonly #categoriesById = computed(
    () => new Map(this.#categoryStore.categories().map((g) => [g.id, g])),
  );

  readonly loading = this.#store.loading;
  readonly error = this.#store.error;
  readonly editingTodo = this.#store.editingTodo;
  readonly formVisible = this.#store.formVisible;
  /** Set by the "+" on a category: the new task starts in it. */
  readonly formPreset = signal<{ categoryId: number } | null>(null);
  readonly saving = this.#store.saving;
  readonly hasOverdue = computed(() =>
    this.rows().some((row) => row.due?.state === 'overdue'),
  );
  readonly #reactions = new TaskReactions();
  readonly mascotEnabled = this.#mascot.enabled;
  readonly completedTodos = this.#store.completedTodos;
  readonly pendingTodos = this.#store.pendingTodos;
  readonly totalTodos = this.#store.totalCount;
  /** Todos can be changed offline too; the changes are queued. */
  readonly hasSession = this.#authStore.hasSession;
  readonly selectedCategories = this.#categoryStore.selectedCategories;
  readonly hasCategorySelection = this.#categoryStore.hasSelection;

  /** False offline: reordering needs the server. */
  readonly #canWrite = this.#authStore.canWrite;
  readonly #currentUser = this.#authStore.currentUser;

  /** What had focus when the form opened; it gets focus back on close. */
  #returnFocusTo: HTMLElement | null = null;
  /**
   * Where the mascot was when the form opened (the button) or closed (the
   * form's top edge): it jumps from there to the other one.
   */
  #mascotJumpFrom: DOMRect | null = null;

  constructor() {
    // A component's effects run before its template is refreshed, so the
    // mascot about to be removed can still be measured here.
    effect(() => {
      const open = this.formVisible();
      untracked(() => {
        const leaving = open ? this.addButton() : this.formPerch();
        this.#mascotJumpFrom =
          this.isBrowser() && this.mascotEnabled() && leaving
            ? leaving.nativeElement.getBoundingClientRect()
            : null;
      });
    });
    effect(() => {
      const mascot = this.formMascot();
      const perch = this.formPerch()?.nativeElement;
      if (mascot && perch) {
        untracked(() =>
          mascot.jumpIn(this.#takeMascotJumpFrom(), () =>
            this.#perchRect(perch),
          ),
        );
      }
    });
    effect(() => {
      const mascot = this.fabMascot();
      if (mascot) {
        untracked(() => {
          const from = this.#takeMascotJumpFrom();
          if (from) {
            mascot.jumpIn(from);
          }
        });
      }
    });

    let seen = this.#store.feedback();
    effect(() => {
      const event = this.#store.feedback();
      if (!event || event === seen) return;
      const target = this.formVisible() ? this.formMascot() : this.fabMascot();
      if (!target) return;
      seen = event;
      untracked(() => target.react(this.#reactions.next(event.kind)));
    });
    // Load categories for a session, and again when an offline session turns
    // into a real one (from the offline snapshot first, then the server).
    effect(() => {
      const isAuthenticated = this.#authStore.isAuthenticated();
      const isOfflineSession = this.#authStore.isOfflineSession();
      if (
        isPlatformBrowser(this.#platformId) &&
        (isAuthenticated || isOfflineSession)
      ) {
        untracked(() => this.#categoryStore.loadCategories());
      }
    });
  }

  ngOnInit(): void {
    this.isBrowser.set(isPlatformBrowser(this.#platformId));
    if (this.isBrowser()) {
      this.#openFormFromShortcut();
      this.#keepNowFresh();
    }
  }

  #keepNowFresh(): void {
    const refresh = (): void => this.now.set(new Date());
    const onVisibility = (): void => {
      if (this.#document.visibilityState === 'visible') refresh();
    };
    const interval = setInterval(refresh, 60_000);
    this.#document.addEventListener('visibilitychange', onVisibility);
    this.#destroyRef.onDestroy(() => {
      clearInterval(interval);
      this.#document.removeEventListener('visibilitychange', onVisibility);
    });
  }

  /**
   * The "New task" shortcut of the installed app (manifest `shortcuts`)
   * opens /todos?action=new. The parameter is dropped right away, so a
   * reload or the back button doesn't open the form again.
   */
  #openFormFromShortcut(): void {
    if (this.#route.snapshot.queryParamMap.get('action') !== 'new') {
      return;
    }
    void this.#router.navigate([], {
      relativeTo: this.#route,
      queryParams: { action: null },
      queryParamsHandling: 'merge',
      replaceUrl: true,
    });
    this.showCreateForm();
  }

  #dueTooltip(
    todo: Todo,
    state: DueStatus | null,
    reminder: string | null,
    lang: string,
  ): string {
    const text = this.#translate.instant('TODOS.LIST.DUE_TOOLTIP', {
      date: formatDueFull(todo.dueDate!, todo.dueTime, lang),
    });
    const withStatus =
      state === 'overdue'
        ? `${text} – ${this.#translate.instant('TODOS.LIST.DUE_OVERDUE')}`
        : text;
    return reminder
      ? `${withStatus} – ${this.#translate.instant('TODOS.LIST.REMINDER_TOOLTIP', { choice: reminder })}`
      : withStatus;
  }

  /** The reminder choice in words, or null without a reminder. */
  #reminderLabel(todo: Todo): string | null {
    const offset = todo.reminderOffsetMinutes;
    if (offset == null) {
      return null;
    }
    const key = reminderKey(offset, !!todo.dueTime);
    return key ? this.#translate.instant(`TODOS.FORM.${key}`) : null;
  }

  #focusSearch(): void {
    const el = this.searchInput()?.nativeElement;
    if (el) {
      el.focus();
      el.select();
    }
  }

  #moveFocus(delta: number): void {
    const list = this.todos();
    if (list.length === 0) return;
    const current = this.focusedIndex();
    let next = current + delta;
    if (current === -1) {
      next = delta > 0 ? 0 : list.length - 1;
    }
    next = Math.max(0, Math.min(list.length - 1, next));
    this.focusedIndex.set(next);
    this.#scrollFocusedIntoView();
  }

  #toggleFocusedTodo(): void {
    const idx = this.focusedIndex();
    const list = this.todos();
    if (idx < 0 || idx >= list.length) return;
    const todo = list[idx];
    if (!this.canEditTodo(todo)) return;
    this.toggleTodoCompletion(todo);
  }

  #scrollFocusedIntoView(): void {
    if (!this.isBrowser()) return;
    queueMicrotask(() => {
      const container = this.scrollContainer()?.nativeElement;
      if (!container) return;
      const el = container.querySelector<HTMLElement>('.todo-row.is-focused');
      if (el) {
        // Real focus, so screen readers follow j/k too.
        el.focus({ preventScroll: true });
        el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    });
  }

  #takeMascotJumpFrom(): DOMRect | null {
    const from = this.#mascotJumpFrom;
    this.#mascotJumpFrom = null;
    return from;
  }

  /**
   * The perch's place once the dialog's opening zoom (a scale around its
   * centre) is over, so the mascot lands where it will stay.
   */
  #perchRect(perch: HTMLElement): DOMRect {
    const rect = perch.getBoundingClientRect();
    const dialog = perch.closest<HTMLElement>('.p-dialog');
    if (!dialog?.offsetWidth) return rect;
    const box = dialog.getBoundingClientRect();
    const scale = box.width / dialog.offsetWidth;
    const cx = box.left + box.width / 2;
    const cy = box.top + box.height / 2;
    return new DOMRect(
      cx + (rect.left - cx) / scale,
      cy + (rect.top - cy) / scale,
      rect.width / scale,
      rect.height / scale,
    );
  }

  #rememberFocus(): void {
    const active = this.#document.activeElement;
    this.#returnFocusTo =
      active instanceof HTMLElement && active !== this.#document.body
        ? active
        : null;
  }

  /**
   * The FAB is re-rendered when the dialog closes, so wait a tick. Falls
   * back to the FAB when the opener is gone (it was the FAB itself, or
   * its row was deleted).
   */
  #restoreFocus(): void {
    const opener = this.#returnFocusTo;
    this.#returnFocusTo = null;
    setTimeout(() => {
      const target = opener?.isConnected
        ? opener
        : this.addButton()?.nativeElement;
      target?.focus();
    });
  }

  setStatusFilter(filter: StatusFilter): void {
    this.statusFilter.set(filter);
    this.focusedIndex.set(-1);
  }

  clearSearch(): void {
    this.searchQuery.set('');
    this.searchInput()?.nativeElement.focus();
  }

  resetFilters(): void {
    this.statusFilter.set('all');
    this.searchQuery.set('');
    this.focusedIndex.set(-1);
  }

  setFocus(index: number): void {
    this.focusedIndex.set(index);
  }

  showCreateForm(categoryId: number | null = null): void {
    if (!this.hasSession()) return;
    this.formPreset.set(categoryId === null ? null : { categoryId });
    this.#rememberFocus();
    this.#store.showCreateForm();
  }

  editTodo(todo: Todo): void {
    if (!this.canEditTodo(todo)) {
      this.#store.setError(
        this.#translate.instant('TODOS.MESSAGES.ERROR_NO_PERM_EDIT'),
      );
      return;
    }
    this.#rememberFocus();
    this.#store.showEditForm(todo.id);
  }

  /** Double-click on a row opens the same edit form as the pencil button. */
  onRowDblClick(event: MouseEvent, row: TodoRow): void {
    const target = event.target as HTMLElement | null;
    // Controls inside the row keep their own behaviour (a double-click on the checkbox
    // toggles it twice, on the delete button asks twice, ...).
    if (!row.canEdit || target?.closest('button, a, input, p-checkbox')) return;
    // The double-click also selects the word under the pointer; drop it.
    getSelection()?.removeAllRanges();
    this.editTodo(row.todo);
  }

  saveTodo(todoData: TodoCreate): void {
    const editing = this.#store.editingTodo();
    if (editing) {
      this.#store.updateTodo(editing.id, todoData);
    } else {
      // Added from a category's "+": the active filter must not hide it.
      if (
        this.formPreset() &&
        todoData.categoryId &&
        this.hasCategorySelection() &&
        !this.#categoryStore.isCategorySelected(todoData.categoryId)
      ) {
        this.#categoryStore.toggleCategorySelection(todoData.categoryId);
      }
      this.#store.createTodo(todoData);
    }
  }

  toggleTodoCompletion(todo: Todo): void {
    this.#store.toggleTodo(todo);
  }

  deleteTodo(todo: Todo): void {
    if (!this.canEditTodo(todo)) {
      this.#store.setError(
        this.#translate.instant('TODOS.MESSAGES.ERROR_NO_PERM_DELETE'),
      );
      return;
    }

    this.#confirmationService.confirm({
      message: this.#translate.instant(
        'TODOS.MESSAGES.DELETE_CONFIRM_MESSAGE',
        {
          title: todo.title,
        },
      ),
      header: this.#translate.instant('TODOS.MESSAGES.DELETE_CONFIRM_TITLE'),
      icon: 'pi pi-exclamation-triangle',
      acceptLabel: this.#translate.instant('TODOS.FORM.SUBMIT_DELETE'),
      rejectLabel: this.#translate.instant('TODOS.FORM.CANCEL'),
      accept: () => {
        this.#store.deleteTodo(todo.id);
      },
    });
  }

  canEditTodo(todo: Todo): boolean {
    const user = this.#currentUser();
    return this.hasSession() && !!user && user.id === todo.userId;
  }

  clearError(): void {
    this.#store.clearError();
  }

  @HostListener('window:keydown', ['$event'])
  onKeydown(event: KeyboardEvent): void {
    if (this.formVisible()) return;
    if (event.ctrlKey || event.metaKey || event.altKey) return;

    const target = event.target as HTMLElement | null;
    const isTyping =
      !!target &&
      (target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.isContentEditable);

    if (isTyping) {
      if (event.key === 'Escape' && target?.id === 'todo-search-input') {
        event.preventDefault();
        this.searchQuery.set('');
        target.blur();
      }
      return;
    }

    switch (event.key) {
      case 'n':
      case 'N':
        event.preventDefault();
        this.showCreateForm();
        break;
      case '/':
        event.preventDefault();
        this.#focusSearch();
        break;
      case 'j':
      case 'J':
        event.preventDefault();
        this.#moveFocus(1);
        break;
      case 'k':
      case 'K':
        event.preventDefault();
        this.#moveFocus(-1);
        break;
      case 'x':
      case 'X':
        event.preventDefault();
        this.#toggleFocusedTodo();
        break;
    }
  }

  onSearchInput(value: string): void {
    this.searchQuery.set(value);
    this.focusedIndex.set(-1);
  }

  onVisibleChange(isVisible: boolean): void {
    if (!isVisible) {
      this.#store.hideForm();
    }
  }

  onDialogHide(): void {
    this.formPreset.set(null);
    this.todoForm()?.reset();
    this.#restoreFocus();
  }

  onDrop(event: CdkDragDrop<Todo[]>): void {
    if (!this.canReorder()) return;
    if (event.previousContainer === event.container) {
      if (event.previousIndex === event.currentIndex) {
        return;
      }
      const todoToMove = this.todos()[event.previousIndex];
      this.#store.reorderTodo(todoToMove.id, event.currentIndex);
    }
  }
}
