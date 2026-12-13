import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { CategoryStore } from '../../features/categories/store/category.store';
import { TodoStore } from '../../features/todos/store/todo.store';
import { AuthStore } from '../store/auth.store';
import { ColorService } from './color.service';
import { CommandPaletteService } from './command-palette.service';
import { LanguageService } from './language.service';
import { ThemeService } from './theme.service';

// Mock dependencies
class MockAuthStore {
  isAuthenticated = signal(true);
  userAvatar = signal(null);
}

class MockCategoryStore {
  categories = signal([]);
  selectedCategoryIds = signal([]);
  createCategory = jasmine.createSpy('createCategory');
}

class MockTodoStore {
  todos = signal([]);
}

describe('CommandPaletteService', () => {
  let service: CommandPaletteService;
  let categoryStore: MockCategoryStore;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        CommandPaletteService,
        { provide: CategoryStore, useClass: MockCategoryStore },
        { provide: AuthStore, useClass: MockAuthStore },
        { provide: TodoStore, useClass: MockTodoStore },
        {
          provide: ColorService,
          useValue: { setColorPalette: jasmine.createSpy() },
        },
        {
          provide: ThemeService,
          useValue: { setMode: jasmine.createSpy() },
        },
        {
          provide: LanguageService,
          useValue: { setLanguage: jasmine.createSpy() },
        },
        {
          provide: Router,
          useValue: { navigate: jasmine.createSpy() },
        },
      ],
    });

    service = TestBed.inject(CommandPaletteService);
    categoryStore = TestBed.inject(
      CategoryStore,
    ) as unknown as MockCategoryStore;
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });

  it('should call createCategory with correct casing', () => {
    const query = 'My Category';
    const commands = service.getTaskCommands(query);
    const addCommand = commands.find((c) => c.id === 'category-add-dynamic');

    expect(addCommand).toBeDefined();
    if (addCommand) {
      addCommand.action();
      expect(categoryStore.createCategory).toHaveBeenCalledWith({
        name: 'My Category',
      });
    }
  });
});
